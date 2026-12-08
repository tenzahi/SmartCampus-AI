from epic23_test_support import jwt_headers, login_candidate, register_candidate, set_user_role


def test_admin_manages_only_the_three_supported_roles_and_rbac_is_enforced(
    epic23_app, fake_redis, sqlite_sessions
):
    client = epic23_app(fake_redis)

    admin_reg = register_candidate(client, "admin-rbac@example.com")
    set_user_role(sqlite_sessions, admin_reg["user_id"], "admin")
    admin_token = login_candidate(client, "admin-rbac@example.com")["access_token"]

    cand_reg = register_candidate(client, "cand-rbac@example.com")
    cand_token = login_candidate(client, "cand-rbac@example.com")["access_token"]

    # 1 & 2. Admin crée un compte Responsable NAU puis refuse l'ancien role.
    res_create = client.post(
        "/api/admin/users",
        headers=jwt_headers(admin_token),
        json={
            "email": "nau-new@example.com",
            "password": "StrongPassword123!",
            "full_name": "Resp NAU",
            "role": "responsable_nau",
        },
    )
    assert res_create.status_code == 201, res_create.text
    assert res_create.json()["role"] == "responsable_nau"
    rejected_role = client.post(
        "/api/admin/users",
        headers=jwt_headers(admin_token),
        json={
            "email": "legacy-entretien@example.com",
            "password": "StrongPassword123!",
            "full_name": "Legacy role",
            "role": "responsable_entretien",
        },
    )
    assert rejected_role.status_code == 400
    listed_users = client.get(
        "/api/admin/users",
        headers=jwt_headers(admin_token),
    )
    assert listed_users.status_code == 200
    assert next(
        user for user in listed_users.json()
        if user["email"] == "nau-new@example.com"
    )["role"] == "responsable_nau"

    # Login du compte Responsable NAU créé
    resp_token = client.post(
        "/api/auth/login",
        data={"username": "nau-new@example.com", "password": "StrongPassword123!"},
    ).json()["access_token"]

    # 3. Admin modifie le rôle d'un utilisateur vers Responsable NAU
    res_patch = client.patch(
        f"/api/admin/users/{cand_reg['user_id']}/role",
        headers=jwt_headers(admin_token),
        json={"role": "responsable_nau"},
    )
    assert res_patch.status_code == 200, res_patch.text
    assert res_patch.json()["role"] == "responsable_nau"
    audit_events = client.get(
        "/api/admin/audit-events",
        params={
            "action": "user.role_changed",
            "target_email": "cand-rbac@example.com",
        },
        headers=jwt_headers(admin_token),
    )
    assert audit_events.status_code == 200
    assert audit_events.json()["items"][0]["details"] == {
        "from_role": "candidate",
        "to_role": "responsable_nau",
    }

    # 4 & 5. Candidate et Responsable NAU reçoivent 403 sur les routes d'administration
    for forbidden_token in (cand_token, resp_token):
        r_post = client.post(
            "/api/admin/users",
            headers=jwt_headers(forbidden_token),
            json={
                "email": "blocked@example.com",
                "password": "StrongPassword123!",
                "full_name": "Blocked",
                "role": "responsable_nau",
            },
        )
        assert r_post.status_code == 403

        r_patch = client.patch(
            f"/api/admin/users/{cand_reg['user_id']}/role",
            headers=jwt_headers(forbidden_token),
            json={"role": "admin"},
        )
        assert r_patch.status_code == 403

    # 6. Les rôles admin et responsable_nau restent fonctionnels
    res_nau = client.post(
        "/api/admin/users",
        headers=jwt_headers(admin_token),
        json={
            "email": "nau-second@example.com",
            "password": "StrongPassword123!",
            "full_name": "Resp NAU",
            "role": "responsable_nau",
        },
    )
    assert res_nau.status_code == 201
    assert res_nau.json()["role"] == "responsable_nau"
    nau_token = client.post(
        "/api/auth/login",
        data={"username": "nau-new@example.com", "password": "StrongPassword123!"},
    ).json()["access_token"]

    # 7. Les routes de gestion des rendez-vous sont interdites à admin
    for non_nau_token in (admin_token,):
        r_slot = client.post(
            "/api/appointments/slots",
            headers=jwt_headers(non_nau_token),
            json={
                "starts_at": "2027-01-10T10:00:00Z",
                "ends_at": "2027-01-10T10:30:00Z",
                "location": "Salle A",
            },
        )
        assert r_slot.status_code == 403

    r_slot = client.post(
        "/api/appointments/slots",
        headers=jwt_headers(resp_token),
        json={
            "starts_at": "2027-01-10T10:00:00Z",
            "ends_at": "2027-01-10T10:30:00Z",
            "location": "Salle A",
        },
    )
    assert r_slot.status_code == 201, r_slot.text
