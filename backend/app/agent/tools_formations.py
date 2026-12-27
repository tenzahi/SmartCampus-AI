"""Outils de consultation des formations (SA-62, branchés en SA-65).

- lister_programmes   : la liste des formations du catalogue (IIT, ISB) ;
- detail_formation    : frais, conditions d'admission et spécialités d'une formation (catalogue) ;
- rechercher_documents: les passages des documents officiels (recherche RAG, SA-53).

Chaque outil renvoie un dictionnaire avec un « statut » :
- "ok" : les données sont dans le résultat ;
- "non_disponible" : rien d'officiel trouvé, l'agent doit le dire ;
- "precision_requise" : plusieurs formations correspondent, l'agent doit demander laquelle.
"""
import logging
import unicodedata

from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.agent.registry import ToolContext, ToolSpec, register
from app.services.document_search import rechercher_passages
from app.services.rag_client import Passage, merge_passages, rag_enabled, retrieve_passages

logger = logging.getLogger(__name__)

TOP_K_PASSAGES = 4
MAX_CARACTERES_PASSAGE = 1200   # un passage trop long ralentit Gemma et noie l'information
MAX_FORMATIONS_DETAILLEES = 2

NON_DISPONIBLE = {"statut": "non_disponible"}


def _normaliser(texte: str) -> str:
    """Minuscules, sans accents ni ponctuation : « Génie-Civil » et « genie civil » se ressemblent."""
    sans_accents = unicodedata.normalize("NFD", (texte or "").lower())
    lettres = "".join(c for c in sans_accents if unicodedata.category(c) != "Mn")
    return " ".join("".join(c if c.isalnum() else " " for c in lettres).split())


def _annuler(ctx: ToolContext) -> None:
    """Après une erreur SQL, la session doit être remise à zéro pour que le chat continue."""
    try:
        ctx.db.rollback()
    except Exception:  # pragma: no cover - rien de plus à faire
        logger.exception("rollback impossible après une erreur d'outil")


# ---------- lister_programmes ----------

class ListerProgrammesArgs(BaseModel):
    etablissement: str | None = Field(None, description="IIT ou ISB")
    niveau: str | None = Field(None, description="Licence, Prépa ou Ingénierie")


def lister_programmes(args: ListerProgrammesArgs, ctx: ToolContext) -> dict:
    sql = "SELECT nom, etablissement, niveau, description FROM programmes WHERE 1=1"
    params: dict = {}
    if args.etablissement:
        sql += " AND UPPER(etablissement) = :etab"
        params["etab"] = args.etablissement.upper()
    if args.niveau:
        sql += " AND LOWER(niveau) = LOWER(:niv)"
        params["niv"] = args.niveau
    sql += " ORDER BY etablissement, nom"
    rows = ctx.db.execute(text(sql), params).mappings().all()
    if not rows:
        return dict(NON_DISPONIBLE)
    return {"statut": "ok", "programmes": [dict(r) for r in rows]}


# ---------- detail_formation ----------

class DetailFormationArgs(BaseModel):
    nom: str = Field(description="Nom de la formation, même partiel, par exemple « Génie Civil » ou « Big Data »")
    etablissement: str | None = Field(None, description="IIT ou ISB")


def _trouver_formations(ctx: ToolContext, nom: str, etablissement: str | None) -> list[dict]:
    """Cherche les formations dont le nom contient tous les mots demandés (sans tenir compte des accents)."""
    sql = "SELECT id, etablissement, nom, niveau, description FROM programmes"
    params: dict = {}
    if etablissement:
        sql += " WHERE UPPER(etablissement) = :etab"
        params["etab"] = etablissement.upper()
    programmes = [dict(r) for r in ctx.db.execute(text(sql), params).mappings().all()]

    demande = _normaliser(nom)
    if not demande:
        return []
    exacts = [p for p in programmes if _normaliser(p["nom"]) == demande]
    if exacts:
        return exacts
    mots = demande.split()
    return [p for p in programmes if all(m in _normaliser(p["nom"]) for m in mots)]


def _frais(ctx: ToolContext, programme_id: int) -> list[dict]:
    rows = ctx.db.execute(
        text(
            """
            SELECT montant, devise, type_frais, annee_academique, description
            FROM tarifs
            WHERE programme_id = :pid AND actif = TRUE AND statut_publication = 'publie'
              AND (date_fin_validite IS NULL OR date_fin_validite >= CURRENT_DATE)
            ORDER BY devise DESC, montant
            """
        ),
        {"pid": programme_id},
    ).mappings().all()
    frais = []
    for r in rows:
        tunisien = (r["devise"] or "").strip().upper() == "TND"
        frais.append({
            "montant": float(r["montant"]),
            "devise": "DT" if tunisien else ("€" if (r["devise"] or "").strip().upper() == "EUR" else r["devise"]),
            "pour": "étudiants tunisiens" if tunisien else "étudiants internationaux",
            # SA-58 : « 9 mois » seul a été pris pour la durée des études (Q36)
            "periode": "par année universitaire (9 mois), ce n'est pas la durée des études",
            "type": r["type_frais"],
            "annee_academique": r["annee_academique"],
        })
    return frais


def _conditions(ctx: ToolContext, programme_id: int) -> list[dict]:
    rows = ctx.db.execute(
        text(
            """
            SELECT type_condition, valeur, description
            FROM conditions_admission
            WHERE programme_id = :pid AND actif = TRUE AND statut_publication = 'publie'
              AND (date_fin_validite IS NULL OR date_fin_validite >= CURRENT_DATE)
            ORDER BY type_condition
            """
        ),
        {"pid": programme_id},
    ).mappings().all()
    return [dict(r) for r in rows]


def _specialites(ctx: ToolContext, programme_id: int) -> list[str]:
    rows = ctx.db.execute(
        text("SELECT nom FROM specialites WHERE programme_id = :pid AND actif = TRUE ORDER BY nom"),
        {"pid": programme_id},
    ).scalars().all()
    return list(rows)


def detail_formation(args: DetailFormationArgs, ctx: ToolContext) -> dict:
    if ctx.db is None:
        return {**NON_DISPONIBLE, "raison": "catalogue indisponible"}
    try:
        trouvees = _trouver_formations(ctx, args.nom, args.etablissement)
        if not trouvees:
            return dict(NON_DISPONIBLE)
        if len(trouvees) > MAX_FORMATIONS_DETAILLEES:
            return {
                "statut": "precision_requise",
                "formations_possibles": [f"{p['nom']} ({p['etablissement']})" for p in trouvees],
            }
        formations = []
        for p in trouvees:
            formations.append({
                "nom": p["nom"],
                "etablissement": p["etablissement"],
                "niveau": p["niveau"],
                "description": p["description"],
                "frais": _frais(ctx, p["id"]),
                "conditions_admission": _conditions(ctx, p["id"]),
                "specialites": _specialites(ctx, p["id"]),
            })
    except SQLAlchemyError:
        logger.exception("detail_formation : erreur de base de données")
        _annuler(ctx)
        return {**NON_DISPONIBLE, "raison": "catalogue indisponible"}
    return {"statut": "ok", "formations": formations}


# ---------- rechercher_documents ----------

class RechercheArgs(BaseModel):
    question: str = Field(description="La question à chercher dans les documents officiels")
    etablissement: str | None = Field(None, description="IIT ou ISB, seulement si la question vise un établissement")


def rechercher_documents(args: RechercheArgs, ctx: ToolContext) -> dict:
    # SA-83: use the shared RAG service when configured. Keep the existing
    # SmartCampus document search as a fallback for installations without it.
    if rag_enabled():
        passages_rag = retrieve_passages(args.question, etablissement=args.etablissement)
        if passages_rag:
            ctx.rag_passages, passages_for_call = merge_passages(ctx.rag_passages, passages_rag)
            return {
                "statut": "ok",
                "passages": [
                    {
                        "numero": p.numero,
                        "source": p.document,
                        "page": p.page,
                        "etablissement": p.etablissement,
                        "programme": p.programme,
                        "contenu": p.contenu[:MAX_CARACTERES_PASSAGE],
                    }
                    for p in passages_for_call
                ],
            }
        logger.error(
            "RAG service returned no passages for question=%r etablissement=%r; "
            "falling back to the backend document search",
            args.question,
            args.etablissement,
        )

    if ctx.db is None:
        return {**NON_DISPONIBLE, "raison": "base documentaire indisponible"}
    try:
        passages = rechercher_passages(
            ctx.db, args.question, top_k=TOP_K_PASSAGES, etablissement=args.etablissement
        )
    except SQLAlchemyError:
        logger.exception("rechercher_documents : erreur de base de données")
        _annuler(ctx)
        return {**NON_DISPONIBLE, "raison": "recherche documentaire indisponible"}
    except (RuntimeError, ValueError) as exc:          # Ollama (bge-m3) indisponible, question vide
        logger.warning("rechercher_documents indisponible : %s", exc)
        return {**NON_DISPONIBLE, "raison": "recherche documentaire indisponible"}
    if not passages:
        return dict(NON_DISPONIBLE)
    passages_local = [
        Passage(
            numero=i,
            document=str(p.get("titre_document", "")),
            page=p.get("page"),
            etablissement=str(p.get("etablissement", "")),
            programme=p.get("programme"),
            score=float(p.get("score", 0.0)),
            contenu=str(p.get("contenu", "")),
        )
        for i, p in enumerate(passages, start=1)
    ]
    ctx.rag_passages, passages_for_call = merge_passages(ctx.rag_passages, passages_local)
    return {
        "statut": "ok",
        "passages": [
            {
                "numero": passage.numero,
                "source": passage.document,
                "page": passage.page,
                "etablissement": passage.etablissement,
                "programme": passage.programme,
                "contenu": passage.contenu[:MAX_CARACTERES_PASSAGE],
            }
            for passage in passages_for_call
        ],
    }


register(ToolSpec(
    name="lister_programmes",
    description="Liste les formations de l'IIT et de l'ISB (nom, niveau, description).",
    args_model=ListerProgrammesArgs,
    handler=lister_programmes,
))
register(ToolSpec(
    name="detail_formation",
    description=(
        "Donne la fiche d'une formation précise : frais (tarif tunisien et tarif international), "
        "conditions d'admission (bac demandé) et spécialités."
    ),
    args_model=DetailFormationArgs,
    handler=detail_formation,
))
register(ToolSpec(
    name="rechercher_documents",
    description=(
        "Cherche dans les documents officiels : conditions d'admission, tarifs, débouchés, durée des études, "
        "procédures et dossier d'inscription."
    ),
    args_model=RechercheArgs,
    handler=rechercher_documents,
))
