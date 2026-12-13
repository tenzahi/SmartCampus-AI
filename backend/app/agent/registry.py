"""Registre des outils de l'agent (SA-62).

Un outil est une fonction du backend que le modèle a le droit de DEMANDER.
Le modèle ne l'exécute jamais lui-même : il écrit une demande, et c'est le backend qui exécute.
"""
from dataclasses import dataclass
from typing import Any, Callable

from pydantic import BaseModel


@dataclass
class ToolContext:
    """Ce dont un outil a besoin pour travailler."""
    db: Any                       # session de base de données
    redis: Any = None
    conv_id: str = ""
    role: str = "visiteur"        # utilisé par le garde de SA-63


@dataclass
class ToolSpec:
    name: str
    description: str              # lue par le modèle pour choisir l'outil
    args_model: type[BaseModel]   # paramètres attendus (validés par le backend)
    handler: Callable             # fonction qui fait le travail : handler(args, ctx) -> dict
    mutates: bool = False         # True si l'outil modifie des données (confirmation exigée par SA-63)


REGISTRY: dict[str, ToolSpec] = {}


def register(spec: ToolSpec) -> None:
    REGISTRY[spec.name] = spec


def ollama_tools() -> list[dict]:
    """La liste des outils au format attendu par Ollama."""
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
    ]
