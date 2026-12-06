
from pathlib import Path

from docx import Document as DocxDocument
from pypdf import PdfReader


class DocumentExtractionError(Exception):
    """Erreur lors de l'extraction du contenu d'un document."""


def extract_pdf(file_path: str) -> list[dict]:
    """Extrait le texte d'un PDF en conservant les numéros de page."""
    try:
        reader = PdfReader(file_path)
        pages = []

        for page_number, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""

            if text.strip():
                pages.append({
                    "page": page_number,
                    "text": text.strip(),
                })

        return pages

    except Exception as exc:
        raise DocumentExtractionError(
            f"Impossible d'extraire le PDF : {exc}"
        ) from exc


def extract_docx(file_path: str) -> list[dict]:
    """Extrait le texte d'un fichier DOCX."""
    try:
        document = DocxDocument(file_path)

        paragraphs = [
            paragraph.text.strip()
            for paragraph in document.paragraphs
            if paragraph.text.strip()
        ]

        text = "\n".join(paragraphs)

        if not text:
            return []

        return [{"page": None, "text": text}]

    except Exception as exc:
        raise DocumentExtractionError(
            f"Impossible d'extraire le DOCX : {exc}"
        ) from exc


def extract_txt(file_path: str) -> list[dict]:
    """Extrait le texte d'un fichier TXT."""
    try:
        path = Path(file_path)

        text = path.read_text(encoding="utf-8").strip()

        if not text:
            return []

        return [{"page": None, "text": text}]

    except Exception as exc:
        raise DocumentExtractionError(
            f"Impossible d'extraire le TXT : {exc}"
        ) from exc


def extract_document(file_path: str) -> list[dict]:
    """Choisit automatiquement la méthode selon l'extension."""
    extension = Path(file_path).suffix.lower()

    extractors = {
        ".pdf": extract_pdf,
        ".docx": extract_docx,
        ".txt": extract_txt,
    }

    extractor = extractors.get(extension)

    if extractor is None:
        raise DocumentExtractionError(
            f"Format non pris en charge : {extension}"
        )

    return extractor(file_path)
