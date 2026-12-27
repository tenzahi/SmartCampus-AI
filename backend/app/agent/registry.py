"""Registre des outils de l'agent (SA-62).

Un outil est une fonction du backend que le modèle a le droit de DEMANDER.
Le modèle ne l'exécute jamais lui-même : il écrit une demande, et c'est le backend qui exécute.
"""
from dataclasses import dataclass
from typing import Any, Callable, Iterable

from pydantic import BaseModel


@dataclass
class ToolContext:
    """Ce dont un outil a besoin pour travailler."""
    db: Any                       # session de base de données
    redis: Any = None
    conv_id: str = ""
    role: str = "visiteur"        # "visiteur" ou "candidate" : utilisé par le garde de SA-63
    confirme: bool = False        # True quand le candidat vient de confirmer l'action en attente (SA-63)
    profile: dict | None = None   # profil retenu pendant la conversation (SA-37), utilisé par SA-66
    reglages: dict | None = None  # réglages de l'administration, lus une fois par message (SA-67)
    journal_en_base: bool = True  # False si la table du journal n'existe pas (migration non appliquée)
    rag_passages: list[Any] | None = None  # passages récupérés pendant ce tour (SA-83)


@dataclass
class ToolSpec:
    name: str
    description: str              # lue par le modèle pour choisir l'outil
    args_model: type[BaseModel]   # paramètres attendus (validés par le backend)
    handler: Callable             # fonction qui fait le travail : handler(args, ctx) -> dict
    mutates: bool = False         # True si l'outil modifie des données (confirmation exigée par SA-63)
    roles: tuple[str, ...] = ("visiteur", "candidate")   # rôles autorisés par défaut (SA-63)


REGISTRY: dict[str, ToolSpec] = {}


def register(spec: ToolSpec) -> None:
    REGISTRY[spec.name] = spec


def ollama_tools(noms: Iterable[str] | None = None) -> list[dict]:
    """La liste des outils au format attendu par Ollama (seulement ``noms`` si elle est donnée)."""
    gardes = None if noms is None else set(noms)
    return [
        {
            "type": "function",
            "function": {
                "name": s.name,
                "description": s.description,
                "parameters": s.args_model.model_json_schema(),
            },
        }
        for s in REGISTRY.values()
        if gardes is None or s.name in gardes
    ]
