"""Outils d'essai de SA-62. SA-65 les remplacera par les vrais outils (programmes détaillés, recherche documentaire)."""
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.agent.registry import ToolContext, ToolSpec, register


class ListerProgrammesArgs(BaseModel):
    etablissement: str | None = Field(None, description="IIT ou ISB")
    niveau: str | None = Field(None, description="Licence, Prépa ou Ingénierie")


def lister_programmes(args: ListerProgrammesArgs, ctx: ToolContext) -> dict:
    sql = "SELECT nom, etablissement, niveau, description FROM programmes WHERE 1=1"
    params: dict = {}
    if args.etablissement:
        sql += " AND UPPER(etablissement) = :etab"
        params["etab"] = args.etablissement.upper()
    if args.niveau:
        sql += " AND LOWER(niveau) = LOWER(:niv)"
        params["niv"] = args.niveau
    rows = ctx.db.execute(text(sql), params).mappings().all()
    if not rows:
        return {"statut": "non_disponible"}
    return {"statut": "ok", "programmes": [dict(r) for r in rows]}


class RechercheArgs(BaseModel):
    question: str = Field(description="La question à chercher dans les documents officiels")


def rechercher_documents(args: RechercheArgs, ctx: ToolContext) -> dict:
    # À brancher sur la recherche vectorielle de SA-53 dans la tâche SA-65.
    return {"statut": "non_disponible", "raison": "recherche documentaire pas encore branchée"}


register(ToolSpec(
    name="lister_programmes",
    description="Liste les programmes de l'IIT et de l'ISB (nom, niveau, description).",
    args_model=ListerProgrammesArgs,
    handler=lister_programmes,
))
register(ToolSpec(
    name="rechercher_documents",
    description="Cherche dans les documents officiels : conditions d'admission, tarifs, débouchés, procédures.",
    args_model=RechercheArgs,
    handler=rechercher_documents,
))
