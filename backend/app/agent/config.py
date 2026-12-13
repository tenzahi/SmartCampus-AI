"""Configuration des outils de l'agent.

SA-63 : le garde lit ici, pour chaque outil, s'il est actif, quels rôles peuvent l'utiliser
et combien d'appels sont permis par heure et par conversation.
SA-67 : ces réglages sont choisis par l'administration (page « Outils de l'agent ») et rangés
dans la table agent_tool_configs. Un outil sans réglage garde les valeurs par défaut.
Chaque demande d'outil est aussi enregistrée dans la table agent_tool_calls (journal).

Si les tables n'existent pas encore (migration non appliquée), l'agent continue avec les
valeurs par défaut et le journal reste dans les logs : le chat ne tombe jamais pour ça.
"""
import logging
from dataclasses import dataclass

from sqlalchemy import inspect, select
from sqlalchemy.exc import SQLAlchemyError

from app.db.models import AgentToolCall, AgentToolConfig

logger = logging.getLogger(__name__)

ROLES_DU_CHAT = ("visiteur", "candidate")
MAX_APPELS_PAR_HEURE = 30
LIMITE_APPELS_MIN = 1
LIMITE_APPELS_MAX = 500

# Taille maximale des paramètres gardés dans le journal
MAX_PARAMETRES_JOURNAL = 6
MAX_CARACTERES_PARAMETRE = 200


@dataclass(frozen=True)
class OutilConfig:
    actif: bool = True
    roles: tuple[str, ...] = ROLES_DU_CHAT
    max_appels_par_heure: int = MAX_APPELS_PAR_HEURE


def _tables_presentes(db) -> set[str]:
    return set(inspect(db.connection()).get_table_names())


def depuis_la_base(ligne: AgentToolConfig) -> OutilConfig:
    """Transforme une ligne de agent_tool_configs en réglage utilisable par le garde."""
    roles = tuple(r for r in ROLES_DU_CHAT if r in (ligne.roles or []))
    limite = min(max(int(ligne.max_calls_per_hour), LIMITE_APPELS_MIN), LIMITE_APPELS_MAX)
    return OutilConfig(actif=bool(ligne.enabled), roles=roles, max_appels_par_heure=limite)


def charger_reglages(ctx) -> dict[str, OutilConfig]:
    """Les réglages de l'administration, lus une seule fois par message puis gardés dans ``ctx``."""
    if ctx.reglages is not None:
        return ctx.reglages
    ctx.reglages = {}
    if ctx.db is None:
        ctx.journal_en_base = False
        return ctx.reglages
    try:
        tables = _tables_presentes(ctx.db)
        ctx.journal_en_base = AgentToolCall.__tablename__ in tables
        if AgentToolConfig.__tablename__ in tables:
            for ligne in ctx.db.scalars(select(AgentToolConfig)):
                ctx.reglages[ligne.tool_name] = depuis_la_base(ligne)
    except SQLAlchemyError:
        logger.warning("agent : réglages des outils illisibles, valeurs par défaut utilisées")
        ctx.db.rollback()
        ctx.reglages = {}
        ctx.journal_en_base = False
    except Exception:
        # pas une vraie session (tests) : valeurs par défaut, journal dans les logs seulement
        ctx.reglages = {}
        ctx.journal_en_base = False
    return ctx.reglages


def config_outil(ctx, spec) -> OutilConfig:
    """Réglages de l'outil ``spec`` : ceux de l'administration, sinon les valeurs par défaut."""
    reglage = charger_reglages(ctx).get(spec.name)
    return reglage if reglage is not None else OutilConfig(roles=tuple(spec.roles))


def apercu_parametres(arguments: dict) -> dict:
    """Version courte des paramètres pour le journal (on ne garde pas de longs textes)."""
    apercu = {}
    for cle, valeur in list((arguments or {}).items())[:MAX_PARAMETRES_JOURNAL]:
        texte = valeur if isinstance(valeur, str) else str(valeur)
        apercu[str(cle)[:40]] = texte[:MAX_CARACTERES_PARAMETRE]
    return apercu


def enregistrer_appel(ctx, nom: str, arguments: dict, decision: str, duree_s: float) -> None:
    """Ajoute la demande d'outil au journal en base (enregistré avec la réponse du chat)."""
    charger_reglages(ctx)
    if ctx.db is None or not ctx.journal_en_base:
        return
    try:
        ctx.db.add(
            AgentToolCall(
                conversation_id=(ctx.conv_id or None),
                tool_name=str(nom)[:64],
                role=str(ctx.role)[:32],
                decision=str(decision)[:32],
                duration_ms=max(0, int(round(duree_s * 1000))),
                arguments=apercu_parametres(arguments),
            )
        )
        ctx.db.flush()
    except SQLAlchemyError:
        logger.warning("agent : journal en base indisponible, journal gardé dans les logs")
        ctx.journal_en_base = False
        ctx.db.rollback()
