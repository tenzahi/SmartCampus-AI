from io import BytesIO
import shutil
from pathlib import Path

import pymupdf
import pytest
from docx import Document
from PIL import Image, ImageDraw, ImageFont

import app.services.equivalence_extraction_service as extraction_service
from app.services.equivalence_extraction_service import (
    DOCX_MIME_TYPE,
    PDF_MIME_TYPE,
    DocumentTextExtractionError,
    EquivalenceExtractionService,
    UnsupportedDocumentFormatError,
)


def _make_pdf(*page_texts: str) -> bytes:
    document = pymupdf.open()
    for text in page_texts:
        page = document.new_page()
        if text:
            page.insert_text((72, 72), text)
    content = document.tobytes()
    document.close()
    return content


def _make_image_pdf() -> bytes:
    image = pymupdf.Pixmap(
        pymupdf.csRGB,
        pymupdf.IRect(0, 0, 8, 8),
        0,
    )
    image.clear_with(180)

    document = pymupdf.open()
    page = document.new_page()
    page.insert_image(page.rect, stream=image.tobytes("png"))
    content = document.tobytes()
    document.close()
    return content


def _make_mixed_pdf() -> bytes:
    scanned_page = pymupdf.Pixmap(
        pymupdf.csRGB,
        pymupdf.IRect(0, 0, 8, 8),
        0,
    )
    scanned_page.clear_with(180)

    document = pymupdf.open()
    text_page = document.new_page()
    text_page.insert_text((72, 72), "Relevé de notes")
    image_page = document.new_page()
    image_page.insert_image(image_page.rect, stream=scanned_page.tobytes("png"))
    content = document.tobytes()
    document.close()
    return content


def _make_text_and_image_page_pdf() -> bytes:
    image = pymupdf.Pixmap(
        pymupdf.csRGB,
        pymupdf.IRect(0, 0, 8, 8),
        0,
    )
    image.clear_with(180)

    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), "Texte natif conservé")
    page.insert_image(
        pymupdf.Rect(72, 120, 87, 135),
        stream=image.tobytes("png"),
    )
    content = document.tobytes()
    document.close()
    return content


def _make_text_image_bytes(text: str, width: int = 1200, height: int = 500) -> bytes:
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    font_path = Path(r"C:\Windows\Fonts\arial.ttf")
    font = (
        ImageFont.truetype(str(font_path), 72)
        if font_path.is_file()
        else ImageFont.load_default()
    )
    draw.multiline_text((60, 60), text, fill="black", font=font, spacing=24)

    image_bytes = BytesIO()
    image.save(image_bytes, format="PNG")
    return image_bytes.getvalue()


def _make_mixed_table_pdf() -> bytes:
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), "Dossier numérique 2026")
    page.insert_image(
        pymupdf.Rect(72, 180, 522, 410),
        stream=_make_text_image_bytes("ALGEBRA\n3 CREDITS"),
    )
    content = document.tobytes()
    document.close()
    return content


def _make_multiple_image_regions_pdf(repeat_first: bool = False) -> bytes:
    first_image = _make_text_image_bytes("COURSE A")
    second_image = _make_text_image_bytes("GRADE 18")

    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), "Transcript 42")
    first_region = pymupdf.Rect(60, 150, 280, 245)
    page.insert_image(first_region, stream=first_image)
    if repeat_first:
        page.insert_image(first_region, stream=first_image)
    page.insert_image(
        pymupdf.Rect(310, 150, 530, 245),
        stream=second_image,
    )
    content = document.tobytes()
    document.close()
    return content


def _make_scanned_pdf(text: str = "COURSE CREDITS 3") -> bytes:
    image = Image.new("RGB", (1200, 1600), "white")
    draw = ImageDraw.Draw(image)
    font_path = Path(r"C:\Windows\Fonts\arial.ttf")
    font = (
        ImageFont.truetype(str(font_path), 100)
        if font_path.is_file()
        else ImageFont.load_default()
    )
    draw.text((100, 500), text, fill="black", font=font)

    image_bytes = BytesIO()
    image.save(image_bytes, format="PNG")

    document = pymupdf.open()
    page = document.new_page()
    page.insert_image(page.rect, stream=image_bytes.getvalue())
    content = document.tobytes()
    document.close()
    return content


def _configure_real_tesseract(monkeypatch, languages="eng"):
    command = shutil.which("tesseract")
    if not command:
        installed_command = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
        if installed_command.is_file():
            command = str(installed_command)
    if not command:
        pytest.skip("Tesseract n'est pas installé sur cette machine.")

    monkeypatch.setattr(
        extraction_service.settings,
        "equivalence_ocr_tesseract_cmd",
        command,
    )
    monkeypatch.setattr(
        extraction_service.settings,
        "equivalence_ocr_languages",
        languages,
    )


def _configure_mock_tesseract(monkeypatch, recognized_text):
    monkeypatch.setattr(
        extraction_service.pytesseract,
        "get_languages",
        lambda **kwargs: ["fra", "eng"],
    )
    monkeypatch.setattr(
        extraction_service.pytesseract,
        "image_to_string",
        lambda *args, **kwargs: recognized_text,
    )


def _make_docx() -> bytes:
    document = Document()
    document.add_paragraph("Relevé de cours")
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Algorithmique"
    table.cell(0, 1).text = "3 crédits"
    table.cell(1, 0).text = "Bases de données"
    table.cell(1, 1).text = "42 heures"
    document.add_paragraph("Fin du document")

    content = BytesIO()
    document.save(content)
    return content.getvalue()


def _make_blank_docx() -> bytes:
    content = BytesIO()
    Document().save(content)
    return content.getvalue()


def test_extraction_pdf_page_par_page_avec_provenance():
    result = EquivalenceExtractionService.extract_document(
        _make_pdf("Relevé de notes", "", "Page trois"),
        PDF_MIME_TYPE,
    )

    assert result.file_format == "pdf"
    assert "Relevé de notes" in result.text
    assert "Page trois" in result.text
    assert [block.page_number for block in result.blocks] == [1, 3]
    assert all(block.source == "pdf_page" for block in result.blocks)
    assert result.pages_without_text == (2,)
    assert [page.page_type for page in result.pdf_pages] == [
        "text",
        "blank",
        "text",
    ]
    assert result.ocr_candidate_pages == ()


def test_pdf_sans_texte_exploitable_retourne_toutes_les_pages_vides():
    result = EquivalenceExtractionService.extract_pdf(_make_pdf("", "   "))

    assert result.file_format == "pdf"
    assert result.text == ""
    assert result.blocks == ()
    assert result.pages_without_text == (1, 2)
    assert [page.page_type for page in result.pdf_pages] == ["blank", "blank"]
    assert result.ocr_candidate_pages == ()


def test_pdf_image_sans_texte_est_identifie_comme_candidat_ocr():
    result = EquivalenceExtractionService.extract_pdf(_make_image_pdf())

    assert result.text == ""
    assert result.pages_without_text == (1,)
    assert result.ocr_candidate_pages == (1,)
    page = result.pdf_pages[0]
    assert page.page_number == 1
    assert page.page_type == "image"
    assert page.image_dominant
    assert page.image_coverage_ratio >= 0.5


def test_pdf_natif_sans_image_ne_declenche_pas_ocr(monkeypatch):
    monkeypatch.setattr(
        extraction_service.pytesseract,
        "get_languages",
        lambda **kwargs: pytest.fail("Aucune invocation Tesseract attendue."),
    )
    monkeypatch.setattr(
        extraction_service.pytesseract,
        "image_to_string",
        lambda *args, **kwargs: pytest.fail("Aucune reconnaissance attendue."),
    )

    result = EquivalenceExtractionService.extract_pdf(
        _make_pdf("Transcript with native text")
    )

    assert result.pdf_pages[0].page_type == "text"
    assert result.ocr_candidate_pages == ()
    assert result.ocr_pages == ()
    assert [block.source for block in result.blocks] == ["pdf_page"]


def test_pdf_texte_et_pages_scanees_conservent_leur_provenance():
    result = EquivalenceExtractionService.extract_pdf(_make_mixed_pdf())

    assert "Relevé de notes" in result.text
    assert [block.page_number for block in result.blocks] == [1]
    assert [page.page_type for page in result.pdf_pages] == ["text", "image"]
    assert result.pages_without_text == (2,)
    assert result.ocr_candidate_pages == (2,)


def test_page_mixte_avec_image_decorative_ne_passe_pas_par_ocr(monkeypatch):
    monkeypatch.setattr(
        extraction_service.pytesseract,
        "get_languages",
        lambda **kwargs: pytest.fail("Aucune invocation Tesseract attendue."),
    )
    monkeypatch.setattr(
        extraction_service.pytesseract,
        "image_to_string",
        lambda *args, **kwargs: pytest.fail("Aucune reconnaissance attendue."),
    )

    result = EquivalenceExtractionService.extract_pdf(
        _make_text_and_image_page_pdf()
    )

    assert result.pdf_pages[0].page_type == "mixed"
    assert not result.pdf_pages[0].image_dominant
    assert not result.pdf_pages[0].ocr_candidate
    assert result.ocr_pages == ()
    assert [block.source for block in result.blocks] == ["pdf_page"]
    assert result.text == "Texte natif conservé"


def test_pdf_mixte_extrait_le_texte_natif_et_le_tableau_image(monkeypatch):
    _configure_real_tesseract(monkeypatch)

    result = EquivalenceExtractionService.extract_pdf(_make_mixed_table_pdf())

    assert "Dossier numérique 2026" in result.text
    assert "ALGEBRA" in result.text.upper()
    assert any(block.source == "pdf_ocr" for block in result.blocks)
    ocr_block = next(
        block for block in result.blocks if block.source == "pdf_ocr"
    )
    assert ocr_block.page_number == 1
    assert ocr_block.image_bbox is not None
    assert ocr_block.image_bbox[0] == pytest.approx(72)
    assert ocr_block.image_bbox[2] == pytest.approx(522)
    assert 180 < ocr_block.image_bbox[1] < ocr_block.image_bbox[3] < 410
    assert result.pdf_pages[0].page_type == "mixed"


def test_pdf_scane_declenche_ocr_et_conserve_la_provenance(monkeypatch):
    _configure_mock_tesseract(monkeypatch, "COURSE CREDITS 3")

    result = EquivalenceExtractionService.extract_pdf(_make_scanned_pdf())

    assert result.ocr_pages[0].status == "recognized"
    assert result.pdf_pages[0].page_type == "image"
    assert len(result.blocks) == 1
    assert result.blocks[0].source == "pdf_ocr"
    assert result.blocks[0].page_number == 1
    assert result.blocks[0].image_bbox is not None
    assert result.blocks[0].text == "COURSE CREDITS 3"


def test_page_mixte_conserve_une_information_image_absente_du_texte_natif(
    monkeypatch,
):
    _configure_mock_tesseract(
        monkeypatch,
        "Dossier numérique 2026\nALGEBRA 3 CREDITS\nGRADE 18/20",
    )

    result = EquivalenceExtractionService.extract_pdf(_make_mixed_table_pdf())

    assert result.text.count("Dossier numérique 2026") == 1
    assert "ALGEBRA 3 CREDITS" in result.text
    assert "GRADE 18/20" in result.text
    ocr_block = next(block for block in result.blocks if block.source == "pdf_ocr")
    assert ocr_block.page_number == 1
    assert ocr_block.image_bbox is not None


def test_fragment_ocr_court_et_sans_valeur_est_ecarte(monkeypatch):
    _configure_mock_tesseract(monkeypatch, "À UNIVERSITY")

    result = EquivalenceExtractionService.extract_pdf(_make_mixed_table_pdf())

    assert not any(block.source == "pdf_ocr" for block in result.blocks)
    assert result.ocr_pages[0].status == "duplicate"
    assert "libellé générique" in result.ocr_pages[0].message


def test_libelle_ocr_avec_information_nouvelle_est_conserve(monkeypatch):
    _configure_mock_tesseract(monkeypatch, "À UNIVERSITY of Example")

    result = EquivalenceExtractionService.extract_pdf(_make_mixed_table_pdf())

    ocr_block = next(block for block in result.blocks if block.source == "pdf_ocr")
    assert ocr_block.text == "À UNIVERSITY of Example"


def test_fragment_ocr_partiellement_redondant_garde_la_ligne_nouvelle(
    monkeypatch,
):
    _configure_mock_tesseract(
        monkeypatch,
        "Dossier numérique 2026\nNOTE 18/20",
    )

    result = EquivalenceExtractionService.extract_pdf(_make_mixed_table_pdf())

    assert result.text.count("Dossier numérique 2026") == 1
    assert "NOTE 18/20" in result.text
    ocr_block = next(block for block in result.blocks if block.source == "pdf_ocr")
    assert ocr_block.text == "NOTE 18/20"


def test_ocr_ne_reajoute_pas_le_texte_deja_extrait_nativement(monkeypatch):
    monkeypatch.setattr(
        extraction_service.pytesseract,
        "get_languages",
        lambda **kwargs: ["fra", "eng"],
    )
    monkeypatch.setattr(
        extraction_service.pytesseract,
        "image_to_string",
        lambda *args, **kwargs: "Dossier numérique 2026\nALGEBRA 3 CREDITS",
    )

    result = EquivalenceExtractionService.extract_pdf(_make_mixed_table_pdf())

    assert result.text.count("Dossier numérique 2026") == 1
    assert "ALGEBRA 3 CREDITS" in result.text
    ocr_block = next(block for block in result.blocks if block.source == "pdf_ocr")
    assert ocr_block.text == "ALGEBRA 3 CREDITS"


def test_images_multiples_et_repetee_ne_produisent_pas_de_doublons(monkeypatch):
    calls = []
    monkeypatch.setattr(
        extraction_service.pytesseract,
        "get_languages",
        lambda **kwargs: ["fra", "eng"],
    )
    monkeypatch.setattr(
        extraction_service.pytesseract,
        "image_to_string",
        lambda image, **kwargs: calls.append(image.size)
        or ("COURSE A" if len(calls) == 1 else "GRADE 18"),
    )

    result = EquivalenceExtractionService.extract_pdf(
        _make_multiple_image_regions_pdf(repeat_first=True)
    )

    assert len(calls) == 2
    assert result.text.count("COURSE A") == 1
    assert result.text.count("GRADE 18") == 1
    assert [block.source for block in result.blocks] == [
        "pdf_page",
        "pdf_ocr",
        "pdf_ocr",
    ]
    assert len({block.image_bbox for block in result.blocks if block.image_bbox}) == 2


def test_erreur_ocr_sur_une_image_n_empeche_pas_les_autres(monkeypatch):
    calls = 0

    def fake_image_to_string(image, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise extraction_service.pytesseract.TesseractError(
                1,
                "private engine details",
            )
        return "GRADE 18"

    monkeypatch.setattr(
        extraction_service.pytesseract,
        "get_languages",
        lambda **kwargs: ["fra", "eng"],
    )
    monkeypatch.setattr(
        extraction_service.pytesseract,
        "image_to_string",
        fake_image_to_string,
    )

    result = EquivalenceExtractionService.extract_pdf(
        _make_multiple_image_regions_pdf()
    )

    assert calls == 2
    assert [page.status for page in result.ocr_pages] == ["failed", "recognized"]
    assert "Transcript 42" in result.text
    assert "GRADE 18" in result.text
    assert "private engine details" not in result.text


def test_ocr_reconnait_une_image_pdf_synthetique(monkeypatch):
    _configure_real_tesseract(monkeypatch)

    result = EquivalenceExtractionService.extract_pdf(_make_scanned_pdf())

    assert result.ocr_pages[0].status == "recognized"
    assert any(block.source == "pdf_ocr" for block in result.blocks)
    assert "COURSE" in result.text.upper()


def test_ocr_utilise_les_langues_configurees(monkeypatch):
    _configure_real_tesseract(monkeypatch, languages="eng")
    ocr_arguments = {}

    monkeypatch.setattr(
        extraction_service.pytesseract,
        "image_to_string",
        lambda image, **kwargs: ocr_arguments.update(kwargs) or "Course name",
    )

    result = EquivalenceExtractionService.extract_pdf(_make_scanned_pdf())

    assert ocr_arguments["lang"] == "eng"
    assert result.ocr_pages[0].status == "recognized"


def test_ocr_sans_texte_reconnu_est_signale(monkeypatch):
    monkeypatch.setattr(
        extraction_service.pytesseract,
        "get_languages",
        lambda **kwargs: ["fra", "eng"],
    )
    monkeypatch.setattr(
        extraction_service.pytesseract,
        "image_to_string",
        lambda *args, **kwargs: " \n",
    )

    result = EquivalenceExtractionService.extract_pdf(_make_scanned_pdf())

    assert result.ocr_pages[0].status == "no_text"
    assert result.ocr_pages[0].message
    assert not any(block.source == "pdf_ocr" for block in result.blocks)


def test_ocr_absent_est_signale_sans_exposer_le_chemin(monkeypatch):
    monkeypatch.setattr(
        extraction_service.settings,
        "equivalence_ocr_tesseract_cmd",
        r"C:\missing\private\tesseract.exe",
    )
    monkeypatch.setattr(
        extraction_service.pytesseract,
        "get_languages",
        lambda **kwargs: (_ for _ in ()).throw(
            extraction_service.pytesseract.TesseractNotFoundError()
        ),
    )

    result = EquivalenceExtractionService.extract_pdf(_make_scanned_pdf())

    assert result.ocr_pages[0].status == "unavailable"
    assert "Tesseract" in result.ocr_pages[0].message
    assert "private" not in result.ocr_pages[0].message


def test_ocr_refuse_une_langue_configuree_indisponible(monkeypatch):
    monkeypatch.setattr(
        extraction_service.settings,
        "equivalence_ocr_languages",
        "fra+eng",
    )
    monkeypatch.setattr(
        extraction_service.pytesseract,
        "get_languages",
        lambda **kwargs: ["eng"],
    )
    monkeypatch.setattr(
        extraction_service.pytesseract,
        "image_to_string",
        lambda *args, **kwargs: pytest.fail("L'OCR ne doit pas être exécuté."),
    )

    result = EquivalenceExtractionService.extract_pdf(_make_scanned_pdf())

    assert result.ocr_pages[0].status == "language_unavailable"
    assert "fra" in result.ocr_pages[0].message


def test_ocr_est_limite_aux_pages_candidates(monkeypatch):
    calls = []
    monkeypatch.setattr(
        extraction_service.pytesseract,
        "get_languages",
        lambda **kwargs: ["fra", "eng"],
    )
    monkeypatch.setattr(
        extraction_service.pytesseract,
        "image_to_string",
        lambda *args, **kwargs: calls.append(kwargs) or "Texte scanné",
    )

    result = EquivalenceExtractionService.extract_pdf(_make_mixed_pdf())

    assert [page.page_number for page in result.ocr_pages] == [2]
    assert len(calls) == 1
    assert [block.page_number for block in result.blocks] == [1, 2]
    assert [block.source for block in result.blocks] == ["pdf_page", "pdf_ocr"]


def test_ocr_refuse_les_pages_depassant_la_limite_de_pixels(monkeypatch):
    monkeypatch.setattr(
        extraction_service.settings,
        "equivalence_ocr_max_pixels",
        10,
    )
    monkeypatch.setattr(
        extraction_service.pytesseract,
        "get_languages",
        lambda **kwargs: ["fra", "eng"],
    )
    monkeypatch.setattr(
        extraction_service.pytesseract,
        "image_to_string",
        lambda *args, **kwargs: pytest.fail("Aucune reconnaissance attendue."),
    )

    result = EquivalenceExtractionService.extract_pdf(_make_scanned_pdf())

    assert result.ocr_pages[0].status == "too_large"


@pytest.mark.parametrize(
    ("exception", "expected_status"),
    [
        (
            extraction_service.pytesseract.TesseractError(1, "internal detail"),
            "failed",
        ),
        (RuntimeError("Tesseract process timeout"), "timeout"),
    ],
)
def test_ocr_echec_et_delai_depasse_sont_signales(
    monkeypatch,
    exception,
    expected_status,
):
    monkeypatch.setattr(
        extraction_service.pytesseract,
        "get_languages",
        lambda **kwargs: ["fra", "eng"],
    )
    monkeypatch.setattr(
        extraction_service.pytesseract,
        "image_to_string",
        lambda *args, **kwargs: (_ for _ in ()).throw(exception),
    )

    result = EquivalenceExtractionService.extract_pdf(_make_scanned_pdf())

    assert result.ocr_pages[0].status == expected_status
    assert "internal detail" not in result.ocr_pages[0].message


def test_extraction_docx_inclut_paragraphes_et_lignes_de_tableau():
    result = EquivalenceExtractionService.extract_document(
        _make_docx(),
        DOCX_MIME_TYPE,
    )

    assert result.file_format == "docx"
    assert "Relevé de cours" in result.text
    assert "Algorithmique\t3 crédits" in result.text
    assert "Bases de données\t42 heures" in result.text
    assert "Fin du document" in result.text
    assert result.pages_without_text == ()

    paragraph_blocks = [
        block for block in result.blocks if block.source == "docx_paragraph"
    ]
    table_blocks = [
        block for block in result.blocks if block.source == "docx_table_row"
    ]
    assert [block.paragraph_index for block in paragraph_blocks] == [1, 2]
    assert [block.table_index for block in table_blocks] == [1, 1]
    assert [block.row_index for block in table_blocks] == [1, 2]


def test_extraction_preserve_les_caracteres_utf8_accentues():
    pdf_result = EquivalenceExtractionService.extract_pdf(
        _make_pdf("Relevé de cours", "3 crédits", "Bases de données")
    )
    docx_result = EquivalenceExtractionService.extract_docx(_make_docx())

    for expected in ("Relevé de cours", "3 crédits", "Bases de données"):
        assert expected in pdf_result.text
        assert expected in docx_result.text


def test_docx_sans_contenu_exploitable_retourne_un_resultat_vide():
    result = EquivalenceExtractionService.extract_docx(_make_blank_docx())

    assert result.file_format == "docx"
    assert result.text == ""
    assert result.blocks == ()


def test_docx_invalide_retourne_un_message_comprehensible():
    with pytest.raises(
        DocumentTextExtractionError,
        match="DOCX est invalide ou illisible",
    ):
        EquivalenceExtractionService.extract_docx(b"not a DOCX")


@pytest.mark.parametrize(
    ("content", "mime_type"),
    [
        (b"", PDF_MIME_TYPE),
        (b"not a PDF", PDF_MIME_TYPE),
        (b"", DOCX_MIME_TYPE),
        (b"not a DOCX", DOCX_MIME_TYPE),
    ],
)
def test_formats_vides_ou_invalides_levent_une_erreur(
    content,
    mime_type,
):
    with pytest.raises(DocumentTextExtractionError):
        EquivalenceExtractionService.extract_document(content, mime_type)


def test_format_non_pris_en_charge_est_refuse():
    with pytest.raises(UnsupportedDocumentFormatError):
        EquivalenceExtractionService.extract_document(
            b"document",
            "application/octet-stream",
        )
