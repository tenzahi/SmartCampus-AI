from typing import Literal

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Path,
    Query,
    UploadFile,
    status,
)
from sqlalchemy.orm import Session

from app.api.routes._service_call import call_service
from app.core.dependencies import require_candidate, require_responsable_nau
from app.db.models import User
from app.db.session import get_db
from app.schemas.equivalence_comparison import (
    EquivalenceComparisonCreate,
    EquivalenceComparisonRead,
)
from app.schemas.equivalence_report import (
    EquivalenceDecisionCreate,
    EquivalenceReportCreate,
    EquivalenceReportRead,
    EquivalenceReportStatus,
    EquivalenceReportSummaryRead,
)
from app.schemas.equivalence import (
    EquivalenceDocumentRead,
    EquivalenceReviewRequestRead,
    EquivalenceReviewRequestSummaryRead,
    EquivalenceRequestCreate,
    EquivalenceRequestRead,
    ExtractedCourseRead,
    ExtractedCourseUpdate,
)
from app.services.equivalence_document_service import EquivalenceDocumentService
from app.services.equivalence_comparison_service import (
    EquivalenceComparisonService,
)
from app.services.equivalence_report_service import EquivalenceReportService
from app.services.equivalence_service import EquivalenceService


router = APIRouter(prefix="/api/equivalences", tags=["equivalences"])


@router.get(
    "/review/requests",
    response_model=list[EquivalenceReviewRequestSummaryRead],
    summary="Lister les dossiers d'équivalence pour le Responsable NAU",
)
def list_equivalence_requests_for_review(
    request_status: str | None = Query(default=None, alias="status", max_length=32),
    candidate_search: str | None = Query(default=None, max_length=255),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_responsable_nau),
):
    return call_service(
        lambda: EquivalenceService.list_for_reviewer(
            db,
            current_user,
            request_status,
            candidate_search,
            skip,
            limit,
        ),
        "Erreur inattendue lors de la lecture des dossiers d'équivalence.",
    )


@router.get(
    "/review/requests/{request_id}",
    response_model=EquivalenceReviewRequestRead,
    summary="Consulter le détail d'un dossier d'équivalence",
)
def get_equivalence_request_for_review(
    request_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_responsable_nau),
):
    return call_service(
        lambda: EquivalenceService.get_for_reviewer(
            db,
            current_user,
            request_id,
        ),
        "Erreur inattendue lors de la lecture du dossier d'équivalence.",
    )


@router.get(
    "/review/reports",
    response_model=list[EquivalenceReportSummaryRead],
    summary="Lister les rapports à examiner",
)
def list_equivalence_reports_for_review(
    report_status: EquivalenceReportStatus | None = "à examiner",
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_responsable_nau),
):
    return call_service(
        lambda: EquivalenceReportService.list_for_reviewer(
            db,
            current_user,
            report_status,
            skip,
            limit,
        ),
        "Erreur inattendue lors de la lecture des rapports d'équivalence.",
    )


@router.get(
    "/review/reports/{report_id}",
    response_model=EquivalenceReportRead,
    summary="Consulter un rapport en tant que responsable",
)
def get_equivalence_report_for_review(
    report_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_responsable_nau),
):
    return call_service(
        lambda: EquivalenceReportService.get_for_reviewer(
            db,
            current_user,
            report_id,
        ),
        "Erreur inattendue lors de la lecture du rapport d'équivalence.",
    )


@router.put(
    "/review/reports/{report_id}/decision",
    response_model=EquivalenceReportRead,
    summary="Enregistrer une décision humaine",
)
def decide_equivalence_report(
    payload: EquivalenceDecisionCreate,
    report_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_responsable_nau),
):
    return call_service(
        lambda: EquivalenceReportService.decide(
            db,
            current_user,
            report_id,
            payload.decision,
            payload.comment,
        ),
        "Erreur inattendue lors de l'enregistrement de la décision.",
    )


@router.post(
    "",
    response_model=EquivalenceRequestRead,
    status_code=status.HTTP_201_CREATED,
    summary="Créer un dossier d'équivalence",
)
def create_equivalence_request(
    payload: EquivalenceRequestCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_candidate),
):
    return call_service(
        lambda: EquivalenceService.create_request(
            db,
            current_user.id,
            payload,
        ),
        "Erreur inattendue lors de la création du dossier d'équivalence.",
    )


@router.get(
    "",
    response_model=list[EquivalenceRequestRead],
    summary="Lister les dossiers d'équivalence du candidat",
)
def list_equivalence_requests(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_candidate),
):
    return call_service(
        lambda: EquivalenceService.list_for_user(db, current_user.id),
        "Erreur inattendue lors de la lecture des dossiers d'équivalence.",
    )


@router.get(
    "/{request_id}",
    response_model=EquivalenceRequestRead,
    summary="Consulter un dossier d'équivalence",
)
def get_equivalence_request(
    request_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_candidate),
):
    request = call_service(
        lambda: EquivalenceService.get_for_user(
            db,
            request_id,
            current_user.id,
        ),
        "Erreur inattendue lors de la lecture du dossier d'équivalence.",
    )
    if request is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Dossier d'équivalence introuvable.",
        )
    return request


@router.post(
    "/{request_id}/documents",
    response_model=EquivalenceDocumentRead,
    status_code=status.HTTP_201_CREATED,
    summary="Déposer un document pour un dossier d'équivalence",
)
def upload_equivalence_document(
    request_id: int = Path(..., ge=1),
    document_type: Literal["transcript", "course_description"] = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_candidate),
):
    return call_service(
        lambda: EquivalenceDocumentService.upload_for_user(
            db,
            request_id,
            current_user.id,
            document_type,
            file.file,
            file.filename,
        ),
        "Erreur inattendue lors du dépôt du document d'équivalence.",
    )


@router.post(
    "/{request_id}/compare",
    response_model=EquivalenceComparisonRead,
    summary="Comparer les matières du dossier à un programme pédagogique",
)
def compare_equivalence_request(
    payload: EquivalenceComparisonCreate,
    request_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_candidate),
):
    return call_service(
        lambda: EquivalenceComparisonService.compare_for_user(
            db,
            request_id,
            current_user.id,
            payload.programme_pedagogique_id,
        ),
        "Erreur inattendue lors de la comparaison des matières.",
    )


@router.post(
    "/{request_id}/reports",
    response_model=EquivalenceReportRead,
    status_code=status.HTTP_201_CREATED,
    summary="Générer et enregistrer un rapport indicatif",
)
def generate_equivalence_report(
    payload: EquivalenceReportCreate,
    request_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_candidate),
):
    return call_service(
        lambda: EquivalenceReportService.generate_for_user(
            db,
            request_id,
            current_user.id,
            payload.programme_pedagogique_id,
        ),
        "Erreur inattendue lors de la génération du rapport d'équivalence.",
    )


@router.get(
    "/{request_id}/reports",
    response_model=list[EquivalenceReportSummaryRead],
    summary="Lister les rapports du dossier",
)
def list_equivalence_reports(
    request_id: int = Path(..., ge=1),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_candidate),
):
    return call_service(
        lambda: EquivalenceReportService.list_for_user(
            db,
            request_id,
            current_user.id,
            skip,
            limit,
        ),
        "Erreur inattendue lors de la lecture des rapports d'équivalence.",
    )


@router.get(
    "/{request_id}/reports/{report_id}",
    response_model=EquivalenceReportRead,
    summary="Consulter un rapport du dossier",
)
def get_equivalence_report(
    request_id: int = Path(..., ge=1),
    report_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_candidate),
):
    return call_service(
        lambda: EquivalenceReportService.get_for_user(
            db,
            request_id,
            report_id,
            current_user.id,
        ),
        "Erreur inattendue lors de la lecture du rapport d'équivalence.",
    )


@router.get(
    "/{request_id}/courses",
    response_model=list[ExtractedCourseRead],
    summary="Lister les matières extraites du dossier",
)
def list_extracted_courses(
    request_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_candidate),
):
    return call_service(
        lambda: EquivalenceService.list_courses_for_user(
            db,
            request_id,
            current_user.id,
        ),
        "Erreur inattendue lors de la lecture des matières extraites.",
    )


@router.patch(
    "/{request_id}/courses/{course_id}",
    response_model=ExtractedCourseRead,
    summary="Corriger une matière extraite du dossier",
)
def update_extracted_course(
    payload: ExtractedCourseUpdate,
    request_id: int = Path(..., ge=1),
    course_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_candidate),
):
    return call_service(
        lambda: EquivalenceService.update_course_for_user(
            db,
            request_id,
            course_id,
            current_user.id,
            payload,
        ),
        "Erreur inattendue lors de la correction de la matière extraite.",
    )
