"""Boucle de l'agent (SA-62) : le modèle décide, le backend exécute, le modèle rédige.

    appel 1 : le modèle reçoit la conversation et la liste des outils -> répond OU demande un outil
    le backend valide les paramètres et exécute l'outil (jamais le modèle)
    appel 2 : le modèle reçoit le résultat de l'outil et rédige la réponse
"""
import json
import logging
import time

from pydantic import ValidationError

from app.agent.registry import REGISTRY, ToolContext, ollama_tools
from app.services import llm_client

logger = logging.getLogger(__name__)

MAX_TOOL_CALLS = 2   # outils exécutés au maximum par message
FALLBACK_ANSWER = "Désolé, je n'ai pas pu formuler de réponse. Pouvez-vous reformuler votre question ?"
import re

# Sujets officiels : le backend impose la recherche documentaire si le modèle ne l'a pas demandée
OFFICIAL_TOPICS = re.compile(
    r"condition|admission|admis|frais|tarif|prix|co[uû]t|date|d[ée]lai|seuil|moyenne minimale|"
    r"d[ée]bouch|proc[ée]dure|dossier|inscri|bourse|chorout|chrout|شروط|معلوم|تسجيل", re.I)

def _parse_arguments(raw):
    """Ollama renvoie les paramètres en dictionnaire ; certains modèles les renvoient en texte JSON."""
    if raw is None:
        return {}
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError:
            return None
    return raw if isinstance(raw, dict) else None


def execute_tool(call: dict, ctx: ToolContext) -> dict:
    """Valide puis exécute UNE demande d'outil. Ne lève jamais d'exception : renvoie {"erreur": ...}."""
    fn = call.get("function", {})
    name = fn.get("name")
    spec = REGISTRY.get(name)
    if spec is None:
        return {"erreur": f"outil inconnu : {name}"}
    raw_args = _parse_arguments(fn.get("arguments"))
    if raw_args is None:
        return {"erreur": "paramètres illisibles"}
    try:
        args = spec.args_model(**raw_args)           # le backend valide les paramètres
    except (ValidationError, TypeError) as exc:
        return {"erreur": f"paramètres invalides : {exc}"}
    # --- SA-63 : le garde (permissions, limite d'appels, confirmation) s'ajoutera ici ---
    start = time.time()
    try:
        result = spec.handler(args, ctx)
    except Exception:
        logger.exception("outil %s en échec", name)
        return {"erreur": "l'outil a échoué"}
    logger.info("agent outil=%s args=%s duree=%.2fs", name, raw_args, time.time() - start)
    return result


def run_agent(history: list[dict], ctx: ToolContext, profile: dict | None = None) -> str:
    """Renvoie la réponse finale à afficher au candidat. Peut lever llm_client.LLMUnavailableError."""
    messages = llm_client.build_messages(history, profile)
    reply = llm_client.chat(messages, tools=ollama_tools())           # appel 1 : le modèle décide
    calls = reply.get("tool_calls") or []
    if not calls:
        question = history[-1]["content"] if history else ""
        if not OFFICIAL_TOPICS.search(question):
            return (reply.get("content") or "").strip() or FALLBACK_ANSWER
        # Le modèle n'a pas demandé d'outil sur un sujet officiel : le backend l'impose
        calls = [{"function": {"name": "rechercher_documents", "arguments": {"question": question}}}]
        reply = {"role": "assistant", "content": "", "tool_calls": calls}

    messages.append(reply)
    for i, call in enumerate(calls):
        result = execute_tool(call, ctx) if i < MAX_TOOL_CALLS else {"erreur": "limite d'outils atteinte"}
        messages.append({
            "role": "tool",
            "tool_name": call.get("function", {}).get("name", ""),
            "content": json.dumps(result, ensure_ascii=False, default=str),
        })
    final = llm_client.chat(messages, tools=None)                     # appel 2 : le modèle rédige
    return (final.get("content") or "").strip() or FALLBACK_ANSWER
