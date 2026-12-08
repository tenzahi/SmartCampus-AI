import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from difflib import SequenceMatcher
from typing import Any, Iterable, Mapping

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import SmartCampusException
from app.db.models import EquivalenceDocument, ExtractedCourse
from app.services.equivalence_service import EquivalenceService
from app.services.formation_service import FormationService
from app.services.matiere_service import MatiereService
from app.services.programme_pedagogique_service import (
    ProgrammePedagogiqueService,
)


BASE_WEIGHTS = {
    "content": 0.50,
    "competencies": 0.20,
    "credits": 0.15,
    "hours": 0.15,
}
PARTIAL_MATCH_THRESHOLD = 45.0
MATCH_THRESHOLD = 80.0
MIN_CONTENT_SIMILARITY = 35.0
MAX_CATALOGUE_COURSES = 500
DECISION_NOTICE = (
    "Résultat indicatif uniquement. La décision finale appartient à un "
    "responsable humain."
)
METHODOLOGY = (
    "La similarité textuelle est le maximum entre SequenceMatcher et le "
    "Jaccard des mots après normalisation de casse et d'accents. Si les deux "
    "descriptions existent, le contenu combine nom (65 %) et description "
    "(35 %). Le score par matière est la moyenne pondérée des critères "
    "disponibles; les poids absents sont renormalisés. Le score global est "
    "pondéré par les crédits officiels positifs, sinon chaque matière vaut "
    "un. L'affectation un-à-un est gloutonne par score décroissant. Les "
    "scores numériques utilisent l'écart relatif à la plus grande valeur. "
    "Seuils: contenu >= 35, partiel >= 45 et correspondance >= 80."
)
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)


@dataclass(frozen=True)
class _ScoredPair:
    candidate_index: int
    official_index: int
    score: float | None
    content_score: float | None
    criteria: list[dict[str, Any]]
    status: str


class EquivalenceComparisonService:
    @staticmethod
    def compare_for_user(
        db: Session,
        request_id: int,
        user_id: int,
        programme_pedagogique_id: int,
    ) -> dict[str, Any]:
        equivalence_request = EquivalenceService.get_for_user(
            db,
            request_id,
            user_id,
        )
        if equivalence_request is None:
            raise SmartCampusException(
                "Dossier d'équivalence introuvable.",
                status_code=404,
            )

        programme = ProgrammePedagogiqueService.get_programme_pedagogique_by_id(
            programme_pedagogique_id,
            db=db,
        )
        if programme is None:
            raise SmartCampusException(
                "Programme pédagogique introuvable.",
                status_code=404,
            )
        if not programme.get("actif", False):
            raise SmartCampusException(
                "Le programme pédagogique sélectionné est inactif.",
                status_code=409,
            )

        parent_programme = FormationService.get_formation_by_id(
            programme["programme_id"],
            db=db,
        )
        if parent_programme is None:
            raise SmartCampusException(
                "Le programme pédagogique ne possède pas de formation parent.",
                status_code=409,
            )

        programme_name = str(programme.get("nom") or "")
        parent_name = str(parent_programme.get("nom") or "")
        programme_context = " ".join(
            (
                programme_name,
                str(programme.get("niveau_etude") or ""),
                parent_name,
                str(parent_programme.get("niveau") or ""),
            )
        )
        official_courses = MatiereService.list_matieres(
            programme_pedagogique_id=programme_pedagogique_id,
            actif=True,
            skip=0,
            limit=MAX_CATALOGUE_COURSES,
            db=db,
        )
        catalogue_values = [
            programme.get("nom"),
            programme.get("niveau_etude"),
            programme.get("description"),
            programme.get("annee_academique"),
            parent_programme.get("nom"),
            parent_programme.get("niveau"),
            parent_programme.get("description"),
            parent_programme.get("etablissement"),
        ]
        for official_course in official_courses:
            catalogue_values.extend(
                official_course.get(key)
                for key in (
                    "nom",
                    "code",
                    "description",
                    "competences",
                    "competencies",
                )
            )
        if _contains_demo_marker(*catalogue_values):
            raise SmartCampusException(
                "Le catalogue sélectionné est identifié comme une donnée de "
                "démonstration; aucune comparaison académique n'est produite.",
                status_code=409,
            )
        if not _is_engineering_programme(programme_context):
            raise SmartCampusException(
                "Le programme sélectionné n'est pas identifié comme un cycle "
                "ingénieur.",
                status_code=422,
            )

        document_statuses = list(
            db.execute(
                select(
                    EquivalenceDocument.document_type,
                    EquivalenceDocument.status,
                ).where(
                    EquivalenceDocument.request_id == equivalence_request.id
                )
            ).all()
        )
        candidate_statement = (
            select(ExtractedCourse)
            .join(
                EquivalenceDocument,
                EquivalenceDocument.id == ExtractedCourse.document_id,
            )
            .where(
                EquivalenceDocument.request_id == equivalence_request.id,
                EquivalenceDocument.document_type == "transcript",
                EquivalenceDocument.status == "extracted",
            )
            .order_by(ExtractedCourse.id)
        )
        transcript_courses = list(db.scalars(candidate_statement).all())
        description_statement = (
            select(ExtractedCourse)
            .join(
                EquivalenceDocument,
                EquivalenceDocument.id == ExtractedCourse.document_id,
            )
            .where(
                EquivalenceDocument.request_id == equivalence_request.id,
                EquivalenceDocument.document_type == "course_description",
                EquivalenceDocument.status == "extracted",
            )
            .order_by(ExtractedCourse.id)
        )
        description_courses = list(db.scalars(description_statement).all())
        candidate_courses, enrichment_warnings = (
            _enrich_candidates_from_descriptions(
                transcript_courses,
                description_courses,
            )
        )

        result = EquivalenceComparisonService.compare_course_sets(
            request_id=equivalence_request.id,
            programme_pedagogique_id=programme_pedagogique_id,
            programme_name=programme_name,
            academic_year=programme.get("annee_academique"),
            candidate_courses=candidate_courses,
            official_courses=official_courses,
        )
        if any(
            document_type == "transcript" and document_status != "extracted"
            for document_type, document_status in document_statuses
        ):
            result["warnings"].append(
                "Les relevés de notes non extraits avec succès ont été "
                "ignorés."
            )
        if any(
            document_type == "course_description"
            and document_status != "extracted"
            for document_type, document_status in document_statuses
        ):
            result["warnings"].append(
                "Les descriptifs non extraits avec succès ont été ignorés."
            )
        result["warnings"].extend(enrichment_warnings)
        return result

    @staticmethod
    def compare_course_sets(
        request_id: int,
        programme_pedagogique_id: int,
        programme_name: str,
        academic_year: str | None,
        candidate_courses: Iterable[Any],
        official_courses: Iterable[Any],
    ) -> dict[str, Any]:
        all_candidates = [
            _candidate_course_view(course) for course in candidate_courses
        ]
        candidates = [candidate for candidate in all_candidates if candidate["name"]]
        incomplete_candidates = [
            candidate for candidate in all_candidates if not candidate["name"]
        ]
        official = [
            _official_course_view(course) for course in official_courses
        ]
        warnings = [DECISION_NOTICE]
        warnings.append(
            "La provenance des matières du catalogue n'est pas enregistrée; "
            "leur caractère officiel doit être vérifié avant toute décision."
        )
        if incomplete_candidates:
            warnings.append(
                f"{len(incomplete_candidates)} ligne(s) candidate(s) sans "
                "nom ont été exclues des correspondances."
            )

        if not official:
            warnings.append(
                "Aucune matière active n'est disponible dans le catalogue "
                "sélectionné; aucun score n'est calculé."
            )
            return _empty_result(
                request_id,
                programme_pedagogique_id,
                programme_name,
                academic_year,
                "insufficient_catalogue",
                all_candidates,
                warnings,
            )

        if not candidates:
            warnings.append(
                "Aucune matière candidate avec un nom exploitable n'est "
                "disponible pour ce dossier."
            )
            comparisons = [
                _unassessed_official_course(course)
                for course in official
            ]
            status = (
                "insufficient_candidate_data"
                if incomplete_candidates
                else "no_candidate_courses"
            )
            return {
                **_result_metadata(
                    request_id,
                    programme_pedagogique_id,
                    programme_name,
                    academic_year,
                    status,
                    len(all_candidates),
                    len(official),
                    warnings,
                ),
                "overall_score": None,
                "matched_count": 0,
                "partial_count": 0,
                "missing_count": 0,
                "comparisons": comparisons,
                "unmatched_candidate_courses": [],
                "incomplete_candidate_courses": [
                    _unmatched_candidate(course)
                    for course in incomplete_candidates
                ],
            }

        pairs = [
            _score_pair(candidate_index, official_index, candidate, subject)
            for candidate_index, candidate in enumerate(candidates)
            for official_index, subject in enumerate(official)
        ]
        assignments: dict[int, _ScoredPair] = {}
        used_candidates: set[int] = set()
        eligible_pairs = sorted(
            (
                pair
                for pair in pairs
                if pair.status in {"matched", "partial"}
            ),
            key=lambda pair: (
                -pair.score,
                pair.official_index,
                pair.candidate_index,
            ),
        )
        for pair in eligible_pairs:
            if (
                pair.official_index not in assignments
                and pair.candidate_index not in used_candidates
            ):
                assignments[pair.official_index] = pair
                used_candidates.add(pair.candidate_index)

        comparisons: list[dict[str, Any]] = []
        insufficient_count = 0
        matched_count = 0
        partial_count = 0
        missing_count = 0
        for official_index, subject in enumerate(official):
            assigned = assignments.get(official_index)
            if assigned is not None:
                candidate = candidates[assigned.candidate_index]
                comparisons.append(
                    _assigned_comparison(subject, candidate, assigned)
                )
                if assigned.status == "matched":
                    matched_count += 1
                else:
                    partial_count += 1
                continue

            subject_pairs = [
                pair for pair in pairs if pair.official_index == official_index
            ]
            best_pair = max(
                subject_pairs,
                key=lambda pair: (
                    pair.score if pair.score is not None else -1.0
                ),
            )
            if best_pair.score is None:
                insufficient_count += 1
                comparisons.append(
                    _unassessed_official(
                        subject,
                        best_pair,
                        candidates,
                        "Les données disponibles ne permettent pas "
                        "d'identifier une matière candidate comparable.",
                    )
                )
                continue

            missing_count += 1
            closest = candidates[best_pair.candidate_index]
            comparisons.append(
                _missing_comparison(
                    subject,
                    best_pair,
                    closest,
                    best_pair.status in {"matched", "partial"},
                )
            )

        if not any(candidate["competencies"] for candidate in candidates) or not any(
            subject["competencies"] for subject in official
        ):
            warnings.append(
                "Les compétences ne sont pas explicitement structurées des "
                "deux côtés; ce critère est exclu du score."
            )
        if any(
            candidate["correction_status"] == "pending"
            for candidate in candidates
        ):
            warnings.append(
                "Certaines matières candidates sont encore en attente de "
                "vérification; leurs correspondances doivent être validées."
            )
        if not any(
            candidate["description"] for candidate in candidates
        ) or not any(subject["description"] for subject in official):
            warnings.append(
                "Une description pédagogique comparable est absente; le "
                "critère de contenu repose alors sur les noms des matières."
            )
        if insufficient_count:
            warnings.append(
                "Des matières officielles ne disposent pas de données "
                "comparables; le score global n'est pas calculé."
            )

        overall_score = (
            None
            if insufficient_count
            else _weighted_overall_score(comparisons, official)
        )
        status = (
            "insufficient_candidate_data"
            if insufficient_count
            else "compared"
        )
        unmatched = [
            _unmatched_candidate(candidate)
            for index, candidate in enumerate(candidates)
            if index not in used_candidates
        ]
        return {
            **_result_metadata(
                request_id,
                programme_pedagogique_id,
                programme_name,
                academic_year,
                status,
                len(all_candidates),
                len(official),
                warnings,
            ),
            "overall_score": overall_score,
            "matched_count": matched_count,
            "partial_count": partial_count,
            "missing_count": missing_count,
            "comparisons": comparisons,
            "unmatched_candidate_courses": unmatched,
            "incomplete_candidate_courses": [
                _unmatched_candidate(candidate)
                for candidate in incomplete_candidates
            ],
        }


def _result_metadata(
    request_id: int,
    programme_pedagogique_id: int,
    programme_name: str,
    academic_year: str | None,
    status: str,
    candidate_count: int,
    official_count: int,
    warnings: list[str],
) -> dict[str, Any]:
    return {
        "request_id": request_id,
        "programme_pedagogique_id": programme_pedagogique_id,
        "programme_name": programme_name,
        "academic_year": academic_year,
        "status": status,
        "candidate_course_count": candidate_count,
        "official_course_count": official_count,
        "criterion_weights": dict(BASE_WEIGHTS),
        "methodology": METHODOLOGY,
        "warnings": warnings,
        "decision_notice": DECISION_NOTICE,
    }


def _empty_result(
    request_id: int,
    programme_pedagogique_id: int,
    programme_name: str,
    academic_year: str | None,
    status: str,
    candidates: list[dict[str, Any]],
    warnings: list[str],
) -> dict[str, Any]:
    usable_candidates = [candidate for candidate in candidates if candidate["name"]]
    incomplete_candidates = [
        candidate for candidate in candidates if not candidate["name"]
    ]
    return {
        **_result_metadata(
            request_id,
            programme_pedagogique_id,
            programme_name,
            academic_year,
            status,
            len(candidates),
            0,
            warnings,
        ),
        "overall_score": None,
        "matched_count": 0,
        "partial_count": 0,
        "missing_count": 0,
        "comparisons": [],
        "unmatched_candidate_courses": [
            _unmatched_candidate(course) for course in usable_candidates
        ],
        "incomplete_candidate_courses": [
            _unmatched_candidate(course) for course in incomplete_candidates
        ],
    }


def _candidate_course_view(course: Any) -> dict[str, Any]:
    extracted_data = _value(course, "extracted_data", {})
    if not isinstance(extracted_data, Mapping):
        extracted_data = {}
    return {
        "id": _value(course, "id"),
        "name": _clean_text(_value(course, "course_name")),
        "code": _clean_text(_value(course, "course_code")),
        "credits": _number(_value(course, "credits")),
        "hours": _number(_value(course, "hours")),
        "description": _clean_text(
            extracted_data.get("description")
            or extracted_data.get("content")
        ),
        "competencies": _clean_text(
            extracted_data.get("competencies")
            or extracted_data.get("skills")
        ),
        "correction_status": _value(course, "correction_status"),
    }


def _official_course_view(course: Any) -> dict[str, Any]:
    return {
        "id": _value(course, "id"),
        "name": _clean_text(_value(course, "nom")),
        "code": _clean_text(_value(course, "code")),
        "credits": _number(_value(course, "credits")),
        "hours": _number(_value(course, "volume_horaire")),
        "description": _clean_text(_value(course, "description")),
        "competencies": _clean_text(
            _value(course, "competences")
            or _value(course, "competencies")
        ),
    }


def _enrich_candidates_from_descriptions(
    transcript_courses: list[Any],
    description_courses: list[Any],
) -> tuple[list[dict[str, Any]], list[str]]:
    candidates: list[dict[str, Any]] = []
    usable_descriptions: list[tuple[dict[str, Any], dict[str, Any]]] = []
    warnings: list[str] = []
    for course in description_courses:
        view = _candidate_course_view(course)
        data = _value(course, "extracted_data", {})
        data = dict(data) if isinstance(data, Mapping) else {}
        detail = {
            key: data[key]
            for key in ("description", "content", "competencies", "skills")
            if _clean_text(data.get(key))
        }
        if detail and (view["code"] or view["name"]):
            usable_descriptions.append((view, detail))

    enriched_count = 0
    for course in transcript_courses:
        view = _candidate_course_view(course)
        source_data = _value(course, "extracted_data", {})
        extracted_data = (
            dict(source_data) if isinstance(source_data, Mapping) else {}
        )
        matching = _matching_description_courses(
            view,
            usable_descriptions,
        )
        if len(matching) > 1:
            warnings.append(
                "Plusieurs descriptifs correspondent à une même matière; "
                "aucun descriptif ambigu n'a été fusionné."
            )
        elif matching:
            _, detail = matching[0]
            for key, value in detail.items():
                if not _clean_text(extracted_data.get(key)):
                    extracted_data[key] = value
            enriched_count += 1
        candidates.append(
            {
                "id": view["id"],
                "course_name": view["name"],
                "course_code": view["code"],
                "credits": view["credits"],
                "hours": view["hours"],
                "grade": _value(course, "grade"),
                "correction_status": view["correction_status"],
                "extracted_data": extracted_data,
            }
        )

    if description_courses and not enriched_count:
        warnings.append(
            "Les documents de descriptif n'ont fourni aucune description ou "
            "compétence exploitable associable sans ambiguïté aux matières "
            "du relevé."
        )
    elif not description_courses:
        warnings.append(
            "Aucun document de descriptif extrait n'est disponible pour "
            "compléter les descriptions ou compétences du relevé."
        )
    return candidates, list(dict.fromkeys(warnings))


def _matching_description_courses(
    transcript: dict[str, Any],
    descriptions: list[tuple[dict[str, Any], dict[str, Any]]],
) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    transcript_code = _normalize_text(transcript["code"] or "")
    if transcript_code:
        by_code = [
            item
            for item in descriptions
            if _normalize_text(item[0]["code"] or "") == transcript_code
        ]
        if by_code:
            return by_code

    transcript_name = _normalize_text(transcript["name"] or "")
    if not transcript_name:
        return []
    return [
        item
        for item in descriptions
        if _normalize_text(item[0]["name"] or "") == transcript_name
    ]


def _contains_demo_marker(*values: Any) -> bool:
    markers = {"demo", "demonstration", "demonstrations"}
    for value in values:
        if isinstance(value, (list, tuple, set)):
            if _contains_demo_marker(*value):
                return True
        elif isinstance(value, str):
            if any(
                token in markers
                for token in _TOKEN_RE.findall(_normalize_text(value))
            ):
                return True
    return False


def _score_pair(
    candidate_index: int,
    official_index: int,
    candidate: dict[str, Any],
    official: dict[str, Any],
) -> _ScoredPair:
    criteria: list[dict[str, Any]] = []
    content_score: float | None = None
    if candidate["name"] and official["name"]:
        name_score = _text_similarity(candidate["name"], official["name"])
        candidate_description = candidate["description"]
        official_description = official["description"]
        if candidate_description and official_description:
            description_score = _text_similarity(
                candidate_description,
                official_description,
            )
            content_score = round(
                0.65 * name_score + 0.35 * description_score,
                2,
            )
            content_explanation = (
                f"Similarité du nom {name_score:.1f}/100 et des descriptions "
                f"{description_score:.1f}/100 (65 % / 35 %)."
            )
        else:
            content_score = name_score
            content_explanation = (
                f"Similarité textuelle des noms: {name_score:.1f}/100; "
                "une description pédagogique comparable n'est pas disponible."
            )
    else:
        content_explanation = (
            "Nom de matière absent d'au moins un côté; le contenu n'est pas "
            "évaluable."
        )
    criteria.append(
        _criterion("content", content_score, content_explanation)
    )

    competencies_score: float | None = None
    if candidate["competencies"] and official["competencies"]:
        competencies_score = _text_similarity(
            candidate["competencies"],
            official["competencies"],
        )
        competencies_explanation = (
            "Similarité textuelle des compétences explicitement fournies."
        )
    else:
        competencies_explanation = (
            "Compétences explicites absentes d'au moins un côté; critère "
            "exclu du score."
        )
    criteria.append(
        _criterion(
            "competencies",
            competencies_score,
            competencies_explanation,
        )
    )

    credits_score, credits_explanation = _numeric_similarity(
        candidate["credits"],
        official["credits"],
        "crédits",
    )
    criteria.append(_criterion("credits", credits_score, credits_explanation))
    hours_score, hours_explanation = _numeric_similarity(
        candidate["hours"],
        official["hours"],
        "volume horaire",
    )
    criteria.append(_criterion("hours", hours_score, hours_explanation))

    available = [
        criterion
        for criterion in criteria
        if criterion["score"] is not None
    ]
    weight_total = sum(BASE_WEIGHTS[item["criterion"]] for item in available)
    for criterion in criteria:
        criterion["effective_weight"] = (
            BASE_WEIGHTS[criterion["criterion"]] / weight_total
            if criterion["score"] is not None and weight_total
            else 0.0
        )
    score = (
        round(
            sum(
                item["score"] * BASE_WEIGHTS[item["criterion"]]
                for item in available
            )
            / weight_total,
            2,
        )
        if weight_total
        else None
    )
    if content_score is None:
        status = "insufficient_data"
    elif content_score < MIN_CONTENT_SIMILARITY:
        status = "missing"
    elif score is not None and score >= MATCH_THRESHOLD:
        status = "matched"
    elif score is not None and score >= PARTIAL_MATCH_THRESHOLD:
        status = "partial"
    else:
        status = "missing"
    return _ScoredPair(
        candidate_index=candidate_index,
        official_index=official_index,
        score=score,
        content_score=content_score,
        criteria=criteria,
        status=status,
    )


def _criterion(
    name: str,
    score: float | None,
    explanation: str,
) -> dict[str, Any]:
    return {
        "criterion": name,
        "score": score,
        "base_weight": BASE_WEIGHTS[name],
        "explanation": explanation,
    }


def _numeric_similarity(
    candidate: Decimal | None,
    official: Decimal | None,
    label: str,
) -> tuple[float | None, str]:
    if candidate is None or official is None:
        return None, f"{label.capitalize()} absent d'au moins un côté."
    denominator = max(abs(candidate), abs(official), Decimal("1"))
    difference = abs(candidate - official)
    score = max(
        Decimal("0"),
        Decimal("100") * (Decimal("1") - difference / denominator),
    )
    return (
        round(float(score), 2),
        f"{label.capitalize()}: candidat={candidate}, programme={official}; "
        "écart relatif à la plus grande valeur.",
    )


def _assigned_comparison(
    official: dict[str, Any],
    candidate: dict[str, Any],
    pair: _ScoredPair,
) -> dict[str, Any]:
    explanation = (
        "Correspondance indicative retenue par affectation un-à-un; "
        "les poids des critères indisponibles ont été redistribués "
        "proportionnellement."
    )
    return {
        "official_course_id": official["id"],
        "official_course_code": official["code"],
        "official_course_name": official["name"],
        "official_credits": (
            float(official["credits"])
            if official["credits"] is not None
            else None
        ),
        "official_hours": (
            float(official["hours"])
            if official["hours"] is not None
            else None
        ),
        "candidate_course_id": candidate["id"],
        "candidate_course_code": candidate["code"],
        "candidate_course_name": candidate["name"],
        "candidate_credits": (
            float(candidate["credits"])
            if candidate["credits"] is not None
            else None
        ),
        "candidate_hours": (
            float(candidate["hours"])
            if candidate["hours"] is not None
            else None
        ),
        "closest_candidate_course_id": candidate["id"],
        "status": pair.status,
        "score": pair.score,
        "closest_candidate_score": pair.score,
        "closest_candidate_content_score": pair.content_score,
        "criteria": pair.criteria,
        "explanation": explanation,
    }


def _missing_comparison(
    official: dict[str, Any],
    best_pair: _ScoredPair,
    closest_candidate: dict[str, Any],
    already_assigned: bool,
) -> dict[str, Any]:
    if already_assigned:
        reason = (
            "Le candidat le plus proche est déjà affecté à une autre matière "
            "officielle plus similaire."
        )
    elif (
        best_pair.content_score is not None
        and best_pair.content_score < MIN_CONTENT_SIMILARITY
    ):
        reason = (
            f"La similarité de contenu ({best_pair.content_score:.1f}/100) "
            f"est sous le minimum de {MIN_CONTENT_SIMILARITY:.0f}/100."
        )
    else:
        reason = (
            f"La meilleure similarité ({best_pair.score:.1f}/100) est sous "
            f"le seuil partiel de {PARTIAL_MATCH_THRESHOLD:.0f}/100."
        )
    return {
        "official_course_id": official["id"],
        "official_course_code": official["code"],
        "official_course_name": official["name"],
        "official_credits": (
            float(official["credits"])
            if official["credits"] is not None
            else None
        ),
        "official_hours": (
            float(official["hours"])
            if official["hours"] is not None
            else None
        ),
        "candidate_course_id": None,
        "candidate_course_code": None,
        "candidate_course_name": None,
        "candidate_credits": None,
        "candidate_hours": None,
        "closest_candidate_course_id": closest_candidate["id"],
        "status": "missing",
        "score": 0.0,
        "closest_candidate_score": best_pair.score,
        "closest_candidate_content_score": best_pair.content_score,
        "criteria": best_pair.criteria,
        "explanation": reason,
    }


def _unassessed_official_course(official: dict[str, Any]) -> dict[str, Any]:
    return _unassessed_official(
        official,
        None,
        [],
        "Aucune matière candidate exploitable n'est disponible.",
    )


def _unassessed_official(
    official: dict[str, Any],
    best_pair: _ScoredPair | None,
    candidates: list[dict[str, Any]],
    explanation: str,
) -> dict[str, Any]:
    candidate = (
        candidates[best_pair.candidate_index]
        if best_pair is not None
        else None
    )
    return {
        "official_course_id": official["id"],
        "official_course_code": official["code"],
        "official_course_name": official["name"],
        "official_credits": (
            float(official["credits"])
            if official["credits"] is not None
            else None
        ),
        "official_hours": (
            float(official["hours"])
            if official["hours"] is not None
            else None
        ),
        "candidate_course_id": None,
        "candidate_course_code": None,
        "candidate_course_name": None,
        "candidate_credits": None,
        "candidate_hours": None,
        "closest_candidate_course_id": (
            candidate["id"] if candidate is not None else None
        ),
        "status": "insufficient_data",
        "score": None,
        "closest_candidate_score": (
            best_pair.score if best_pair is not None else None
        ),
        "closest_candidate_content_score": (
            best_pair.content_score if best_pair is not None else None
        ),
        "criteria": best_pair.criteria if best_pair is not None else [],
        "explanation": explanation,
    }


def _unmatched_candidate(candidate: dict[str, Any]) -> dict[str, Any]:
    return {
        "candidate_course_id": candidate["id"],
        "course_code": candidate["code"],
        "course_name": candidate["name"],
        "credits": (
            float(candidate["credits"])
            if candidate["credits"] is not None
            else None
        ),
        "hours": (
            float(candidate["hours"])
            if candidate["hours"] is not None
            else None
        ),
        "correction_status": candidate["correction_status"],
    }


def _weighted_overall_score(
    comparisons: list[dict[str, Any]],
    official: list[dict[str, Any]],
) -> float | None:
    weighted_scores: list[tuple[float, Decimal]] = []
    for comparison, course in zip(comparisons, official):
        score = comparison["score"]
        if score is None:
            return None
        credits = course["credits"]
        weight = credits if credits is not None and credits > 0 else Decimal("1")
        weighted_scores.append((score, weight))
    if not weighted_scores:
        return None
    total_weight = sum((weight for _, weight in weighted_scores), Decimal("0"))
    weighted_score = sum(
        (Decimal(str(score)) * weight for score, weight in weighted_scores),
        Decimal("0"),
    ) / total_weight
    return round(float(weighted_score), 2)


def _value(record: Any, key: str, default: Any = None) -> Any:
    if isinstance(record, Mapping):
        return record.get(key, default)
    return getattr(record, key, default)


def _clean_text(value: Any) -> str | None:
    if isinstance(value, str):
        clean_value = value.strip()
        return clean_value or None
    if isinstance(value, (list, tuple, set)):
        items = [str(item).strip() for item in value if str(item).strip()]
        return " ".join(items) or None
    return None


def _number(value: Any) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None
    return result if result.is_finite() else None


def _normalize_text(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    without_accents = "".join(
        character
        for character in decomposed
        if not unicodedata.combining(character)
    )
    return " ".join(_TOKEN_RE.findall(without_accents))


def _text_similarity(left: str, right: str) -> float:
    normalized_left = _normalize_text(left)
    normalized_right = _normalize_text(right)
    if not normalized_left or not normalized_right:
        return 0.0
    sequence_score = SequenceMatcher(
        None,
        normalized_left,
        normalized_right,
    ).ratio()
    left_tokens = set(normalized_left.split())
    right_tokens = set(normalized_right.split())
    union = left_tokens | right_tokens
    token_score = len(left_tokens & right_tokens) / len(union) if union else 0
    return round(max(sequence_score, token_score) * 100, 2)


def _is_engineering_programme(value: str) -> bool:
    normalized = _normalize_text(value)
    tokens = normalized.split()
    return any(
        token.startswith("ingenieur")
        or token.startswith("ingenierie")
        or token.startswith("engineering")
        or re.fullmatch(r"ing\d*", token) is not None
        for token in tokens
    )
