"""End-to-end SA-77 integration test (AC-I.1 / AC-I.2).

Drives the complete HTTP chain through the public API — no direct ORM seeding
of questions, criteria, sessions or answers:

    staff create questions (SA-78)
    staff create criteria  (SA-78)
    candidate starts session, answers all questions (SA-79)
    staff list pending, open workspace, evaluate, fetch report (SA-80)

It also asserts cross-module state consistency (AC-I.2): session lifecycle
(in_progress -> completed), one answer per (session, question) and the exact
question/answer linkage.

Requires PostgreSQL test infrastructure (TEST_DATABASE_URL + TESTING=true),
reusing the isolated schema fixture from ``epic23_test_support``.
"""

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
from app.services import (
    evaluation_criteria_service,
    interview_evaluation_service,
    interview_service,
    question_bank_service,
)
from tests.epic23_test_support import (  # noqa: F401
    epic23_app,
    fake_redis,
    postgres_sessions,
    set_user_role,
)

PASSWORD = "Secure-test-password-23"


@pytest.fixture(autouse=True)
def _patch_sa77_engines(postgres_sessions, monkeypatch):
    """Point every SA-77 service at the schema-isolated engine.

    The services talk to the database through ``app.core.database.engine``
    directly (not the request-scoped ``get_db`` dependency), so each module
    attribute must be redirected to the isolated test schema.
    """
    engine = postgres_sessions.kw.get("bind")
    assert engine is not None
    for module in (
        interview_service,
        interview_evaluation_service,
        question_bank_service,
        evaluation_criteria_service,
    ):
        monkeypatch.setattr(module, "engine", engine)


def _register(client: TestClient, email: str, full_name: str = "SA77 E2E User") -> int:
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": PASSWORD, "full_name": full_name},
    )
    assert response.status_code == 201, response.text
    return response.json()["user_id"]


def _login(client: TestClient, email: str) -> dict:
    response = client.post(
        "/api/auth/login",
        data={"username": email, "password": PASSWORD},
    )
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _make_staff(
    client: TestClient,
    postgres_sessions,
    email: str,
    role: str = "responsable_nau",
) -> tuple[dict, int]:
    user_id = _register(client, email)
    set_user_role(postgres_sessions, user_id, role)
    return _login(client, email), user_id


def _make_candidate(client: TestClient, email: str) -> tuple[dict, int]:
    user_id = _register(client, email)
    return _login(client, email), user_id


def test_full_interview_lifecycle_end_to_end(
    epic23_app, fake_redis, postgres_sessions
):
    client = epic23_app(fake_redis, postgres_sessions)
    staff_headers, staff_id = _make_staff(
        client, postgres_sessions, "e2e-staff@example.com"
    )
    candidate_headers, candidate_id = _make_candidate(
        client, "e2e-candidate@example.com"
    )

    # --- SA-78: staff creates the question bank through the API ----------
    created_questions = []
    for index in range(2):
        resp = client.post(
            "/api/interview/questions",
            headers=staff_headers,
            json={
                "text": f"Question E2E {index + 1} ?",
                "category": "general",
                "type": "open",
                "score_weight": 1.0,
                "is_active": True,
            },
        )
        assert resp.status_code == 201, resp.text
        created_questions.append(resp.json())
    question_ids = sorted(question["id"] for question in created_questions)
    assert len(set(question_ids)) == 2

    # --- SA-78: staff creates the active evaluation criteria -------------
    criteria_specs = [("Communication", 10.0), ("Technique", 20.0)]
    criteria = []
    for name, max_score in criteria_specs:
        resp = client.post(
            "/api/interview/criteria",
            headers=staff_headers,
            json={
                "name": name,
                "description": f"Critère {name}",
                "max_score": max_score,
                "is_active": True,
            },
        )
        assert resp.status_code == 201, resp.text
        criteria.append(resp.json())
    criteria_by_name = {item["name"]: item for item in criteria}

    # --- SA-79: candidate starts the session -----------------------------
    start = client.post("/api/interview/session", headers=candidate_headers)
    assert start.status_code == 201, start.text
    session = start.json()
    session_id = session["id"]
    assert session["status"] == "in_progress"
    assert session["current_question_index"] == 0
    assert session["total_questions"] == 2
    assert session["candidate_id"] == candidate_id

    # --- SA-79: answer each question, in the order served by the bank ----
    submitted: list[tuple[int, int]] = []  # (question_id, answer_id)
    for position, question_id in enumerate(question_ids):
        current = client.get(
            f"/api/interview/session/{session_id}", headers=candidate_headers
        )
        assert current.status_code == 200, current.text
        current_body = current.json()
        assert current_body["status"] == "in_progress"
        assert current_body["current_question_index"] == position
        assert current_body["current_question"] is not None
        assert current_body["current_question"]["id"] == question_id

        answer = client.post(
            f"/api/interview/session/{session_id}/answers",
            headers=candidate_headers,
            json={
                "question_id": question_id,
                "answer_text": f"Réponse E2E à la question {position + 1}",
            },
        )
        assert answer.status_code == 200, answer.text
        answer_body = answer.json()
        # AC-I.2: the persisted answer is linked to the session and question.
        assert answer_body["answer"]["session_id"] == session_id
        assert answer_body["answer"]["question_id"] == question_id
        assert answer_body["answer"]["candidate_id"] == candidate_id
        submitted.append((question_id, answer_body["answer"]["id"]))
        assert answer_body["session"]["current_question_index"] == position + 1

    # --- SA-79: session is now completed and locked ----------------------
    final = client.get(
        f"/api/interview/session/{session_id}", headers=candidate_headers
    )
    assert final.status_code == 200, final.text
    final_body = final.json()
    assert final_body["status"] == "completed"
    assert final_body["current_question_index"] == 2
    assert final_body["current_question"] is None

    # Re-submitting after completion is refused (session locked).
    locked = client.post(
        f"/api/interview/session/{session_id}/answers",
        headers=candidate_headers,
        json={
            "question_id": question_ids[-1],
            "answer_text": "Tentative après clôture",
        },
    )
    assert locked.status_code in (400, 409), locked.text

    # AC-I.2: DB-level state consistency.
    with postgres_sessions() as db:
        stored_session = db.get(InterviewSession, session_id)
        assert stored_session is not None
        assert stored_session.status == "completed"
        assert stored_session.current_question_index == 2

        stored_answers = (
            db.query(InterviewAnswer).filter_by(session_id=session_id).all()
        )
        assert len(stored_answers) == 2
        assert {answer.question_id for answer in stored_answers} == set(
            question_ids
        )
        assert all(
            answer.candidate_id == candidate_id for answer in stored_answers
        )

    # --- SA-80: pending queue lists the completed interview --------------
    pending = client.get(
        "/api/interview/evaluations/pending", headers=staff_headers
    )
    assert pending.status_code == 200, pending.text
    pending_items = {item["session_id"]: item for item in pending.json()}
    assert session_id in pending_items
    assert pending_items[session_id]["answer_count"] == 2
    assert pending_items[session_id]["candidate_email"] == (
        "e2e-candidate@example.com"
    )

    # --- SA-80: evaluation workspace -------------------------------------
    workspace = client.get(
        f"/api/interview/evaluations/session/{session_id}",
        headers=staff_headers,
    )
    assert workspace.status_code == 200, workspace.text
    workspace_body = workspace.json()
    assert workspace_body["status"] == "completed"
    assert workspace_body["already_evaluated"] is False
    assert len(workspace_body["answers"]) == 2
    assert {answer["question_id"] for answer in workspace_body["answers"]} == set(
        question_ids
    )
    assert {item["id"] for item in workspace_body["criteria"]} == {
        item["id"] for item in criteria
    }

    # --- SA-80: create the evaluation (weighted overall score) -----------
    # (8 / 10) and (15 / 20) -> 23 / 30 * 100 = 76.67
    evaluation = client.post(
        f"/api/interview/evaluations/session/{session_id}",
        headers=staff_headers,
        json={
            "criterion_scores": [
                {
                    "criterion_id": criteria_by_name["Communication"]["id"],
                    "score": 8.0,
                    "comment": "Bonne communication",
                },
                {
                    "criterion_id": criteria_by_name["Technique"]["id"],
                    "score": 15.0,
                    "comment": "Technique solide",
                },
            ],
            "strengths": "Bonne communication",
            "areas_for_improvement": "Approfondir la technique",
            "comments": "Candidat prometteur",
        },
    )
    assert evaluation.status_code == 201, evaluation.text
    evaluation_body = evaluation.json()
    assert evaluation_body["overall_score"] == 76.67
    assert evaluation_body["candidate_id"] == candidate_id
    assert evaluation_body["evaluator_id"] == staff_id
    assert evaluation_body["report_id"] is not None
    assert len(evaluation_body["criterion_scores"]) == 2

    # --- SA-80: persisted competency report is retrievable ---------------
    report = client.get(
        f"/api/interview/reports/session/{session_id}",
        headers=staff_headers,
    )
    assert report.status_code == 200, report.text
    report_body = report.json()
    assert report_body["evaluation_id"] == evaluation_body["id"]
    assert report_body["session_id"] == session_id
    assert report_body["overall_score"] == 76.67
    assert report_body["candidate_email"] == "e2e-candidate@example.com"
    assert report_body["strengths"] == "Bonne communication"
    assert len(report_body["criterion_scores"]) == 2
    assert report_body["report_data"]["interview"]["session_id"] == session_id

    # The session leaves the pending queue once evaluated.
    pending_after = client.get(
        "/api/interview/evaluations/pending", headers=staff_headers
    )
    assert pending_after.status_code == 200
    assert all(
        item["session_id"] != session_id for item in pending_after.json()
    )

    # AC-I.2: DB-level evaluation persistence.
    with postgres_sessions() as db:
        assert db.query(InterviewEvaluation).count() == 1
        assert db.query(CompetencyReport).count() == 1
        assert db.query(EvaluationCriterionScore).count() == 2
        stored_report = db.query(CompetencyReport).one()
        assert stored_report.evaluation_id == evaluation_body["id"]
        assert stored_report.session_id == session_id
        assert stored_report.overall_score == 76.67

    # --- AC-80.5: candidates cannot reach the staff evaluation surface ---
    assert client.get(
        "/api/interview/evaluations/pending", headers=candidate_headers
    ).status_code == 403
    assert client.get(
        f"/api/interview/reports/session/{session_id}",
        headers=candidate_headers,
    ).status_code == 403
