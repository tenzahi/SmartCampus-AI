import logging
import math
import os
import shutil
import threading
from dataclasses import dataclass, replace
from io import BytesIO
from pathlib import Path
from typing import Literal
from zipfile import BadZipFile

import pymupdf
import pytesseract
from docx import Document
from docx.opc.exceptions import PackageNotFoundError
from docx.table import Table
from docx.text.paragraph import Paragraph
from lxml.etree import XMLSyntaxError

from app.core.config import settings


DocumentFormat = Literal["pdf", "docx"]
TextSource = Literal["pdf_page", "pdf_ocr", "docx_paragraph", "docx_table_row"]
PDFPageType = Literal["text", "blank", "image", "mixed"]
OCRPageStatus = Literal[
    "recognized",
    "no_text",
    "duplicate",
    "unavailable",
    "language_unavailable",
    "too_large",
    "failed",
    "timeout",
]
ImageBounds = tuple[float, float, float, float]

PDF_MIME_TYPE = "application/pdf"
DOCX_MIME_TYPE = (
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
)
IMAGE_DOMINANCE_THRESHOLD = 0.5
MIN_OCR_IMAGE_AREA_RATIO = 0.015
MIN_OCR_IMAGE_WIDTH_POINTS = 40
MIN_OCR_IMAGE_HEIGHT_POINTS = 22
MAX_OCR_DPI = 300
_OCR_LABEL_FILLER_WORDS = {"à", "de", "des", "du", "of", "the"}
_OCR_GENERIC_LABELS = {"university", "universite", "institution"}
_TESSERACT_LOCK = threading.Lock()
_LOGGER = logging.getLogger(__name__)


class UnsupportedDocumentFormatError(ValueError):
    pass


class DocumentTextExtractionError(ValueError):
    pass


@dataclass(frozen=True)
class ExtractedTextBlock:
    text: str
    source: TextSource
    page_number: int | None = None
    paragraph_index: int | None = None
    table_index: int | None = None
    row_index: int | None = None
    image_bbox: ImageBounds | None = None


@dataclass(frozen=True)
class PDFPageInfo:
    page_number: int
    page_type: PDFPageType
    image_coverage_ratio: float
    image_dominant: bool
    ocr_candidate: bool


@dataclass(frozen=True)
class OCRPageResult:
    page_number: int
    status: OCRPageStatus
    message: str | None = None
    image_bbox: ImageBounds | None = None


@dataclass(frozen=True)
class _OCRConfiguration:
    dpi: int
    max_pixels: int
    timeout: int
    languages: str
    command: str
    status: OCRPageStatus | None = None
    message: str | None = None


@dataclass(frozen=True)
class ExtractedDocumentText:
    file_format: DocumentFormat
    text: str
    blocks: tuple[ExtractedTextBlock, ...]
    pages_without_text: tuple[int, ...] = ()
    pdf_pages: tuple[PDFPageInfo, ...] = ()
    ocr_pages: tuple[OCRPageResult, ...] = ()

    @property
    def ocr_candidate_pages(self) -> tuple[int, ...]:
        return tuple(
            page.page_number for page in self.pdf_pages if page.ocr_candidate
        )


class EquivalenceExtractionService:
    @staticmethod
    def extract_document(
        content: bytes,
        mime_type: str,
    ) -> ExtractedDocumentText:
        if mime_type == PDF_MIME_TYPE:
            return EquivalenceExtractionService.extract_pdf(content)
        if mime_type == DOCX_MIME_TYPE:
            return EquivalenceExtractionService.extract_docx(content)
        raise UnsupportedDocumentFormatError(
            "Seuls les documents PDF et DOCX peuvent être extraits."
        )

    @staticmethod
    def extract_pdf(content: bytes) -> ExtractedDocumentText:
        if not content:
            raise DocumentTextExtractionError("Le document PDF est vide.")

        blocks: list[ExtractedTextBlock] = []
        pdf_pages: list[PDFPageInfo] = []
        ocr_pages: list[OCRPageResult] = []
        ocr_configuration: _OCRConfiguration | None = None
        try:
            with pymupdf.open(stream=content, filetype="pdf") as document:
                if document.page_count == 0:
                    raise DocumentTextExtractionError(
                        "Le document PDF ne contient aucune page."
                    )

                for page_number, page in enumerate(document, start=1):
                    page_text = page.get_text("text", sort=True).strip()
                    has_text = _has_exploitable_text(page_text)
                    image_infos = page.get_image_info(xrefs=True)
                    has_images, image_coverage_ratio = _get_image_metrics(
                        page,
                        image_infos,
                    )
                    ocr_regions = _get_ocr_image_regions(page, image_infos)
                    image_dominant = (
                        image_coverage_ratio >= IMAGE_DOMINANCE_THRESHOLD
                    )

                    if has_text and has_images:
                        page_type: PDFPageType = "mixed"
                    elif has_text:
                        page_type = "text"
                    elif has_images:
                        page_type = "image"
                    else:
                        page_type = "blank"

                    pdf_pages.append(
                        PDFPageInfo(
                            page_number=page_number,
                            page_type=page_type,
                            image_coverage_ratio=image_coverage_ratio,
                            image_dominant=image_dominant,
                            ocr_candidate=bool(ocr_regions),
                        )
                    )
                    if has_text:
                        blocks.append(
                            ExtractedTextBlock(
                                text=page_text,
                                source="pdf_page",
                                page_number=page_number,
                            )
                        )
                    if ocr_regions:
                        if ocr_configuration is None:
                            ocr_configuration = _prepare_ocr_configuration()
                        for image_bbox in ocr_regions:
                            ocr_result, ocr_text = _extract_pdf_image_ocr(
                                page,
                                page_number,
                                image_bbox,
                                ocr_configuration,
                            )
                            if ocr_text:
                                ocr_text = _remove_duplicate_ocr_text(
                                    ocr_text,
                                    page_text,
                                )
                                if ocr_text:
                                    blocks.append(
                                        ExtractedTextBlock(
                                            text=ocr_text,
                                            source="pdf_ocr",
                                            page_number=page_number,
                                            image_bbox=image_bbox,
                                        )
                                    )
                                else:
                                    ocr_result = replace(
                                        ocr_result,
                                        status="duplicate",
                                        message=(
                                            "Le texte OCR était redondant ou "
                                            "limité à un libellé générique."
                                        ),
                                    )
                            ocr_pages.append(ocr_result)
        except DocumentTextExtractionError:
            raise
        except (pymupdf.FileDataError, RuntimeError, ValueError) as exc:
            raise DocumentTextExtractionError(
                "Le document PDF est invalide ou illisible."
            ) from exc

        return ExtractedDocumentText(
            file_format="pdf",
            text="\n".join(block.text for block in blocks),
            blocks=tuple(blocks),
            pages_without_text=tuple(
                page.page_number
                for page in pdf_pages
                if page.page_type in {"blank", "image"}
            ),
            pdf_pages=tuple(pdf_pages),
            ocr_pages=tuple(ocr_pages),
        )

    @staticmethod
    def extract_docx(content: bytes) -> ExtractedDocumentText:
        if not content:
            raise DocumentTextExtractionError("Le document DOCX est vide.")

        blocks: list[ExtractedTextBlock] = []
        paragraph_index = 0
        table_index = 0
        try:
            document = Document(BytesIO(content))
            for item in document.iter_inner_content():
                if isinstance(item, Paragraph):
                    paragraph_index += 1
                    paragraph_text = item.text.strip()
                    if _has_exploitable_text(paragraph_text):
                        blocks.append(
                            ExtractedTextBlock(
                                text=paragraph_text,
                                source="docx_paragraph",
                                paragraph_index=paragraph_index,
                            )
                        )
                elif isinstance(item, Table):
                    table_index += 1
                    for row_index, row in enumerate(item.rows, start=1):
                        row_text = "\t".join(
                            cell.text.strip() for cell in row.cells
                        ).strip()
                        if _has_exploitable_text(row_text):
                            blocks.append(
                                ExtractedTextBlock(
                                    text=row_text,
                                    source="docx_table_row",
                                    table_index=table_index,
                                    row_index=row_index,
                                )
                            )
        except (
            BadZipFile,
            KeyError,
            PackageNotFoundError,
            XMLSyntaxError,
            ValueError,
        ) as exc:
            raise DocumentTextExtractionError(
                "Le document DOCX est invalide ou illisible."
            ) from exc

        return ExtractedDocumentText(
            file_format="docx",
            text="\n".join(block.text for block in blocks),
            blocks=tuple(blocks),
        )


def _has_exploitable_text(text: str) -> bool:
    return any(character.isalnum() for character in text)


def _clip_image_bbox(
    page: pymupdf.Page,
    image_bbox: tuple[float, float, float, float],
) -> ImageBounds | None:
    page_rectangle = page.rect
    x0 = max(image_bbox[0], page_rectangle.x0)
    y0 = max(image_bbox[1], page_rectangle.y0)
    x1 = min(image_bbox[2], page_rectangle.x1)
    y1 = min(image_bbox[3], page_rectangle.y1)
    if x1 <= x0 or y1 <= y0:
        return None
    return x0, y0, x1, y1


def _get_image_metrics(
    page: pymupdf.Page,
    image_infos: list[dict],
) -> tuple[bool, float]:
    page_rectangle = page.rect
    page_area = page_rectangle.width * page_rectangle.height
    if page_area <= 0:
        return False, 0.0

    rectangles = {
        rectangle
        for image_info in image_infos
        if (
            rectangle := _clip_image_bbox(
                page,
                tuple(image_info["bbox"]),
            )
        )
        is not None
    }

    if not rectangles:
        return False, 0.0

    x_coordinates = sorted(
        coordinate
        for rectangle in rectangles
        for coordinate in (rectangle[0], rectangle[2])
    )
    covered_area = 0.0
    for left, right in zip(x_coordinates, x_coordinates[1:]):
        if right <= left:
            continue
        y_intervals = sorted(
            (rectangle[1], rectangle[3])
            for rectangle in rectangles
            if rectangle[0] < right and rectangle[2] > left
        )
        covered_height = 0.0
        if y_intervals:
            interval_start, interval_end = y_intervals[0]
            for start, end in y_intervals[1:]:
                if start > interval_end:
                    covered_height += interval_end - interval_start
                    interval_start, interval_end = start, end
                else:
                    interval_end = max(interval_end, end)
            covered_height += interval_end - interval_start
        covered_area += (right - left) * covered_height

    return True, min(covered_area / page_area, 1.0)


def _get_ocr_image_regions(
    page: pymupdf.Page,
    image_infos: list[dict],
) -> tuple[ImageBounds, ...]:
    page_area = page.rect.width * page.rect.height
    if page_area <= 0:
        return ()

    image_regions: list[ImageBounds] = []
    seen_bboxes: set[tuple[float, float, float, float]] = set()
    seen_digests: set[bytes | str] = set()
    for image_info in image_infos:
        image_bbox = _clip_image_bbox(page, tuple(image_info["bbox"]))
        if image_bbox is None:
            continue

        bbox_key = tuple(round(coordinate, 2) for coordinate in image_bbox)
        if bbox_key in seen_bboxes:
            continue

        width = image_bbox[2] - image_bbox[0]
        height = image_bbox[3] - image_bbox[1]
        if (
            width * height / page_area < MIN_OCR_IMAGE_AREA_RATIO
            or width < MIN_OCR_IMAGE_WIDTH_POINTS
            or height < MIN_OCR_IMAGE_HEIGHT_POINTS
        ):
            continue

        digest = image_info.get("digest")
        digest_key = (
            digest
            if isinstance(digest, (bytes, str))
            else None
        )
        if digest_key is not None and digest_key in seen_digests:
            continue

        seen_bboxes.add(bbox_key)
        if digest_key is not None:
            seen_digests.add(digest_key)
        image_regions.append(image_bbox)

    return tuple(_merge_overlapping_regions(image_regions))


def _merge_overlapping_regions(
    regions: list[ImageBounds],
) -> list[ImageBounds]:
    merged_regions: list[ImageBounds] = []
    for region in regions:
        merged = region
        index = 0
        while index < len(merged_regions):
            existing = merged_regions[index]
            overlaps = (
                merged[0] < existing[2]
                and merged[2] > existing[0]
                and merged[1] < existing[3]
                and merged[3] > existing[1]
            )
            if overlaps:
                merged = (
                    min(merged[0], existing[0]),
                    min(merged[1], existing[1]),
                    max(merged[2], existing[2]),
                    max(merged[3], existing[3]),
                )
                merged_regions.pop(index)
                index = 0
            else:
                index += 1
        merged_regions.append(merged)

    return sorted(merged_regions, key=lambda bounds: (bounds[1], bounds[0]))


def _resolve_tesseract_command(configured_command: str) -> str:
    command_path = Path(configured_command).expanduser()
    if command_path.is_file():
        return str(command_path)

    resolved_command = shutil.which(configured_command)
    if resolved_command:
        return resolved_command

    if os.name == "nt":
        windows_install = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
        if windows_install.is_file():
            return str(windows_install)

    return configured_command


def _prepare_ocr_configuration() -> _OCRConfiguration:
    dpi = settings.equivalence_ocr_dpi
    max_pixels = settings.equivalence_ocr_max_pixels
    timeout = settings.equivalence_ocr_timeout_seconds
    languages = settings.equivalence_ocr_languages.strip()
    command = _resolve_tesseract_command(
        settings.equivalence_ocr_tesseract_cmd
    )
    configuration = _OCRConfiguration(
        dpi=dpi,
        max_pixels=max_pixels,
        timeout=timeout,
        languages=languages,
        command=command,
    )

    if (
        not 1 <= dpi <= MAX_OCR_DPI
        or max_pixels <= 0
        or timeout <= 0
        or not languages
    ):
        return replace(
            configuration,
            status="failed",
            message="La configuration du traitement OCR est invalide.",
        )

    try:
        with _TESSERACT_LOCK:
            pytesseract.pytesseract.tesseract_cmd = command
            available_languages = set(
                pytesseract.get_languages(cached=False)
            )
    except pytesseract.TesseractNotFoundError:
        _LOGGER.warning("Tesseract is unavailable for PDF extraction")
        return replace(
            configuration,
            status="unavailable",
            message="Le moteur OCR Tesseract est indisponible.",
        )
    except (OSError, pytesseract.TesseractError):
        _LOGGER.warning("Tesseract OCR preflight failed")
        return replace(
            configuration,
            status="failed",
            message="Le moteur OCR n'a pas pu être initialisé.",
        )

    missing_languages = set(languages.split("+")) - available_languages
    if missing_languages:
        missing = ", ".join(sorted(missing_languages))
        return replace(
            configuration,
            status="language_unavailable",
            message=f"Langue(s) OCR indisponible(s) : {missing}.",
        )
    return configuration


def _extract_pdf_image_ocr(
    page: pymupdf.Page,
    page_number: int,
    image_bbox: ImageBounds,
    configuration: _OCRConfiguration,
) -> tuple[OCRPageResult, str]:
    if configuration.status:
        return (
            OCRPageResult(
                page_number,
                configuration.status,
                configuration.message,
                image_bbox,
            ),
            "",
        )

    try:
        clip = pymupdf.Rect(image_bbox)
        scale = configuration.dpi / 72
        predicted_width = math.ceil(clip.width * scale)
        predicted_height = math.ceil(clip.height * scale)
        if predicted_width <= 0 or predicted_height <= 0:
            raise ValueError("Invalid image dimensions")
        if predicted_width * predicted_height > configuration.max_pixels:
            return (
                OCRPageResult(
                    page_number,
                    "too_large",
                    "La zone dépasse la limite de taille configurée pour l'OCR.",
                    image_bbox,
                ),
                "",
            )

        pixmap = page.get_pixmap(
            matrix=pymupdf.Matrix(scale, scale),
            clip=clip,
            colorspace=pymupdf.csRGB,
            alpha=False,
        )
        if pixmap.width * pixmap.height > configuration.max_pixels:
            return (
                OCRPageResult(
                    page_number,
                    "too_large",
                    "La zone dépasse la limite de taille configurée pour l'OCR.",
                    image_bbox,
                ),
                "",
            )
        image = pixmap.pil_image()
    except (ImportError, MemoryError, OverflowError, RuntimeError, ValueError):
        _LOGGER.warning(
            "OCR image preparation failed for PDF page %s",
            page_number,
        )
        return (
            OCRPageResult(
                page_number,
                "failed",
                "La page n'a pas pu être préparée pour la reconnaissance OCR.",
                image_bbox,
            ),
            "",
        )

    try:
        with _TESSERACT_LOCK:
            pytesseract.pytesseract.tesseract_cmd = configuration.command
            recognized_text = pytesseract.image_to_string(
                image,
                lang=configuration.languages,
                timeout=configuration.timeout,
            ).strip()
    except pytesseract.TesseractNotFoundError:
        _LOGGER.warning("Tesseract is unavailable for PDF page %s", page_number)
        return (
            OCRPageResult(
                page_number,
                "unavailable",
                "Le moteur OCR Tesseract est indisponible.",
                image_bbox,
            ),
            "",
        )
    except pytesseract.TesseractError:
        _LOGGER.warning("Tesseract failed for PDF page %s", page_number)
        return (
            OCRPageResult(
                page_number,
                "failed",
                "La reconnaissance OCR de cette page a échoué.",
                image_bbox,
            ),
            "",
        )
    except RuntimeError:
        _LOGGER.warning("Tesseract timed out for PDF page %s", page_number)
        return (
            OCRPageResult(
                page_number,
                "timeout",
                "La reconnaissance OCR de cette page a dépassé le délai autorisé.",
                image_bbox,
            ),
            "",
        )
    except OSError:
        _LOGGER.warning(
            "Tesseract could not access OCR resources for page %s",
            page_number,
        )
        return (
            OCRPageResult(
                page_number,
                "failed",
                "Les ressources nécessaires à la reconnaissance OCR sont indisponibles.",
                image_bbox,
            ),
            "",
        )

    if not _has_exploitable_text(recognized_text):
        return (
            OCRPageResult(
                page_number,
                "no_text",
                "Aucun texte exploitable n'a été reconnu sur cette page.",
                image_bbox,
            ),
            "",
        )

    return OCRPageResult(page_number, "recognized", image_bbox=image_bbox), recognized_text


def _normalize_text_for_deduplication(text: str) -> str:
    return " ".join(
        "".join(
            character.casefold() if character.isalnum() else " "
            for character in text
        ).split()
    )


def _is_low_value_ocr_label(line: str) -> bool:
    tokens = [
        token.strip(".,:;()[]{}<>\"'")
        for token in line.casefold().split()
    ]
    tokens = [token for token in tokens if token]
    value_tokens = [
        token for token in tokens if token not in _OCR_LABEL_FILLER_WORDS
    ]
    return bool(tokens) and (
        not value_tokens
        or all(token in _OCR_GENERIC_LABELS for token in value_tokens)
    )


def _remove_duplicate_ocr_text(
    ocr_text: str,
    native_text: str,
) -> str:
    normalized_native_lines = {
        _normalize_text_for_deduplication(line)
        for line in native_text.splitlines()
    }
    retained_lines: list[str] = []
    for line in ocr_text.splitlines():
        line = line.strip()
        normalized_line = _normalize_text_for_deduplication(line)
        if not normalized_line:
            continue
        is_duplicate = any(
            normalized_line == native_line
            or f" {normalized_line} " in f" {native_line} "
            for native_line in normalized_native_lines
            if native_line
        )
        if is_duplicate or _is_low_value_ocr_label(line):
            continue
        retained_lines.append(line)
    return "\n".join(retained_lines)
