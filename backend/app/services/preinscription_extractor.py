
"""Extraction déterministe des champs de préinscription (SA-76).

Langues prises en charge :
- Français
- Arabe
- Arabizi / Tounsi
"""

import re
import unicodedata
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session


# ============================================================
# NORMALISATION
# ============================================================

ARABIC_DIGITS = str.maketrans(
    "٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹",
    "01234567890123456789",
)


def _normalize(value: str) -> str:
    value = value.translate(ARABIC_DIGITS)
    decomposed = unicodedata.normalize("NFKD", value)
    stripped = "".join(
        ch for ch in decomposed
        if not unicodedata.combining(ch)
    )
    return re.sub(r"\s+", " ", stripped).strip().lower()


# Lettres latines et arabes, sans chiffres ni ponctuation.
NAME_TOKEN = r"[^\W\d_]+(?:['’\-][^\W\d_]+)*"
NAME_SEQUENCE = rf"{NAME_TOKEN}(?:\s+{NAME_TOKEN}){{0,2}}"


def _clean_name(value: str) -> str:
    return re.sub(
        r"\s+",
        " ",
        value.strip(" \t\r\n.,;:!?؟"),
    )


def _extract_named_value(
    message: str,
    patterns: list[str],
) -> str | None:
    for pattern in patterns:
        match = re.search(
            pattern,
            message,
            re.IGNORECASE | re.UNICODE,
        )
        if match:
            return _clean_name(match.group(1))
    return None


# ============================================================
# ANNÉE UNIVERSITAIRE
# ============================================================

def extract_academic_year(message: str) -> str | None:
    message = message.translate(ARABIC_DIGITS)

    match = re.search(
        r"\b(20\d{2})\s*[-/]\s*(20\d{2})\b",
        message,
    )

    if not match:
        return None

    y1, y2 = int(match.group(1)), int(match.group(2))

    if y2 != y1 + 1:
        return None

    return f"{y1}-{y2}"


# ============================================================
# TÉLÉPHONE
# ============================================================

def extract_phone(message: str) -> str | None:
    message = message.translate(ARABIC_DIGITS)

    explicit = re.search(
        r"(?:t[ée]l[ée]phone|t[ée]l|num[ée]ro|phone|"
        r"رقم الهاتف|الهاتف|تليفون|تلفون|"
        r"numero tel|num tel)"
        r"\s*(?:est|:|هو)?\s*"
        r"(\+?\d[\d\s().-]{5,18}\d)",
        message,
        re.IGNORECASE,
    )

    if explicit:
        cleaned = re.sub(r"[\s().-]", "", explicit.group(1))

        if 8 <= len(cleaned.lstrip("+")) <= 15:
            return cleaned

    standalone = re.search(
        r"(?<!\d)([24579]\d{7})(?!\d)",
        message,
    )

    if standalone:
        return standalone.group(1)

    return None


# ============================================================
# PRÉNOM ET NOM
# ============================================================

def extract_names(message: str) -> tuple[str | None, str | None]:
    # Nom de famille explicite en français.
    last_name_patterns = [
        rf"(?:mon\s+nom\s+de\s+famille|mon\s+nom\s+familial)"
        rf"\s*(?:est|:)?\s+({NAME_SEQUENCE})\s*[.!]?\s*$",

        # Arabe.
        rf"(?:اسم\s+العائلة|اسمي\s+العائلي|لقبي)"
        rf"\s*(?:هو|هي|:)?\s*({NAME_SEQUENCE})\s*[.!؟]?\s*$",

        # Arabizi.
        rf"(?:esm\s+el\s+3ayla|ism\s+al\s+3aela|"
        rf"el\s+la9ab|la9bi|laqabi)"
        rf"\s*(?:howa|hiya|:)?\s*({NAME_SEQUENCE})\s*[.!]?\s*$",
    ]

    last_name = _extract_named_value(
        message,
        last_name_patterns,
    )

    if last_name:
        return None, last_name

    # Prénom explicite en français.
    first_name_patterns = [
        rf"(?:mon\s+pr[ée]nom|pr[ée]nom)"
        rf"\s*(?:est|:)?\s+({NAME_SEQUENCE})\s*[.!]?\s*$",

        # Arabe.
        rf"(?:الاسم\s+الأول|اسمي)"
        rf"\s*(?:هو|:)?\s*({NAME_SEQUENCE})\s*[.!؟]?\s*$",

        # Arabizi.
        rf"(?:esmi|ismi|esm)"
        rf"\s+(?!el\s+3ayla\b)({NAME_SEQUENCE})\s*[.!]?\s*$",
    ]

    first_name = _extract_named_value(
        message,
        first_name_patterns,
    )

    if first_name:
        return first_name, None

    # Nom complet en français.
    french_full_name = re.search(
        rf"(?:je\s+m'appelle|je\s+me\s+nomme|"
        rf"mon\s+nom\s+est|je\s+suis)"
        rf"\s+({NAME_TOKEN})\s+({NAME_SEQUENCE})"
        rf"(?=\s*(?:,|;|\.|et\b|mon\b|ma\b|je\b|j'|$))",
        message,
        re.IGNORECASE | re.UNICODE,
    )

    if french_full_name:
        return (
            _clean_name(french_full_name.group(1)),
            _clean_name(french_full_name.group(2)),
        )

    # Nom complet en arabe.
    arabic_full_name = re.search(
        rf"(?:اسمي|انا|أنا)\s+({NAME_TOKEN})\s+({NAME_SEQUENCE})"
        rf"(?=\s*(?:،|,|\.|$))",
        message,
        re.UNICODE,
    )

    if arabic_full_name:
        return (
            _clean_name(arabic_full_name.group(1)),
            _clean_name(arabic_full_name.group(2)),
        )

    # Nom complet en Arabizi.
    arabizi_full_name = re.search(
        rf"(?:esmi|ismi|ena|ana)\s+"
        rf"({NAME_TOKEN})\s+({NAME_SEQUENCE})"
        rf"(?=\s*(?:,|\.|$))",
        message,
        re.IGNORECASE | re.UNICODE,
    )

    if arabizi_full_name:
        return (
            _clean_name(arabizi_full_name.group(1)),
            _clean_name(arabizi_full_name.group(2)),
        )

    return None, None


def extract_contextual_name(
    message: str,
    expected_field: str | None,
) -> str | None:
    """Interprète un nom court uniquement si le champ est connu."""

    if expected_field not in ("first_name", "last_name"):
        return None

    value = message.strip()

    if not re.fullmatch(
        rf"{NAME_SEQUENCE}[.!؟]?",
        value,
        re.UNICODE,
    ):
        return None

    value = value.rstrip(".!?؟").strip()

    return _clean_name(value) or None


# ============================================================
# NATIONALITÉ
# ============================================================

def extract_nationality(message: str) -> str | None:
    patterns = [
        r"(?:de\s+nationalit[ée]|nationalit[ée]\s*(?:est|:)?)\s+"
        r"([A-Za-zÀ-ÿ-]{3,40})",

        r"(?:جنسيتي|الجنسية)\s*(?:هي|:)?\s*"
        r"([\u0600-\u06FF-]{3,40})",

        r"(?:jensiyti|jensiya)\s*(?:hiya|:)?\s*"
        r"([A-Za-z-]{3,40})",
    ]

    value = _extract_named_value(message, patterns)

    if value:
        return value

    normalized = _normalize(message).strip(" .!?")

    nationalities = {
        "tunisien": "Tunisienne",
        "tunisienne": "Tunisienne",
        "tounsi": "Tunisienne",
        "tounsia": "Tunisienne",
        "تونسي": "Tunisienne",
        "تونسية": "Tunisienne",

        "marocain": "Marocaine",
        "marocaine": "Marocaine",
        "mghribi": "Marocaine",
        "mghribia": "Marocaine",
        "مغربي": "Marocaine",
        "مغربية": "Marocaine",

        "algerien": "Algérienne",
        "algerienne": "Algérienne",
        "dziri": "Algérienne",
        "dziriya": "Algérienne",
        "جزائري": "Algérienne",
        "جزائرية": "Algérienne",

        "francais": "Française",
        "francaise": "Française",
        "فرنسي": "Française",
        "فرنسية": "Française",
    }

    return nationalities.get(normalized)


# ============================================================
# NIVEAU D'ÉTUDES
# ============================================================

def extract_education_level(message: str) -> str | None:
    normalized = _normalize(message)

    patterns = [
        r"(?:j'ai\s+(?:un|une)\s+|niveau\s*(?:d'etude)?\s*(?:est|:)?\s*)"
        r"(licence(?:\s+en\s+[a-z\s]{2,40})?|"
        r"master(?:\s+en\s+[a-z\s]{2,40})?|"
        r"baccalaureat|bac(?:\s+[a-z]{2,30})?|"
        r"ingenieur|bts|dut)"
        r"(?=\s*(?:,|;|\.|et\b|j'|$))",

        r"(?:مستوايا|مستوى الدراسة|المستوى الدراسي)"
        r"\s*(?:هو|:)?\s*"
        r"(إجازة|ليسانس|ماستر|ماجستير|بكالوريا|باكالوريا|مهندس)",

        r"(?:niveau mte3i|niveau|3andi)\s+"
        r"(licence|master|bac|ingenieur|bts|dut)",
    ]

    for pattern in patterns:
        match = re.search(
            pattern,
            normalized,
            re.IGNORECASE,
        )

        if match:
            return re.sub(
                r"\s+",
                " ",
                match.group(1),
            ).strip()

    return None


# ============================================================
# ÉTABLISSEMENT D'ORIGINE
# ============================================================

def extract_origin_institution(message: str) -> str | None:
    patterns = [
        r"(?:j'ai\s+[ée]tudi[ée]\s+[àa]\s+(?:l'|la\s+|le\s+)?|"
        r"[ée]tablissement(?:\s+d'origine)?\s*(?:est|:)?\s*|"
        r"dipl[ôo]m[ée]\s+de\s+(?:l'|la\s+)?)"
        r"([A-Za-zÀ-ÿ0-9][A-Za-zÀ-ÿ0-9\s'’-]{2,80}?)(?=[.,;!?]|$)",

        r"(?:قريت\s+في|درست\s+في|المؤسسة\s+هي)\s*"
        r"([\u0600-\u06FFA-Za-z0-9\s'’-]{3,80})(?=[،,;.!؟]|$)",

        r"(?:9rit\s+fi|9rit\s+f|etablissement\s+mte3i\s+howa)\s*"
        r"([A-Za-zÀ-ÿ0-9\s'’-]{3,80})(?=[,;.!?]|$)",
    ]

    for pattern in patterns:
        match = re.search(
            pattern,
            message,
            re.IGNORECASE | re.UNICODE,
        )

        if match:
            return re.sub(
                r"\s+",
                " ",
                match.group(1),
            ).strip()

    return None


# ============================================================
# CATALOGUE DES FORMATIONS
# ============================================================

def _strip_demo_suffix(norm_name: str) -> str:
    return re.sub(
        r"\s*\(demo\)\s*",
        " ",
        norm_name,
    ).strip()


def _detect_requested_level(norm_msg: str) -> str | None:
    if re.search(
        r"\b(?:cycle\s+)?ingenieur\b|\bgenie\b|"
        r"هندسة|مهندس|ingenieur",
        norm_msg,
    ):
        return "ingenieur"

    if re.search(
        r"\bmaster\b|ماستر|ماجستير",
        norm_msg,
    ):
        return "master"

    if re.search(
        r"\blicence\b|إجازة|ليسانس",
        norm_msg,
    ):
        return "licence"

    if re.search(
        r"\bprepa\b|\bpreparatoire\b|تحضيري|تحضيرية",
        norm_msg,
    ):
        return "prepa"

    return None


def _is_level_compatible(
    requested_level: str | None,
    prog_nom: str,
    prog_niveau: str,
) -> bool:
    if requested_level is None:
        return True

    combined = f"{_normalize(prog_nom)} {_normalize(prog_niveau)}"

    if requested_level == "ingenieur":
        return "ingenieur" in combined or "ingenierie" in combined

    if requested_level == "master":
        return "master" in combined

    if requested_level == "licence":
        return "licence" in combined

    if requested_level == "prepa":
        return "prepa" in combined or "preparatoire" in combined

    return True


def resolve_programme_from_catalog(
    db: Session,
    message: str,
) -> tuple[int | None, list[dict[str, Any]]]:

    try:
        rows = db.execute(
            text(
                "SELECT id, nom, etablissement, niveau "
                "FROM programmes ORDER BY id ASC"
            )
        ).mappings().all()

    except SQLAlchemyError:
        return None, []

    if not rows:
        return None, []

    norm_msg = _normalize(message)
    requested_level = _detect_requested_level(norm_msg)

    all_progs: list[dict[str, Any]] = []
    exact_matches: list[dict[str, Any]] = []

    for row in rows:
        prog = {
            "id": int(row["id"]),
            "nom": str(row["nom"]),
            "etablissement": str(row["etablissement"]),
            "niveau": str(row["niveau"]),
        }

        all_progs.append(prog)

        norm_nom = _strip_demo_suffix(_normalize(prog["nom"]))

        if not norm_nom:
            continue

        if re.search(
            rf"(?<![a-z0-9]){re.escape(norm_nom)}(?![a-z0-9])",
            norm_msg,
        ):
            if _is_level_compatible(
                requested_level,
                prog["nom"],
                prog["niveau"],
            ):
                exact_matches.append(prog)

    if len(exact_matches) == 1:
        return exact_matches[0]["id"], []

    if len(exact_matches) > 1:
        return None, exact_matches

    has_programme_intent = any(
        kw in norm_msg
        for kw in (
            "formation",
            "programme",
            "integrer",
            "filiere",
            "genie",
            "cycle",
            "master",
            "licence",
            "تكوين",
            "اختصاص",
            "نقرا",
            "نحب نقرا",
        )
    )

    if has_programme_intent:
        return None, all_progs

    return None, []


# ============================================================
# EXTRACTION GLOBALE
# ============================================================

def extract_preinscription_fields(
    db: Session,
    message: str,
    expected_field: str | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:

    extracted: dict[str, Any] = {}

    academic_year = extract_academic_year(message)

    if academic_year:
        extracted["academic_year"] = academic_year

    phone = extract_phone(message)

    if phone:
        extracted["phone"] = phone

    first_name, last_name = extract_names(message)

    if first_name:
        extracted["first_name"] = first_name

    if last_name:
        extracted["last_name"] = last_name

    # Réponse courte interprétée selon la question attendue.
    contextual_name = extract_contextual_name(
        message,
        expected_field,
    )

    if contextual_name:
        extracted[expected_field] = contextual_name

    nationality = extract_nationality(message)

    if nationality:
        extracted["nationality"] = nationality

    education_level = extract_education_level(message)

    if education_level:
        extracted["education_level"] = education_level

    origin_institution = extract_origin_institution(message)

    if origin_institution:
        extracted["origin_institution"] = origin_institution

    programme_id, candidates = resolve_programme_from_catalog(
        db,
        message,
    )

    if programme_id is not None:
        extracted["programme_id"] = programme_id

    return extracted, candidates
