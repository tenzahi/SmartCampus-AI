import re
import unicodedata
from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation
from typing import Iterable

from app.services.equivalence_extraction_service import (
    ExtractedTextBlock,
    ImageBounds,
    TextSource,
)


_NUMBER = r"[+-]?\d+(?:[.,]\d+)?"
_NUMBER_RE = re.compile(_NUMBER)
_GRADE_RATIO_RE = re.compile(
    rf"(?<!\d)({_NUMBER})\s*/\s*({_NUMBER})(?!\d)"
)
_ACADEMIC_YEAR_RE = re.compile(
    r"\b(20\d{2})\s*[-/–]\s*(20\d{2}|\d{2})\b"
)
_COURSE_CODE_RE = re.compile(
    r"\b[A-Z]{2,}[-]?\d{2,}[A-Z0-9-]*\b",
    re.IGNORECASE,
)
_AUSTRALIAN_COURSE_CODE_RE = re.compile(
    r"^\s*(?P<course_code>[A-Z]{2,5}\d[A-Z]{2,8})\b",
    re.IGNORECASE,
)
_AUSTRALIAN_COURSE_CODE_TOKEN_RE = re.compile(
    r"\b[A-Z]{2,5}\d[A-Z]{2,8}\b",
    re.IGNORECASE,
)
_AUSTRALIAN_TRANSCRIPT_ROW_RE = re.compile(
    rf"^\s*(?P<course_code>[A-Z]{{2,5}}\d[A-Z]{{2,8}})\s+"
    rf"(?P<course_name>.+?)\s+"
    rf"(?P<period>W\d{{4}}|[12])\s+"
    rf"(?P<credits>{_NUMBER})\s+"
    rf"(?P<grade>{_NUMBER})\s+"
    r"(?P<grade_letter>[A-F])\s*$",
    re.IGNORECASE,
)
_ISOLATED_YEAR_RE = re.compile(r"^\s*(20\d{2})\s*$")
_ACADEMIC_YEAR_CONTEXT_RE = re.compile(
    r"^\s*(?:academic\s+year|school\s+year|annee\s+universitaire)"
    r"\s*[:=]\s*(?P<year>20\d{2}(?:\s*[-/–]\s*(?:20)?\d{2})?)\s*$",
    re.IGNORECASE,
)
_ACADEMIC_YEAR_LABEL_RE = re.compile(
    r"^\s*(?:academic\s+year|school\s+year|annee\s+universitaire)\b",
    re.IGNORECASE,
)
_DEGREE_INFORMATION_RE = re.compile(
    r"\b(?:qualified\s+for\s+admission|council\s+conferred\s+award)\b",
    re.IGNORECASE,
)
_SEMESTER_RE = re.compile(
    r"\b(?:S\s*[1-9]\d?|(?:fall|spring|summer|winter|automne|"
    r"printemps|été|hiver))\b",
    re.IGNORECASE,
)
_SEMESTER_HEADING_RE = re.compile(
    r"^(fall|spring|summer|winter|automne|printemps|été|hiver)\s+semester"
    r"(?:\s+(?:average|total|gpa|grade|result|credits?|ects))*$",
    re.IGNORECASE,
)

_HEADER_ALIASES = {
    "course_name": {
        "course",
        "cours",
        "course name",
        "subject",
        "subject name",
        "matiere",
        "nom matiere",
        "intitule",
        "module",
    },
    "course_code": {
        "code",
        "course code",
        "subject code",
        "module code",
        "code cours",
        "code matiere",
        "code module",
    },
    "grade": {
        "note",
        "note obtenue",
        "grade",
        "mark",
        "score",
        "result",
        "resultat",
    },
    "max_grade": {
        "max",
        "maximum",
        "max grade",
        "max note",
        "note max",
        "note maximale",
        "out of",
    },
    "coefficient": {"coefficient", "coef", "weight"},
    "credits": {
        "credit",
        "credits",
        "credit ects",
        "european credits",
        "european credits ects",
        "ects",
    },
    "hours": {
        "hours",
        "hour",
        "heures",
        "heure",
        "volume horaire",
        "contact hours",
    },
    "semester": {"semester", "semestre", "term"},
    "academic_year": {
        "academic year",
        "school year",
        "annee universitaire",
        "annee academique",
    },
}

_LABEL_PATTERNS = {
    "course_code": re.compile(
        r"\b(?:code(?:\s+(?:de\s+)?(?:mati[eè]re|cours|module|course))?)"
        r"\s*[:=#]\s*([A-Z0-9][A-Z0-9-]*)",
        re.IGNORECASE,
    ),
    "grade": re.compile(
        rf"\b(?:note(?!\s*(?:max|maximale|maximum))"
        rf"(?:\s+obtenue)?|grade|mark|score|result|résultat)"
        rf"\s*[:=]?\s*({_NUMBER})(?:\s*/\s*({_NUMBER}))?",
        re.IGNORECASE,
    ),
    "max_grade": re.compile(
        rf"\b(?:note\s*(?:max(?:imale)?|maximum)|"
        rf"max(?:imum)?\s*(?:note|grade)|out\s+of)"
        rf"\s*[:=]?\s*({_NUMBER})",
        re.IGNORECASE,
    ),
    "coefficient": re.compile(
        rf"\b(?:coefficient|coef|weight)\s*[:=]?\s*({_NUMBER})",
        re.IGNORECASE,
    ),
    "credits": re.compile(
        rf"\b(?:(?:european\s+)?cr[eé]dits?|ects)\s*[:=]?\s*({_NUMBER})",
        re.IGNORECASE,
    ),
    "hours": re.compile(
        rf"\b(?:volume\s+horaire|hours?|heures?)\s*[:=]?\s*({_NUMBER})",
        re.IGNORECASE,
    ),
    "semester": re.compile(
        r"\b(?:semester|semestre|term)\s*[:=]?\s*"
        r"(S\s*[1-9]\d?|fall|spring|summer|winter|automne|"
        r"printemps|été|hiver)\b",
        re.IGNORECASE,
    ),
    "academic_year": _ACADEMIC_YEAR_RE,
}

_COURSE_NAME_LABEL_RE = re.compile(
    r"\b(?:mati[eè]re|course(?:\s+name)?|subject)\s*[:=]\s*",
    re.IGNORECASE,
)
_NON_NAME_LABEL_RE = re.compile(
    r"\b(?:code|note|grade|mark|score|result|résultat|coefficient|coef|"
    r"weight|cr[eé]dits?|ects|volume|horaire|hours?|heures?|semester|"
    r"semestre|term|academic|school|année|annee|year|max|maximum|out)\b",
    re.IGNORECASE,
)
_UNLABELLED_VALUE_FIELDS = ("grade", "coefficient", "credits")
_NUMERIC_FIELDS = {"grade", "max_grade", "coefficient", "credits", "hours"}
_OCR_TRANSCRIPT_VALUE_TAIL_RE = re.compile(
    rf"^(?P<course_name>.+?)\s+(?P<credits>{_NUMBER})\s+"
    rf"(?P<grade>{_NUMBER})\s*$"
)
_OCR_TRANSCRIPT_VALUES_ONLY_RE = re.compile(
    rf"^\s*(?P<credits>{_NUMBER})\s+(?P<grade>{_NUMBER})\s*$"
)


@dataclass(frozen=True)
class CourseEvidence:
    source_text: str
    source: TextSource
    page_number: int | None = None
    paragraph_index: int | None = None
    table_index: int | None = None
    row_index: int | None = None
    line_index: int = 1
    image_bbox: ImageBounds | None = None


@dataclass(frozen=True)
class AcademicCourseProposal:
    course_name: str | None
    course_code: str | None
    grade: Decimal | None
    max_grade: Decimal | None
    coefficient: Decimal | None
    credits: Decimal | None
    hours: Decimal | None
    semester: str | None
    academic_year: str | None
    evidence: tuple[CourseEvidence, ...]
    grade_letter: str | None = None
    teaching_period: str | None = None
    ambiguous_fields: tuple[str, ...] = ()
    ambiguity_reasons: tuple[str, ...] = ()
    description: str | None = None
    competencies: tuple[str, ...] = ()

    @property
    def source_text(self) -> str:
        return self.evidence[0].source_text


@dataclass(frozen=True)
class SemesterContext:
    semester: str | None
    evidence: CourseEvidence
    teaching_period: str | None = None


@dataclass(frozen=True)
class AcademicYearContext:
    year: str
    evidence: CourseEvidence


@dataclass(frozen=True)
class CourseParseResult:
    proposals: tuple[AcademicCourseProposal, ...]
    semester_contexts: tuple[SemesterContext, ...]
    academic_year_contexts: tuple[AcademicYearContext, ...] = ()


@dataclass
class _PendingOCRCourse:
    course_code: str
    course_name_parts: list[str]
    credits: Decimal | None
    grade: Decimal | None
    first_line_index: int
    source_lines: list[str]


class EquivalenceCourseParser:
    @staticmethod
    def parse(
        blocks: Iterable[ExtractedTextBlock],
    ) -> tuple[AcademicCourseProposal, ...]:
        return EquivalenceCourseParser.parse_with_metadata(blocks).proposals

    @staticmethod
    def parse_with_metadata(
        blocks: Iterable[ExtractedTextBlock],
    ) -> CourseParseResult:
        proposals: list[AcademicCourseProposal] = []
        semester_contexts: list[SemesterContext] = []
        academic_year_contexts: list[AcademicYearContext] = []
        headers: dict[tuple[object, ...], dict[str, tuple[int, ...]]] = {}

        for block in blocks:
            if block.source == "pdf_ocr" and _has_ocr_transcript_header(block.text):
                (
                    ocr_proposals,
                    ocr_semester_contexts,
                    ocr_year_contexts,
                ) = _parse_ocr_transcript_block(block)
                proposals.extend(ocr_proposals)
                semester_contexts.extend(ocr_semester_contexts)
                academic_year_contexts.extend(ocr_year_contexts)
                continue

            context = _block_context(block)
            for line_index, raw_line in enumerate(block.text.splitlines(), start=1):
                source_text = raw_line.strip(" \r\n")
                if not source_text.strip():
                    continue

                year_match = _ISOLATED_YEAR_RE.fullmatch(source_text)
                if year_match is not None:
                    if block.source != "pdf_ocr":
                        academic_year_contexts.append(
                            AcademicYearContext(
                                year=year_match.group(1),
                                evidence=_course_evidence(
                                    block,
                                    line_index,
                                    source_text,
                                ),
                            )
                        )
                    continue

                academic_year = _parse_academic_year_context(source_text)
                if academic_year is not None:
                    academic_year_contexts.append(
                        AcademicYearContext(
                            year=academic_year,
                            evidence=_course_evidence(
                                block,
                                line_index,
                                source_text,
                            ),
                        )
                    )
                    continue

                semester_heading = _parse_semester_heading(source_text)
                if semester_heading is not None:
                    semester_contexts.append(
                        SemesterContext(
                            semester=semester_heading,
                            evidence=_course_evidence(
                                block,
                                line_index,
                                source_text,
                            ),
                        )
                    )
                    continue

                cells = _split_cells(source_text)
                header = _parse_header(cells)
                if header is not None:
                    headers[context] = header
                    continue
                if _is_non_course_line(source_text):
                    continue

                australian_code = _AUSTRALIAN_COURSE_CODE_RE.match(source_text)
                if australian_code is not None:
                    proposal = _parse_australian_transcript_row(
                        source_text,
                        block,
                        line_index,
                    )
                    if proposal is not None:
                        proposals.append(proposal)
                    continue
                if _AUSTRALIAN_COURSE_CODE_TOKEN_RE.search(source_text):
                    continue

                active_header = headers.get(context)
                if active_header is not None and len(cells) > 1:
                    proposal = _parse_table_row(
                        cells,
                        active_header,
                        block,
                        line_index,
                        source_text,
                    )
                else:
                    proposal = _parse_text_line(
                        source_text,
                        block,
                        line_index,
                    )
                if block.source == "pdf_ocr" and not _is_verifiable_ocr_proposal(
                    proposal
                ):
                    continue
                if proposal is not None:
                    proposals.append(proposal)

        merged_proposals = _merge_native_ocr_duplicates(proposals)
        for proposal in merged_proposals:
            evidence = proposal.evidence[0]
            if proposal.semester is not None or proposal.teaching_period is not None:
                semester_contexts.append(
                    SemesterContext(
                        semester=proposal.semester,
                        evidence=evidence,
                        teaching_period=proposal.teaching_period,
                    )
                )

        return CourseParseResult(
            proposals=merged_proposals,
            semester_contexts=tuple(semester_contexts),
            academic_year_contexts=tuple(academic_year_contexts),
        )

    @staticmethod
    def parse_course_descriptions(
        blocks: Iterable[ExtractedTextBlock],
    ) -> tuple[AcademicCourseProposal, ...]:
        """Extrait les matières, descriptions et compétences d'un descriptif."""
        return _parse_course_description_blocks(blocks)


def _block_context(block: ExtractedTextBlock) -> tuple[object, ...]:
    return (
        block.source,
        block.page_number,
        block.paragraph_index,
        block.table_index,
        block.image_bbox,
    )


def _split_cells(line: str) -> list[str]:
    if "\t" in line:
        return [cell.strip() for cell in line.split("\t")]
    if line.count("|") >= 2:
        return [cell.strip() for cell in line.split("|")]
    return [line]


def _normalize_label(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value.casefold())
    without_accents = "".join(
        character
        for character in normalized
        if not unicodedata.combining(character)
    )
    return re.sub(r"[^a-z0-9 ]+", " ", without_accents).strip()


def _parse_header(cells: list[str]) -> dict[str, tuple[int, ...]] | None:
    if len(cells) < 2:
        return None

    columns: dict[str, list[int]] = {}
    for index, cell in enumerate(cells):
        label = _normalize_label(cell)
        for field, aliases in _HEADER_ALIASES.items():
            if label in aliases:
                columns.setdefault(field, []).append(index)
                break

    if len(columns) < 2 or not {"course_name", "course_code"}.intersection(columns):
        return None
    return {field: tuple(indices) for field, indices in columns.items()}


def _looks_like_text_header(line: str) -> bool:
    normalized = _normalize_label(line)
    if re.match(r"^out of\s+\d", normalized):
        return True
    if "grade point average" in normalized and "credits" in normalized:
        return True

    matched_fields = {
        field
        for field, aliases in _HEADER_ALIASES.items()
        if any(
            normalized == _normalize_label(alias)
            or re.search(
                rf"\b{re.escape(_normalize_label(alias))}\b",
                normalized,
            )
            for alias in aliases
        )
    }
    if (
        len(matched_fields) >= 2
        and _NUMBER_RE.search(line) is None
        and _COURSE_CODE_RE.search(line) is None
        and re.match(
            r"^(?:course|subject|module|code|grade|note|result|"
            r"coefficient|credits?|ects)\b",
            normalized,
        )
    ):
        return True

    return bool(
        re.match(
            r"^(?:grade|result|european credits|credits?|ects|"
            r"course|subject|module|code|coefficient|semester|term)\b",
            normalized,
        )
    )


def _parse_semester_heading(line: str) -> str | None:
    match = _SEMESTER_HEADING_RE.fullmatch(_normalize_label(line))
    if match is None:
        return None
    return match.group(1).capitalize()


def _parse_academic_year_context(line: str) -> str | None:
    match = _ACADEMIC_YEAR_CONTEXT_RE.fullmatch(line)
    if match is None:
        return None
    return _normalize_academic_year(match.group("year"))


def _is_non_course_line(line: str) -> bool:
    normalized = _normalize_label(line)
    if _looks_like_text_header(line):
        return True
    if _DEGREE_INFORMATION_RE.search(line):
        return True
    if _ACADEMIC_YEAR_LABEL_RE.match(line):
        return True
    if "unspecified credit" in normalized:
        return True
    if _is_grading_legend(line, normalized):
        return True
    if re.fullmatch(r"(?:course|subject|module)\s+\d+(?:\s+title)?", normalized):
        return True
    if re.match(
        r"^(?:official transcript|university|student(?: name| id| number)?|"
        r"name of (?:the )?student|first name|last name|date of birth|"
        r"home campus|institution|degree|programme|program|faculty)\b",
        normalized,
    ):
        return True
    return bool(
        re.search(
            r"\b(?:instructions?|please fill|please enter|please indicate|"
            r"must be completed|should be completed|complete the following|"
            r"for each course|do not|not applicable)\b",
            normalized,
        )
    )


def _is_grading_legend(line: str, normalized: str) -> bool:
    has_grade_scale_value = re.search(
        r"\b[a-z]{1,8}\s*\(\s*=?\s*\d+(?:[.,]\d+)?\s*\)",
        line,
        re.IGNORECASE,
    )
    return bool(
        has_grade_scale_value
        and re.search(
            r"\b(?:keep in|failed|passable|french|grading scale|grade scale)\b",
            normalized,
        )
    )


def _parse_table_row(
    cells: list[str],
    header: dict[str, tuple[int, ...]],
    block: ExtractedTextBlock,
    line_index: int,
    source_text: str,
) -> AcademicCourseProposal | None:
    values: dict[str, str] = {}
    ambiguous_fields: set[str] = set()
    reasons: list[str] = []

    for field, indices in header.items():
        if len(indices) != 1:
            ambiguous_fields.add(field)
            reasons.append(f"Plusieurs colonnes correspondent au champ {field}.")
            continue
        index = indices[0]
        if index >= len(cells):
            ambiguous_fields.add(field)
            reasons.append(f"La colonne {field} est absente de cette ligne.")
            continue
        values[field] = cells[index].strip()

    proposal = _proposal_from_values(
        values,
        block,
        line_index,
        source_text,
        ambiguous_fields,
        reasons,
    )
    return proposal


def _parse_australian_transcript_row(
    source_text: str,
    block: ExtractedTextBlock,
    line_index: int,
) -> AcademicCourseProposal | None:
    match = _AUSTRALIAN_TRANSCRIPT_ROW_RE.fullmatch(source_text)
    if match is None:
        return None

    course_name = _clean_course_name(match.group("course_name"))
    credits = _parse_decimal(match.group("credits"))
    grade = _parse_decimal(match.group("grade"))
    if (
        not course_name
        or credits is None
        or credits <= 0
        or grade is None
        or not Decimal("0") <= grade <= Decimal("100")
    ):
        return None

    period = match.group("period").upper()
    is_semester = period in {"1", "2"}
    return AcademicCourseProposal(
        course_name=course_name,
        course_code=match.group("course_code").upper(),
        grade=grade,
        max_grade=None,
        coefficient=None,
        credits=credits,
        hours=None,
        semester=period if is_semester else None,
        academic_year=None,
        evidence=(_course_evidence(block, line_index, source_text),),
        grade_letter=match.group("grade_letter").upper(),
        teaching_period=None if is_semester else period,
    )


def _is_verifiable_ocr_proposal(
    proposal: AcademicCourseProposal | None,
) -> bool:
    return bool(
        proposal is not None
        and proposal.course_code
        and proposal.course_name
        and (proposal.grade is not None or proposal.credits is not None)
        and not {"course_code", "course_name"}.intersection(
            proposal.ambiguous_fields
        )
    )


def _parse_text_line(
    source_text: str,
    block: ExtractedTextBlock,
    line_index: int,
) -> AcademicCourseProposal | None:
    values: dict[str, str] = {}
    spans: list[tuple[int, int]] = []
    ambiguous_fields: set[str] = set()
    reasons: list[str] = []

    for field, pattern in _LABEL_PATTERNS.items():
        matches = list(pattern.finditer(source_text))
        if field == "academic_year":
            matches = [
                match
                for match in matches
                if _is_labeled_year(source_text, match.start())
            ]
        if len(matches) > 1:
            raw_values = {
                tuple(group for group in match.groups() if group is not None)
                for match in matches
            }
            if len(raw_values) > 1:
                ambiguous_fields.add(field)
                reasons.append(f"Plusieurs valeurs différentes pour {field}.")
                spans.extend((match.start(), match.end()) for match in matches)
                continue
        if matches:
            match = matches[0]
            spans.append((match.start(), match.end()))
            if field == "grade":
                values[field] = match.group(1)
                if match.group(2):
                    values["max_grade"] = match.group(2)
            elif field == "academic_year":
                values[field] = match.group(0)
            else:
                values[field] = match.group(1)

    labeled_years = [
        match
        for match in _ACADEMIC_YEAR_RE.finditer(source_text)
        if _is_labeled_year(source_text, match.start())
    ]
    if not labeled_years:
        year_matches = list(_ACADEMIC_YEAR_RE.finditer(source_text))
        if len(year_matches) == 1:
            match = year_matches[0]
            values["academic_year"] = match.group(0)
            spans.append((match.start(), match.end()))
        elif len(year_matches) > 1:
            ambiguous_fields.add("academic_year")
            reasons.append("Plusieurs années universitaires possibles.")
            spans.extend((match.start(), match.end()) for match in year_matches)

    if "grade" not in values and "grade" not in ambiguous_fields:
        ratios = [
            match
            for match in _GRADE_RATIO_RE.finditer(source_text)
            if not any(
                start < match.end() and end > match.start()
                for start, end in spans
            )
        ]
        if len(ratios) == 1:
            match = ratios[0]
            values["grade"] = match.group(1)
            values["max_grade"] = match.group(2)
            spans.append((match.start(), match.end()))
        elif len(ratios) > 1:
            ambiguous_fields.update(("grade", "max_grade"))
            reasons.append("Plusieurs notes sous forme de fraction.")
            spans.extend((match.start(), match.end()) for match in ratios)

    code_matches = list(_LABEL_PATTERNS["course_code"].finditer(source_text))
    if code_matches:
        codes = {match.group(1).strip() for match in code_matches}
        spans.extend((match.start(), match.end()) for match in code_matches)
        if len(codes) == 1:
            values["course_code"] = code_matches[0].group(1).strip()
        else:
            ambiguous_fields.add("course_code")
            reasons.append("Plusieurs codes de matière possibles.")
    else:
        residual = _mask_spans(source_text, spans)
        code_matches = list(_COURSE_CODE_RE.finditer(residual))
        if len(code_matches) == 1:
            match = code_matches[0]
            values["course_code"] = match.group(0)
            spans.append(match.span())
        elif len(code_matches) > 1:
            ambiguous_fields.add("course_code")
            reasons.append("Plusieurs codes de matière possibles.")
            spans.extend(match.span() for match in code_matches)

    semester_matches = list(_SEMESTER_RE.finditer(source_text))
    if "semester" not in values:
        if len(semester_matches) == 1:
            values["semester"] = semester_matches[0].group(0)
            spans.append(semester_matches[0].span())
        elif len(semester_matches) > 1:
            ambiguous_fields.add("semester")
            reasons.append("Plusieurs semestres possibles.")
            spans.extend(match.span() for match in semester_matches)

    residual = _mask_spans(source_text, spans)
    residual = _COURSE_NAME_LABEL_RE.sub(" ", residual)
    residual = _NON_NAME_LABEL_RE.sub(" ", residual)
    unknown_numbers = list(_NUMBER_RE.finditer(residual))
    if unknown_numbers:
        ambiguous_fields.update(_UNLABELLED_VALUE_FIELDS)
        reasons.append(
            "Des nombres sans en-tête ou libellé ne peuvent pas être attribués."
        )
        residual = _NUMBER_RE.sub(" ", residual)

    name = _clean_course_name(residual)
    if name:
        values["course_name"] = name
    elif any(field in values for field in ("course_code", *_NUMERIC_FIELDS)):
        ambiguous_fields.add("course_name")
        reasons.append("Le nom de la matière ne peut pas être identifié.")

    has_academic_value = any(
        value
        for field, value in values.items()
        if field != "course_name"
    )
    has_explicit_course_label = _COURSE_NAME_LABEL_RE.search(source_text) is not None
    if not has_academic_value and not has_explicit_course_label and not ambiguous_fields:
        return None

    if not values and not ambiguous_fields:
        return None
    return _proposal_from_values(
        values,
        block,
        line_index,
        source_text,
        ambiguous_fields,
        reasons,
    )


def _course_evidence(
    block: ExtractedTextBlock,
    line_index: int,
    source_text: str,
) -> CourseEvidence:
    return CourseEvidence(
        source_text=source_text,
        source=block.source,
        page_number=block.page_number,
        paragraph_index=block.paragraph_index,
        table_index=block.table_index,
        row_index=block.row_index,
        line_index=line_index,
        image_bbox=block.image_bbox,
    )


def _has_ocr_transcript_header(text: str) -> bool:
    normalized = _normalize_label(text)
    return bool(
        "course code" in normalized
        and "course name" in normalized
        and re.search(r"\bcredits?\b", normalized)
        and re.search(r"\bgrade\b", normalized)
    )


def _parse_ocr_transcript_block(
    block: ExtractedTextBlock,
) -> tuple[
    list[AcademicCourseProposal],
    list[SemesterContext],
    list[AcademicYearContext],
]:
    proposals: list[AcademicCourseProposal] = []
    semester_contexts: list[SemesterContext] = []
    academic_year_contexts: list[AcademicYearContext] = []
    pending: _PendingOCRCourse | None = None

    def flush_pending() -> None:
        nonlocal pending
        if (
            pending is not None
            and pending.course_name_parts
            and pending.credits is not None
            and pending.grade is not None
        ):
            course_name = _clean_course_name(
                " ".join(pending.course_name_parts)
            )
            if course_name:
                evidence = _course_evidence(
                    block,
                    pending.first_line_index,
                    "\n".join(pending.source_lines),
                )
                proposals.append(
                    AcademicCourseProposal(
                        course_name=course_name,
                        course_code=pending.course_code,
                        grade=pending.grade,
                        max_grade=None,
                        coefficient=None,
                        credits=pending.credits,
                        hours=None,
                        semester=None,
                        academic_year=None,
                        evidence=(evidence,),
                    )
                )
        pending = None

    for line_index, raw_line in enumerate(block.text.splitlines(), start=1):
        source_text = raw_line.strip(" \r\n")
        if not source_text.strip():
            continue

        academic_year = _parse_academic_year_context(source_text)
        if academic_year is not None:
            flush_pending()
            academic_year_contexts.append(
                AcademicYearContext(
                    year=academic_year,
                    evidence=_course_evidence(block, line_index, source_text),
                )
            )
            continue

        year_match = _ISOLATED_YEAR_RE.fullmatch(source_text)
        if year_match is not None:
            flush_pending()
            academic_year_contexts.append(
                AcademicYearContext(
                    year=year_match.group(1),
                    evidence=_course_evidence(block, line_index, source_text),
                )
            )
            continue

        semester_heading = _parse_semester_heading(source_text)
        if semester_heading is not None:
            flush_pending()
            semester_contexts.append(
                SemesterContext(
                    semester=semester_heading,
                    evidence=_course_evidence(block, line_index, source_text),
                )
            )
            continue

        code_match = _AUSTRALIAN_COURSE_CODE_RE.match(source_text)
        if code_match is None:
            code_match = _COURSE_CODE_RE.match(source_text)
        if code_match is not None:
            flush_pending()
            if "course_code" in code_match.groupdict():
                course_code = code_match.group("course_code").upper()
            else:
                course_code = code_match.group(0).upper()
            remainder = source_text[code_match.end():].strip()
            pending = _PendingOCRCourse(
                course_code=course_code,
                course_name_parts=[],
                credits=None,
                grade=None,
                first_line_index=line_index,
                source_lines=[source_text],
            )
            parsed_values = _parse_ocr_credit_grade_tail(remainder)
            if parsed_values is not None:
                course_name, credits, grade = parsed_values
                if course_name:
                    pending.course_name_parts.append(course_name)
                pending.credits = credits
                pending.grade = grade
            elif remainder:
                pending.course_name_parts.append(remainder)
            continue

        if pending is None:
            continue
        if _is_non_course_line(source_text):
            flush_pending()
            continue

        values_only = _OCR_TRANSCRIPT_VALUES_ONLY_RE.fullmatch(source_text)
        if values_only is not None and pending.credits is None:
            parsed_values = _parse_ocr_credit_grade_tail(source_text)
            if parsed_values is not None:
                _, pending.credits, pending.grade = parsed_values
                pending.source_lines.append(source_text)
                continue

        parsed_values = _parse_ocr_credit_grade_tail(source_text)
        if (
            parsed_values is not None
            and pending.credits is None
            and pending.grade is None
        ):
            course_name, credits, grade = parsed_values
            if course_name:
                pending.course_name_parts.append(course_name)
            pending.credits = credits
            pending.grade = grade
        else:
            pending.course_name_parts.append(source_text)
        pending.source_lines.append(source_text)

    flush_pending()
    return proposals, semester_contexts, academic_year_contexts


def _parse_ocr_credit_grade_tail(
    line: str,
) -> tuple[str, Decimal, Decimal] | None:
    match = _OCR_TRANSCRIPT_VALUE_TAIL_RE.fullmatch(line.strip())
    if match is not None:
        course_name = match.group("course_name").strip()
        credits_value = match.group("credits")
        grade_value = match.group("grade")
    else:
        values_only = _OCR_TRANSCRIPT_VALUES_ONLY_RE.fullmatch(line.strip())
        if values_only is None:
            return None
        course_name = ""
        credits_value = values_only.group("credits")
        grade_value = values_only.group("grade")

    credits = _parse_decimal(credits_value)
    grade = _parse_decimal(grade_value)
    if (
        credits is None
        or credits <= 0
        or grade is None
        or not Decimal("0") <= grade <= Decimal("100")
    ):
        return None
    return course_name, credits, grade


def _is_labeled_year(text: str, position: int) -> bool:
    prefix = _normalize_label(text[:position])
    return any(
        label in prefix
        for label in (
            "annee universitaire",
            "annee academique",
            "academic year",
            "school year",
        )
    )


def _mask_spans(text: str, spans: list[tuple[int, int]]) -> str:
    characters = list(text)
    for start, end in spans:
        characters[start:end] = " " * (end - start)
    return "".join(characters)


def _clean_course_name(value: str) -> str | None:
    cleaned = re.sub(r"[\s:;,|/–—-]+", " ", value).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned or None


def _proposal_from_values(
    values: dict[str, str],
    block: ExtractedTextBlock,
    line_index: int,
    source_text: str,
    ambiguous_fields: set[str],
    reasons: list[str],
) -> AcademicCourseProposal | None:
    parsed: dict[str, str | Decimal | None] = {
        field: None
        for field in (
            "course_name",
            "course_code",
            "grade",
            "max_grade",
            "coefficient",
            "credits",
            "hours",
            "semester",
            "academic_year",
        )
    }
    for field, raw_value in values.items():
        value = raw_value.strip()
        if not value:
            continue
        if field in _NUMERIC_FIELDS:
            if field == "grade":
                grade, maximum, invalid = _parse_grade(value)
                parsed["grade"] = grade
                if maximum is not None:
                    if parsed["max_grade"] not in (None, maximum):
                        ambiguous_fields.add("max_grade")
                        reasons.append("Les notes maximales extraites divergent.")
                        parsed["max_grade"] = None
                    else:
                        parsed["max_grade"] = maximum
                if invalid:
                    ambiguous_fields.add("grade")
                    reasons.append(f"La valeur de {field} est ambiguë.")
            else:
                number = _parse_decimal(value)
                if number is None or number < 0:
                    ambiguous_fields.add(field)
                    reasons.append(f"La valeur de {field} est invalide ou ambiguë.")
                else:
                    parsed[field] = number
        elif field == "max_grade":
            number = _parse_decimal(value)
            if number is None or number <= 0:
                ambiguous_fields.add(field)
                reasons.append("La note maximale est invalide ou ambiguë.")
            else:
                parsed[field] = number
        elif field == "academic_year":
            year = _normalize_academic_year(value)
            if year is None:
                ambiguous_fields.add(field)
                reasons.append("Le format de l'année universitaire est ambigu.")
            else:
                parsed[field] = year
        elif field == "semester":
            parsed[field] = value
        else:
            parsed[field] = value

    grade = parsed["grade"]
    maximum = parsed["max_grade"]
    if (
        isinstance(grade, Decimal)
        and isinstance(maximum, Decimal)
        and grade > maximum
    ):
        ambiguous_fields.update(("grade", "max_grade"))
        reasons.append("La note obtenue dépasse la note maximale.")
        parsed["grade"] = None
        parsed["max_grade"] = None

    course_name = parsed["course_name"]
    course_code = parsed["course_code"]
    if not course_name:
        has_values = any(
            value is not None
            for field, value in parsed.items()
            if field != "course_name"
        )
        if not has_values and not ambiguous_fields:
            return None
        ambiguous_fields.add("course_name")
        if "Le nom de la matière ne peut pas être identifié." not in reasons:
            reasons.append("Le nom de la matière ne peut pas être identifié.")

    if not any(value is not None for value in parsed.values()) and not ambiguous_fields:
        return None

    evidence = _course_evidence(block, line_index, source_text)
    return AcademicCourseProposal(
        course_name=course_name if isinstance(course_name, str) else None,
        course_code=course_code if isinstance(course_code, str) else None,
        grade=parsed["grade"] if isinstance(parsed["grade"], Decimal) else None,
        max_grade=(
            parsed["max_grade"]
            if isinstance(parsed["max_grade"], Decimal)
            else None
        ),
        coefficient=(
            parsed["coefficient"]
            if isinstance(parsed["coefficient"], Decimal)
            else None
        ),
        credits=parsed["credits"] if isinstance(parsed["credits"], Decimal) else None,
        hours=parsed["hours"] if isinstance(parsed["hours"], Decimal) else None,
        semester=parsed["semester"] if isinstance(parsed["semester"], str) else None,
        academic_year=(
            parsed["academic_year"]
            if isinstance(parsed["academic_year"], str)
            else None
        ),
        evidence=(evidence,),
        ambiguous_fields=tuple(sorted(ambiguous_fields)),
        ambiguity_reasons=tuple(dict.fromkeys(reasons)),
    )


def _parse_grade(value: str) -> tuple[Decimal | None, Decimal | None, bool]:
    ratio = _GRADE_RATIO_RE.fullmatch(value.strip())
    if ratio:
        grade = _parse_decimal(ratio.group(1))
        maximum = _parse_decimal(ratio.group(2))
        if grade is None or maximum is None or maximum <= 0 or grade < 0:
            return None, None, True
        return grade, maximum, False
    grade = _parse_decimal(value)
    return grade, None, grade is None or grade < 0


def _parse_decimal(value: str) -> Decimal | None:
    normalized = re.sub(r"[\s\u00a0\u202f]", "", value)
    if not normalized:
        return None

    if "," in normalized and "." in normalized:
        decimal_separator = "," if normalized.rfind(",") > normalized.rfind(".") else "."
        grouping_separator = "." if decimal_separator == "," else ","
        integer_part, fractional_part = normalized.rsplit(decimal_separator, 1)
        groups = integer_part.split(grouping_separator)
        if (
            not fractional_part.isdigit()
            or not groups[0].lstrip("+-").isdigit()
            or any(len(group) != 3 or not group.isdigit() for group in groups[1:])
        ):
            return None
        normalized = "".join(groups) + "." + fractional_part
    else:
        normalized = normalized.replace(",", ".")

    if not re.fullmatch(r"[+-]?\d+(?:\.\d+)?", normalized):
        return None
    try:
        return Decimal(normalized)
    except InvalidOperation:
        return None


def _normalize_academic_year(value: str) -> str | None:
    value = value.strip()
    if re.fullmatch(r"20\d{2}", value):
        return value
    match = _ACADEMIC_YEAR_RE.fullmatch(value.strip())
    if not match:
        return None
    return f"{match.group(1)}-{match.group(2)}"


def _merge_native_ocr_duplicates(
    proposals: list[AcademicCourseProposal],
) -> tuple[AcademicCourseProposal, ...]:
    merged = list(proposals)
    discarded: set[int] = set()
    for ocr_index, ocr_candidate in enumerate(merged):
        if ocr_candidate.evidence[0].source != "pdf_ocr":
            continue
        for native_index, native_candidate in enumerate(merged):
            if (
                native_index == ocr_index
                or native_candidate.evidence[0].source != "pdf_page"
                or not _same_page(native_candidate, ocr_candidate)
                or not _same_course_identity(native_candidate, ocr_candidate)
            ):
                continue
            if _same_course_result(native_candidate, ocr_candidate):
                merged[native_index] = _combine_evidence(
                    native_candidate,
                    ocr_candidate,
                )
            elif _same_australian_transcript_identity(
                native_candidate,
                ocr_candidate,
            ):
                merged[native_index] = _combine_evidence_with_conflicts(
                    native_candidate,
                    ocr_candidate,
                )
            else:
                continue
            discarded.add(ocr_index)
            break
    return tuple(
        candidate
        for index, candidate in enumerate(merged)
        if index not in discarded
    )


def _same_course_identity(
    first: AcademicCourseProposal,
    second: AcademicCourseProposal,
) -> bool:
    first_code = _normalize_label(first.course_code or "")
    second_code = _normalize_label(second.course_code or "")
    first_name = _normalize_label(first.course_name or "")
    second_name = _normalize_label(second.course_name or "")
    return bool(
        (first_code and first_code == second_code)
        or (first_name and first_name == second_name)
    )


def _same_australian_transcript_identity(
    first: AcademicCourseProposal,
    second: AcademicCourseProposal,
) -> bool:
    return bool(
        first.grade_letter is not None
        and second.grade_letter is not None
        and _normalize_label(first.course_code or "")
        == _normalize_label(second.course_code or "")
        and first.semester == second.semester
        and first.teaching_period == second.teaching_period
    )


def _same_page(
    first: AcademicCourseProposal,
    second: AcademicCourseProposal,
) -> bool:
    return (
        first.evidence[0].page_number is not None
        and first.evidence[0].page_number == second.evidence[0].page_number
    )


def _same_course_result(
    first: AcademicCourseProposal,
    second: AcademicCourseProposal,
) -> bool:
    if not _same_course_identity(first, second):
        return False

    for field in (
        "course_name",
        "course_code",
        "grade",
        "max_grade",
        "coefficient",
        "credits",
        "hours",
        "semester",
        "academic_year",
        "grade_letter",
        "teaching_period",
    ):
        first_value = getattr(first, field)
        second_value = getattr(second, field)
        if first_value is not None and second_value is not None:
            if first_value != second_value:
                return False
    return True


def _combine_evidence_with_conflicts(
    native: AcademicCourseProposal,
    ocr: AcademicCourseProposal,
) -> AcademicCourseProposal:
    fields = (
        "course_name",
        "course_code",
        "grade",
        "grade_letter",
        "credits",
        "semester",
        "teaching_period",
    )
    conflicts = {
        field
        for field in fields
        if getattr(native, field) is not None
        and getattr(ocr, field) is not None
        and getattr(native, field) != getattr(ocr, field)
    }
    combined = _combine_evidence(native, ocr)
    if not conflicts:
        return combined
    return replace(
        combined,
        ambiguous_fields=tuple(
            sorted(set(combined.ambiguous_fields) | conflicts)
        ),
        ambiguity_reasons=tuple(
            dict.fromkeys(
                combined.ambiguity_reasons
                + (
                    "Les valeurs OCR divergent; les valeurs du texte natif "
                    "sont conservées.",
                )
            )
        ),
    )


def _combine_evidence(
    native: AcademicCourseProposal,
    ocr: AcademicCourseProposal,
) -> AcademicCourseProposal:
    merged_fields = {
        field: getattr(native, field)
        if getattr(native, field) is not None
        else getattr(ocr, field)
        for field in (
            "course_name",
            "course_code",
            "grade",
            "max_grade",
            "coefficient",
            "credits",
            "hours",
            "semester",
            "academic_year",
            "grade_letter",
            "teaching_period",
        )
    }
    return replace(
        native,
        **merged_fields,
        evidence=native.evidence + ocr.evidence,
        ambiguous_fields=tuple(
            sorted(set(native.ambiguous_fields) | set(ocr.ambiguous_fields))
        ),
        ambiguity_reasons=tuple(
            dict.fromkeys(native.ambiguity_reasons + ocr.ambiguity_reasons)
        ),
    )


_DESCRIPTION_SECTION_RE = re.compile(
    r"^\s*(?:course\s+description|description|contenu|content|syllabus|"
    r"objectifs?(?:\s+p[eé]dagogiques?)?|course\s+objectives?|objectives?)"
    r"\s*[:=]\s*(?P<rest>.*)$",
    re.IGNORECASE,
)
_COMPETENCIES_SECTION_RE = re.compile(
    r"^\s*(?:comp[eé]tences?(?:\s+vis[eé]es?)?|competencies|skills|"
    r"acquis\s+d['’]apprentissage|learning\s+outcomes?)"
    r"\s*[:=]\s*(?P<rest>.*)$",
    re.IGNORECASE,
)
_COURSE_HEADER_LABEL_RE = re.compile(
    r"^\s*(?:mati[eè]re|cours|course(?:\s+name)?|subject|module|intitul[eé])"
    r"\s*[:=]\s*(?P<title>.+?)\s*$",
    re.IGNORECASE,
)
_CODE_PREFIX_HEADER_RE = re.compile(
    r"^\s*(?P<code>[A-Z]{2,}[-]?\d{2,}[A-Z0-9-]*)\s*[:\-–—]\s*(?P<title>.+?)\s*$",
    re.IGNORECASE,
)
_TITLE_WITH_PAREN_CODE_RE = re.compile(
    r"^(?P<title>.+?)\s*\(\s*(?P<code>[A-Z]{2,}[-]?\d{2,}[A-Z0-9-]*)\s*\)\s*$",
    re.IGNORECASE,
)
_BULLET_PREFIX_RE = re.compile(r"^\s*(?:[-*•]+|\d+[.)])\s*")


@dataclass
class _PendingDescriptionCourse:
    course_name: str | None
    course_code: str | None
    credits: Decimal | None
    hours: Decimal | None
    description_parts: list[str]
    competencies: list[str]
    evidence: list[CourseEvidence]
    active_section: str | None = None


def _parse_course_description_blocks(
    blocks: Iterable[ExtractedTextBlock],
) -> tuple[AcademicCourseProposal, ...]:
    courses: list[_PendingDescriptionCourse] = []
    current: _PendingDescriptionCourse | None = None

    def start_new_course(
        name: str | None,
        code: str | None,
        evidence: CourseEvidence,
    ) -> _PendingDescriptionCourse:
        nonlocal current
        if current is not None:
            courses.append(current)
        current = _PendingDescriptionCourse(
            course_name=name,
            course_code=code,
            credits=None,
            hours=None,
            description_parts=[],
            competencies=[],
            evidence=[evidence],
            active_section=None,
        )
        return current

    for block in blocks:
        lines_in_block = [
            (line_index, raw_line.strip(" \r\n"))
            for line_index, raw_line in enumerate(block.text.splitlines(), start=1)
        ]
        non_empty = [
            (line_index, text) for line_index, text in lines_in_block if text
        ]
        for idx, (line_index, source_text) in enumerate(non_empty):
            next_text = (
                non_empty[idx + 1][1] if idx + 1 < len(non_empty) else None
            )
            evidence = _course_evidence(block, line_index, source_text)

            header_match = _COURSE_HEADER_LABEL_RE.match(source_text)
            if header_match is not None:
                name, code = _split_title_and_code(header_match.group("title"))
                if (
                    current is not None
                    and current.course_name is None
                    and current.course_code is not None
                    and not current.description_parts
                    and not current.competencies
                    and (code is None or code == current.course_code)
                ):
                    current.course_name = name
                    current.evidence.append(evidence)
                else:
                    start_new_course(name, code, evidence)
                continue

            code_header_match = _CODE_PREFIX_HEADER_RE.match(source_text)
            if code_header_match is not None:
                start_new_course(
                    _clean_course_name(code_header_match.group("title")),
                    code_header_match.group("code").upper(),
                    evidence,
                )
                continue

            code_match = _LABEL_PATTERNS["course_code"].fullmatch(source_text)
            if code_match is not None:
                code_value = code_match.group(1).strip().upper()
                if current is None or (
                    current.course_code is not None
                    and current.course_code != code_value
                    and (current.description_parts or current.competencies)
                ):
                    start_new_course(None, code_value, evidence)
                else:
                    current.course_code = code_value
                    current.evidence.append(evidence)
                current.active_section = None
                continue

            desc_match = _DESCRIPTION_SECTION_RE.match(source_text)
            if desc_match is not None:
                if current is None:
                    continue
                current.active_section = "description"
                current.evidence.append(evidence)
                rest = desc_match.group("rest").strip()
                if rest:
                    current.description_parts.append(rest)
                continue

            comp_match = _COMPETENCIES_SECTION_RE.match(source_text)
            if comp_match is not None:
                if current is None:
                    continue
                current.active_section = "competencies"
                current.evidence.append(evidence)
                rest = comp_match.group("rest").strip()
                if rest:
                    current.competencies.extend(_split_competencies(rest))
                continue

            if _looks_like_unlabeled_course_title(source_text, next_text):
                name, code = _split_title_and_code(source_text)
                start_new_course(name, code, evidence)
                continue

            if current is None:
                continue

            credits_match = _LABEL_PATTERNS["credits"].fullmatch(source_text)
            if credits_match is not None:
                parsed_credits = _parse_decimal(credits_match.group(1))
                if parsed_credits is not None and parsed_credits >= 0:
                    current.credits = parsed_credits
                    current.evidence.append(evidence)
                continue

            hours_match = _LABEL_PATTERNS["hours"].fullmatch(source_text)
            if hours_match is not None:
                parsed_hours = _parse_decimal(hours_match.group(1))
                if parsed_hours is not None and parsed_hours >= 0:
                    current.hours = parsed_hours
                    current.evidence.append(evidence)
                continue

            if current.active_section == "description":
                current.description_parts.append(source_text)
                current.evidence.append(evidence)
            elif current.active_section == "competencies":
                current.competencies.extend(_split_competencies(source_text))
                current.evidence.append(evidence)

    if current is not None:
        courses.append(current)

    proposals: list[AcademicCourseProposal] = []
    for item in courses:
        description = " ".join(
            part.strip() for part in item.description_parts if part.strip()
        ).strip() or None
        competencies = tuple(dict.fromkeys(item.competencies))
        if not item.course_name and not item.course_code:
            continue
        if description is None and not competencies:
            continue
        proposals.append(
            AcademicCourseProposal(
                course_name=item.course_name,
                course_code=item.course_code,
                grade=None,
                max_grade=None,
                coefficient=None,
                credits=item.credits,
                hours=item.hours,
                semester=None,
                academic_year=None,
                evidence=tuple(item.evidence),
                description=description,
                competencies=competencies,
            )
        )
    return tuple(proposals)


def _split_title_and_code(raw_title: str) -> tuple[str | None, str | None]:
    paren_match = _TITLE_WITH_PAREN_CODE_RE.match(raw_title.strip())
    if paren_match is not None:
        return (
            _clean_course_name(paren_match.group("title")),
            paren_match.group("code").upper(),
        )
    return _clean_course_name(raw_title), None


def _looks_like_unlabeled_course_title(
    line: str,
    next_line: str | None,
) -> bool:
    if next_line is None or len(line) > 120 or line.endswith("."):
        return False
    if _BULLET_PREFIX_RE.match(line) or _is_non_course_line(line):
        return False
    if any(
        pattern.fullmatch(line) is not None
        for pattern in (
            _LABEL_PATTERNS["credits"],
            _LABEL_PATTERNS["hours"],
        )
    ):
        return False
    return bool(
        _DESCRIPTION_SECTION_RE.match(next_line)
        or _COMPETENCIES_SECTION_RE.match(next_line)
        or _LABEL_PATTERNS["course_code"].fullmatch(next_line)
    )


def _split_competencies(raw_text: str) -> list[str]:
    cleaned = _BULLET_PREFIX_RE.sub("", raw_text).strip()
    if not cleaned:
        return []
    if ";" in cleaned:
        return [part.strip() for part in cleaned.split(";") if part.strip()]
    if "," in cleaned:
        parts = [part.strip() for part in cleaned.split(",") if part.strip()]
        if (
            len(parts) >= 2
            and not cleaned.endswith(".")
            and all(len(part.split()) <= 4 for part in parts)
        ):
            return parts
    return [cleaned]
