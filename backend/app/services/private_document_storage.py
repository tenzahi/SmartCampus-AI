import hashlib
import logging
import os
import re
import tempfile
import unicodedata
import xml.etree.ElementTree as ElementTree
import zipfile
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO
from uuid import uuid4

from app.core.config import settings
from app.core.exceptions import SmartCampusException


logger = logging.getLogger(__name__)

CHUNK_SIZE = 64 * 1024
MAX_STORAGE_KEY_ATTEMPTS = 5
MAX_DOCX_ENTRIES = 1000
MAX_DOCX_UNCOMPRESSED_BYTES = 50 * 1024 * 1024
MAX_DOCX_XML_BYTES = 1024 * 1024
DOCX_MAIN_CONTENT_TYPE = (
    "application/vnd.openxmlformats-officedocument."
    "wordprocessingml.document.main+xml"
)
DOCX_CONTENT_TYPES_NAMESPACE = (
    "http://schemas.openxmlformats.org/package/2006/content-types"
)
DOCX_WORD_NAMESPACE = (
    "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
)


@dataclass(frozen=True)
class StoredDocument:
    storage_key: str
    original_filename: str
    size_bytes: int
    mime_type: str
    sha256: str


class PrivateDocumentStorage:
    @staticmethod
    def store(source: BinaryIO, original_filename: str | None) -> StoredDocument:
        filename = PrivateDocumentStorage._sanitize_filename(original_filename)
        extension = Path(filename).suffix.lower()
        if extension not in {".pdf", ".docx"}:
            raise SmartCampusException(
                "Seuls les fichiers PDF et DOCX sont acceptés.",
                status_code=415,
            )

        max_bytes = settings.equivalence_upload_max_bytes
        if max_bytes <= 0:
            raise SmartCampusException(
                "La limite de taille des documents est mal configurée.",
                status_code=500,
            )

        storage_dir = Path(settings.equivalence_storage_dir)
        temporary_path: Path | None = None
        final_path: Path | None = None
        stored = False

        try:
            storage_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
            if not PrivateDocumentStorage._is_windows():
                os.chmod(storage_dir, 0o700)
            digest = hashlib.sha256()
            size_bytes = 0
            prefix = bytearray()
            tail = bytearray()
            file_descriptor, temporary_name = tempfile.mkstemp(
                prefix=".equivalence-upload-",
                suffix=".tmp",
                dir=storage_dir,
            )
            temporary_path = Path(temporary_name)

            with os.fdopen(file_descriptor, "wb") as destination:
                if not PrivateDocumentStorage._is_windows():
                    os.chmod(temporary_path, 0o600)
                while True:
                    chunk = source.read(CHUNK_SIZE)
                    if not chunk:
                        break
                    size_bytes += len(chunk)
                    if size_bytes > max_bytes:
                        raise SmartCampusException(
                            "Le fichier dépasse la limite de taille autorisée "
                            f"({max_bytes} octets).",
                            status_code=413,
                        )
                    if len(prefix) < 8:
                        prefix.extend(chunk[: 8 - len(prefix)])
                    tail.extend(chunk)
                    if len(tail) > 1024:
                        del tail[:-1024]
                    PrivateDocumentStorage._write_chunk(destination, chunk)
                    digest.update(chunk)

            if size_bytes == 0:
                raise SmartCampusException(
                    "Le fichier ne peut pas être vide.",
                    status_code=400,
                )

            mime_type = PrivateDocumentStorage._validate_content(
                temporary_path,
                extension,
                bytes(prefix),
                bytes(tail),
            )
            storage_key, final_path = (
                PrivateDocumentStorage._publish_temporary_file(
                    temporary_path,
                    storage_dir,
                )
            )
            stored = True
            return StoredDocument(
                storage_key=storage_key,
                original_filename=filename,
                size_bytes=size_bytes,
                mime_type=mime_type,
                sha256=digest.hexdigest(),
            )
        except SmartCampusException:
            raise
        except OSError as exc:
            logger.exception("Erreur lors de l'écriture d'un document privé.")
            raise SmartCampusException(
                "Impossible de stocker le document.",
                status_code=500,
            ) from exc
        finally:
            if not stored:
                PrivateDocumentStorage._remove_paths(
                    temporary_path,
                    final_path,
                )

    @staticmethod
    def read(storage_key: str) -> bytes:
        if not isinstance(storage_key, str) or not re.fullmatch(
            r"[0-9a-f]{32}",
            storage_key,
        ):
            raise SmartCampusException(
                "Clé de stockage invalide.",
                status_code=400,
            )

        storage_dir = Path(settings.equivalence_storage_dir).resolve()
        file_path = storage_dir / storage_key
        try:
            if file_path.is_symlink():
                raise SmartCampusException(
                    "Clé de stockage invalide.",
                    status_code=400,
                )
            resolved_path = file_path.resolve(strict=True)
        except FileNotFoundError as exc:
            raise SmartCampusException(
                "Document stocké introuvable.",
                status_code=404,
            ) from exc
        except RuntimeError as exc:
            raise SmartCampusException(
                "Clé de stockage invalide.",
                status_code=400,
            ) from exc
        except OSError as exc:
            logger.exception("Erreur lors de la lecture d'un document privé.")
            raise SmartCampusException(
                "Impossible de lire le document stocké.",
                status_code=500,
            ) from exc

        if resolved_path.parent != storage_dir:
            raise SmartCampusException(
                "Clé de stockage invalide.",
                status_code=400,
            )

        try:
            return resolved_path.read_bytes()
        except FileNotFoundError as exc:
            raise SmartCampusException(
                "Document stocké introuvable.",
                status_code=404,
            ) from exc
        except OSError as exc:
            logger.exception("Erreur lors de la lecture d'un document privé.")
            raise SmartCampusException(
                "Impossible de lire le document stocké.",
                status_code=500,
            ) from exc

    @staticmethod
    def remove(storage_key: str) -> None:
        if not re.fullmatch(r"[0-9a-f]{32}", storage_key):
            raise SmartCampusException(
                "Clé de stockage invalide.",
                status_code=500,
            )
        storage_dir = Path(settings.equivalence_storage_dir).resolve()
        file_path = storage_dir / storage_key
        if file_path.parent != storage_dir:
            raise SmartCampusException(
                "Clé de stockage invalide.",
                status_code=500,
            )
        try:
            file_path.unlink()
        except FileNotFoundError:
            return
        except OSError as exc:
            logger.exception("Erreur lors du nettoyage d'un document privé.")
            raise SmartCampusException(
                "Impossible de nettoyer le document stocké.",
                status_code=500,
            ) from exc

    @staticmethod
    def _sanitize_filename(original_filename: str | None) -> str:
        filename = unicodedata.normalize("NFC", original_filename or "")
        filename = filename.replace("\\", "/").rsplit("/", 1)[-1]
        filename = "".join(
            character
            for character in filename
            if character.isprintable() and character not in "/\\"
        ).strip()
        if not filename or len(filename) > 255:
            raise SmartCampusException(
                "Le nom du fichier est invalide.",
                status_code=400,
            )
        return filename

    @staticmethod
    def _is_windows() -> bool:
        return os.name == "nt"

    @staticmethod
    def _publish_temporary_file(
        temporary_path: Path,
        storage_dir: Path,
    ) -> tuple[str, Path]:
        """Publie atomiquement le fichier temporaire sans écrasement existant."""
        for _ in range(MAX_STORAGE_KEY_ATTEMPTS):
            storage_key = uuid4().hex
            candidate_path = storage_dir / storage_key
            try:
                if PrivateDocumentStorage._is_windows():
                    # Sous Windows, os.rename (MoveFileExW sans REPLACE_EXISTING)
                    # déplace atomiquement dans le même répertoire et lève
                    # FileExistsError en cas de collision, contrairement à
                    # os.replace ou à os.link qui échoue en WinError 5.
                    os.rename(temporary_path, candidate_path)
                else:
                    # Sous POSIX, os.link échoue atomiquement sur FileExistsError
                    # alors que os.rename/os.replace écraserait la cible.
                    os.link(temporary_path, candidate_path)
                    try:
                        temporary_path.unlink()
                    except OSError:
                        PrivateDocumentStorage._remove_paths(candidate_path)
                        raise
                return storage_key, candidate_path
            except FileExistsError:
                continue

        raise SmartCampusException(
            "Impossible de générer une clé de stockage unique.",
            status_code=500,
        )

    @staticmethod
    def _write_chunk(destination, chunk: bytes) -> None:
        destination.write(chunk)

    @staticmethod
    def _validate_content(
        file_path: Path,
        extension: str,
        prefix: bytes,
        tail: bytes,
    ) -> str:
        if extension == ".pdf":
            header_matches = re.match(rb"%PDF-(?:1\.[0-7]|2\.0)", prefix)
            trailer_matches = re.search(
                rb"%%EOF[\x00\t\n\f\r ]*$",
                tail,
            )
            if not header_matches or not trailer_matches:
                raise SmartCampusException(
                    "Le contenu du fichier PDF est invalide.",
                    status_code=415,
                )
            return "application/pdf"

        PrivateDocumentStorage._validate_docx(file_path)
        return (
            "application/vnd.openxmlformats-officedocument."
            "wordprocessingml.document"
        )

    @staticmethod
    def _validate_docx(file_path: Path) -> None:
        try:
            with zipfile.ZipFile(file_path) as archive:
                entries = archive.infolist()
                if len(entries) > MAX_DOCX_ENTRIES:
                    raise SmartCampusException(
                        "Le document DOCX dépasse les limites autorisées.",
                        status_code=413,
                    )

                entry_names = [entry.filename for entry in entries]
                if len(set(entry_names)) != len(entry_names):
                    raise SmartCampusException(
                        "Le document DOCX contient des entrées en double.",
                        status_code=415,
                    )
                if (
                    "[Content_Types].xml" not in entry_names
                    or "word/document.xml" not in entry_names
                    or any(
                        name.startswith(("/", "\\"))
                        or "\\" in name
                        or ".." in name.split("/")
                        for name in entry_names
                    )
                    or any(entry.flag_bits & 0x1 for entry in entries)
                    or any("vbaproject.bin" in name.lower() for name in entry_names)
                ):
                    raise SmartCampusException(
                        "La structure du fichier DOCX est invalide.",
                        status_code=415,
                    )

                advertised_size = sum(entry.file_size for entry in entries)
                if advertised_size > MAX_DOCX_UNCOMPRESSED_BYTES:
                    raise SmartCampusException(
                        "Le document DOCX dépasse les limites autorisées.",
                        status_code=413,
                    )

                xml_parts: dict[str, bytearray] = {
                    "[Content_Types].xml": bytearray(),
                    "word/document.xml": bytearray(),
                }
                actual_size = 0
                for entry in entries:
                    if entry.file_size < 0:
                        raise SmartCampusException(
                            "La structure du fichier DOCX est invalide.",
                            status_code=415,
                        )
                    with archive.open(entry) as part:
                        while True:
                            chunk = part.read(CHUNK_SIZE)
                            if not chunk:
                                break
                            actual_size += len(chunk)
                            if actual_size > MAX_DOCX_UNCOMPRESSED_BYTES:
                                raise SmartCampusException(
                                    "Le document DOCX dépasse les limites autorisées.",
                                    status_code=413,
                                )
                            captured = xml_parts.get(entry.filename)
                            if captured is not None:
                                if len(captured) + len(chunk) > MAX_DOCX_XML_BYTES:
                                    raise SmartCampusException(
                                        "La structure XML du DOCX est trop volumineuse.",
                                        status_code=413,
                                    )
                                captured.extend(chunk)

                content_types = ElementTree.fromstring(
                    xml_parts["[Content_Types].xml"]
                )
                document = ElementTree.fromstring(xml_parts["word/document.xml"])
                overrides = content_types.findall(
                    f"{{{DOCX_CONTENT_TYPES_NAMESPACE}}}Override"
                )
                has_word_document_type = any(
                    item.attrib.get("PartName") == "/word/document.xml"
                    and item.attrib.get("ContentType") == DOCX_MAIN_CONTENT_TYPE
                    for item in overrides
                )
                if (
                    content_types.tag
                    != f"{{{DOCX_CONTENT_TYPES_NAMESPACE}}}Types"
                    or not has_word_document_type
                    or document.tag != f"{{{DOCX_WORD_NAMESPACE}}}document"
                ):
                    raise SmartCampusException(
                        "La structure du fichier DOCX est invalide.",
                        status_code=415,
                    )
        except SmartCampusException:
            raise
        except (
            ElementTree.ParseError,
            NotImplementedError,
            RuntimeError,
            zipfile.BadZipFile,
            zipfile.LargeZipFile,
            zlib.error,
        ) as exc:
            raise SmartCampusException(
                "La structure du fichier DOCX est invalide.",
                status_code=415,
            ) from exc

    @staticmethod
    def _remove_paths(*paths: Path | None) -> None:
        for path in paths:
            if path is None:
                continue
            try:
                path.unlink()
            except FileNotFoundError:
                continue
            except OSError as exc:
                logger.exception("Erreur lors du nettoyage d'un fichier temporaire.")
                raise SmartCampusException(
                    "Impossible de nettoyer un fichier temporaire.",
                    status_code=500,
                ) from exc
