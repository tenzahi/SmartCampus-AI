"""Create isolated, repeatable SA-81 browser-test fixtures.

This script accepts only backend/.env.test endpoints and refuses every other
database or Redis target. It creates synthetic users and a synthetic catalogue
pair; it never deletes or updates existing business records.
"""

from __future__ import annotations

import json
import os
import secrets
import sys
import uuid
from pathlib import Path

from dotenv import load_dotenv
from redis import Redis
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
ENV_FILE = ROOT / "backend" / ".env.test"
CREDENTIALS_FILE = ROOT / "frontend" / ".playwright-sa81-credentials.json"


def fail(message: str) -> None:
    raise SystemExit(message)


def main() -> None:
    if not ENV_FILE.is_file():
        fail("backend/.env.test is required; no fallback environment is allowed.")
    load_dotenv(ENV_FILE, override=True)
    database_url = os.environ.get("TEST_DATABASE_URL", "")
    redis_url = os.environ.get("TEST_REDIS_URL", "")
    if os.environ.get("TESTING", "").lower() != "true":
        fail("TESTING=true is required.")

    db_target = make_url(database_url)
    redis_target = make_url(redis_url)
    if not (
        db_target.get_backend_name() == "postgresql"
        and db_target.host == "127.0.0.1"
        and db_target.port == 5435
        and db_target.database == "smartcampus_test"
    ):
        fail("Refusing to seed: TEST_DATABASE_URL must target 127.0.0.1:5435/smartcampus_test.")
    if not (
        redis_target.get_backend_name() == "redis"
        and redis_target.host == "127.0.0.1"
        and redis_target.port == 6380
        and str(redis_target.database) == "0"
    ):
        fail("Refusing to seed: TEST_REDIS_URL must target 127.0.0.1:6380/0.")

    os.environ["DATABASE_URL"] = database_url
    os.environ["REDIS_URL"] = redis_url
    engine = create_engine(database_url, pool_pre_ping=True)
    with engine.connect() as connection:
        active_database = connection.scalar(text("SELECT current_database()"))
        if active_database != "smartcampus_test":
            fail("Refusing to seed: active database is not smartcampus_test.")
    if not Redis.from_url(redis_url).ping():
        fail("Refusing to seed: isolated test Redis did not answer PING.")

    from app.core.security import verify_password
    from app.db.models import User
    from app.db.session import SessionLocal
    from app.services.auth_service import register_user
    from app.services.formation_service import FormationService

    if CREDENTIALS_FILE.exists():
        credentials = json.loads(CREDENTIALS_FILE.read_text(encoding="utf-8"))
    else:
        suffix = uuid.uuid4().hex[:12]
        credentials = {
            "candidate": {
                "email": f"sa81-candidate-{suffix}@example.invalid",
                "password": secrets.token_urlsafe(32),
                "role": "candidate",
                "full_name": "SA-81 Synthetic Candidate",
            },
            "responsable": {
                "email": f"sa81-responsable-{suffix}@example.invalid",
                "password": secrets.token_urlsafe(32),
                "role": "responsable_nau",
                "full_name": "SA-81 Synthetic Responsable",
            },
            "fixture_tag": f"SA81-E2E-{suffix}",
        }
        CREDENTIALS_FILE.write_text(
            json.dumps(credentials, indent=2), encoding="utf-8"
        )

    with SessionLocal() as db:
        for role_key in ("candidate", "responsable"):
            item = credentials[role_key]
            user = db.scalar(select(User).where(User.email == item["email"]))
            if user is None:
                user = register_user(
                    db,
                    item["email"],
                    item["password"],
                    item["full_name"],
                    commit=False,
                )
                user.role = item["role"]
                db.commit()
            if user.role != item["role"] or not verify_password(
                item["password"], user.password_hash
            ):
                fail(f"Stored synthetic {role_key} account failed verification.")
            item["user_id"] = user.id

    tag = credentials["fixture_tag"]
    formations = FormationService.list_formations(q=tag, limit=10)
    if formations:
        formation_id = formations[0]["id"]
    else:
        formation = FormationService.create_formation(
            {
                "nom": f"{tag} Licence informatique",
                "etablissement": "IIT",
                "niveau": "Licence",
                "description": "Donnée synthétique pour les tests Playwright SA-81.",
            }
        )
        formation_id = formation["id"]

    with engine.begin() as connection:
        existing_tariff = connection.scalar(
            text("SELECT id FROM tarifs WHERE type_frais = :tag LIMIT 1"),
            {"tag": tag},
        )
        if existing_tariff is None:
            connection.execute(
                text(
                    "INSERT INTO tarifs "
                    "(programme_id, montant, devise, type_frais, description, "
                    "annee_academique, actif, modalite_paiement, statut_publication) "
                    "VALUES (:programme_id, 1250.00, 'TND', :tag, :description, "
                    "'2026-2027', TRUE, 'Paiement synthétique en deux échéances', 'publie')"
                ),
                {
                    "programme_id": formation_id,
                    "tag": tag,
                    "description": "Tarif synthétique de test SA-81.",
                },
            )

    credentials["formation_id"] = formation_id
    CREDENTIALS_FILE.write_text(
        json.dumps(credentials, indent=2), encoding="utf-8"
    )
    print(
        "Safe SA-81 fixtures ready: database=smartcampus_test; "
        f"candidate_id={credentials['candidate']['user_id']}; "
        f"responsable_id={credentials['responsable']['user_id']}; "
        f"formation_id={formation_id}. Credentials were not printed."
    )
    engine.dispose()


if __name__ == "__main__":
    main()
