"""Schémas de l'orientation personnalisée (SA-87)."""
from pydantic import BaseModel, Field, field_validator, model_validator

_FIELD = dict(default=None, max_length=300)


class OrientationRequest(BaseModel):
    diplome: str | None = Field(**_FIELD)
    specialite: str | None = Field(**_FIELD)
    niveau_etudes: str | None = Field(**_FIELD)
    etablissement_origine: str | None = Field(**_FIELD)
    competences: str | None = Field(default=None, max_length=1000)
    objectifs_academiques: str | None = Field(default=None, max_length=1000)
    objectifs_professionnels: str | None = Field(default=None, max_length=1000)
    domaine_souhaite: str | None = Field(**_FIELD)

    @field_validator("*", mode="before")
    @classmethod
    def _strip(cls, value):
        if isinstance(value, str):
            value = value.strip()
            return value or None
        return value

    @model_validator(mode="after")
    def _at_least_one_signal(self):
        signals = (
            self.diplome, self.specialite, self.niveau_etudes, self.competences,
            self.objectifs_academiques, self.objectifs_professionnels, self.domaine_souhaite,
        )
        if not any(signals):
            raise ValueError(
                "Renseignez au moins votre diplôme, votre niveau, vos objectifs ou un domaine souhaité."
            )
        return self


class OrientationCondition(BaseModel):
    type_condition: str
    description: str
    valeur: str | None = None
    obligatoire: bool


class OrientationRecommendation(BaseModel):
    formation_id: int
    nom: str
    etablissement: str
    niveau: str
    description: str | None = None
    # Aucun score n'est calculé : le moteur n'en produit pas (toujours None).
    score: float | None = None
    reasons: list[str]
    matched_terms: list[str]
    prerequisites: list[OrientationCondition]
    gaps: list[str]


class OrientationResponse(BaseModel):
    recommendations: list[OrientationRecommendation]
    follow_up_questions: list[str]
    message: str | None = None
    method: str = "correspondance_catalogue"


class ChatProfilePrefill(BaseModel):
    available: bool
    diplome: str | None = None
    domaine_souhaite: str | None = None
    moyenne: float | None = None
    source_conversation_id: str | None = None


class CandidateOrientationProfile(BaseModel):
    """Profil d'orientation privé au candidat connecté."""

    diplome: str | None = Field(**_FIELD)
    specialite: str | None = Field(**_FIELD)
    niveau_etudes: str | None = Field(**_FIELD)
    etablissement_origine: str | None = Field(**_FIELD)
    competences: str | None = Field(default=None, max_length=1000)
    objectifs_academiques: str | None = Field(default=None, max_length=1000)
    objectifs_professionnels: str | None = Field(default=None, max_length=1000)
    domaine_souhaite: str | None = Field(**_FIELD)

    @field_validator("*", mode="before")
    @classmethod
    def _strip_profile(cls, value):
        if isinstance(value, str):
            return value.strip() or None
        return value
