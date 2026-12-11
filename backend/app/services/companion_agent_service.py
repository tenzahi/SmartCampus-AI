import hashlib
import json
import logging
import re
import secrets
from datetime import datetime, timezone
from typing import Any, cast
from uuid import UUID

from redis import Redis
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.exceptions import SmartCampusException
from app.db.models import (
    Appointment,
    AppointmentSlot,
    Conversation,
    ConversationProfile,
    Message,
    User,
)
from app.schemas.appointment import AppointmentCreate, AppointmentRead, AppointmentSlotRead
from app.schemas.companion_agent import (
    CompanionChatRequest,
    CompanionChatResponse,
    CompanionResumeResponse,
    CompanionState,
)
from app.schemas.preinscription import PreinscriptionCreate
from app.services import llm_client
from app.services.appointment_service import AppointmentService
from app.services.conversation_memory import get_or_restore_context, push_message
from app.services.equivalence_service import EquivalenceService
from app.services.preinscription_extractor import extract_preinscription_fields
from app.services.preinscription_service import (
    PreinscriptionService,
    REQUIRED_SUBMISSION_FIELDS,
)
from app.services.profile_extractor import extract_profile_updates, merge_profile


logger = logging.getLogger(__name__)

ALLOWED_COMPANION_FIELDS = (
    "programme_id",
    "specialite_id",
    "academic_year",
    "first_name",
    "last_name",
    "email",
    "phone",
    "nationality",
    "education_level",
    "origin_institution",
    "motivation",
)
REQUIRED_COMPANION_FIELDS = ("programme_id", "academic_year") + REQUIRED_SUBMISSION_FIELDS

APPOINTMENT_INTENT_KEYWORDS = (
    "rendez-vous",
    "rendez vous",
    "rdv",
    "créneau",
    "creneau",
    "créneaux",
    "creneaux",
    "disponibilité",
    "disponibilite",
    "disponibilités",
    "disponibilites",
    "prendre un rendez",
    "réserver un",
    "reserver un",
)
APPOINTMENT_CANCEL_KEYWORDS = ("annuler", "abandonner", "plus tard", "stop")
APPOINTMENT_STATES = {
    "appointment_selecting",
    "appointment_awaiting_confirmation",
    "appointment_booked",
    "appointment_unavailable",
    "appointment_cancelled",
}


def _has_appointment_intent(message: str | None) -> bool:
    if not message:
        return False
    lowered = message.lower()
    return any(kw in lowered for kw in APPOINTMENT_INTENT_KEYWORDS)


def _has_cancel_intent(message: str | None) -> bool:
    if not message:
        return False
    lowered = message.lower()
    return any(kw in lowered for kw in APPOINTMENT_CANCEL_KEYWORDS)


def _clean_programme_name(name: str) -> str:
    return re.sub(r"\s*\(d[ée]mo\)\s*", " ", name, flags=re.IGNORECASE).strip()


def _lookup_programme_name(db: Session, programme_id: Any) -> str | None:
    if not isinstance(programme_id, int):
        return None
    try:
        row = db.execute(
            text("SELECT nom FROM programmes WHERE id = :id"),
            {"id": programme_id},
        ).scalar_one_or_none()
    except SQLAlchemyError:
        return None
    if not row:
        return None
    return _clean_programme_name(str(row))


def _list_programme_candidates(db: Session) -> list[dict[str, Any]]:
    """Retourne le catalogue réel des formations pour guider le candidat."""
    try:
        rows = db.execute(
            text(
                "SELECT id, nom, etablissement, niveau "
                "FROM programmes ORDER BY etablissement, nom, id"
            )
        ).mappings().all()
    except SQLAlchemyError:
        logger.exception("Impossible de récupérer le catalogue des formations.")
        return []

    return [
        {
            "id": int(row["id"]),
            "nom": _clean_programme_name(str(row["nom"])),
            "etablissement": str(row["etablissement"]),
            "niveau": str(row["niveau"]),
        }
        for row in rows
    ]


def _format_slot_label(slot: AppointmentSlotRead) -> str:
    start_str = slot.starts_at.strftime("%d/%m/%Y %H:%M")
    end_str = slot.ends_at.strftime("%H:%M")
    loc = f" ({slot.location})" if slot.location else ""
    return f"Créneau #{slot.id} : {start_str} - {end_str}{loc}"


def _compute_appointment_fingerprint(
    user_id: int,
    conversation_id: UUID,
    slot_id: int,
    notes: str | None,
    starts_at: datetime,
    ends_at: datetime,
    location: str | None,
) -> str:
    canonical = json.dumps(
        {
            "user_id": user_id,
            "conversation_id": str(conversation_id),
            "slot_id": slot_id,
            "notes": notes or "",
            "starts_at": starts_at.isoformat(),
            "ends_at": ends_at.isoformat(),
            "location": location or "",
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _compute_fingerprint(
    user_id: int,
    conversation_id: UUID,
    collected_data: dict[str, Any],
) -> str:
    canonical = json.dumps(
        {
            "user_id": user_id,
            "conversation_id": str(conversation_id),
            "data": collected_data,
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _missing_fields(collected_data: dict[str, Any]) -> list[str]:
    missing: list[str] = []
    for field in REQUIRED_COMPANION_FIELDS:
        val = collected_data.get(field)
        if val is None or (isinstance(val, str) and not val.strip()):
            missing.append(field)
    return missing



def _deterministic_reply(
    state: str,
    missing: list[str],
    preinscription_id: int | None = None,
) -> str:
    if state == "submitted":
        return (
            f"Votre préinscription (n°{preinscription_id}) "
            "a été enregistrée et soumise avec succès."
        )

    if state == "awaiting_confirmation":
        return (
            "Toutes les informations requises sont prêtes. "
            "Veuillez vérifier le récapitulatif et confirmer "
            "pour soumettre votre préinscription."
        )

    questions = {
        "programme_id": (
            "Quelle formation souhaitez-vous intégrer ? "
            "Je peux vous présenter les formations disponibles à l'IIT et à l'ISB."
        ),
        "academic_year": (
            "Pour quelle année universitaire souhaitez-vous vous inscrire ? "
            "Par exemple : 2026-2027."
        ),
        "first_name": "Quel est votre prénom ?",
        "last_name": "Quel est votre nom de famille ?",
        "email": "Quelle est votre adresse e-mail ?",
        "phone": "Quel est votre numéro de téléphone ?",
        "nationality": "Quelle est votre nationalité ?",
        "education_level": "Quel est votre dernier niveau d'études ?",
        "origin_institution": "Dans quel établissement avez-vous étudié ?",
        "motivation": "Pouvez-vous nous expliquer votre motivation pour cette formation ?",
    }

    if not missing:
        return "Pouvez-vous me donner davantage d'informations pour continuer ?"

    next_field = missing[0]

    return questions.get(
        next_field,
        "Pour continuer, pouvez-vous préciser cette information ?",
    )



class CompanionAgentService:
    @staticmethod
    def _save_message(
        db: Session,
        redis: Redis,
        conv: Conversation,
        role: str,
        content: str,
    ) -> None:
        if role == "user" and not conv.title:
            title = " ".join(content.split())
            conv.title = title[:200] or None
        conv.updated_at = datetime.now(timezone.utc)
        db.add(Message(conversation_id=conv.id, role=role, content=content))
        try:
            db.commit()
        except SQLAlchemyError as exc:
            db.rollback()
            logger.exception("Erreur lors de l'enregistrement d'un message.")
            raise SmartCampusException(
                message="Erreur base de données lors de l'enregistrement du message.",
                status_code=500,
            ) from exc

        try:
            push_message(redis, str(conv.id), role, content)
        except Exception:
            logger.warning("Redis indisponible lors de l'enregistrement du message.")

    @staticmethod
    def _get_or_create_conversation(
        db: Session,
        user: User,
        conversation_id: UUID | None,
    ) -> Conversation:
        if conversation_id is not None:
            conv = db.scalar(
                select(Conversation).where(
                    Conversation.id == conversation_id,
                    Conversation.candidate_id == user.id,
                )
            )
            if conv is None:
                raise SmartCampusException(
                    message="Conversation introuvable.",
                    status_code=404,
                )
            return conv

        conv = Conversation(candidate_id=user.id)
        db.add(conv)
        try:
            db.commit()
        except SQLAlchemyError as exc:
            db.rollback()
            logger.exception("Erreur lors de la création de la conversation.")
            raise SmartCampusException(
                message="Erreur base de données lors de la création de la conversation.",
                status_code=500,
            ) from exc
        db.refresh(conv)
        return conv

    @staticmethod
    def get_latest_resume(
        db: Session,
        user: User,
    ) -> CompanionResumeResponse | None:
        rows = db.execute(
            select(Conversation, ConversationProfile)
            .join(
                ConversationProfile,
                ConversationProfile.conversation_id == Conversation.id,
            )
            .where(Conversation.candidate_id == user.id)
            .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
        ).all()

        resumable_states = {
            "collecting",
            "awaiting_confirmation",
            "submitted",
            "appointment_selecting",
            "appointment_awaiting_confirmation",
            "appointment_booked",
            "appointment_unavailable",
            "appointment_cancelled",
        }
        selected: tuple[Conversation, dict[str, Any]] | None = None
        for conversation, stored_profile in rows:
            profile_json = stored_profile.profile_json
            companion_state = (
                profile_json.get("companion_state")
                if isinstance(profile_json, dict)
                else None
            )
            if not isinstance(companion_state, dict):
                continue
            if companion_state.get("state") in resumable_states:
                selected = (conversation, companion_state)
                break

        if selected is None:
            return None

        conversation, companion_state = selected
        state = cast(CompanionState, companion_state["state"])
        collected_data = dict(companion_state.get("collected_data") or {})
        programme_name = _lookup_programme_name(
            db,
            collected_data.get("programme_id"),
        )
        messages = db.scalars(
            select(Message)
            .where(Message.conversation_id == conversation.id)
            .order_by(Message.created_at.asc(), Message.id.asc())
        ).all()

        summary: dict[str, Any] | None = None
        selected_slot: AppointmentSlotRead | None = None
        available_slots: list[AppointmentSlotRead] = []
        appointment_id = companion_state.get("appointment_id")
        appointment: AppointmentRead | None = None
        if state == "awaiting_confirmation":
            summary = dict(collected_data)
            if programme_name:
                summary["programme_name"] = programme_name
        elif state in ("appointment_selecting", "appointment_unavailable"):
            available_slots = [
                AppointmentSlotRead.model_validate(slot)
                for slot in AppointmentService.list_available_slots(db)
            ]
        elif state == "appointment_awaiting_confirmation":
            selected_slot_id = companion_state.get("selected_slot_id")
            slot = (
                db.get(AppointmentSlot, selected_slot_id)
                if isinstance(selected_slot_id, int)
                else None
            )
            if slot is not None:
                selected_slot = AppointmentSlotRead.model_validate(slot)
                summary = {
                    "slot_id": slot.id,
                    "starts_at": slot.starts_at.isoformat(),
                    "ends_at": slot.ends_at.isoformat(),
                    "location": slot.location or "À préciser",
                    "notes": companion_state.get("appointment_notes") or "",
                }

        if isinstance(appointment_id, int):
            stored_appointment = db.get(Appointment, appointment_id)
            if stored_appointment is not None:
                appointment = AppointmentRead.model_validate(stored_appointment)

        confirmation_token = (
            companion_state.get("appointment_confirmation_token")
            if state == "appointment_awaiting_confirmation"
            else companion_state.get("confirmation_token")
        )
        return CompanionResumeResponse(
            conversation_id=conversation.id,
            state=state,
            messages=messages,
            collected_data=collected_data,
            missing_fields=(
                [] if state == "submitted" else _missing_fields(collected_data)
            ),
            summary=summary,
            confirmation_token=confirmation_token,
            preinscription_id=companion_state.get("preinscription_id"),
            available_slots=available_slots,
            selected_slot=selected_slot,
            appointment_id=appointment_id,
            appointment=appointment,
            programme_name=programme_name,
            programme_candidates=list(
                companion_state.get("programme_candidates") or []
            ),
        )

    @staticmethod
    def _prefill_from_candidate(db: Session, user: User) -> dict[str, Any]:
        prefill: dict[str, Any] = {}
        if user.email:
            prefill["email"] = user.email
        if user.full_name:
            parts = user.full_name.strip().split(None, 1)
            if parts:
                prefill["first_name"] = parts[0]
            if len(parts) > 1:
                prefill["last_name"] = parts[1]

        eq_requests = EquivalenceService.list_for_user(db, user.id)
        if eq_requests:
            latest = eq_requests[0]
            if latest.origin_institution:
                prefill["origin_institution"] = latest.origin_institution
            if latest.origin_level:
                prefill["education_level"] = latest.origin_level
        return prefill

    @staticmethod
    def handle_turn(
        db: Session,
        redis: Redis,
        user: User,
        payload: CompanionChatRequest,
    ) -> CompanionChatResponse:
        conv = CompanionAgentService._get_or_create_conversation(
            db,
            user,
            payload.conversation_id,
        )

        stored_profile = db.get(ConversationProfile, conv.id)
        profile_json = (
            dict(stored_profile.profile_json)
            if stored_profile is not None and isinstance(stored_profile.profile_json, dict)
            else {}
        )
        companion_state = dict(profile_json.get("companion_state") or {})
        current_state = companion_state.get("state")

        if payload.message:
            extracted = extract_profile_updates(payload.message)
            if extracted:
                profile_json = merge_profile(profile_json, extracted)
            CompanionAgentService._save_message(
                db,
                redis,
                conv,
                "user",
                payload.message,
            )

        is_appointment_request = (
            payload.list_slots
            or payload.selected_slot_id is not None
            or payload.cancel_appointment
            or _has_appointment_intent(payload.message)
            or (
                current_state in APPOINTMENT_STATES
                and (payload.confirm or _has_cancel_intent(payload.message))
            )
        )

        if is_appointment_request:
            return CompanionAgentService._handle_appointment_turn(
                db=db,
                user=user,
                conv=conv,
                redis=redis,
                stored_profile=stored_profile,
                profile_json=profile_json,
                companion_state=companion_state,
                payload=payload,
            )

        # Bloc correctement indenté : on vérifie l'état "submitted"
        # avant toute nouvelle soumission de préinscription.
        if current_state == "submitted":
            raise SmartCampusException(
                message="Cette préinscription a déjà été soumise.",
                status_code=409,
            )

        collected: dict[str, Any] = dict(
            companion_state.get("collected_data") or {}
        )

        if not collected:
            collected = CompanionAgentService._prefill_from_candidate(
                db,
                user,
            )

        # Initialiser toujours cette variable.
        data_changed = False

        if not collected:
            collected = CompanionAgentService._prefill_from_candidate(
                db,
                user,
            )

        # Initialiser toujours cette variable, même si collected contient déjà des données.
        data_changed = False

        programme_candidates: list[dict[str, Any]] = []
        if payload.message:
            # Déterminer le prochain champ obligatoire manquant
            # afin de mieux interpréter les réponses courtes du candidat.
            missing_before_extraction = _missing_fields(collected)
            expected_field = (
                missing_before_extraction[0]
                if missing_before_extraction
                else None
            )

            # Extraction des informations depuis le message du candidat.
            # expected_field aide l'extracteur à interpréter une réponse courte
            # comme "Ayedi" selon le champ actuellement attendu.
            pre_extracted, programme_candidates = extract_preinscription_fields(
                db,
                payload.message,
                expected_field=expected_field,
            )

            for key, value in pre_extracted.items():
                if key not in ALLOWED_COMPANION_FIELDS:
                    continue

                existing = collected.get(key)

                # Ne pas écraser une information déjà collectée.
                if existing is None or (
                    isinstance(existing, str) and not existing.strip()
                ):
                    collected[key] = value
                    data_changed = True

        # Prise en compte d'une formation choisie explicitement depuis l'interface.
        if (
            payload.programme_id is not None
            and collected.get("programme_id") != payload.programme_id
        ):
            collected["programme_id"] = payload.programme_id
            data_changed = True

        # Prise en compte de l'année universitaire choisie explicitement.
        if (
            payload.academic_year is not None
            and collected.get("academic_year") != payload.academic_year
        ):
            collected["academic_year"] = payload.academic_year
            data_changed = True

        # Application des corrections envoyées explicitement par le candidat.
        if payload.updates:
            invalid_keys = [
                key
                for key in payload.updates.keys()
                if key not in ALLOWED_COMPANION_FIELDS
            ]

            if invalid_keys:
                raise SmartCampusException(
                    message=(
                        "Champs non autorisés dans updates : "
                        f"{', '.join(invalid_keys)}"
                    ),
                    status_code=422,
                )

            for key, value in payload.updates.items():
                if collected.get(key) != value:
                    collected[key] = value
                    data_changed = True

        # Toute modification invalide l'ancienne confirmation.
        if data_changed:
            companion_state.pop("confirmation_token", None)
            companion_state.pop("data_fingerprint", None)

        # Vérifier les champs obligatoires après extraction et corrections.
        missing = _missing_fields(collected)

        # ============================================================
        # CONFIRMATION ET SOUMISSION EXPLICITE DE LA PRÉINSCRIPTION
        # ============================================================
        if payload.confirm:
            if data_changed:
                raise SmartCampusException(
                    message=(
                        "Les données ont été modifiées ; veuillez confirmer "
                        "le nouveau récapitulatif."
                    ),
                    status_code=409,
                )

            if missing:
                raise SmartCampusException(
                    message=(
                        "Impossible de soumettre : des champs obligatoires "
                        "sont manquants."
                    ),
                    status_code=422,
                )

            stored_token = companion_state.get("confirmation_token")
            stored_fp = companion_state.get("data_fingerprint")

            current_fp = _compute_fingerprint(
                user.id,
                conv.id,
                collected,
            )

            # Vérification du token et de l'empreinte des données.
            if (
                not stored_token
                or not payload.confirmation_token
                or not secrets.compare_digest(
                    payload.confirmation_token,
                    stored_token,
                )
                or stored_fp != current_fp
            ):
                raise SmartCampusException(
                    message="Token de confirmation invalide ou expiré.",
                    status_code=409,
                )

            # Création du dossier de préinscription.
            create_payload = PreinscriptionCreate(
                programme_id=collected["programme_id"],
                specialite_id=collected.get("specialite_id"),
                academic_year=collected["academic_year"],
                first_name=collected.get("first_name"),
                last_name=collected.get("last_name"),
                email=collected.get("email"),
                phone=collected.get("phone"),
                nationality=collected.get("nationality"),
                education_level=collected.get("education_level"),
                origin_institution=collected.get("origin_institution"),
                motivation=collected.get("motivation"),
            )

            draft = PreinscriptionService.create_draft(
                db,
                user.id,
                create_payload,
            )

            submitted = PreinscriptionService.submit(
                db,
                draft.id,
                user.id,
            )

            # Mise à jour de l'état de la conversation.
            companion_state["state"] = "submitted"
            companion_state["preinscription_id"] = submitted.id
            companion_state["collected_data"] = collected

            companion_state.pop("confirmation_token", None)
            companion_state.pop("data_fingerprint", None)

            companion_state["programme_candidates"] = []

            profile_json["companion_state"] = companion_state

            CompanionAgentService._save_profile(
                db,
                stored_profile,
                conv.id,
                profile_json,
            )

            reply = _deterministic_reply(
                "submitted",
                [],
                submitted.id,
            )

            response = CompanionChatResponse(
                conversation_id=conv.id,
                state="submitted",
                reply=reply,
                collected_data=collected,
                missing_fields=[],
                summary=None,
                confirmation_token=None,
                preinscription_id=submitted.id,
                programme_name=_lookup_programme_name(
                    db,
                    collected.get("programme_id"),
                ),
                programme_candidates=[],
            )

            CompanionAgentService._save_message(
                db,
                redis,
                conv,
                "assistant",
                response.reply,
            )

            return response

        # ============================================================
        # DÉTERMINATION DE L'ÉTAT MÉTIER
        # ============================================================
        programme_name = _lookup_programme_name(
            db,
            collected.get("programme_id"),
        )

        if missing:
            state = "collecting"
            summary = None
            confirmation_token = None

        else:
            state = "awaiting_confirmation"
            summary = dict(collected)

            if programme_name:
                summary["programme_name"] = programme_name

            fingerprint = _compute_fingerprint(
                user.id,
                conv.id,
                collected,
            )

            # Conserver le token si les données n'ont pas changé.
            if (
                companion_state.get("data_fingerprint") == fingerprint
                and companion_state.get("confirmation_token")
            ):
                confirmation_token = companion_state["confirmation_token"]

            else:
                confirmation_token = secrets.token_urlsafe(24)

            companion_state["confirmation_token"] = confirmation_token
            companion_state["data_fingerprint"] = fingerprint

        # ============================================================
        # PROPOSITION DU CATALOGUE RÉEL DES FORMATIONS
        # ============================================================
        cleaned_candidates = [
            {
                **programme,
                "nom": _clean_programme_name(
                    str(programme["nom"])
                ),
            }
            for programme in programme_candidates
        ]

        # Si aucune formation n'est choisie et qu'aucun résultat
        # n'a été trouvé dans le message, charger le catalogue réel.
        if (
            collected.get("programme_id") is None
            and not cleaned_candidates
        ):
            cleaned_candidates = _list_programme_candidates(db)

        response_candidates = (
            cleaned_candidates
            if collected.get("programme_id") is None
            else []
        )

        # Sauvegarde de l'état de la conversation.
        companion_state["state"] = state
        companion_state["collected_data"] = collected
        companion_state["programme_candidates"] = response_candidates

        profile_json["companion_state"] = companion_state

        CompanionAgentService._save_profile(
            db,
            stored_profile,
            conv.id,
            profile_json,
        )

        # ============================================================
        # CONSTRUCTION DE LA RÉPONSE DÉTERMINISTE
        # ============================================================
        # Les décisions métier, le catalogue et les champs obligatoires
        # restent déterministes. Le LLM ne les remplace pas.

        if (
            collected.get("programme_id") is None
            and response_candidates
        ):
            establishments = sorted(
                {
                    str(programme.get("etablissement", ""))
                    for programme in response_candidates
                }
                - {""}
            )

            if len(establishments) > 1:
                establishment_text = " et ".join(establishments)

                reply = (
                    "Bienvenue ! Je vais vous accompagner dans votre "
                    "préinscription. "
                    f"Voici les formations disponibles dans notre catalogue "
                    f"({establishment_text}). "
                    "Choisissez la formation qui vous intéresse."
                )

            else:
                reply = (
                    "Bienvenue ! Je vais vous accompagner dans votre "
                    "préinscription. "
                    "Voici les formations disponibles dans notre catalogue. "
                    "Choisissez celle qui vous intéresse."
                )

        else:
            reply = _deterministic_reply(
                state,
                missing,
            )

            if (
                cleaned_candidates
                and collected.get("programme_id") is None
            ):
                names = ", ".join(
                    programme["nom"]
                    for programme in cleaned_candidates
                )

                reply = (
                    "Plusieurs formations correspondent à votre demande : "
                    f"{names}. "
                    "Veuillez choisir celle qui vous intéresse."
                )

        # ============================================================
        # CONSTRUCTION DE LA RÉPONSE FINALE
        # ============================================================
        response = CompanionChatResponse(
            conversation_id=conv.id,
            state=state,
            reply=reply,
            collected_data=collected,
            missing_fields=missing,
            summary=summary,
            confirmation_token=confirmation_token,
            preinscription_id=None,
            programme_name=programme_name,
            programme_candidates=response_candidates,
        )

        CompanionAgentService._save_message(
            db,
            redis,
            conv,
            "assistant",
            response.reply,
        )

        return response

    @staticmethod
    def _handle_appointment_turn(
        db: Session,
        redis: Redis,
        user: User,
        conv: Conversation,
        stored_profile: ConversationProfile | None,
        profile_json: dict[str, Any],
        companion_state: dict[str, Any],
        payload: CompanionChatRequest,
    ) -> CompanionChatResponse:
        collected: dict[str, Any] = dict(companion_state.get("collected_data") or {})
        current_state = companion_state.get("state")
        preinscription_id = companion_state.get("preinscription_id")

        def _save_and_return(
            state: str,
            reply: str,
            available_slots: list[AppointmentSlotRead] | None = None,
            selected_slot: AppointmentSlotRead | None = None,
            confirmation_token: str | None = None,
            appointment: AppointmentRead | None = None,
            appointment_summary: dict[str, Any] | None = None,
        ) -> CompanionChatResponse:
            companion_state["state"] = state
            profile_json["companion_state"] = companion_state
            CompanionAgentService._save_profile(db, stored_profile, conv.id, profile_json)
            response = CompanionChatResponse(
                conversation_id=conv.id,
                state=state,  # type: ignore[arg-type]
                reply=reply,
                collected_data=collected,
                missing_fields=[],
                summary=appointment_summary,
                confirmation_token=confirmation_token,
                preinscription_id=preinscription_id,
                available_slots=available_slots or [],
                selected_slot=selected_slot,
                appointment_id=appointment.id if appointment else companion_state.get("appointment_id"),
                appointment=appointment,
            )
            CompanionAgentService._save_message(
                db,
                redis,
                conv,
                "assistant",
                response.reply,
            )
            return response

        if payload.cancel_appointment or (
            current_state in ("appointment_selecting", "appointment_awaiting_confirmation")
            and _has_cancel_intent(payload.message)
        ):
            companion_state.pop("selected_slot_id", None)
            companion_state.pop("appointment_notes", None)
            companion_state.pop("appointment_confirmation_token", None)
            companion_state.pop("appointment_fingerprint", None)
            return _save_and_return(
                state="appointment_cancelled",
                reply="La prise de rendez-vous a été annulée. Vous pouvez consulter les créneaux à tout moment.",
            )

        if payload.confirm:
            if current_state == "appointment_booked":
                raise SmartCampusException(
                    message="Ce rendez-vous a déjà été réservé.",
                    status_code=409,
                )
            slot_id = companion_state.get("selected_slot_id")
            notes = companion_state.get("appointment_notes")
            stored_token = companion_state.get("appointment_confirmation_token")
            stored_fp = companion_state.get("appointment_fingerprint")
            if not slot_id:
                raise SmartCampusException(
                    message="Aucun créneau sélectionné pour la confirmation.",
                    status_code=422,
                )
            current_slot = db.get(AppointmentSlot, slot_id)
            if current_slot is None:
                raise SmartCampusException(
                    message="Le créneau sélectionné n'existe plus.",
                    status_code=409,
                )
            current_fp = _compute_appointment_fingerprint(
                user.id,
                conv.id,
                slot_id,
                notes,
                current_slot.starts_at,
                current_slot.ends_at,
                current_slot.location,
            )
            if (
                not stored_token
                or not payload.confirmation_token
                or not secrets.compare_digest(payload.confirmation_token, stored_token)
                or stored_fp != current_fp
            ):
                raise SmartCampusException(
                    message="Token de confirmation de rendez-vous invalide ou expiré.",
                    status_code=409,
                )

            try:
                booked = AppointmentService.book_slot(
                    db,
                    user.id,
                    AppointmentCreate(slot_id=slot_id, notes=notes),
                )
            except SmartCampusException as exc:
                if exc.status_code in (404, 409, 422):
                    companion_state.pop("selected_slot_id", None)
                    companion_state.pop("appointment_confirmation_token", None)
                    companion_state.pop("appointment_fingerprint", None)
                    fresh_slots = [
                        AppointmentSlotRead.model_validate(s)
                        for s in AppointmentService.list_available_slots(db)
                    ]
                    if fresh_slots:
                        reply = (
                            "Ce créneau n'est malheureusement plus disponible. "
                            f"Voici {len(fresh_slots)} autre(s) créneau(x) disponible(s) pour votre rendez-vous."
                        )
                    else:
                        reply = (
                            "Ce créneau n'est malheureusement plus disponible et aucun autre "
                            "créneau n'est ouvert pour le moment."
                        )
                    return _save_and_return(
                        state="appointment_unavailable",
                        reply=reply,
                        available_slots=fresh_slots,
                    )
                raise

            appointment_read = AppointmentRead.model_validate(booked)
            companion_state["appointment_id"] = booked.id
            companion_state.pop("appointment_confirmation_token", None)
            companion_state.pop("appointment_fingerprint", None)
            return _save_and_return(
                state="appointment_booked",
                reply=f"Votre rendez-vous (n°{booked.id}) a été réservé avec succès.",
                appointment=appointment_read,
                appointment_summary={
                    "appointment_id": booked.id,
                    "slot_id": booked.slot_id,
                    "status": booked.status,
                    "notes": booked.notes,
                },
            )

        if payload.selected_slot_id is not None:
            slots = [
                AppointmentSlotRead.model_validate(s)
                for s in AppointmentService.list_available_slots(db)
            ]
            chosen = next((s for s in slots if s.id == payload.selected_slot_id), None)
            if chosen is None:
                companion_state.pop("selected_slot_id", None)
                companion_state.pop("appointment_confirmation_token", None)
                companion_state.pop("appointment_fingerprint", None)
                reply = (
                    "Le créneau sélectionné n'est plus disponible. "
                    + (
                        f"Veuillez choisir parmi les {len(slots)} créneau(x) disponible(s)."
                        if slots
                        else "Aucun autre créneau n'est disponible pour le moment."
                    )
                )
                return _save_and_return(
                    state="appointment_unavailable",
                    reply=reply,
                    available_slots=slots,
                )

            notes = payload.appointment_notes
            fp = _compute_appointment_fingerprint(
                user.id,
                conv.id,
                chosen.id,
                notes,
                chosen.starts_at,
                chosen.ends_at,
                chosen.location,
            )
            token = secrets.token_urlsafe(24)
            companion_state["selected_slot_id"] = chosen.id
            companion_state["appointment_notes"] = notes
            companion_state["appointment_confirmation_token"] = token
            companion_state["appointment_fingerprint"] = fp
            summary = {
                "slot_id": chosen.id,
                "starts_at": chosen.starts_at.isoformat(),
                "ends_at": chosen.ends_at.isoformat(),
                "location": chosen.location or "À préciser",
                "notes": notes or "",
            }
            return _save_and_return(
                state="appointment_awaiting_confirmation",
                reply=(
                    f"Vous avez sélectionné : {_format_slot_label(chosen)}. "
                    "Veuillez vérifier le récapitulatif et confirmer explicitement pour réserver."
                ),
                available_slots=slots,
                selected_slot=chosen,
                confirmation_token=token,
                appointment_summary=summary,
            )

        # Consultation des créneaux disponibles
        slots = [
            AppointmentSlotRead.model_validate(s)
            for s in AppointmentService.list_available_slots(db)
        ]
        if not slots:
            return _save_and_return(
                state="appointment_selecting",
                reply="Aucun créneau de rendez-vous n'est disponible pour le moment.",
                available_slots=[],
            )
        return _save_and_return(
            state="appointment_selecting",
            reply=(
                f"Voici {len(slots)} créneau(x) disponible(s). "
                "Sélectionnez celui qui vous convient pour afficher le récapitulatif."
            ),
            available_slots=slots,
        )

    @staticmethod
    def _save_profile(
        db: Session,
        stored_profile: ConversationProfile | None,
        conversation_id: UUID,
        profile_json: dict[str, Any],
    ) -> None:
        if stored_profile is None:
            stored_profile = ConversationProfile(
                conversation_id=conversation_id,
                profile_json=profile_json,
            )
            db.add(stored_profile)
        else:
            stored_profile.profile_json = profile_json
        try:
            db.commit()
        except SQLAlchemyError as exc:
            db.rollback()
            logger.exception("Erreur lors de la sauvegarde du profil compagnon.")
            raise SmartCampusException(
                message="Erreur base de données lors de la sauvegarde de l'état.",
                status_code=500,
            ) from exc