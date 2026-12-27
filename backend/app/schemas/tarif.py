from datetime import date
from decimal import Decimal
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Devise = Literal["TND", "EUR", "USD"]
StatutPublication = Literal["brouillon", "publie", "archive"]
ANNEE_PATTERN = r"^[0-9]{4}-[0-9]{4}$"

# Colonnes NOT NULL en base : une mise à jour peut les omettre, pas les vider.
CHAMPS_NON_NULL = (
    "montant",
    "devise",
    "type_frais",
    "annee_academique",
    "actif",
    "statut_publication",
)


def _texte_ou_none(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    return value.strip() or None


def _type_frais_non_vide(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    if not value.strip():
        raise ValueError("Le type de frais ne peut pas être vide.")
    return value.strip()


class TarifCreate(BaseModel):
    programme_id: Optional[int] = Field(None, ge=1)
    programme_pedagogique_id: Optional[int] = Field(None, ge=1)
    montant: Decimal = Field(..., ge=0, max_digits=12, decimal_places=2)
    devise: Devise = "TND"
    type_frais: str = Field(..., min_length=1, max_length=50)
    description: Optional[str] = None
    annee_academique: str = Field(..., pattern=ANNEE_PATTERN)
    modalite_paiement: Optional[str] = Field(None, max_length=100)
    actif: bool = True
    statut_publication: StatutPublication = "publie"
    date_debut_validite: Optional[date] = None
    date_fin_validite: Optional[date] = None

    _type = field_validator("type_frais")(_type_frais_non_vide)
    _textes = field_validator("description", "modalite_paiement")(_texte_ou_none)

    @model_validator(mode="after")
    def parent_exclusif(self):
        if (self.programme_id is None) == (self.programme_pedagogique_id is None):
            raise ValueError(
                "Exactement un des deux parents doit être renseigné : "
                "programme_id ou programme_pedagogique_id."
            )
        return self


class TarifUpdate(BaseModel):
    programme_id: Optional[int] = Field(None, ge=1)
    programme_pedagogique_id: Optional[int] = Field(None, ge=1)
    montant: Optional[Decimal] = Field(None, ge=0, max_digits=12, decimal_places=2)
    devise: Optional[Devise] = None
    type_frais: Optional[str] = Field(None, min_length=1, max_length=50)
    description: Optional[str] = None
    annee_academique: Optional[str] = Field(None, pattern=ANNEE_PATTERN)
    modalite_paiement: Optional[str] = Field(None, max_length=100)
    actif: Optional[bool] = None
    statut_publication: Optional[StatutPublication] = None
    date_debut_validite: Optional[date] = None
    date_fin_validite: Optional[date] = None

    _type = field_validator("type_frais")(_type_frais_non_vide)
    _textes = field_validator("description", "modalite_paiement")(_texte_ou_none)

    @model_validator(mode="before")
    @classmethod
    def refuser_null_interdits(cls, data):
        if isinstance(data, dict):
            for field in CHAMPS_NON_NULL:
                if field in data and data[field] is None:
                    raise ValueError(f"Le champ '{field}' ne peut pas être null.")
        return data


class TarifRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    programme_id: Optional[int] = None
    programme_pedagogique_id: Optional[int] = None
    # float : le frontend attend un nombre (un Decimal serait envoyé en texte).
    montant: float
    devise: str
    type_frais: str
    description: Optional[str] = None
    annee_academique: str
    modalite_paiement: Optional[str] = None
    actif: bool
    statut_publication: str
    date_debut_validite: Optional[date] = None
    date_fin_validite: Optional[date] = None
