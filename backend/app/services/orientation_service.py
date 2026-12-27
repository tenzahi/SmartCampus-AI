"""Orientation personnalisée (SA-87).

Correspondance TRANSPARENTE entre le profil déclaré et le catalogue réel
(formations, spécialités, programmes, conditions d'admission publiées).
Aucun score n'est produit, aucune formation inventée : chaque recommandation
est justifiée par des recoupements concrets, listés dans ``reasons``.
"""
import re
import unicodedata
from datetime import date

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.schemas.orientation import (
    OrientationCondition,
    OrientationRecommendation,
    OrientationRequest,
    OrientationResponse,
)

_STOPWORDS = {
    "dans", "pour", "avec", "sans", "sont", "plus", "tres", "tout", "tous", "mais", "comme",
    "etre", "avoir", "faire", "leur", "leurs", "cette", "cela", "ainsi", "entre", "vers",
    "veux", "voudrais", "souhaite", "etude", "etudes", "formation", "formations", "niveau",
    "diplome", "domaine", "bac", "licence", "master", "dune", "dun", "aux", "des", "les",
    "une", "que", "qui", "par", "sur", "son", "ses", "mes", "mon", "ma", "nos", "nous",
}


def _fold(value: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", value.lower()) if unicodedata.category(c) != "Mn"
    )


def _tokens(value: str | None) -> set[str]:
    if not value:
        return set()
    return {
        t for t in re.findall(r"[a-z0-9+#]{4,}", _fold(value)) if t not in _STOPWORDS
    }


def _overlap(profile_tokens: set[str], corpus_tokens: set[str]) -> set[str]:
    """Recoupement exact ou par préfixe commun de 5 lettres (pluriels, dérivés)."""
    found = set()
    for p in profile_tokens:
        for c in corpus_tokens:
            if p == c or (len(p) >= 5 and len(c) >= 5 and p[:5] == c[:5]):
                found.add(p)
                break
    return found


def _follow_up_questions(req: OrientationRequest) -> list[str]:
    questions = []
    if not req.diplome:
        questions.append("Quel diplôme avez-vous obtenu ou préparez-vous actuellement ?")
    if not req.niveau_etudes:
        questions.append("Quel est votre niveau d'études actuel ?")
    if not req.domaine_souhaite:
        questions.append("Quel domaine ou quelle formation vous intéresse ?")
    if not (req.objectifs_academiques or req.objectifs_professionnels):
        questions.append("Quels sont vos objectifs académiques ou professionnels ?")
    if not req.competences:
        questions.append("Quelles compétences ou expériences pertinentes pouvez-vous mentionner ?")
    return questions


def _load_catalogue(db: Session) -> list[dict]:
    today = date.today()
    programmes = db.execute(
        text("SELECT id, etablissement, nom, niveau, description FROM programmes ORDER BY id")
    ).mappings().all()
    specialites = db.execute(
        text("SELECT programme_id, nom, description FROM specialites WHERE actif IS TRUE")
    ).mappings().all()
    pedagogiques = db.execute(
        text("SELECT programme_id, nom, description FROM programmes_pedagogiques WHERE actif IS TRUE")
    ).mappings().all()
    conditions = db.execute(
        text(
            "SELECT programme_id, type_condition, description, valeur, obligatoire "
            "FROM conditions_admission "
            "WHERE actif IS TRUE AND statut_publication = 'publie' "
            "AND (date_debut_validite IS NULL OR date_debut_validite <= :today) "
            "AND (date_fin_validite IS NULL OR date_fin_validite >= :today) "
            "AND programme_id IS NOT NULL ORDER BY id"
        ),
        {"today": today},
    ).mappings().all()

    catalogue = []
    for p in programmes:
        pid = p["id"]
        catalogue.append(
            {
                **dict(p),
                "specialites": [s for s in specialites if s["programme_id"] == pid],
                "pedagogiques": [s for s in pedagogiques if s["programme_id"] == pid],
                "conditions": [c for c in conditions if c["programme_id"] == pid],
            }
        )
    return catalogue


def recommend(db: Session, req: OrientationRequest) -> OrientationResponse:
    intent_tokens = _tokens(
        " ".join(
            filter(
                None,
                [req.domaine_souhaite, req.objectifs_academiques, req.objectifs_professionnels,
                 req.competences, req.specialite],
            )
        )
    )
    background_tokens = _tokens(" ".join(filter(None, [req.diplome, req.specialite, req.niveau_etudes])))

    scored: list[tuple[int, OrientationRecommendation]] = []
    for formation in _load_catalogue(db):
        names = " ".join(
            [formation["nom"], formation["description"] or ""]
            + [f"{s['nom']} {s['description'] or ''}" for s in formation["specialites"]]
            + [f"{s['nom']} {s['description'] or ''}" for s in formation["pedagogiques"]]
        )
        corpus = _tokens(names)
        reasons: list[str] = []
        matched: set[str] = set()

        domain_hits = _overlap(_tokens(req.domaine_souhaite), corpus)
        if domain_hits:
            reasons.append(
                f"Le domaine souhaité correspond au contenu de la formation ({', '.join(sorted(domain_hits))})."
            )
            matched |= domain_hits
        goal_hits = _overlap(
            _tokens(" ".join(filter(None, [req.objectifs_academiques, req.objectifs_professionnels]))),
            corpus,
        ) - domain_hits
        if goal_hits:
            reasons.append(
                f"Vos objectifs recoupent la description de la formation ({', '.join(sorted(goal_hits))})."
            )
            matched |= goal_hits
        skill_hits = _overlap(_tokens(req.competences), corpus) - matched
        if skill_hits:
            reasons.append(
                f"Vos compétences recoupent la formation ({', '.join(sorted(skill_hits))})."
            )
            matched |= skill_hits
        spec_hits = _overlap(_tokens(req.specialite), _tokens(" ".join(s["nom"] for s in formation["specialites"]))) - matched
        if spec_hits:
            reasons.append(
                f"Votre spécialité correspond à une spécialité proposée ({', '.join(sorted(spec_hits))})."
            )
            matched |= spec_hits

        prerequisites = [
            OrientationCondition(
                type_condition=c["type_condition"],
                description=c["description"],
                valeur=c["valeur"],
                obligatoire=bool(c["obligatoire"]),
            )
            for c in formation["conditions"]
        ]
        # Recoupement du parcours avec une condition d'admission publiée
        for c in formation["conditions"]:
            cond_hits = _overlap(
                background_tokens, _tokens(f"{c['description']} {c['valeur'] or ''}")
            )
            if cond_hits:
                reasons.append(
                    f"Votre parcours correspond à une condition d'admission publiée "
                    f"({c['description']})."
                )
                matched |= cond_hits

        if not reasons:
            continue

        gaps: list[str] = []
        if not formation["conditions"]:
            gaps.append("Aucune condition d'admission n'est publiée pour cette formation.")
        for c in formation["conditions"]:
            if c["obligatoire"] and not _overlap(
                background_tokens, _tokens(f"{c['description']} {c['valeur'] or ''}")
            ):
                gaps.append(f"À vérifier auprès de l'établissement : {c['description']}")
        if not req.diplome:
            gaps.append("Votre diplôme n'est pas renseigné : la correspondance avec les conditions est incomplète.")

        scored.append(
            (
                len(reasons) * 100 + len(matched),
                OrientationRecommendation(
                    formation_id=formation["id"],
                    nom=formation["nom"],
                    etablissement=formation["etablissement"],
                    niveau=formation["niveau"],
                    description=formation["description"],
                    score=None,
                    reasons=reasons,
                    matched_terms=sorted(matched),
                    prerequisites=prerequisites,
                    gaps=gaps,
                ),
            )
        )

    scored.sort(key=lambda item: (-item[0], item[1].nom))
    recommendations = [rec for _, rec in scored]
    message = None
    if not recommendations:
        message = (
            "Aucune formation du catalogue ne recoupe clairement les informations fournies. "
            "Précisez votre domaine ou vos objectifs, ou posez la question à l'assistant."
        )
    return OrientationResponse(
        recommendations=recommendations,
        follow_up_questions=_follow_up_questions(req),
        message=message,
    )
