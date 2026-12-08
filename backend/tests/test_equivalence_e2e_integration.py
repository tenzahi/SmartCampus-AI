import io

from docx import Document
from sqlalchemy import select, text

from app.core.config import settings
from app.db.models import ExtractedCourse
from epic23_test_support import (
    jwt_headers,
    login_candidate,
    register_candidate,
    set_user_role,
)

DOCX_CONTENT_TYPE = (
    "application/vnd.openxmlformats-officedocument."
    "wordprocessingml.document.main+xml"
)


def _build_docx(lines: list[str]) -> bytes:
    document = Document()
    for line in lines:
        document.add_paragraph(line)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def _seed_official_catalogue(sqlite_sessions) -> int:
    with sqlite_sessions() as db:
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
                CREATE TABLE IF NOT EXISTS programmes_pedagogiques (
                    id INTEGER PRIMARY KEY,
                    programme_id INTEGER NOT NULL,
                    specialite_id INTEGER,
                    nom VARCHAR(200) NOT NULL,
                    annee_academique VARCHAR(20) NOT NULL,
                    niveau_etude VARCHAR(100) NOT NULL,
                    description TEXT,
                    actif BOOLEAN NOT NULL DEFAULT 1,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
        db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS matieres (
                    id INTEGER PRIMARY KEY,
                    programme_pedagogique_id INTEGER NOT NULL,
                    nom VARCHAR(200) NOT NULL,
                    code VARCHAR(50),
                    description TEXT,
                    semestre INTEGER,
                    coefficient NUMERIC(6, 2),
                    volume_horaire NUMERIC(7, 2),
                    credits NUMERIC(6, 2),
                    actif BOOLEAN NOT NULL DEFAULT 1,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
        db.execute(
            text(
                """
                INSERT INTO programmes (id, etablissement, nom, niveau, description)
                VALUES (1, 'IIT', 'Cycle Ingénieur Informatique', 'Ingénieur', 'Formation ingénieur')
                """
            )
        )
        db.execute(
            text(
                """
                INSERT INTO programmes_pedagogiques (
                    id, programme_id, specialite_id, nom, annee_academique, niveau_etude, description, actif
                )
                VALUES (
                    10, 1, NULL, 'Génie Logiciel', '2026-2027', '1ère année',
                    'Programme officiel de génie logiciel', 1
                )
                """
            )
        )
        db.execute(
            text(
                """
                INSERT INTO matieres (
                    id, programme_pedagogique_id, nom, code, description, semestre, coefficient, volume_horaire, credits, actif
                )
                VALUES (
                    100, 10, 'Algorithmique avancée', 'INF101',
                    'Structures de données, graphes et programmation dynamique',
                    1, 2.0, 45.0, 6.0, 1
                )
                """
            )
        )
        db.commit()
    return 10


def test_integration_bout_en_bout_sa70_sa71_sa72(
    epic23_app, fake_redis, sqlite_sessions, monkeypatch, tmp_path
):
    monkeypatch.setattr(settings, "equivalence_storage_dir", tmp_path)
    programme_id = _seed_official_catalogue(sqlite_sessions)

    client = epic23_app(fake_redis)

    # 1. Authentifier un candidat
    register_candidate(client, "e2e-candidate@example.com")
    candidate_token = login_candidate(client, "e2e-candidate@example.com")["access_token"]

    # 2. Créer un dossier d'équivalence
    req_resp = client.post(
        "/api/equivalences",
        headers=jwt_headers(candidate_token),
        json={
            "origin_institution": "Université Exemple",
            "origin_country": "Tunisie",
            "origin_degree": "Licence en informatique",
            "origin_level": "Licence",
            "graduation_year": 2025,
        },
    )
    assert req_resp.status_code == 201, req_resp.text
    request_id = req_resp.json()["id"]

    # 3-5. Générer deux vrais DOCX et les envoyer via les routes d'upload (extraction + parsing réels)
    transcript_docx = _build_docx(
        [
            "Relevé de notes",
            "Algorithmique | INFO101 | 6 ECTS | 45h | 15.0/20",
        ]
    )
    description_docx = _build_docx(
        [
            "Matière : Algorithmique",
            "Code : INFO101",
            "Description : Structures de données et graphes",
            "Compétences : Python, Graphes, Complexité",
        ]
    )

    up_transcript = client.post(
        f"/api/equivalences/{request_id}/documents",
        headers=jwt_headers(candidate_token),
        data={"document_type": "transcript"},
        files={
            "file": (
                "releve.docx",
                transcript_docx,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert up_transcript.status_code == 201, up_transcript.text

    up_desc = client.post(
        f"/api/equivalences/{request_id}/documents",
        headers=jwt_headers(candidate_token),
        data={"document_type": "course_description"},
        files={
            "file": (
                "descriptif.docx",
                description_docx,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert up_desc.status_code == 201, up_desc.text

    # 6-7. Vérifier la persistance des ExtractedCourse et la présence de description + competencies
    with sqlite_sessions() as db:
        persisted = list(db.scalars(select(ExtractedCourse).order_by(ExtractedCourse.id.asc())).all())
        assert len(persisted) >= 2
        desc_courses = [
            c
            for c in persisted
            if isinstance(c.extracted_data, dict) and c.extracted_data.get("description")
        ]
        assert len(desc_courses) >= 1
        assert "Structures de données et graphes" in desc_courses[0].extracted_data["description"]
        assert desc_courses[0].extracted_data["competencies"] == [
            "Python",
            "Graphes",
            "Complexité",
        ]

    # 8. Consulter les matières via GET /courses
    courses_resp = client.get(
        f"/api/equivalences/{request_id}/courses",
        headers=jwt_headers(candidate_token),
    )
    assert courses_resp.status_code == 200, courses_resp.text
    courses = courses_resp.json()
    assert len(courses) >= 2
    target_course = next(c for c in courses if c["description"] is not None)

    # 9-10. Corriger la matière du relevé via PATCH /courses/{course_id} et vérifier correction_status == "corrected"
    transcript_course = next(c for c in courses if c["description"] is None)
    patch_resp = client.patch(
        f"/api/equivalences/{request_id}/courses/{transcript_course['id']}",
        headers=jwt_headers(candidate_token),
        json={
            "course_name": "Algorithmique avancée",
            "credits": 6,
            "hours": 45,
            "description": "Structures de données, graphes et programmation dynamique",
            "competencies": ["Python", "Graphes", "Programmation dynamique"],
        },
    )
    assert patch_resp.status_code == 200, patch_resp.text
    assert patch_resp.json()["correction_status"] == "corrected"

    # 11-12. Exécuter la comparaison SA-71 via la vraie route
    compare_resp = client.post(
        f"/api/equivalences/{request_id}/compare",
        headers=jwt_headers(candidate_token),
        json={"programme_pedagogique_id": programme_id},
    )
    assert compare_resp.status_code == 200, compare_resp.text
    compare_body = compare_resp.json()
    assert compare_body["request_id"] == request_id
    assert compare_body["programme_pedagogique_id"] == programme_id
    assert compare_body["status"] == "compared"
    assert isinstance(compare_body["overall_score"], (int, float))
    assert 0 < compare_body["overall_score"] <= 100
    assert len(compare_body["comparisons"]) >= 1
    first_match = compare_body["comparisons"][0]
    assert first_match["official_course_name"] == "Algorithmique avancée"
    assert first_match["candidate_course_name"] == "Algorithmique avancée"
    assert first_match["status"] in ("matched", "partial")

    # 13-14. Générer un rapport SA-72 et vérifier son association au dossier et son snapshot
    report_resp = client.post(
        f"/api/equivalences/{request_id}/reports",
        headers=jwt_headers(candidate_token),
        json={"programme_pedagogique_id": programme_id},
    )
    assert report_resp.status_code == 201, report_resp.text
    report_id = report_resp.json()["id"]
    assert report_resp.json()["request_id"] == request_id

    get_report_resp = client.get(
        f"/api/equivalences/{request_id}/reports/{report_id}",
        headers=jwt_headers(candidate_token),
    )
    assert get_report_resp.status_code == 200, get_report_resp.text
    report_body = get_report_resp.json()
    assert report_body["id"] == report_id
    assert report_body["comparison_status"] == "compared"
    assert report_body["overall_score"] == compare_body["overall_score"]
    assert report_body["comparison"]["comparisons"][0]["official_course_name"] == "Algorithmique avancée"
    assert report_body["comparison"]["comparisons"][0]["candidate_course_name"] == "Algorithmique avancée"

    # Isolation : un second candidat ne peut consulter ni les cours ni le rapport du premier
    register_candidate(client, "e2e-other-candidate@example.com")
    other_token = login_candidate(client, "e2e-other-candidate@example.com")["access_token"]
    assert (
        client.get(
            f"/api/equivalences/{request_id}/courses",
            headers=jwt_headers(other_token),
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/equivalences/{request_id}/reports/{report_id}",
            headers=jwt_headers(other_token),
        ).status_code
        == 404
    )

    # Scénario décision humaine avec un responsable_nau authentifié
    reviewer_reg = register_candidate(client, "e2e-reviewer@example.com")
    set_user_role(sqlite_sessions, reviewer_reg["user_id"], "responsable_nau")
    reviewer_token = login_candidate(client, "e2e-reviewer@example.com")["access_token"]

    decision_resp = client.put(
        f"/api/equivalences/review/reports/{report_id}/decision",
        headers=jwt_headers(reviewer_token),
        json={
            "decision": "validé",
            "comment": "Équivalence validée après vérification des compétences.",
        },
    )
    assert decision_resp.status_code == 200, decision_resp.text
    assert decision_resp.json()["status"] == "validé"
