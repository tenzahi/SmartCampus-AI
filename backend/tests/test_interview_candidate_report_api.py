"""Isolated API tests for a candidate's interview report views (SA-81)."""

from datetime import datetime, timezone

import pytest

from app.db.models import (
    CompetencyReport,
    EvaluationCriteria,
    EvaluationCriterionScore,
    InterviewAnswer,
    InterviewEvaluation,
    InterviewQuestion,
    InterviewSession,
    User,
)


PASSWORD = "Secure-test-password-23"
SESSIONS_URL = "/api/interview/my/sessions"


def _register_and_login(client, email: str) -> tuple[dict, int]:
    registered = client.post(
        "/api/auth/register",
        json={
            "email": email,
            "password": PASSWORD,
            "full_name": "Report API Candidate",
        },
    )
    assert registered.status_code == 201, registered.text
    user_id = registered.json()["user_id"]

    login = client.post(
        "/api/auth/login",
        data={"username": email, "password": PASSWORD},
    )
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}"}, user_id


def _create_session(
    db,
    candidate_id: int,
    *,
    status: str = "in_progress",
    created_at: datetime | None = None,
    updated_at: datetime | None = None,
    total_questions: int = 2,
    answered_texts: tuple[str, ...] = (),
) -> InterviewSession:
    created_at = created_at or datetime(2025, 1, 1, tzinfo=timezone.utc)
    updated_at = updated_at or created_at
    session = InterviewSession(
        candidate_id=candidate_id,
        status=status,
        current_question_index=len(answered_texts),
        total_questions=total_questions,
        created_at=created_at,
        updated_at=updated_at,
    )
    db.add(session)
    db.flush()

    for index, answer_text in enumerate(answered_texts):
        question = InterviewQuestion(
            text=f"Question {index + 1}?",
            category="general",
            type="open",
            score_weight=1.0,
            is_active=True,
        )
        db.add(question)
        db.flush()
        db.add(
            InterviewAnswer(
                session_id=session.id,
                candidate_id=candidate_id,
                question_id=question.id,
                answer_text=answer_text,
            )
        )

    db.flush()
    return session


def _create_evaluated_report(
    db,
    session: InterviewSession,
    candidate_id: int,
    evaluator_id: int,
    *,
    report_candidate_id: int | None = None,
) -> CompetencyReport:
    evaluation = InterviewEvaluation(
        session_id=session.id,
        candidate_id=candidate_id,
        evaluator_id=evaluator_id,
        overall_score=78.5,
        strengths="Clear explanations",
        areas_for_improvement="Add more examples",
        comments="Candidate-facing feedback",
    )
    db.add(evaluation)
    db.flush()

    criteria = [
        EvaluationCriteria(name="Communication", max_score=10.0),
        EvaluationCriteria(name="Technique", max_score=20.0),
    ]
    db.add_all(criteria)
    db.flush()
    db.add_all(
        [
            EvaluationCriterionScore(
                evaluation_id=evaluation.id,
                criterion_id=criteria[0].id,
                criterion_name="Communication",
                score=8.0,
                max_score=10.0,
                comment="Concise and clear",
            ),
            EvaluationCriterionScore(
                evaluation_id=evaluation.id,
                criterion_id=criteria[1].id,
                criterion_name="Technique",
                score=14.0,
                max_score=20.0,
                comment=None,
            ),
        ]
    )
    report = CompetencyReport(
        evaluation_id=evaluation.id,
        session_id=session.id,
        candidate_id=report_candidate_id or candidate_id,
        evaluator_id=evaluator_id,
        overall_score=78.5,
        report_data={
            "evaluation": {
                "strengths": "Clear explanations",
                "areas_for_improvement": "Add more examples",
                "comments": "Candidate-facing feedback",
            },
            "internal_notes": "PRIVATE: evaluator calibration notes",
            "evaluator_email": "private-evaluator@example.com",
            "evaluation_id": evaluation.id,
        },
        generated_at=datetime(2025, 1, 3, tzinfo=timezone.utc),
    )
    db.add(report)
    db.flush()
    return report


def test_candidate_report_endpoints_require_authentication(
    epic23_app, fake_redis, sqlite_sessions
):
    client = epic23_app(fake_redis, sqlite_sessions)

    assert client.get(SESSIONS_URL).status_code == 401
    assert client.get(f"{SESSIONS_URL}/1/report").status_code == 401


def test_candidate_sees_only_own_sessions_and_other_candidate_gets_404(
    epic23_app, fake_redis, sqlite_sessions
):
    client = epic23_app(fake_redis, sqlite_sessions)
    candidate_a_headers, candidate_a_id = _register_and_login(
        client, "report-owner-a@example.com"
    )
    _, candidate_b_id = _register_and_login(client, "report-owner-b@example.com")

    with sqlite_sessions() as db:
        own = _create_session(db, candidate_a_id, status="completed")
        other = _create_session(db, candidate_b_id, status="completed")
        db.commit()

    listed = client.get(SESSIONS_URL, headers=candidate_a_headers)
    assert listed.status_code == 200, listed.text
    assert [item["session_id"] for item in listed.json()] == [own.id]

    response = client.get(
        f"{SESSIONS_URL}/{other.id}/report", headers=candidate_a_headers
    )
    assert response.status_code == 404
    assert response.json() == {"detail": "Entretien introuvable."}


@pytest.mark.parametrize(
    "role", ["admin", "responsable_nau", "responsable_entretien"]
)
def test_staff_roles_are_forbidden_from_candidate_report_endpoints(
    epic23_app, fake_redis, sqlite_sessions, role
):
    client = epic23_app(fake_redis, sqlite_sessions)
    headers, user_id = _register_and_login(
        client, f"report-staff-{role}@example.com"
    )
    with sqlite_sessions() as db:
        user = db.get(User, user_id)
        assert user is not None
        user.role = role
        db.commit()

    assert client.get(SESSIONS_URL, headers=headers).status_code == 403
    assert client.get(f"{SESSIONS_URL}/1/report", headers=headers).status_code == 403


def test_empty_candidate_session_list_is_an_empty_array(
    epic23_app, fake_redis, sqlite_sessions
):
    client = epic23_app(fake_redis, sqlite_sessions)
    headers, _ = _register_and_login(client, "report-empty@example.com")

    response = client.get(SESSIONS_URL, headers=headers)

    assert response.status_code == 200
    assert response.json() == []


def test_session_list_orders_newest_first_and_reports_actual_states(
    epic23_app, fake_redis, sqlite_sessions
):
    client = epic23_app(fake_redis, sqlite_sessions)
    headers, candidate_id = _register_and_login(
        client, "report-statuses@example.com"
    )
    _, evaluator_id = _register_and_login(
        client, "report-evaluator@example.com"
    )

    with sqlite_sessions() as db:
        in_progress = _create_session(
            db,
            candidate_id,
            created_at=datetime(2025, 1, 1, tzinfo=timezone.utc),
            answered_texts=("Answer 1",),
        )
        awaiting = _create_session(
            db,
            candidate_id,
            status="completed",
            created_at=datetime(2025, 2, 1, tzinfo=timezone.utc),
            updated_at=datetime(2025, 2, 2, tzinfo=timezone.utc),
        )
        evaluated = _create_session(
            db,
            candidate_id,
            status="completed",
            created_at=datetime(2025, 3, 1, tzinfo=timezone.utc),
            updated_at=datetime(2025, 3, 2, tzinfo=timezone.utc),
        )
        _create_evaluated_report(db, evaluated, candidate_id, evaluator_id)
        db.commit()

    response = client.get(SESSIONS_URL, headers=headers)

    assert response.status_code == 200, response.text
    summaries = response.json()
    assert [item["session_id"] for item in summaries] == [
        evaluated.id,
        awaiting.id,
        in_progress.id,
    ]
    assert [item["evaluation_status"] for item in summaries] == [
        "evaluated",
        "awaiting_evaluation",
        "in_progress",
    ]
    assert [item["report_available"] for item in summaries] == [True, False, False]
    assert set(summaries[0]) == {
        "session_id",
        "status",
        "evaluation_status",
        "report_available",
        "total_questions",
        "started_at",
        "completed_at",
    }
    assert summaries[0]["status"] == "completed"
    assert summaries[0]["completed_at"] is not None
    assert summaries[2]["status"] == "in_progress"
    assert summaries[2]["completed_at"] is None


def test_report_detail_returns_in_progress_and_awaiting_states(
    epic23_app, fake_redis, sqlite_sessions
):
    client = epic23_app(fake_redis, sqlite_sessions)
    headers, candidate_id = _register_and_login(
        client, "report-unscored@example.com"
    )

    with sqlite_sessions() as db:
        in_progress = _create_session(db, candidate_id)
        completed = _create_session(db, candidate_id, status="completed")
        db.commit()

    in_progress_response = client.get(
        f"{SESSIONS_URL}/{in_progress.id}/report", headers=headers
    )
    awaiting_response = client.get(
        f"{SESSIONS_URL}/{completed.id}/report", headers=headers
    )

    assert in_progress_response.status_code == 200
    assert in_progress_response.json()["evaluation_status"] == "in_progress"
    assert in_progress_response.json()["report_available"] is False
    assert in_progress_response.json()["overall_score"] is None
    assert in_progress_response.json()["criteria"] == []

    assert awaiting_response.status_code == 200
    assert awaiting_response.json()["evaluation_status"] == "awaiting_evaluation"
    assert awaiting_response.json()["report_available"] is False
    assert "en attente d'évaluation" in awaiting_response.json()["message"]


def test_evaluated_report_matches_candidate_schema_and_hides_private_metadata(
    epic23_app, fake_redis, sqlite_sessions
):
    client = epic23_app(fake_redis, sqlite_sessions)
    headers, candidate_id = _register_and_login(
        client, "report-evaluated@example.com"
    )
    _, evaluator_id = _register_and_login(
        client, "report-evaluated-staff@example.com"
    )

    with sqlite_sessions() as db:
        session = _create_session(
            db,
            candidate_id,
            status="completed",
            answered_texts=("First answer", "Second answer"),
        )
        _create_evaluated_report(db, session, candidate_id, evaluator_id)
        db.commit()

    response = client.get(
        f"{SESSIONS_URL}/{session.id}/report", headers=headers
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) == {
        "session_id",
        "status",
        "evaluation_status",
        "report_available",
        "message",
        "interview_date",
        "completed_at",
        "total_questions",
        "answered_questions",
        "overall_score",
        "max_score",
        "criteria",
        "strengths",
        "areas_for_improvement",
        "comments",
        "generated_at",
    }
    assert body["evaluation_status"] == "evaluated"
    assert body["report_available"] is True
    assert body["total_questions"] == 2
    assert body["answered_questions"] == 2
    assert body["overall_score"] == 78.5
    assert body["max_score"] == 30.0
    assert body["criteria"] == [
        {
            "name": "Communication",
            "score": 8.0,
            "max_score": 10.0,
            "comment": "Concise and clear",
        },
        {
            "name": "Technique",
            "score": 14.0,
            "max_score": 20.0,
            "comment": None,
        },
    ]
    assert body["strengths"] == "Clear explanations"
    assert body["areas_for_improvement"] == "Add more examples"
    assert body["comments"] == "Candidate-facing feedback"
    serialized = response.text
    for private_value in (
        "evaluator_id",
        "evaluator_email",
        "candidate_id",
        "evaluation_id",
        "report_data",
        "internal_notes",
        "evaluator calibration notes",
        "private-evaluator@example.com",
    ):
        assert private_value not in serialized


def test_report_with_evaluation_for_another_candidate_is_unavailable_in_both_views(
    epic23_app, fake_redis, sqlite_sessions
):
    client = epic23_app(fake_redis, sqlite_sessions)
    owner_headers, owner_id = _register_and_login(
        client, "report-inconsistent-owner@example.com"
    )
    _, other_candidate_id = _register_and_login(
        client, "report-inconsistent-other@example.com"
    )
    _, evaluator_id = _register_and_login(
        client, "report-inconsistent-evaluator@example.com"
    )

    with sqlite_sessions() as db:
        session = _create_session(db, owner_id, status="completed")
        _create_evaluated_report(
            db,
            session,
            other_candidate_id,
            evaluator_id,
            report_candidate_id=owner_id,
        )
        db.commit()

    summary = client.get(SESSIONS_URL, headers=owner_headers)
    assert summary.status_code == 200, summary.text
    assert summary.json()[0]["evaluation_status"] == "awaiting_evaluation"
    assert summary.json()[0]["report_available"] is False

    response = client.get(
        f"{SESSIONS_URL}/{session.id}/report", headers=owner_headers
    )

    assert response.status_code == 200, response.text
    assert response.json()["evaluation_status"] == "awaiting_evaluation"
    assert response.json()["report_available"] is False
    assert response.json()["overall_score"] is None
    assert response.json()["criteria"] == []
