from __future__ import annotations

import json
import logging
from typing import Any

from pydantic import ValidationError

from app.schemas.feedback_analysis import LLMFeedbackAnalysisResponse, PreparedFeedbackItem
from app.services.llm_client import LLMUnavailableError, chat

logger = logging.getLogger(__name__)

PROMPT_VERSION = "fb02-v2"
MAX_ITEMS_PER_BATCH = 2
_MAX_COMMA_INSERTIONS = 2
# Plafond de génération dédié aux analyses FB-02 (lots de 2 items + retry) :
# ~300-600 tokens attendus, 1024 laisse une marge > 1,7x sans dépasser le
# timeout HTTP (ollama_timeout_seconds=180 au débit observé ~9 tokens/s).
ANALYSIS_NUM_PREDICT = 1024


def _strip_code_fences(text: str) -> str:
    """Retire les barres de code accidentelles (``` ... ```)."""
    raw = text.strip()
    if raw.startswith("```"):
        lines = raw.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        raw = "\n".join(lines).strip()
    return raw


def _first_complete_object(text: str) -> str | None:
    """Extrait le premier objet JSON complet (accolades balancées, chaînes prises en compte).

    Renvoie None si aucun objet complet n'existe (texte tronqué ou sans accolade ouvrante).
    """
    start = text.find("{")
    if start == -1:
        return None
    depth = 0
    in_string = False
    escaped = False
    for i in range(start, len(text)):
        ch = text[i]
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
        elif ch == '"':
            in_string = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start : i + 1]
    return None


def _is_truncated_json(text: str) -> bool:
    """Vrai si le texte se termine au milieu d'une structure JSON
    (chaîne non fermée ou crochets/accolades encore ouverts), typiquement
    une sortie coupée par num_predict.
    """
    in_string = False
    escaped = False
    open_count = 0
    for ch in text:
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
        elif ch == '"':
            in_string = True
        elif ch in "{[":
            open_count += 1
        elif ch in "}]":
            open_count -= 1
    return in_string or open_count > 0


def _repair_missing_commas(text: str, max_insertions: int = _MAX_COMMA_INSERTIONS) -> str | None:
    """Réparation bornée de virgules manquantes entre valeurs.

    N'ajoute que de la ponctuation (jamais de contenu), uniquement sur les erreurs
    « Expecting ',' delimiter », avec au plus `max_insertions` insertions.
    Renvoie le texte réparé s'il devient parseable, sinon None.
    """
    current = text
    for _ in range(max_insertions):
        try:
            json.loads(current)
            return current
        except json.JSONDecodeError as exc:
            if exc.msg != "Expecting ',' delimiter":
                return None
            pos = exc.pos
            if not (0 < pos < len(current)):
                return None
            prev_ch, next_ch = current[pos - 1], current[pos]
            if prev_ch not in "}]0123456789\"" or next_ch not in "{[0123456789\"tfn":
                return None
            current = current[:pos] + "," + current[pos:]
    try:
        json.loads(current)
        return current
    except json.JSONDecodeError:
        return None


def recover_json_object(text: str) -> dict[str, Any]:
    """Récupère de manière contrôlée l'objet JSON d'une réponse LLM.

    Étapes (chaque résultat repasse ensuite par json.loads, par le schéma Pydantic
    et par la validation des identifiants, côté appelant) :
      1. parsing direct après nettoyage des barres de code éventuelles ;
      2. extraction du premier objet JSON complet : ignore le texte parasite ajouté
         après l'objet (cas « Extra data » observé avec Gemma) ;
      3. texte tronqué (crochets ouverts, chaîne non fermée) : rejet immédiat —
         une réponse coupée n'est jamais complétée artificiellement ;
      4. réparation bornée de virgules manquantes (ponctuation seule, sans inventer
         de champ ni de contenu).
    """
    raw = (text or "").strip()
    if not raw:
        raise ValueError("Réponse LLM vide.")
    candidate = _strip_code_fences(raw)

    try:
        parsed = json.loads(candidate)
        if not isinstance(parsed, dict):
            raise ValueError("La réponse LLM doit être un objet JSON.")
        return parsed
    except json.JSONDecodeError as exc:
        first_error = exc

    balanced = _first_complete_object(candidate)
    if balanced is not None:
        try:
            parsed = json.loads(balanced)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass

    if _is_truncated_json(candidate):
        raise ValueError(f"Réponse LLM tronquée, non acceptée comme complète ({first_error}")

    repaired = _repair_missing_commas(candidate)
    if repaired is not None:
        try:
            parsed = json.loads(repaired)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass

    raise ValueError(f"Réponse LLM JSON invalide : {first_error}")


def build_analysis_messages(items: list[PreparedFeedbackItem]) -> list[dict[str, str]]:
    system = (
        "Tu analyses des feedbacks négatifs sur les réponses d'un chatbot d'orientation. "
        "Tu dois classifier chaque feedback, résumer le problème et proposer une piste d'amélioration. "
        "N'invente aucune information absente des feedbacks. "
        "Réponds UNIQUEMENT avec un JSON valide, sans markdown, sans texte avant/après. "
        "Chaque problem_summary et improvement_suggestion en une phrase, maximum 300 caractères. "
        "Schéma JSON attendu: {\"items\":[{\"feedback_id\":int,\"category\":\"incorrect_information|incomplete_answer|irrelevant_answer|unclear_or_unhelpful_tone|missing_official_source|other\",\"problem_summary\":str,\"improvement_suggestion\":str}]} . "
        "Utilise uniquement les feedback_id fournis."
    )
    payload = {
        "task": "analyze_negative_chatbot_feedbacks",
        "language": "fr",
        "feedbacks": [
            {
                "feedback_id": item.feedback_id,
                "reason_code": item.reason_code,
                "candidate_comment": item.candidate_comment,
                "assistant_message": item.assistant_message,
                "conversation_context": [m.model_dump() for m in item.conversation_context],
            }
            for item in items
        ],
    }
    user = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]


def analyze_feedback_batch(items: list[PreparedFeedbackItem]) -> LLMFeedbackAnalysisResponse:
    """Analyse un lot de feedbacks (≤ MAX_ITEMS_PER_BATCH) via Ollama.

    Au plus un retry par lot : si la réponse est non exploitable (JSON non
    récupérable, schéma non respecté, feedback_id inconnu, contenu manquant),
    le lot est réessayé une seule fois (2 appels LLM maximum).
    LLMUnavailableError n'est jamais réessayé (propagation immédiate).
    """
    if not items:
        raise ValueError("Aucun feedback à analyser.")
    if len(items) > MAX_ITEMS_PER_BATCH:
        raise ValueError(f"Lot trop grand (max {MAX_ITEMS_PER_BATCH}).")

    messages = build_analysis_messages(items)
    allowed_ids = {item.feedback_id for item in items}
    last_error: Exception | None = None

    for attempt in (1, 2):
        try:
            response = chat(messages, tools=None, num_predict=ANALYSIS_NUM_PREDICT)
        except LLMUnavailableError:
            raise  # Ollama indisponible : on ne réessaie pas
        try:
            content = response.get("content") if isinstance(response, dict) else None
            if not isinstance(content, str):
                raise ValueError("Réponse LLM invalide: contenu manquant.")
            parsed = recover_json_object(content)
            validated = LLMFeedbackAnalysisResponse.model_validate(parsed)
            unknown = sorted({i.feedback_id for i in validated.items} - allowed_ids)
            if unknown:
                raise ValueError(f"Réponse LLM contient des feedback_id inconnus: {unknown}")
            # Keep only known items (dedupe already handled); missing items handled by caller.
            validated.items = [i for i in validated.items if i.feedback_id in allowed_ids]
            return validated
        except (ValueError, ValidationError) as exc:
            last_error = exc
            logger.warning("Réponse LLM non exploitable (tentative %d/2): %s", attempt, exc)

    raise ValueError(f"Réponse LLM non récupérable après retry: {last_error}")
