"""Configuration des outils de l'agent.

SA-63 : le garde lit ici, pour chaque outil, s'il est actif, quels rôles peuvent l'utiliser
et combien d'appels sont permis par heure et par conversation.
Pour l'instant ce sont les valeurs par défaut ; SA-67 les rendra modifiables par l'administration.
"""
from dataclasses import dataclass

ROLES_DU_CHAT = ("visiteur", "candidate")
MAX_APPELS_PAR_HEURE = 30


@dataclass(frozen=True)
class OutilConfig:
    actif: bool = True
    roles: tuple[str, ...] = ROLES_DU_CHAT
    max_appels_par_heure: int = MAX_APPELS_PAR_HEURE


def config_outil(ctx, spec) -> OutilConfig:
    """Réglages de l'outil ``spec`` pour ce contexte."""
    return OutilConfig(roles=tuple(spec.roles))
