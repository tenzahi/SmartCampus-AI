import os

os.environ["DATABASE_URL"] = "sqlite://"

import pytest
from fastapi.testclient import TestClient

from app.db.models import (
    CompetencyReport,
    EvaluationCriteria,
    EvaluationCriterionScore,
    InterviewAnswer,
    InterviewEvaluation,
    InterviewQuestion,
    InterviewSession,
)
from app.services import interview_evaluation_service
from tests.epic23_test_support import (  # noqa: F401
    epic23_app,
    fake_redis,
    postgres_sessions,
    set_user_role,
)

PASSWORD = "Secure-test-password-23"


@pytest.fixture(autouse=True)
def _patch_evaluation_engine(postgres_sessions, monkeypatch):
    monkeypatch.setattr(
        interview_evaluation_service,
        "engine",
        postgres_sessions.kw["bind"],
    )


def _register(client: TestClient, email: str) -> int:
    response = client.post(
        "/api/auth/register",
        json={
            "email": email,
            "password": PASSWORD,
            "full_name": "SA80 Test User",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["user_id"]


def _login(client: TestClient, email: str) -> dict:
    response = client.post(
        "/api/auth/login",
        data={"username": email, "password": PASSWORD},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _make_staff(
    client: TestClient,
    postgres_sessions,
    email: str,
    role: str = "responsable_nau",
) -> tuple[dict, int]:
    user_id = _register(client, email)
    set_user_role(postgres_sessions, user_id, role)
    login = _login(client, email)
    return _headers(login["access_token"]), user_id


def _make_candidate(client: TestClient, email: str) -> tuple[dict, int]:
    user_id = _register(client, email)
    login = _login(client, email)
    return _headers(login["access_token"]), user_id


def _seed_criteria(
    postgres_sessions,
    specs: tuple[tuple[str, float], ...] = (
        ("Communication", 10.0),
        ("Technique", 20.0),
    ),
) -> list[dict]:
    with postgres_sessions() as db:
        criteria = [
            EvaluationCriteria(
                name=name,
                description=f"Critère {name}",
                max_score=max_score,
                is_active=True,
            )
            for name, max_score in specs
        ]
        db.add_all(criteria)
        db.commit()
        return [
            {
                "id": item.id,
                "name": item.name,
                "max_score": item.max_score,
            }
            for item in criteria
        ]


def _seed_interview(
    postgres_sessions,
    candidate_id: int,
    *,
    status: str = "completed",
    with_answers: bool = True,
    question_count: int = 2,
) -> dict:
    with postgres_sessions() as db:
        questions = [
            InterviewQuestion(
                text=f"Question SA80 {index + 1}?",
                category="general",
                type="open",
                score_weight=1.0,
                is_active=True,
            )
            for index in range(question_count)
        ]
        db.add_all(questions)
        db.flush()

        session = InterviewSession(
            candidate_id=candidate_id,
            status=status,
            current_question_index=(
                question_count if status == "completed" else 0
            ),
            total_questions=question_count,
        )
        db.add(session)
        db.flush()

        if with_answers:
            db.add_all(
                [
                    InterviewAnswer(
                        session_id=session.id,
                        candidate_id=candidate_id,
                        question_id=question.id,
                        answer_text=f"Réponse SA80 {index + 1}",
                    )
                    for index, question in enumerate(questions)
                ]
            )

        db.commit()
        return {
            "session_id": session.id,
            "question_ids": [question.id for question in questions],
        }


def _create_evaluation(
    client: TestClient,
    headers: dict,
    session_id: int,
    criteria: list[dict],
    *,
    scores: list[float] | None = None,
) -> object:
    if scores is None:
        scores = [criterion["max_score"] / 2 for criterion in criteria]
    return client.post(
        f"/api/interview/evaluations/session/{session_id}",
        headers=headers,
        json={
            "criterion_scores": [
                {
                    "criterion_id": criterion["id"],
                    "score": score,
                    "comment": f"Commentaire {criterion['name']}",
                }
                for criterion, score in zip(criteria, scores)
            ],
            "strengths": "Bonne communication",
            "areas_for_improvement": "Approfondir la technique",
            "comments": "Candidat prometteur",
        },
    )


def test_list_pending_and_workspace(
    epic23_app, fake_redis, postgres_sessions
):
    client = epic23_app(fake_redis, postgres_sessions)
    staff_headers, _ = _make_staff(client, postgres_sessions, "sa80-staff@example.com")
    _, candidate_id = _make_candidate(client, "sa80-cand@example.com")
    criteria = _seed_criteria(postgres_sessions)
    seeded = _seed_interview(postgres_sessions, candidate_id)

    pending = client.get(
        "/api/interview/evaluations/pending", headers=staff_headers
    )
    assert pending.status_code == 200, pending.text
    items = pending.json()
    assert any(item["session_id"] == seeded["session_id"] for item in items)
    item = next(
        item for item in items if item["session_id"] == seeded["session_id"]
    )
    assert item["candidate_email"] == "sa80-cand@example.com"
    assert item["answer_count"] == 2
    assert item["total_questions"] == 2

    workspace = client.get(
        f"/api/interview/evaluations/session/{seeded['session_id']}",
        headers=staff_headers,
    )
    assert workspace.status_code == 200, workspace.text
    body = workspace.json()
    assert body["session_id"] == seeded["session_id"]
    assert body["status"] == "completed"
    assert body["already_evaluated"] is False
    assert len(body["answers"]) == 2
    assert {answer["question_id"] for answer in body["answers"]} == set(
        seeded["question_ids"]
    )
    assert {criterion["id"] for criterion in body["criteria"]} == {
        criterion["id"] for criterion in criteria
    }


def test_create_evaluation_weighted_score_report_and_persistence(
    epic23_app, fake_redis, postgres_sessions
):
    client = epic23_app(fake_redis, postgres_sessions)
    staff_headers, staff_id = _make_staff(
        client, postgres_sessions, "sa80-evaluator@example.com"
    )
    _, candidate_id = _make_candidate(client, "sa80-candidate@example.com")
    criteria = _seed_criteria(postgres_sessions)
    seeded = _seed_interview(postgres_sessions, candidate_id)
    session_id = seeded["session_id"]

    # (8 + 15) / (10 + 20) * 100 = 76.67
    response = _create_evaluation(
        client, staff_headers, session_id, criteria, scores=[8.0, 15.0]
    )
    assert response.status_code == 201, response.text
    evaluation = response.json()
    assert evaluation["overall_score"] == 76.67
    assert evaluation["evaluator_id"] == staff_id
    assert evaluation["candidate_id"] == candidate_id
    assert evaluation["report_id"] is not None
    assert len(evaluation["criterion_scores"]) == 2

    report_resp = client.get(
        f"/api/interview/reports/session/{session_id}",
        headers=staff_headers,
    )
    assert report_resp.status_code == 200, report_resp.text
    report = report_resp.json()
    assert report["evaluation_id"] == evaluation["id"]
    assert report["overall_score"] == 76.67
    assert report["candidate_email"] == "sa80-candidate@example.com"
    assert report["strengths"] == "Bonne communication"
    assert report["areas_for_improvement"] == "Approfondir la technique"
    assert report["comments"] == "Candidat prometteur"
    assert len(report["criterion_scores"]) == 2
    assert report["report_data"]["interview"]["session_id"] == session_id

    by_id = client.get(
        f"/api/interview/reports/{report['id']}", headers=staff_headers
    )
    assert by_id.status_code == 200, by_id.text
    assert by_id.json()["id"] == report["id"]

    evaluation_detail = client.get(
        f"/api/interview/evaluations/{evaluation['id']}",
        headers=staff_headers,
    )
    assert evaluation_detail.status_code == 200, evaluation_detail.text
    assert evaluation_detail.json()["overall_score"] == 76.67

    with postgres_sessions() as db:
        assert db.query(InterviewEvaluation).count() == 1
        assert db.query(EvaluationCriterionScore).count() == 2
        assert db.query(CompetencyReport).count() == 1
        stored = db.query(CompetencyReport).one()
        assert stored.evaluation_id == evaluation["id"]
        assert stored.report_data["evaluation"]["overall_score"] == 76.67

    pending = client.get(
        "/api/interview/evaluations/pending", headers=staff_headers
    )
    assert pending.status_code == 200
    assert all(
        item["session_id"] != session_id for item in pending.json()
    )


def test_invalid_scores_rejected(
    epic23_app, fake_redis, postgres_sessions
):
    client = epic23_app(fake_redis, postgres_sessions)
    staff_headers, _ = _make_staff(
        client, postgres_sessions, "sa80-invalid@example.com"
    )
    _, candidate_id = _make_candidate(client, "sa80-invalid-cand@example.com")
    criteria = _seed_criteria(postgres_sessions)
    seeded = _seed_interview(postgres_sessions, candidate_id)

    above_max = _create_evaluation(
        client, staff_headers, seeded["session_id"], criteria, scores=[8.0, 21.0]
    )
    assert above_max.status_code == 400, above_max.text

    negative = _create_evaluation(
        client, staff_headers, seeded["session_id"], criteria, scores=[-1.0, 15.0]
    )
    assert negative.status_code == 422, negative.text

    with postgres_sessions() as db:
        assert db.query(InterviewEvaluation).count() == 0
        assert db.query(EvaluationCriterionScore).count() == 0


def test_missing_and_unknown_criteria_rejected(
    epic23_app, fake_redis, postgres_sessions
):
    client = epic23_app(fake_redis, postgres_sessions)
    staff_headers, _ = _make_staff(
        client, postgres_sessions, "sa80-missing@example.com"
    )
    _, candidate_id = _make_candidate(client, "sa80-missing-cand@example.com")
    criteria = _seed_criteria(postgres_sessions)
    seeded = _seed_interview(postgres_sessions, candidate_id)

    missing = client.post(
        f"/api/interview/evaluations/session/{seeded['session_id']}",
        headers=staff_headers,
        json={
            "criterion_scores": [
                {"criterion_id": criteria[0]["id"], "score": 5.0}
            ]
        },
    )
    assert missing.status_code == 400, missing.text
    assert "Tous les critères actifs" in missing.text

    unknown = client.post(
        f"/api/interview/evaluations/session/{seeded['session_id']}",
        headers=staff_headers,
        json={
            "criterion_scores": [
                {"criterion_id": 999999, "score": 5.0},
                {"criterion_id": criteria[1]["id"], "score": 5.0},
            ]
        },
    )
    assert unknown.status_code == 400, unknown.text


def test_duplicate_criterion_in_payload_rejected(
    epic23_app, fake_redis, postgres_sessions
):
    client = epic23_app(fake_redis, postgres_sessions)
    staff_headers, _ = _make_staff(
        client, postgres_sessions, "sa80-dupcrit@example.com"
    )
    _, candidate_id = _make_candidate(client, "sa80-dupcrit-cand@example.com")
    criteria = _seed_criteria(postgres_sessions)
    seeded = _seed_interview(postgres_sessions, candidate_id)

    response = client.post(
        f"/api/interview/evaluations/session/{seeded['session_id']}",
        headers=staff_headers,
        json={
            "criterion_scores": [
                {"criterion_id": criteria[0]["id"], "score": 5.0},
                {"criterion_id": criteria[0]["id"], "score": 6.0},
            ]
        },
    )
    assert response.status_code == 422, response.text


def test_duplicate_evaluation_rejected(
    epic23_app, fake_redis, postgres_sessions
):
    client = epic23_app(fake_redis, postgres_sessions)
    staff_headers, _ = _make_staff(
        client, postgres_sessions, "sa80-dup@example.com"
    )
    _, candidate_id = _make_candidate(client, "sa80-dup-cand@example.com")
    criteria = _seed_criteria(postgres_sessions)
    seeded = _seed_interview(postgres_sessions, candidate_id)

    first = _create_evaluation(
        client, staff_headers, seeded["session_id"], criteria, scores=[8.0, 15.0]
    )
    assert first.status_code == 201, first.text
    second = _create_evaluation(
        client, staff_headers, seeded["session_id"], criteria, scores=[9.0, 16.0]
    )
    assert second.status_code == 409, second.text

    with postgres_sessions() as db:
        assert db.query(InterviewEvaluation).count() == 1
        assert db.query(EvaluationCriterionScore).count() == 2


def test_incomplete_interview_rejected(
    epic23_app, fake_redis, postgres_sessions
):
    client = epic23_app(fake_redis, postgres_sessions)
    staff_headers, _ = _make_staff(
        client, postgres_sessions, "sa80-incomplete@example.com"
    )
    _, candidate_id = _make_candidate(client, "sa80-incomplete-cand@example.com")
    criteria = _seed_criteria(postgres_sessions)
    seeded = _seed_interview(
        postgres_sessions, candidate_id, status="in_progress", with_answers=False
    )

    workspace = client.get(
        f"/api/interview/evaluations/session/{seeded['session_id']}",
        headers=staff_headers,
    )
    assert workspace.status_code == 400, workspace.text

    response = _create_evaluation(
        client, staff_headers, seeded["session_id"], criteria, scores=[8.0, 15.0]
    )
    assert response.status_code == 400, response.text


def test_score_boundaries_and_completed_without_answers(
    epic23_app, fake_redis, postgres_sessions
):
    client = epic23_app(fake_redis, postgres_sessions)
    staff_headers, _ = _make_staff(
        client, postgres_sessions, "sa80-bounds@example.com"
    )
    _, candidate_id = _make_candidate(
        client, "sa80-bounds-candidate@example.com"
    )
    criteria = _seed_criteria(postgres_sessions)

    zero_seed = _seed_interview(postgres_sessions, candidate_id)
    zero = _create_evaluation(
        client,
        staff_headers,
        zero_seed["session_id"],
        criteria,
        scores=[0.0, 0.0],
    )
    assert zero.status_code == 201, zero.text
    assert zero.json()["overall_score"] == 0.0

    full_seed = _seed_interview(postgres_sessions, candidate_id)
    full = _create_evaluation(
        client,
        staff_headers,
        full_seed["session_id"],
        criteria,
        scores=[10.0, 20.0],
    )
    assert full.status_code == 201, full.text
    assert full.json()["overall_score"] == 100.0

    with postgres_sessions() as db:
        assert db.query(InterviewEvaluation).count() == 2
        assert db.query(CompetencyReport).count() == 2
        assert db.query(EvaluationCriterionScore).count() == 4

    empty_seed = _seed_interview(
        postgres_sessions, candidate_id, with_answers=False
    )
    empty = _create_evaluation(
        client,
        staff_headers,
        empty_seed["session_id"],
        criteria,
        scores=[8.0, 15.0],
    )
    assert empty.status_code == 400, empty.text
    assert "sans réponse" in empty.text

    with postgres_sessions() as db:
        assert db.query(InterviewEvaluation).count() == 2


def test_unauthorized_access_and_ownership(
    epic23_app, fake_redis, postgres_sessions
):
    client = epic23_app(fake_redis, postgres_sessions)
    owner_headers, _ = _make_staff(
        client, postgres_sessions, "sa80-owner@example.com"
    )
    other_headers, _ = _make_staff(
        client, postgres_sessions, "sa80-other@example.com"
    )
    admin_headers, _ = _make_staff(
        client, postgres_sessions, "sa80-admin@example.com", role="admin"
    )
    candidate_headers, candidate_id = _make_candidate(
        client, "sa80-sec-candidate@example.com"
    )
    criteria = _seed_criteria(postgres_sessions)
    seeded = _seed_interview(postgres_sessions, candidate_id)

    assert client.get(
        "/api/interview/evaluations/pending"
    ).status_code == 401
    assert client.get(
        "/api/interview/evaluations/pending", headers=candidate_headers
    ).status_code == 403
    assert client.post(
        f"/api/interview/evaluations/session/{seeded['session_id']}",
        headers=candidate_headers,
        json={
            "criterion_scores": [
                {"criterion_id": criteria[0]["id"], "score": 5.0}
            ]
        },
    ).status_code == 403

    created = _create_evaluation(
        client, owner_headers, seeded["session_id"], criteria, scores=[8.0, 15.0]
    )
    assert created.status_code == 201, created.text
    evaluation_id = created.json()["id"]

    assert client.get(
        f"/api/interview/reports/session/{seeded['session_id']}",
        headers=other_headers,
    ).status_code == 403
    assert client.get(
        f"/api/interview/evaluations/{evaluation_id}",
        headers=other_headers,
    ).status_code == 403
    assert client.get(
        f"/api/interview/reports/session/{seeded['session_id']}",
        headers=candidate_headers,
    ).status_code == 403

    assert client.get(
        f"/api/interview/reports/session/{seeded['session_id']}",
        headers=owner_headers,
    ).status_code == 200
    assert client.get(
        f"/api/interview/reports/session/{seeded['session_id']}",
        headers=admin_headers,
    ).status_code == 200
