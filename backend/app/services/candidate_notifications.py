"""Notifications intelligentes du candidat.

Quatre étapes :

1. Analyse du dossier (règles, sans LLM) : préinscription, équivalence,
   rendez-vous, entretien et profil d'orientation sont lus dans la base.
2. Priorisation : chaque situation reçoit une priorité (haute, moyenne,
   basse) et une urgence ; la liste est triée.
3. Conseil personnalisé : Gemma rédige UN conseil court à partir de la liste.
   Il est calculé en arrière-plan et gardé en cache tant que le dossier ne
   change pas, pour que la page reste instantanée. En attendant, ou si le
   modèle est indisponible, un conseil écrit par les règles est affiché.
4. Suggestions d'actions : chaque notification propose un bouton vers la
   bonne page.

Les règles décrivent l'état réel du dossier : le modèle ne fait que
reformuler, il ne décide d'aucun statut.
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy import bindparam, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.models import (
    Appointment,
    AppointmentSlot,
    CompetencyReport,
    EquivalenceDocument,
    EquivalenceRequest,
    InterviewSession,
    Preinscription,
    User,
)
from app.services import llm_client
from app.services.preinscription_service import REQUIRED_SUBMISSION_FIELDS

logger = logging.getLogger(__name__)

# La Tunisie est à UTC+1 toute l'année (pas d'heure d'été).
HEURE_TUNISIE = timezone(timedelta(hours=1))

PRIORITES = ("haute", "moyenne", "basse")
_RANG_PRIORITE = {nom: rang for rang, nom in enumerate(PRIORITES)}

CACHE_CONSEIL_SECONDES = 24 * 3600
VERROU_CONSEIL_SECONDES = 300
REFUS_RECENT_JOURS = 30

_LIBELLES_CHAMPS = {
    "first_name": "prénom",
    "last_name": "nom",
    "email": "e-mail",
    "phone": "téléphone",
    "nationality": "nationalité",
    "education_level": "niveau d'études",
    "origin_institution": "établissement d'origine",
}

_PROMPT_CONSEIL = (
    "Tu es le conseiller d'orientation de SmartCampus (IIT et ISB, Sfax). "
    "À partir de la situation du candidat ci-dessous, écris UN conseil "
    "personnalisé en 2 phrases maximum, en français, bienveillant et concret, "
    "qui dit ce qu'il doit faire en premier. N'invente aucune information : "
    "utilise seulement la liste fournie. Pas de titre, pas de liste."
)


@dataclass
class Notification:
    id: str
    type: str          # dossier_incomplet, document_manquant, rappel, decision, information
    priorite: str      # haute, moyenne, basse
    titre: str
    message: str
    action_libelle: str | None = None
    action_lien: str | None = None
    urgence: float = field(default=0.0, repr=False)  # plus petit = plus urgent

    def en_dict(self) -> dict:
        donnees = asdict(self)
        donnees.pop("urgence")
        action = None
        if self.action_libelle and self.action_lien:
            action = {"libelle": self.action_libelle, "lien": self.action_lien}
        donnees.pop("action_libelle")
        donnees.pop("action_lien")
        donnees["action"] = action
        return donnees


# --------------------------------------------------------------------------
# Étape 1 : analyse du dossier
# --------------------------------------------------------------------------

def _en_utc(moment: datetime | None) -> datetime | None:
    if moment is None:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _date_lisible(moment: datetime) -> str:
    local = _en_utc(moment).astimezone(HEURE_TUNISIE)
    return local.strftime("%d/%m/%Y à %Hh%M")


def _noms_formations(db: Session, ids: set[int]) -> dict[int, str]:
    if not ids:
        return {}
    requete = text("SELECT id, nom FROM programmes WHERE id IN :ids").bindparams(
        bindparam("ids", expanding=True)
    )
    try:
        # SAVEPOINT : si la table des formations n'existe pas, la session reste utilisable.
        with db.begin_nested():
            lignes = db.execute(requete, {"ids": sorted(ids)}).all()
    except SQLAlchemyError:
        return {}
    return {int(ligne.id): ligne.nom for ligne in lignes}


def _regles_preinscription(db: Session, user: User, maintenant: datetime) -> list[Notification]:
    dossiers = db.scalars(
        select(Preinscription)
        .where(Preinscription.user_id == user.id)
        .order_by(Preinscription.updated_at.desc())
    ).all()
    noms = _noms_formations(db, {d.programme_id for d in dossiers})
    notifications: list[Notification] = []
    for dossier in dossiers:
        formation = noms.get(dossier.programme_id, f"formation n° {dossier.programme_id}")
        lien = f"/candidate/pre-registration?formation={dossier.programme_id}"
        if dossier.status == "draft":
            manquants = [
                _LIBELLES_CHAMPS[champ]
                for champ in REQUIRED_SUBMISSION_FIELDS
                if not (getattr(dossier, champ) or "").strip()
            ]
            if manquants:
                notifications.append(Notification(
                    id=f"preinscription-incomplete-{dossier.id}",
                    type="dossier_incomplet",
                    priorite="haute",
                    titre="Dossier de préinscription incomplet",
                    message=(
                        f"Votre dossier pour « {formation} » est incomplet : "
                        f"il manque {', '.join(manquants)}."
                    ),
                    action_libelle="Compléter mon dossier",
                    action_lien=lien,
                ))
            else:
                notifications.append(Notification(
                    id=f"preinscription-a-soumettre-{dossier.id}",
                    type="dossier_incomplet",
                    priorite="moyenne",
                    titre="Dossier prêt à être envoyé",
                    message=(
                        f"Votre dossier pour « {formation} » est complet mais pas encore "
                        "soumis. Envoyez-le pour qu'il soit étudié par l'établissement."
                    ),
                    action_libelle="Soumettre mon dossier",
                    action_lien=lien,
                ))
        elif dossier.status in ("submitted", "under_review"):
            notifications.append(Notification(
                id=f"preinscription-en-etude-{dossier.id}",
                type="information",
                priorite="basse",
                titre="Dossier en cours d'étude",
                message=(
                    f"Votre préinscription pour « {formation} » a bien été reçue. "
                    "Vous serez informé dès qu'une décision sera prise."
                ),
            ))
        elif dossier.status == "accepted":
            notifications.append(Notification(
                id=f"preinscription-acceptee-{dossier.id}",
                type="decision",
                priorite="moyenne",
                titre="Préinscription acceptée",
                message=(
                    f"Félicitations, votre préinscription pour « {formation} » est acceptée. "
                    "Prochaine étape : réservez un rendez-vous avec l'établissement."
                ),
                action_libelle="Réserver un rendez-vous",
                action_lien="/candidate/appointments",
            ))
        elif dossier.status == "rejected":
            revue = _en_utc(dossier.reviewed_at or dossier.updated_at)
            if revue and maintenant - revue > timedelta(days=REFUS_RECENT_JOURS):
                continue
            motif = (dossier.decision_comment or "").strip()
            notifications.append(Notification(
                id=f"preinscription-refusee-{dossier.id}",
                type="decision",
                priorite="haute",
                titre="Préinscription non retenue",
                message=(
                    f"Votre préinscription pour « {formation} » n'a pas été retenue."
                    + (f" Motif : {motif}." if motif else "")
                    + " Découvrez d'autres formations adaptées à votre profil."
                ),
                action_libelle="Voir d'autres formations",
                action_lien="/candidate/orientation",
            ))
    return notifications


def _regles_rendez_vous(db: Session, user: User, maintenant: datetime) -> list[Notification]:
    lignes = db.execute(
        select(Appointment, AppointmentSlot)
        .join(AppointmentSlot, AppointmentSlot.id == Appointment.slot_id)
        .where(
            Appointment.candidate_user_id == user.id,
            Appointment.status.in_(("pending", "confirmed")),
        )
        .order_by(AppointmentSlot.starts_at)
    ).all()
    notifications: list[Notification] = []
    for rendez_vous, creneau in lignes:
        debut = _en_utc(creneau.starts_at)
        if debut is None or debut < maintenant:
            continue
        delai = debut - maintenant
        quand = _date_lisible(debut)
        lieu = f" ({creneau.location})" if creneau.location else ""
        if rendez_vous.status == "pending":
            notifications.append(Notification(
                id=f"rendez-vous-en-attente-{rendez_vous.id}",
                type="information",
                priorite="basse",
                titre="Rendez-vous en attente de confirmation",
                message=f"Votre demande de rendez-vous du {quand}{lieu} attend la confirmation de l'établissement.",
                action_libelle="Voir mes rendez-vous",
                action_lien="/candidate/appointments",
                urgence=delai.total_seconds(),
            ))
            continue
        if delai <= timedelta(hours=48):
            priorite, titre = "haute", "Rendez-vous imminent"
        elif delai <= timedelta(days=7):
            priorite, titre = "moyenne", "Rappel de rendez-vous"
        else:
            priorite, titre = "basse", "Rendez-vous confirmé"
        notifications.append(Notification(
            id=f"rendez-vous-{rendez_vous.id}",
            type="rappel",
            priorite=priorite,
            titre=titre,
            message=(
                f"Votre rendez-vous est prévu le {quand}{lieu}. "
                "Pensez à préparer les documents nécessaires."
            ),
            action_libelle="Voir le rendez-vous",
            action_lien="/candidate/appointments",
            urgence=delai.total_seconds(),
        ))
    return notifications


def _regles_equivalence(db: Session, user: User) -> list[Notification]:
    demandes = db.scalars(
        select(EquivalenceRequest).where(
            EquivalenceRequest.user_id == user.id,
            EquivalenceRequest.status.notin_(("cancelled", "completed")),
        )
    ).all()
    notifications: list[Notification] = []
    for demande in demandes:
        documents = db.scalars(
            select(EquivalenceDocument).where(EquivalenceDocument.request_id == demande.id)
        ).all()
        releves = [d for d in documents if d.document_type == "transcript"]
        if not releves:
            notifications.append(Notification(
                id=f"equivalence-releve-manquant-{demande.id}",
                type="document_manquant",
                priorite="haute",
                titre="Document manquant : relevé de notes",
                message=(
                    "Votre demande d'équivalence n'a pas encore de relevé de notes. "
                    "Ajoutez-le pour que vos matières puissent être analysées."
                ),
                action_libelle="Ajouter mon relevé",
                action_lien="/candidate/equivalence",
            ))
        elif all(d.status == "failed" for d in releves):
            notifications.append(Notification(
                id=f"equivalence-releve-illisible-{demande.id}",
                type="document_manquant",
                priorite="haute",
                titre="Relevé de notes illisible",
                message=(
                    "Votre relevé n'a pas pu être lu automatiquement. Déposez une "
                    "version plus nette (PDF ou scan de bonne qualité)."
                ),
                action_libelle="Déposer un nouveau relevé",
                action_lien="/candidate/equivalence",
            ))
        elif demande.status == "review_required":
            notifications.append(Notification(
                id=f"equivalence-a-verifier-{demande.id}",
                type="information",
                priorite="moyenne",
                titre="Vérifiez vos matières extraites",
                message=(
                    "Les matières de votre relevé ont été extraites. Vérifiez-les et "
                    "corrigez-les si besoin avant la comparaison."
                ),
                action_libelle="Vérifier mes matières",
                action_lien="/candidate/equivalence",
            ))
    return notifications


def _regles_entretien(db: Session, user: User) -> list[Notification]:
    sessions = db.scalars(
        select(InterviewSession)
        .where(InterviewSession.candidate_id == user.id)
        .order_by(InterviewSession.created_at.desc())
    ).all()
    rapports = set(
        db.scalars(
            select(CompetencyReport.session_id).where(CompetencyReport.candidate_id == user.id)
        ).all()
    )
    notifications: list[Notification] = []
    for session in sessions:
        if session.id in rapports:
            notifications.append(Notification(
                id=f"entretien-rapport-{session.id}",
                type="information",
                priorite="moyenne",
                titre="Rapport d'entretien disponible",
                message="L'établissement a évalué votre entretien : votre rapport est disponible.",
                action_libelle="Voir mon rapport",
                action_lien=f"/candidate/interview/reports/{session.id}",
            ))
        elif session.status == "in_progress":
            notifications.append(Notification(
                id=f"entretien-a-terminer-{session.id}",
                type="rappel",
                priorite="moyenne",
                titre="Entretien à terminer",
                message=(
                    f"Vous avez répondu à {session.current_question_index} question(s) "
                    f"sur {session.total_questions}. Terminez votre entretien pour qu'il "
                    "puisse être évalué."
                ),
                action_libelle="Reprendre mon entretien",
                action_lien="/candidate/interview",
            ))
    return notifications


def _est_rempli(valeur) -> bool:
    if valeur is None:
        return False
    if isinstance(valeur, str):
        return bool(valeur.strip())
    if isinstance(valeur, (list, tuple, set, dict)):
        return any(_est_rempli(v) for v in (valeur.values() if isinstance(valeur, dict) else valeur))
    return True


def _regles_profil(user: User) -> list[Notification]:
    profil = user.orientation_profile if isinstance(user.orientation_profile, dict) else {}
    if any(_est_rempli(valeur) for valeur in profil.values()):
        return []
    return [Notification(
        id="profil-orientation-vide",
        type="information",
        priorite="basse",
        titre="Complétez votre profil d'orientation",
        message=(
            "Indiquez votre diplôme, votre niveau et vos objectifs pour recevoir "
            "des recommandations de formations adaptées."
        ),
        action_libelle="Compléter mon profil",
        action_lien="/candidate/orientation",
    )]


# --------------------------------------------------------------------------
# Étape 2 : priorisation
# --------------------------------------------------------------------------

def analyser_dossier(db: Session, user: User, maintenant: datetime | None = None) -> list[Notification]:
    """Toutes les notifications du candidat, triées de la plus urgente à la moins urgente."""
    maintenant = maintenant or datetime.now(timezone.utc)
    notifications = (
        _regles_preinscription(db, user, maintenant)
        + _regles_equivalence(db, user)
        + _regles_rendez_vous(db, user, maintenant)
        + _regles_entretien(db, user)
        + _regles_profil(user)
    )
    return sorted(notifications, key=lambda n: (_RANG_PRIORITE[n.priorite], n.urgence))


# --------------------------------------------------------------------------
# Étape 3 : conseil personnalisé (LLM en arrière-plan + cache)
# --------------------------------------------------------------------------

def conseil_par_regles(notifications: list[Notification]) -> str:
    if not notifications:
        return (
            "Votre dossier est à jour. Vous pouvez explorer les formations ou poser "
            "vos questions à l'assistant."
        )
    premiere = notifications[0]
    action = f" ({premiere.action_libelle.lower()})" if premiere.action_libelle else ""
    return (
        f"Priorité du moment : {premiere.titre.lower()}{action}. "
        "En le faisant dès maintenant, vous évitez tout retard dans votre dossier."
    )


def signature(user: User, notifications: list[Notification]) -> str:
    contenu = json.dumps(
        [[n.id, n.priorite, n.message] for n in notifications], ensure_ascii=False
    )
    return hashlib.sha256(f"{user.id}|{contenu}".encode("utf-8")).hexdigest()[:24]


def cle_conseil(user: User, empreinte: str) -> str:
    return f"notifications:conseil:{user.id}:{empreinte}"


def construire_messages_llm(user: User, notifications: list[Notification]) -> list[dict]:
    prenom = (user.full_name or "").strip().split(" ")[0] or "le candidat"
    lignes = [f"- [{n.priorite}] {n.titre} : {n.message}" for n in notifications[:6]]
    return [
        {"role": "system", "content": _PROMPT_CONSEIL},
        {
            "role": "user",
            "content": f"Candidat : {prenom}.\nSituation, par priorité :\n" + "\n".join(lignes),
        },
    ]


def generer_conseil_ia(redis, cle: str, messages: list[dict]) -> None:
    """Appelé en arrière-plan : demande le conseil à Gemma et le met en cache."""
    try:
        reponse = llm_client.chat(messages, num_predict=120)
        conseil = (reponse.get("content") or "").strip()
    except Exception as erreur:  # modèle arrêté, délai dépassé, réponse invalide...
        logger.warning("Conseil IA indisponible (%s) : le conseil par règles reste affiché", erreur)
        return
    if conseil:
        redis.setex(cle, CACHE_CONSEIL_SECONDES, conseil[:600])


def conseil(redis, user: User, notifications: list[Notification]) -> tuple[dict, list[dict] | None]:
    """Renvoie le conseil à afficher, et les messages à envoyer au modèle s'il faut le calculer.

    Le second élément vaut ``None`` quand rien n'est à calculer : le conseil
    IA est déjà en cache, un calcul est déjà en cours, ou le dossier est vide.
    """
    if not notifications:
        return {"message": conseil_par_regles(notifications), "source": "regles"}, None
    empreinte = signature(user, notifications)
    cle = cle_conseil(user, empreinte)
    en_cache = redis.get(cle)
    if en_cache:
        texte = en_cache.decode() if isinstance(en_cache, bytes) else en_cache
        return {"message": texte, "source": "ia"}, None
    verrou = f"{cle}:en-cours"
    if redis.get(verrou):
        return {"message": conseil_par_regles(notifications), "source": "regles"}, None
    redis.set(verrou, "1", ex=VERROU_CONSEIL_SECONDES)
    return (
        {"message": conseil_par_regles(notifications), "source": "regles"},
        construire_messages_llm(user, notifications),
    )


def compter(notifications: list[Notification]) -> dict:
    comptes = {nom: 0 for nom in PRIORITES}
    for notification in notifications:
        comptes[notification.priorite] += 1
    comptes["total"] = len(notifications)
    return comptes
