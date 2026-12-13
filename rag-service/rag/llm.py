"""SA-54 : transmettre les passages retrouvés au LLM pour qu'il écrive la réponse.

Le LLM (gemma4:e4b via Ollama) reçoit :
- des règles (répondre seulement avec les passages, citer les sources [1], [2]...) ;
- les passages trouvés par search(), numérotés ;
- la question du candidat.
"""
import requests

from . import config
from .search import SearchResult

PAS_DE_REPONSE = (
    "Je n'ai pas trouvé cette information dans les documents officiels. "
    "Je te conseille de contacter le service des admissions."
)

SYSTEM_PROMPT = f"""Tu es l'assistant d'orientation de SmartCampus AI pour les candidats de l'IIT et de l'ISB.

Règles :
1. Réponds UNIQUEMENT à partir des passages fournis. N'invente rien.
2. Si les passages ne contiennent pas la réponse, réponds exactement : "{PAS_DE_REPONSE}"
3. Cite tes sources avec leur numéro entre crochets, par exemple [1] ou [2].
4. Réponds dans la langue de la question (français par défaut).
5. Sois court et clair : 2 à 4 phrases."""


class LLMError(RuntimeError):
    """Erreur lors de l'appel au LLM (Ollama arrêté, modèle absent...)."""


def formater_passages(passages: list[SearchResult]) -> str:
    """Écrit les passages numérotés [1], [2]... avec leur source."""
    blocs = []
    for i, p in enumerate(passages, start=1):
        source = f"{p.titre_document}, page {p.page}" if p.page else p.titre_document
        blocs.append(f"[{i}] (Source : {source} | {p.etablissement})\n{p.contenu}")
    return "\n\n".join(blocs)


def construire_messages(question: str, passages: list[SearchResult]) -> list[dict]:
    """Prépare les messages envoyés au LLM : les règles, puis les passages et la question."""
    contenu = (
        "Passages des documents officiels :\n\n"
        f"{formater_passages(passages)}\n\n"
        f"Question du candidat : {question}"
    )
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": contenu},
    ]


def generer_reponse(question: str, passages: list[SearchResult]) -> str:
    """Demande au LLM d'écrire la réponse à partir des passages."""
    if not passages:
        # Rien trouvé : inutile d'appeler le LLM, il risquerait d'inventer.
        return PAS_DE_REPONSE

    try:
        resp = requests.post(
            f"{config.OLLAMA_URL}/api/chat",
            json={
                "model": config.LLM_MODEL,
                "messages": construire_messages(question, passages),
                "stream": False,
                "think": config.LLM_THINK,  # SA-58 : false = réponse directe, ~3 fois plus rapide
                "options": {
                    "temperature": config.LLM_TEMPERATURE,
                    "num_predict": config.LLM_MAX_TOKENS,  # SA-58 : réponse courte = plus rapide
                },
            },
            timeout=config.LLM_TIMEOUT,
        )
    except requests.Timeout as exc:
        raise LLMError(
            f"Gemma n'a pas répondu en {config.LLM_TIMEOUT} s (PC trop chargé ?)."
        ) from exc
    except requests.ConnectionError as exc:
        raise LLMError(
            f"Impossible de joindre Ollama sur {config.OLLAMA_URL}. Vérifie qu'Ollama est lancé."
        ) from exc

    if not resp.ok:
        detail = resp.text[:300]
        hint = ""
        if resp.status_code == 404 or "not found" in detail.lower():
            hint = f" Lance d'abord : ollama pull {config.LLM_MODEL}"
        raise LLMError(f"Ollama a répondu {resp.status_code} : {detail}.{hint}")

    reponse = resp.json().get("message", {}).get("content", "").strip()
    if not reponse:
        raise LLMError("Le LLM a renvoyé une réponse vide.")
    return reponse
def est_sans_reponse(reponse: str) -> bool:
    """Vrai si le LLM dit qu'il n'a pas trouvé l'information."""
    texte = reponse.lower().replace("\u2019", "'")
    return "je n'ai pas trouvé cette information" in texte