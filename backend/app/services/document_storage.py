
from pathlib import Path
from uuid import uuid4
import codecs
import zipfile

from fastapi import UploadFile

from app.core.config import settings


ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt"}

STORAGE_DIR = Path(settings.documents_storage_dir)

CHUNK_SIZE = 1024 * 1024
MAX_DOCX_UNCOMPRESSED_SIZE = 100 * 1024 * 1024


class DocumentStorageError(Exception):
    """Erreur liée au stockage des documents."""


def validate_document(file: UploadFile) -> None:
    """Vérifie le nom et l'extension du fichier."""

    if not file.filename:
        raise DocumentStorageError("Le nom du fichier est obligatoire.")

    extension = Path(file.filename).suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise DocumentStorageError(
            "Format non autorisé. Formats acceptés : PDF, DOCX et TXT."
        )


def _validate_file_content(file_path: Path, extension: str) -> None:
    """Vérifie que le contenu correspond réellement au format annoncé."""

    if extension == ".pdf":
        with file_path.open("rb") as file:
            if not file.read(5).startswith(b"%PDF-"):
                raise DocumentStorageError(
                    "Le contenu du fichier n'est pas un PDF valide."
                )

    elif extension == ".docx":
        try:
            with zipfile.ZipFile(file_path, "r") as archive:
                names = set(archive.namelist())

                required_files = {
                    "[Content_Types].xml",
                    "word/document.xml",
                }

                if not required_files.issubset(names):
                    raise DocumentStorageError(
                        "Le contenu du fichier n'est pas un DOCX valide."
                    )

                total_size = sum(
                    item.file_size for item in archive.infolist()
                )

                if total_size > MAX_DOCX_UNCOMPRESSED_SIZE:
                    raise DocumentStorageError(
                        "Le contenu décompressé du DOCX est trop volumineux."
                    )

        except zipfile.BadZipFile as exc:
            raise DocumentStorageError(
                "Le fichier DOCX est une archive invalide."
            ) from exc

    elif extension == ".txt":
        decoder = codecs.getincrementaldecoder("utf-8-sig")()
        try:
            with file_path.open("rb") as file:
                while True:
                    chunk = file.read(CHUNK_SIZE)

                    if not chunk:
                        break

                    if b"\x00" in chunk:
                        raise DocumentStorageError(
                            "Le fichier TXT contient des données binaires."
                        )

                    decoder.decode(chunk)

                decoder.decode(b"", final=True)

        except UnicodeDecodeError as exc:
            raise DocumentStorageError(
                "Le fichier TXT doit être encodé en UTF-8."
            ) from exc


def save_document(file: UploadFile) -> tuple[str, int]:
    """
    Enregistre un document avec un nom unique.

    Retourne le chemin du fichier et sa taille en octets.
    """

    validate_document(file)

    STORAGE_DIR.mkdir(parents=True, exist_ok=True)

    extension = Path(file.filename).suffix.lower()
    generated_filename = f"{uuid4().hex}{extension}"
    destination = STORAGE_DIR / generated_filename

    max_size = settings.documents_max_file_size_mb * 1024 * 1024
    total_size = 0

    try:
        file.file.seek(0)

        with destination.open("xb") as output:
            while True:
                chunk = file.file.read(CHUNK_SIZE)

                if not chunk:
                    break

                total_size += len(chunk)

                if total_size > max_size:
                    raise DocumentStorageError(
                        f"Le fichier dépasse la taille maximale de "
                        f"{settings.documents_max_file_size_mb} MB."
                    )

                output.write(chunk)

        if total_size == 0:
            raise DocumentStorageError("Le fichier est vide.")

        _validate_file_content(destination, extension)

        return str(destination.resolve()), total_size

    except Exception:
        destination.unlink(missing_ok=True)
        raise


def delete_document(file_path: str) -> bool:
    """Supprime uniquement un fichier situé dans le dossier autorisé."""

    storage_root = STORAGE_DIR.resolve()
    target = Path(file_path).resolve()

    if target.parent != storage_root:
        raise DocumentStorageError("Chemin de fichier non autorisé.")

    if not target.exists():
        return False

    if not target.is_file():
        raise DocumentStorageError(
            "La cible à supprimer n'est pas un fichier."
        )

    target.unlink()
    return True
