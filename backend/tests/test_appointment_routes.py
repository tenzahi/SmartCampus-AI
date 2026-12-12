from datetime import datetime, timedelta, timezone

from epic23_test_support import (
    jwt_headers,
    login_candidate,
    register_candidate,
    set_user_role,
)


def test_appointments_lifecycle_and_rbac(epic23_app, fake_redis, sqlite_sessions):
    client = epic23_app(fake_redis)

    assert client.get("/api/appointments/slots/available").status_code == 401
    assert client.post("/api/appointments/slots", json={}).status_code == 401

    resp_reg = register_candidate(client, "resp-route@example.com")
    set_user_role(sqlite_sessions, resp_reg["user_id"], "responsable_nau")
    resp_token = login_candidate(client, "resp-route@example.com")["access_token"]

    admin_user = register_candidate(client, "admin-route@example.com")
    set_user_role(sqlite_sessions, admin_user["user_id"], "admin")
    admin_token = login_candidate(client, "admin-route@example.com")["access_token"]

    register_candidate(client, "cand1-route@example.com")
    cand1_token = login_candidate(client, "cand1-route@example.com")["access_token"]
    register_candidate(client, "cand2-route@example.com")
    cand2_token = login_candidate(client, "cand2-route@example.com")["access_token"]

    start = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    end = (datetime.now(timezone.utc) + timedelta(days=2, minutes=30)).isoformat()

    # Un candidat ne peut pas créer de créneau -> 403
    assert (
        client.post(
            "/api/appointments/slots",
            headers=jwt_headers(cand1_token),
            json={"starts_at": start, "ends_at": end},
        ).status_code
        == 403
    )

    slot_resp = client.post(
        "/api/appointments/slots",
        headers=jwt_headers(resp_token),
        json={"starts_at": start, "ends_at": end, "location": "Visio"},
    )
    assert slot_resp.status_code == 201, slot_resp.text
    slot_id = slot_resp.json()["id"]

    avail = client.get(
        "/api/appointments/slots/available",
        headers=jwt_headers(cand1_token),
    )
    assert avail.status_code == 200
    assert any(s["id"] == slot_id for s in avail.json())

    booked = client.post(
        "/api/appointments",
        headers=jwt_headers(cand1_token),
        json={"slot_id": slot_id, "notes": "Dossier équivalence"},
    )
    assert booked.status_code == 201, booked.text
    appt_id = booked.json()["id"]
    reviewed = client.get(
        "/api/appointments/review/appointments?status=pending",
        headers=jwt_headers(resp_token),
    )
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()[0]["candidate_email"] == "cand1-route@example.com"
    assert reviewed.json()[0]["status"] == "pending"
    assert client.get(
        "/api/appointments/review/appointments",
        headers=jwt_headers(admin_token),
    ).status_code == 403
    candidate_appointments = client.get(
        "/api/appointments",
        headers=jwt_headers(cand1_token),
    )
    assert candidate_appointments.status_code == 200
    candidate_appointment = candidate_appointments.json()[0]
    assert candidate_appointment["slot_id"] == slot_id
    assert candidate_appointment["location"] == "Visio"
    assert candidate_appointment["starts_at"].startswith(start[:19])
    assert candidate_appointment["ends_at"].startswith(end[:19])

    # Double réservation -> 409
    assert (
        client.post(
            "/api/appointments",
            headers=jwt_headers(cand2_token),
            json={"slot_id": slot_id},
        ).status_code
        == 409
    )

    # Isolation : cand2 ne peut ni consulter ni annuler le rendez-vous de cand1 -> 404
    assert (
        client.get(
            f"/api/appointments/{appt_id}",
            headers=jwt_headers(cand2_token),
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/appointments/{appt_id}/cancel",
            headers=jwt_headers(cand2_token),
        ).status_code
        == 404
    )

    confirmed = client.put(
        f"/api/appointments/review/{appt_id}/confirm",
        headers=jwt_headers(resp_token),
    )
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["status"] == "confirmed"
    assert client.put(
        f"/api/appointments/review/{appt_id}/confirm",
        headers=jwt_headers(admin_token),
    ).status_code == 403

    cancelled = client.post(
        f"/api/appointments/{appt_id}/cancel",
        headers=jwt_headers(cand1_token),
    )
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "cancelled"

    rebooked = client.post(
        "/api/appointments",
        headers=jwt_headers(cand2_token),
        json={"slot_id": slot_id},
    )
    assert rebooked.status_code == 201, rebooked.text
