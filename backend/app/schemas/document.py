
from datetime import datetime



from pydantic import BaseModel, ConfigDict, Field, field_validator

class DocumentCreate(BaseModel):
    original_filename: str = Field(..., min_length=1, max_length=255)
    etablissement: str = Field(..., max_length=10)
    programme_id: int = Field(..., ge=1)
    programme_pedagogique_id: int | None = Field(default=None, ge=1)

    @field_validator("etablissement")
    @classmethod
    def validate_etablissement(cls, value: str) -> str:
        value = value.strip().upper()

        if value not in ("IIT", "ISB"):
            raise ValueError("L'établissement doit être IIT ou ISB.")

        return value


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    filename: str
    original_filename: str
    content_type: str
    file_size: int
    programme_id: int
    programme_pedagogique_id: int | None = None
    current_version: int
    indexed_version: int | None = None
    status: str
    indexing_error: str | None = None
    uploaded_by: int | None
    created_at: datetime
    updated_at: datetime


class DocumentIndexation(BaseModel):
    document_id: int
    chunks_actifs: int
    derniere_indexation: datetime | None = None


class IndexationSuivi(BaseModel):
    total_documents: int
    a_jour: int
    en_attente: int
    en_echec: int
    chunks_actifs: int
    derniere_indexation: datetime | None = None
    documents: list[DocumentIndexation]
