"""Garde de l'agent (SA-63) : c'est le backend, jamais le modèle, qui décide si un outil s'exécute.

Avant chaque outil, le garde vérifie :
1. que l'outil est actif (réglage de l'administration, page « Outils de l'agent », SA-67) ;
2. que le rôle de la personne (visiteur, candidat) a le droit de l'utiliser ;
3. que la conversation n'a pas dépassé sa limite d'appels par heure (compteur Redis) ;
4. qu'un outil qui MODIFIE des données a été confirmé par le candidat.

Pour le point 4, la demande est mise en attente dans Redis (10 minutes). L'agent demande
confirmation ; si le message suivant du candidat est un « oui », l'action est exécutée.
Chaque décision est journalisée (SA-61 : traçabilité).
"""
import json
import logging
import re
import unicodedata
from dataclasses import dataclass

from app.agent.config import config_outil, enregistrer_appel

logger = logging.getLogger(__name__)

ATTENTE_TTL_SECONDES = 600

# Réponses courtes qui valent un « oui » (français, tunisien, arabizi, arabe)
OUI = re.compile(
    r"^(oui|ouais|ok|okay|d accord|je confirme|confirme|confirmer|vas y|valide|ey|eyh|eyy|iyeh|ih|"
    r"behi|mrigel|nheb|n7eb|yes|نعم|ايه|إيه|ايوه|موافق|باهي)\b"
)
MAX_LONGUEUR_CONFIRMATION = 40


@dataclass(frozen=True)
class Decision:
    autorise: bool
    code: str          # ok, outil_desactive, role_refuse, limite_atteinte, confirmation_requise
    message: str = ""


AUTORISE = Decision(True, "ok")


def _texte(valeur) -> str:
    return valeur.decode() if isinstance(valeur, bytes) else (valeur or "")


def _normaliser(message: str) -> str:
    sans_accents = unicodedata.normalize("NFD", (message or "").lower().strip())
    lettres = "".join(c for c in sans_accents if unicodedata.category(c) != "Mn")
    return " ".join(lettres.replace("'", " ").replace("’", " ").replace("-", " ").split())


def est_une_confirmation(message: str) -> bool:
    """Vrai si le message est un « oui » court (pas « oui mais je voudrais plutôt… »)."""
    texte = _normaliser(message)
    return len(texte) <= MAX_LONGUEUR_CONFIRMATION and bool(OUI.match(texte))


def _cle_appels(ctx) -> str:
    return f"agent:appels:{ctx.conv_id}"


def _cle_attente(ctx) -> str:
    return f"agent:attente:{ctx.conv_id}"


def _limite_depassee(ctx, maximum: int) -> bool:
    """Compte les appels d'outils de la conversation sur une heure glissante simple."""
    if ctx.redis is None or not ctx.conv_id:
        return False
    try:
        nombre = int(ctx.redis.incr(_cle_appels(ctx)))
        if nombre == 1:
            ctx.redis.expire(_cle_appels(ctx), 3600)
    except Exception:
        # Redis indisponible : le chat ne peut de toute façon pas fonctionner sans lui ;
        # on n'empêche pas l'outil, mais on le note.
        logger.warning("garde : compteur Redis indisponible, limite non vérifiée")
        return False
    return nombre > maximum


def outil_propose(spec, ctx) -> bool:
    """L'outil peut-il être proposé au modèle ? (actif et autorisé pour ce rôle)"""
    config = config_outil(ctx, spec)
    return config.actif and ctx.role in config.roles


def verifier(spec, ctx, arguments: dict) -> Decision:
    """Décide si l'outil ``spec`` peut s'exécuter maintenant avec ces arguments."""
    config = config_outil(ctx, spec)
    if not config.actif:
        return Decision(False, "outil_desactive", "Cet outil est désactivé par l'administration.")
    if ctx.role not in config.roles:
        return Decision(False, "role_refuse", "Cette action n'est pas autorisée pour ce profil.")
    if _limite_depassee(ctx, config.max_appels_par_heure):
        return Decision(False, "limite_atteinte", "Trop de recherches dans cette conversation, réessayez plus tard.")
    if spec.mutates and not ctx.confirme:
        mettre_en_attente(ctx, spec.name, arguments)
        return Decision(
            False,
            "confirmation_requise",
            "Demande au candidat de confirmer cette action par « oui » avant de l'exécuter.",
        )
    return AUTORISE


def mettre_en_attente(ctx, nom: str, arguments: dict) -> None:
    if ctx.redis is None or not ctx.conv_id:
        return
    ctx.redis.setex(
        _cle_attente(ctx),
        ATTENTE_TTL_SECONDES,
        json.dumps({"name": nom, "arguments": arguments}, ensure_ascii=False),
    )


def reprendre_action(ctx, message: str) -> dict | None:
    """Si une action attend confirmation : la renvoie quand le candidat dit « oui », l'annule sinon."""
    if ctx.redis is None or not ctx.conv_id:
        return None
    try:
        brut = _texte(ctx.redis.get(_cle_attente(ctx)))
    except Exception:
        logger.warning("garde : action en attente illisible (Redis indisponible)")
        return None
    if not brut:
        return None
    ctx.redis.delete(_cle_attente(ctx))          # une seule chance : « oui » maintenant, ou annulée
    if not est_une_confirmation(message):
        journaliser(ctx, "?", {}, "confirmation_annulee", 0.0)
        return None
    try:
        action = json.loads(brut)
    except json.JSONDecodeError:
        return None
    return {"function": {"name": action.get("name"), "arguments": action.get("arguments") or {}}}


def journaliser(ctx, nom: str, arguments: dict, decision: str, duree_s: float) -> None:
    """Trace de chaque demande d'outil (qui, quoi, décision, durée).

    Dans les logs du backend, et (SA-67) dans la table agent_tool_calls, lue par la page admin.
    """
    logger.info(
        "agent outil=%s role=%s conversation=%s decision=%s duree=%.2fs args=%s",
        nom, ctx.role, ctx.conv_id or "-", decision, duree_s,
        json.dumps(arguments, ensure_ascii=False, default=str)[:300],
    )
    enregistrer_appel(ctx, nom, arguments, decision, duree_s)
