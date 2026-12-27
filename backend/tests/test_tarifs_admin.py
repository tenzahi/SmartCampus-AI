"""SA-96 : administration des tarifs (service réel sur une base SQLite)."""

import sqlite3
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.routes import tarifs as tarifs_routes
from app.core.dependencies import catalogue_writer, get_current_user
from app.core.exceptions import SmartCampusException, smartcampus_exception_handler
from app.db.session import get_db
from app.services import catalogue_service, tarif_service

# PostgreSQL accepte les Decimal ; SQLite (tests uniquement) a besoin d'un adaptateur.
sqlite3.register_adapter(Decimal, float)


@pytest.fixture
def app(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    with engine.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE tarifs (id INTEGER PRIMARY KEY, programme_id INTEGER, "
                "programme_pedagogique_id INTEGER, montant NUMERIC, devise TEXT, "
                "type_frais TEXT, description TEXT, annee_academique TEXT, "
                "modalite_paiement TEXT, actif BOOLEAN, statut_publication TEXT, "
                "date_debut_validite DATE, date_fin_validite DATE)"
            )
        )
    monkeypatch.setattr(catalogue_service, "engine", engine)
    monkeypatch.setattr(
        tarif_service.FormationService,
        "get_formation_by_id",
        staticmethod(lambda i: {"id": i} if i == 1 else None),
    )
    monkeypatch.setattr(
        tarif_service.ProgrammePedagogiqueService,
        "get_programme_pedagogique_by_id",
        staticmethod(lambda i: {"id": i} if i == 5 else None),
    )
    sessions = sessionmaker(bind=engine)

    def db():
        with sessions() as session:
            yield session

    application = FastAPI()
    application.add_exception_handler(
        SmartCampusException, smartcampus_exception_handler
    )
    application.include_router(tarifs_routes.router)
    application.dependency_overrides[get_db] = db
    return application


@pytest.fixture
def client(app):
    app.dependency_overrides[catalogue_writer] = lambda: SimpleNamespace(id=1)
    return TestClient(app)


def payload(**overrides):
    return {
        "programme_id": 1,
        "montant": 6500.5,
        "type_frais": "scolarite",
        "annee_academique": "2026-2027",
        **overrides,
    }


def test_creer_lister_modifier_supprimer(client):
    created = client.post("/api/tarifs", json=payload(statut_publication="brouillon"))
    assert created.status_code == 201, created.text
    tarif = created.json()
    assert tarif["montant"] == 6500.5
    assert tarif["devise"] == "TND"

    # Le brouillon est visible dans l'espace d'administration.
    assert [t["id"] for t in client.get("/api/tarifs").json()] == [tarif["id"]]

    url = f"/api/tarifs/{tarif['id']}"
    updated = client.put(url, json={"montant": 7000, "statut_publication": "publie"})
    assert updated.status_code == 200, updated.text
    assert updated.json()["montant"] == 7000
    assert updated.json()["type_frais"] == "scolarite"

    assert client.delete(url).status_code == 200
    assert client.get("/api/tarifs").json() == []
    assert client.delete(url).status_code == 404


def test_changer_de_parent_libere_l_ancien(client):
    tarif = client.post("/api/tarifs", json=payload()).json()
    updated = client.put(
        f"/api/tarifs/{tarif['id']}", json={"programme_pedagogique_id": 5}
    ).json()
    assert updated["programme_id"] is None
    assert updated["programme_pedagogique_id"] == 5


@pytest.mark.parametrize(
    ("overrides", "status_code"),
    [
        ({"montant": -1}, 422),
        ({"devise": "GBP"}, 422),
        ({"type_frais": "  "}, 422),
        ({"annee_academique": "2026"}, 422),
        ({"programme_id": None}, 422),
        ({"programme_pedagogique_id": 5}, 422),
        ({"statut_publication": "inconnu"}, 422),
        ({"annee_academique": "2026-2029"}, 400),
        ({"programme_id": 99}, 400),
        (
            {"date_debut_validite": "2027-01-01", "date_fin_validite": "2026-01-01"},
            400,
        ),
    ],
)
def test_creation_refuse_les_donnees_invalides(client, overrides, status_code):
    response = client.post("/api/tarifs", json=payload(**overrides))
    assert response.status_code == status_code, response.text
    assert client.get("/api/tarifs").json() == []


def test_modification_refuse_une_periode_inversee(client):
    tarif = client.post("/api/tarifs", json=payload())
    response = client.put(
        f"/api/tarifs/{tarif.json()['id']}",
        json={"date_debut_validite": "2026-09-01", "date_fin_validite": "2026-01-01"},
    )
    assert response.status_code == 400


def test_un_candidat_ne_peut_pas_administrer_les_tarifs(app):
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=2, role="candidate"
    )
    client = TestClient(app)
    assert client.get("/api/tarifs").status_code == 403
    assert client.post("/api/tarifs", json=payload()).status_code == 403
    assert client.delete("/api/tarifs/1").status_code == 403
