import pytest
from sqlalchemy import text

from app.core.exceptions import SmartCampusException
from app.db.models import User
from app.schemas.preinscription import PreinscriptionCreate, PreinscriptionUpdate
from app.services.preinscription_service import PreinscriptionService


def _seed_programme(db, programme_id: int = 1) -> None:
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS programmes (
                id INTEGER PRIMARY KEY,
                etablissement VARCHAR(100) NOT NULL,
                nom VARCHAR(200) NOT NULL,
                niveau VARCHAR(100) NOT NULL,
                description TEXT
            )
            """
        )
    )
    db.execute(
        text(
            """
            INSERT INTO programmes (id, etablissement, nom, niveau, description)
            VALUES (:id, 'IIT', 'Cycle Ingénieur Informatique', 'Ingénieur', 'Formation')
            """
        ),
        {"id": programme_id},
    )
    db.commit()


def _create_user(db, email: str, role: str = "candidate") -> User:
    user = User(
        email=email,
        password_hash="hashed",
        full_name="Test User",
        role=role,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def test_create_update_and_submit_preinscription(sqlite_sessions):
    with sqlite_sessions() as db:
        _seed_programme(db, 1)
        candidate = _create_user(db, "cand-svc@example.com")

        draft = PreinscriptionService.create_draft(
            db,
            candidate.id,
            PreinscriptionCreate(
                programme_id=1,
                academic_year="2026-2027",
                first_name="Amira",
            ),
        )
        assert draft.status == "draft"
        assert draft.first_name == "Amira"

        updated = PreinscriptionService.update_draft(
            db,
            draft.id,
            candidate.id,
            PreinscriptionUpdate(
                last_name="Ben Ali",
                email="amira@example.com",
                phone="+21620000000",
                nationality="Tunisienne",
                education_level="Licence",
                origin_institution="FST",
            ),
        )
        assert updated.last_name == "Ben Ali"
        assert updated.status == "draft"

        submitted = PreinscriptionService.submit(db, draft.id, candidate.id)
        assert submitted.status == "submitted"
        assert submitted.submitted_at is not None


def test_submit_incomplete_draft_raises_422(sqlite_sessions):
    with sqlite_sessions() as db:
        _seed_programme(db, 1)
        candidate = _create_user(db, "incomplete@example.com")
        draft = PreinscriptionService.create_draft(
            db,
            candidate.id,
            PreinscriptionCreate(programme_id=1, academic_year="2026-2027"),
        )
        with pytest.raises(SmartCampusException) as exc:
            PreinscriptionService.submit(db, draft.id, candidate.id)
        assert exc.value.status_code == 422


def test_update_submitted_preinscription_raises_409(sqlite_sessions):
    with sqlite_sessions() as db:
        _seed_programme(db, 1)
        candidate = _create_user(db, "locked@example.com")
        draft = PreinscriptionService.create_draft(
            db,
            candidate.id,
            PreinscriptionCreate(
                programme_id=1,
                academic_year="2026-2027",
                first_name="Sami",
                last_name="Trabelsi",
                email="sami@example.com",
                phone="20111222",
                nationality="Tunisienne",
                education_level="Licence",
                origin_institution="INSAT",
            ),
        )
        PreinscriptionService.submit(db, draft.id, candidate.id)

        with pytest.raises(SmartCampusException) as exc:
            PreinscriptionService.update_draft(
                db,
                draft.id,
                candidate.id,
                PreinscriptionUpdate(first_name="Autre"),
            )
        assert exc.value.status_code == 409


def test_duplicate_active_preinscription_raises_409(sqlite_sessions):
    with sqlite_sessions() as db:
        _seed_programme(db, 1)
        candidate = _create_user(db, "dup@example.com")
        payload = PreinscriptionCreate(
            programme_id=1,
            academic_year="2026-2027",
            first_name="Sami",
            last_name="Trabelsi",
            email="sami@example.com",
            phone="20111222",
            nationality="Tunisienne",
            education_level="Licence",
            origin_institution="INSAT",
        )
        first = PreinscriptionService.create_draft(db, candidate.id, payload)
        PreinscriptionService.submit(db, first.id, candidate.id)

        with pytest.raises(SmartCampusException) as exc:
            PreinscriptionService.create_draft(db, candidate.id, payload)
        assert exc.value.status_code == 409


def test_update_draft_rechecks_active_duplicate_after_programme_change(sqlite_sessions):
    with sqlite_sessions() as db:
        _seed_programme(db, 1)
        _seed_programme(db, 2)
        candidate = _create_user(db, "update-dup@example.com")
        complete = PreinscriptionCreate(
            programme_id=1,
            academic_year="2026-2027",
            first_name="Sami",
            last_name="Trabelsi",
            email="sami@example.com",
            phone="20111222",
            nationality="Tunisienne",
            education_level="Licence",
            origin_institution="INSAT",
        )
        submitted = PreinscriptionService.create_draft(db, candidate.id, complete)
        PreinscriptionService.submit(db, submitted.id, candidate.id)

        second = PreinscriptionService.create_draft(
            db,
            candidate.id,
            PreinscriptionCreate(programme_id=2, academic_year="2026-2027"),
        )
        with pytest.raises(SmartCampusException) as exc:
            PreinscriptionService.update_draft(
                db,
                second.id,
                candidate.id,
                PreinscriptionUpdate(programme_id=1),
            )
        assert exc.value.status_code == 409


def test_reviewer_decision_and_self_decision_forbidden(sqlite_sessions):
    with sqlite_sessions() as db:
        _seed_programme(db, 1)
        candidate = _create_user(db, "cand-dec@example.com", role="candidate")
        reviewer = _create_user(db, "rev-dec@example.com", role="responsable_nau")

        draft = PreinscriptionService.create_draft(
            db,
            candidate.id,
            PreinscriptionCreate(
                programme_id=1,
                academic_year="2026-2027",
                first_name="Nour",
                last_name="Khelifi",
                email="nour@example.com",
                phone="22333444",
                nationality="Tunisienne",
                education_level="Licence",
                origin_institution="ISI",
            ),
        )
        PreinscriptionService.submit(db, draft.id, candidate.id)

        with pytest.raises(SmartCampusException) as exc_cand:
            PreinscriptionService.decide(db, candidate, draft.id, "accepted")
        assert exc_cand.value.status_code == 403

        decided = PreinscriptionService.decide(
            db,
            reviewer,
            draft.id,
            "accepted",
            "Dossier complet",
        )
        assert decided.status == "accepted"
        assert decided.reviewed_by_user_id == reviewer.id
        assert decided.decision_comment == "Dossier complet"
