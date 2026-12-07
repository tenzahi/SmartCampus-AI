"""Routes pour la gestion documentaire (SA-47 / Rim)."""

from fastapi import APIRouter

router = APIRouter(prefix="/documents", tags=["documents"])


@router.get("/")
async def list_documents():
    """Liste les documents (a implementer)."""
    return {"message": "Document routes - not yet implemented"}


@router.get("/{document_id}")
async def get_document(document_id: int):
    """Recupere un document (a implementer)."""
    return {"message": f"Document {document_id} - not yet implemented"}