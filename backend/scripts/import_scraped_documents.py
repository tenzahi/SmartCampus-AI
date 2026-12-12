"""Alimente la base documentaire RAG avec les fiches scrapées (IIT, SA-46 ; ISB).

Pour chaque formation de ``scraping/data/formations_iit_details.json``
(ou du fichier donné avec ``--fichier``, par ex. ``formations_isb_details.json``) :
1. génère une fiche texte UTF-8 (description, frais, organisation, objectifs,
   plan d'études, débouchés, conditions d'admission...) ;
2. la rattache au programme du catalogue portant le même nom ;
3. l'enregistre et l'indexe avec le même pipeline que ``POST /api/documents/upload``
   (extraction -> chunking -> embeddings BGE-M3 -> document_chunks).

Le script est idempotent : une fiche déjà importée pour un programme n'est pas
réimportée (utiliser ``--force`` pour en envoyer une nouvelle version).

Usage (depuis le dossier backend, Ollama + PostgreSQL démarrés) :
    python -m scripts.import_scraped_documents
    python -m scripts.import_scraped_documents --dry-run
    python -m scripts.import_scraped_documents --fichier formations_isb_details.json --creer-programmes

``--creer-programmes`` ajoute au catalogue les formations qui n'y sont pas encore
(établissement, nom et niveau lus dans le fichier JSON).
"""

from __future__ import annotations

import argparse
import io
import json
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy import select, text

from app.core.database import engine
from app.db.models import Document, User
from app.db.session import SessionLocal
from app.services.document_pipeline import DocumentPipeline, DocumentPipelineError
from app.services.document_service import DocumentService
from app.services.document_storage import delete_document, save_document


DATA_DIR = Path(__file__).resolve().parents[2] / "scraping" / "data"
DATA_FILE = DATA_DIR / "formations_iit_details.json"

SECTIONS = [
    ("description", "Présentation"),
    ("prerequis", "Prérequis"),
    ("langue_formation", "Langue de la formation"),
    ("organisation_diplome", "Organisation et diplôme"),
    ("objectifs", "Objectifs"),
    ("specialites", "Spécialités"),
    ("plans_etudes", "Plan d'études"),
    ("resultats_apprentissage", "Résultats d'apprentissage"),
    ("debouches", "Débouchés"),
    ("conditions_admission_detaillees", "Conditions d'admission"),
]


def _value_to_text(value) -> str:
    if isinstance(value, list):
        return "\n".join(f"- {item}" for item in value if str(item).strip())
    return str(value or "").strip()


def build_fiche(formation: dict) -> str | None:
    """Construit le texte de la fiche ; None si aucune information utile."""
    parts = [
        f"Formation : {formation['nom']}",
        f"Établissement : {formation.get('etablissement', 'IIT')}",
    ]

    frais = []
    if formation.get("frais_national"):
        frais.append(f"Frais pour les étudiants tunisiens : {formation['frais_national']}")
    if formation.get("frais_international"):
        frais.append(f"Frais pour les étudiants internationaux : {formation['frais_international']}")

    body = []
    if frais:
        body.append("## Frais de scolarité\n" + "\n".join(frais))

    for key, title in SECTIONS:
        content = _value_to_text(formation.get(key))
        if content:
            body.append(f"## {title}\n{content}")

    if not body:
        return None

    if formation.get("url"):
        parts.append(f"Source : {formation['url']}")

    return "\n".join(parts) + "\n\n" + "\n\n".join(body) + "\n"


def find_programme_id(etablissement: str, nom: str) -> int | None:
    with engine.connect() as connection:
        return connection.execute(
            text(
                "SELECT id FROM programmes "
                "WHERE etablissement = :etab AND lower(nom) = lower(:nom) "
                "ORDER BY id LIMIT 1"
            ),
            {"etab": etablissement, "nom": nom.strip()},
        ).scalar()


def create_programme(etablissement: str, nom: str, niveau: str, description: str | None) -> int:
    """Ajoute la formation au catalogue et renvoie son id."""
    with engine.begin() as connection:
        return connection.execute(
            text(
                "INSERT INTO programmes (etablissement, nom, niveau, description) "
                "VALUES (:etab, :nom, :niveau, :description) RETURNING id"
            ),
            {"etab": etablissement, "nom": nom.strip(), "niveau": niveau, "description": description},
        ).scalar_one()


def fiche_filename(nom: str, etablissement: str = "IIT") -> str:
    safe = "".join(c if c.isalnum() else "_" for c in nom).strip("_")
    return f"fiche_{etablissement.lower()}_{safe}.txt"[:255]


def resolve_data_file(value: str) -> Path:
    """Chemin donné tel quel, ou nom de fichier cherché dans scraping/data."""
    path = Path(value)
    if not path.is_absolute() and not path.exists():
        path = DATA_DIR / value
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="Affiche sans rien écrire.")
    parser.add_argument("--force", action="store_true", help="Réimporte même si la fiche existe.")
    parser.add_argument("--uploader-email", default="admin@smartcampus.tn")
    parser.add_argument("--fichier", default=str(DATA_FILE),
                        help="Fichier JSON des formations (défaut : formations_iit_details.json).")
    parser.add_argument("--creer-programmes", action="store_true",
                        help="Ajoute au catalogue les formations absentes.")
    args = parser.parse_args()

    formations = json.loads(resolve_data_file(args.fichier).read_text(encoding="utf-8"))

    db = SessionLocal()
    try:
        uploader = db.scalar(select(User).where(User.email == args.uploader_email))
        uploader_id = uploader.id if uploader else None

        summary = {"importées": 0, "ignorées": 0, "échecs": 0}

        for formation in formations:
            nom = formation["nom"]
            etab = (formation.get("etablissement") or "IIT").strip().upper()
            fiche = build_fiche(formation)

            if fiche is None:
                print(f"[ignorée] {nom} : aucune information scrapée.")
                summary["ignorées"] += 1
                continue

            programme_id = find_programme_id(etab, nom)
            if programme_id is None and args.creer_programmes:
                niveau = formation.get("niveau") or "Licence"
                if args.dry_run:
                    print(f"[dry-run] {nom} : programme {etab} « {niveau} » à créer, {len(fiche)} caractères.")
                    continue
                programme_id = create_programme(etab, nom, niveau, formation.get("description") or None)
                print(f"[catalogue] {nom} : programme {etab} créé (id={programme_id}).")
            if programme_id is None:
                print(f"[ignorée] {nom} : programme introuvable dans le catalogue.")
                summary["ignorées"] += 1
                continue

            filename = fiche_filename(nom, etab)
            existing = db.scalar(
                select(Document).where(
                    Document.programme_id == programme_id,
                    Document.original_filename == filename,
                )
            )
            if existing is not None and not args.force:
                print(f"[déjà là] {nom} -> document {existing.id} ({existing.status}).")
                summary["ignorées"] += 1
                continue

            if args.dry_run:
                print(f"[dry-run] {nom} -> programme {programme_id}, {len(fiche)} caractères.")
                continue

            upload = UploadFile(filename=filename, file=io.BytesIO(fiche.encode("utf-8")))
            file_path, file_size = save_document(upload)

            try:
                if existing is not None:
                    old_path = existing.file_path
                    existing.filename = Path(file_path).name
                    existing.file_path = file_path
                    existing.file_size = file_size
                    existing.current_version += 1
                    existing.status = "uploaded"
                    existing.indexing_error = None
                    document = existing
                else:
                    old_path = None
                    document = DocumentService.create_document(
                        db,
                        filename=Path(file_path).name,
                        original_filename=filename,
                        file_path=file_path,
                        content_type="text/plain",
                        file_size=file_size,
                        etablissement=etab,
                        programme_id=programme_id,
                        uploaded_by=uploader_id,
                    )
                db.commit()
            except Exception:
                db.rollback()
                delete_document(file_path)
                raise

            if old_path:
                delete_document(old_path)

            try:
                count = DocumentPipeline.process_document(db, document)
                print(f"[indexée] {nom} -> document {document.id} v{document.current_version}, {count} chunks.")
                summary["importées"] += 1
            except DocumentPipelineError as exc:
                print(f"[échec]  {nom} -> document {document.id} : {exc}")
                summary["échecs"] += 1

        print("Résumé :", summary)
        return 1 if summary["échecs"] else 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
