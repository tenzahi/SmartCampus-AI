"""SA-55 : API de réponse avec sources (FastAPI).

Lancer (depuis le dossier rag-service) :
    uvicorn main:app --reload --port 8002
Puis ouvrir http://localhost:8002/docs pour tester dans le navigateur.
"""
import os
from typing import Literal

import psycopg
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from rag.ask import ask
from rag.embeddings import EmbeddingError
from rag.llm import LLMError
from rag.search import search

app = FastAPI(
    title="SmartCampus AI - Service RAG",
    description="Répond aux candidats à partir des documents officiels IIT / ISB (Epic SA-51).",
    version="0.1.0",
)

# Autoriser le frontend (Next.js) à appeler l'API depuis le navigateur.
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:3000").split(","),
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


# ---------- Ce que l'API reçoit et renvoie ----------

class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=500,
                          examples=["Combien d'années dure la prépa ?"])
    top_k: int = Field(4, ge=1, le=10, description="Nombre de passages donnés au LLM")
    etablissement: Literal["IIT", "ISB"] | None = Field(None, description="Filtrer par établissement")
    programme: str | None = Field(None, description="Filtrer : Licence, Prépa, Ingénierie...")
    min_score: float = Field(0.0, ge=0.0, le=1.0, description="Ignorer les passages trop faibles")


class Source(BaseModel):
    numero: int
    document: str
    page: int | None
    etablissement: str
    programme: str | None
    score: float
    extrait: str


class AskResponse(BaseModel):
    question: str
    reponse: str
    sources: list[Source]


class Passage(BaseModel):
    document: str
    page: int | None
    etablissement: str
    programme: str | None
    score: float
    contenu: str


class SearchResponse(BaseModel):
    question: str
    passages: list[Passage]


# ---------- Erreurs : messages clairs au lieu d'une erreur 500 ----------

@app.exception_handler(ValueError)
async def erreur_requete(request: Request, exc: ValueError):
    return JSONResponse(status_code=400, content={"erreur": str(exc)})


@app.exception_handler(psycopg.OperationalError)
async def erreur_base(request: Request, exc: psycopg.OperationalError):
    return JSONResponse(status_code=503, content={"erreur": "Base de données indisponible."})


@app.exception_handler(EmbeddingError)
@app.exception_handler(LLMError)
async def erreur_ia(request: Request, exc: Exception):
    return JSONResponse(status_code=503, content={"erreur": f"Service IA indisponible : {exc}"})


# ---------- Les routes ----------

@app.get("/health")
def health() -> dict:
    """Vérifier que l'API tourne."""
    return {"status": "ok"}


@app.post("/rag/ask", response_model=AskResponse)
def rag_ask(req: AskRequest) -> dict:
    """Répondre à la question du candidat, avec les sources utilisées."""
    return ask(
        req.question,
        top_k=req.top_k,
        etablissement=req.etablissement,
        programme=req.programme,
        min_score=req.min_score,
    )


@app.post("/rag/search", response_model=SearchResponse)
def rag_search(req: AskRequest) -> dict:
    """Renvoyer seulement les passages trouvés, sans LLM (utile pour l'agent et pour SA-58)."""
    resultats = search(
        req.question,
        top_k=req.top_k,
        etablissement=req.etablissement,
        programme=req.programme,
        min_score=req.min_score,
    )
    return {
        "question": req.question,
        "passages": [
            {
                "document": r.titre_document,
                "page": r.page,
                "etablissement": r.etablissement,
                "programme": r.programme,
                "score": r.score,
                "contenu": r.contenu,
            }
            for r in resultats
        ],
    }