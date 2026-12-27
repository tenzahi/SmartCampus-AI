"""Outil d'orientation personnalisée (SA-66) : proposer_orientation.

Il réunit le profil du candidat (retenu pendant la conversation, SA-37) et ce que le modèle
vient d'apprendre, lit les formations du catalogue, puis laisse orientation.classer() décider.
"""
import logging

from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.agent import orientation
from app.agent.registry import ToolContext, ToolSpec, register
from app.agent.tools_formations import _conditions, _frais, _specialites
from app.services.profile_extractor import extract_bac_section, extract_interests

logger = logging.getLogger(__name__)


class ProposerOrientationArgs(BaseModel):
    etablissement: str | None = Field(None, description="IIT ou ISB, seulement si le candidat en préfère un")
    bac_section: str | None = Field(None, description="Section du bac, si le candidat vient de la donner")
    interets: list[str] | None = Field(None, description="Centres d'intérêt que le candidat vient de citer")


def profil_complet(args: ProposerOrientationArgs, ctx: ToolContext) -> dict:
    """Le profil retenu (SA-37), complété par ce que le modèle a compris dans le dernier message."""
    profil = dict(ctx.profile or {})
    # SA-87 profile fields are shared with the existing conversation tool.
    # Use them as defaults while preserving explicitly captured chat values.
    if profil.get("diplome") and not profil.get("bac_section"):
        profil["bac_section"] = profil["diplome"]
    saved_interests = [
        profil.get("domaine_souhaite"),
        profil.get("objectifs_academiques"),
        profil.get("objectifs_professionnels"),
        profil.get("specialite"),
    ]
    if not profil.get("interets"):
        profil["interets"] = [value for value in saved_interests if isinstance(value, str) and value.strip()]
    if args.bac_section and not profil.get("bac_section"):
        profil["bac_section"] = extract_bac_section(f"bac {args.bac_section}") or args.bac_section
    if args.interets:
        reconnus = extract_interests(" , ".join(args.interets)) or list(args.interets)
        profil["interets"] = list(dict.fromkeys(list(profil.get("interets") or []) + reconnus))
    return profil


def formations_du_catalogue(ctx: ToolContext, etablissement: str | None) -> list[dict]:
    sql = "SELECT id, etablissement, nom, niveau, description FROM programmes"
    params: dict = {}
    if etablissement:
        sql += " WHERE UPPER(etablissement) = :etab"
        params["etab"] = etablissement.upper()
    formations = []
    for p in ctx.db.execute(text(sql + " ORDER BY id"), params).mappings().all():
        conditions = _conditions(ctx, p["id"])
        formations.append({
            "nom": p["nom"],
            "etablissement": p["etablissement"],
            "niveau": p["niveau"],
            "description": p["description"],
            "specialites": _specialites(ctx, p["id"]),
            "prerequis": [c["valeur"] or c["description"] for c in conditions if c["type_condition"] == "prerequis"],
            "frais": _frais(ctx, p["id"]),
        })
    return formations


def proposer_orientation(args: ProposerOrientationArgs, ctx: ToolContext) -> dict:
    profil = profil_complet(args, ctx)
    absents = orientation.manquants(profil)
    if absents:
        return {"statut": "profil_incomplet", "manquant": absents}
    if ctx.db is None:
        return {"statut": "non_disponible", "raison": "catalogue indisponible"}
    try:
        formations = formations_du_catalogue(ctx, args.etablissement)
    except SQLAlchemyError:
        logger.exception("proposer_orientation : erreur de base de données")
        ctx.db.rollback()
        return {"statut": "non_disponible", "raison": "catalogue indisponible"}
    if not formations:
        return {"statut": "non_disponible"}
    return orientation.classer(formations, profil)


register(ToolSpec(
    name="proposer_orientation",
    description=(
        "Propose 2 ou 3 formations adaptées au profil du candidat (section du bac, centres d'intérêt, "
        "établissement préféré), avec les raisons et les frais. Si le profil est incomplet, indique quoi demander."
    ),
    args_model=ProposerOrientationArgs,
    handler=proposer_orientation,
))
