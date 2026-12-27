"""Tests des notifications intelligentes du candidat."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from app.db.models import (
    Appointment,
    AppointmentSlot,
    CompetencyReport,
    EquivalenceDocument,
    EquivalenceRequest,
    InterviewEvaluation,
    InterviewSession,
    Preinscription,
    User,
)
from app.services import candidate_notifications as service
from app.services.llm_client import LLMUnavailableError
from epic23_test_support import (
    MemoryRedis,
    jwt_headers,
    login_candidate,
    register_candidate,
    set_user_role,
)

MAINTENANT = datetime(2027, 1, 10, 9, 0, tzinfo=timezone.utc)


# --------------------------------------------------------------------------
# Outils
# --------------------------------------------------------------------------

def _utilisateur(db, email="cand@example.com", role="candidate", profil=None) -> User:
    user = User(
        email=email,
        password_hash="hashed",
        full_name="Ghofrane Test",
        role=role,
        is_active=True,
        orientation_profile=profil if profil is not None else {},
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _formation(db, programme_id=1, nom="Cycle Ingénieur Informatique"):
    db.execute(text(
        "CREATE TABLE IF NOT EXISTS programmes (id INTEGER PRIMARY KEY, "
        "etablissement VARCHAR(100) NOT NULL, nom VARCHAR(200) NOT NULL, "
        "niveau VARCHAR(100) NOT NULL, description TEXT)"
    ))
    db.execute(
        text("INSERT INTO programmes (id, etablissement, nom, niveau) VALUES (:id, 'IIT', :nom, 'Ingénieur')"),
        {"id": programme_id, "nom": nom},
    )
    db.commit()


def _preinscription(db, user, status="draft", programme_id=1, complet=False, **champs):
    valeurs = dict(
        first_name="Ghofrane", last_name="Test", email="cand@example.com",
        phone="+21620000000", nationality="Tunisienne",
        education_level="Licence", origin_institution="ISET Sfax",
    ) if complet else {"first_name": "Ghofrane"}
    valeurs.update(champs)
    dossier = Preinscription(
        user_id=user.id, programme_id=programme_id, academic_year="2026-2027",
        status=status, **valeurs,
    )
    db.add(dossier)
    db.commit()
    db.refresh(dossier)
    return dossier


def _rendez_vous(db, candidat, responsable, debut, status="confirmed", lieu="Bureau NAU"):
    creneau = AppointmentSlot(
        responsable_user_id=responsable.id, starts_at=debut,
        ends_at=debut + timedelta(minutes=30), location=lieu, is_available=False,
    )
    db.add(creneau)
    db.commit()
    rendez_vous = Appointment(slot_id=creneau.id, candidate_user_id=candidat.id, status=status)
    db.add(rendez_vous)
    db.commit()
    return rendez_vous


def _demande_equivalence(db, user, status="draft"):
    demande = EquivalenceRequest(
        user_id=user.id, origin_institution="Université X", origin_country="France",
        origin_degree="Licence", origin_level="L3", status=status,
    )
    db.add(demande)
    db.commit()
    db.refresh(demande)
    return demande


def _document(db, demande, document_type="transcript", status="uploaded"):
    document = EquivalenceDocument(
        request_id=demande.id, document_type=document_type,
        original_filename="releve.pdf", storage_key=f"k/{demande.id}/{document_type}",
        size_bytes=1000, mime_type="application/pdf", sha256="a" * 64, status=status,
    )
    db.add(document)
    db.commit()
    return document



# --------------------------------------------------------------------------
# Étape 1 et 2 : règles et priorités
# --------------------------------------------------------------------------

def test_candidat_sans_dossier_recoit_seulement_le_profil_a_completer(sqlite_sessions):
    with sqlite_sessions() as db:
        user = _utilisateur(db)
        notifications = service.analyser_dossier(db, user, MAINTENANT)
    assert [n.id for n in notifications] == ["profil-orientation-vide"]
    assert notifications[0].priorite == "basse"


def test_profil_avec_champs_vides_compte_comme_vide(sqlite_sessions):
    with sqlite_sessions() as db:
        user = _utilisateur(db, profil={"diplome": "  ", "interets": [], "objectifs": {"court": ""}})
        assert [n.id for n in service.analyser_dossier(db, user, MAINTENANT)] == ["profil-orientation-vide"]


def test_profil_rempli_ne_declenche_rien(sqlite_sessions):
    with sqlite_sessions() as db:
        user = _utilisateur(db, profil={"diplome": "Licence", "objectif": "Data"})
        assert service.analyser_dossier(db, user, MAINTENANT) == []


def test_brouillon_incomplet_liste_les_champs_manquants_et_le_lien(sqlite_sessions):
    with sqlite_sessions() as db:
        _formation(db, 7, "Master Data Science")
        user = _utilisateur(db, profil={"diplome": "Licence"})
        _preinscription(db, user, programme_id=7)
        [notif] = service.analyser_dossier(db, user, MAINTENANT)
    assert notif.priorite == "haute"
    assert notif.type == "dossier_incomplet"
    assert "Master Data Science" in notif.message
    assert "téléphone" in notif.message and "nationalité" in notif.message
    assert "prénom" not in notif.message
    assert notif.action_lien == "/candidate/pre-registration?formation=7"


def test_brouillon_complet_demande_de_soumettre(sqlite_sessions):
    with sqlite_sessions() as db:
        user = _utilisateur(db, profil={"diplome": "Licence"})
        _preinscription(db, user, complet=True)
        [notif] = service.analyser_dossier(db, user, MAINTENANT)
    assert notif.priorite == "moyenne"
    assert notif.action_libelle == "Soumettre mon dossier"
    # Sans table des formations, le nom de secours est utilisé.
    assert "formation n° 1" in notif.message


def test_refus_recent_affiche_le_motif_et_refus_ancien_disparait(sqlite_sessions):
    with sqlite_sessions() as db:
        user = _utilisateur(db, profil={"diplome": "Licence"})
        _preinscription(
            db, user, status="rejected", complet=True, programme_id=1,
            decision_comment="Moyenne insuffisante", reviewed_at=MAINTENANT - timedelta(days=2),
        )
        _preinscription(
            db, user, status="rejected", complet=True, programme_id=2,
            reviewed_at=MAINTENANT - timedelta(days=90),
        )
        notifications = service.analyser_dossier(db, user, MAINTENANT)
    assert len(notifications) == 1
    assert notifications[0].priorite == "haute"
    assert "Motif : Moyenne insuffisante." in notifications[0].message
    assert notifications[0].action_lien == "/candidate/orientation"


def test_acceptation_propose_un_rendez_vous(sqlite_sessions):
    with sqlite_sessions() as db:
        user = _utilisateur(db, profil={"diplome": "Licence"})
        _preinscription(db, user, status="accepted", complet=True)
        [notif] = service.analyser_dossier(db, user, MAINTENANT)
    assert notif.type == "decision"
    assert notif.action_lien == "/candidate/appointments"


def test_rendez_vous_priorite_selon_la_date(sqlite_sessions):
    with sqlite_sessions() as db:
        user = _utilisateur(db, profil={"diplome": "Licence"})
        resp = _utilisateur(db, "resp@example.com", role="responsable_nau")
        _rendez_vous(db, user, resp, MAINTENANT + timedelta(hours=20))
        _rendez_vous(db, user, resp, MAINTENANT + timedelta(days=5))
        _rendez_vous(db, user, resp, MAINTENANT + timedelta(days=20))
        _rendez_vous(db, user, resp, MAINTENANT + timedelta(days=3), status="pending")
        _rendez_vous(db, user, resp, MAINTENANT - timedelta(days=1))          # passé
        _rendez_vous(db, user, resp, MAINTENANT + timedelta(days=1), status="cancelled")
        notifications = service.analyser_dossier(db, user, MAINTENANT)
    assert [(n.titre, n.priorite) for n in notifications] == [
        ("Rendez-vous imminent", "haute"),
        ("Rappel de rendez-vous", "moyenne"),
        ("Rendez-vous en attente de confirmation", "basse"),
        ("Rendez-vous confirmé", "basse"),
    ]
    # Heure de Tunisie (UTC+1) : 09h00 UTC + 20 h = 06h00 UTC le 11/01 -> 06h00 + 1 h.
    assert "11/01/2027 à 06h00" in notifications[0].message
    assert "Bureau NAU" in notifications[0].message


def test_equivalence_releve_manquant_illisible_ou_a_verifier(sqlite_sessions):
    with sqlite_sessions() as db:
        user = _utilisateur(db, profil={"diplome": "Licence"})
        sans_releve = _demande_equivalence(db, user)
        _document(db, sans_releve, document_type="course_description")
        illisible = _demande_equivalence(db, user, status="processing")
        _document(db, illisible, status="failed")
        a_verifier = _demande_equivalence(db, user, status="review_required")
        _document(db, a_verifier, status="extracted")
        terminee = _demande_equivalence(db, user, status="completed")
        notifications = service.analyser_dossier(db, user, MAINTENANT)
    ids = {n.id for n in notifications}
    assert f"equivalence-releve-manquant-{sans_releve.id}" in ids
    assert f"equivalence-releve-illisible-{illisible.id}" in ids
    assert f"equivalence-a-verifier-{a_verifier.id}" in ids
    assert not any(str(terminee.id) == n.id.rsplit("-", 1)[1] for n in notifications)
    assert [n.priorite for n in notifications] == ["haute", "haute", "moyenne"]


def test_entretien_en_cours_et_rapport_disponible(sqlite_sessions):
    with sqlite_sessions() as db:
        user = _utilisateur(db, profil={"diplome": "Licence"})
        evaluateur = _utilisateur(db, "eval@example.com", role="responsable_nau")
        en_cours = InterviewSession(
            candidate_id=user.id, status="in_progress", current_question_index=2, total_questions=5
        )
        evaluee = InterviewSession(candidate_id=user.id, status="completed", total_questions=5)
        attente = InterviewSession(candidate_id=user.id, status="completed", total_questions=5)
        db.add_all([en_cours, evaluee, attente])
        db.commit()
        evaluation = InterviewEvaluation(
            session_id=evaluee.id, candidate_id=user.id, evaluator_id=evaluateur.id, overall_score=15
        )
        db.add(evaluation)
        db.commit()
        db.add(CompetencyReport(
            evaluation_id=evaluation.id, session_id=evaluee.id, candidate_id=user.id,
            evaluator_id=evaluateur.id, overall_score=15, report_data={},
        ))
        db.commit()
        notifications = service.analyser_dossier(db, user, MAINTENANT)
    par_id = {n.id: n for n in notifications}
    assert len(notifications) == 2
    assert "2 question(s) sur 5" in par_id[f"entretien-a-terminer-{en_cours.id}"].message
    assert par_id[f"entretien-rapport-{evaluee.id}"].action_lien == (
        f"/candidate/interview/reports/{evaluee.id}"
    )


def test_tri_global_haute_puis_moyenne_puis_basse(sqlite_sessions):
    with sqlite_sessions() as db:
        user = _utilisateur(db)                                   # profil vide -> basse
        _preinscription(db, user, status="accepted", complet=True)  # moyenne
        _demande_equivalence(db, user)                            # haute
        notifications = service.analyser_dossier(db, user, MAINTENANT)
    assert [n.priorite for n in notifications] == ["haute", "moyenne", "basse"]
    assert service.compter(notifications) == {"haute": 1, "moyenne": 1, "basse": 1, "total": 3}


def test_les_notifications_d_un_autre_candidat_ne_sont_pas_melangees(sqlite_sessions):
    with sqlite_sessions() as db:
        moi = _utilisateur(db, profil={"diplome": "Licence"})
        autre = _utilisateur(db, "autre@example.com")
        _preinscription(db, autre)
        _demande_equivalence(db, autre)
        assert service.analyser_dossier(db, moi, MAINTENANT) == []


# --------------------------------------------------------------------------
# Étape 3 : conseil IA, cache et secours
# --------------------------------------------------------------------------

def test_conseil_regles_puis_ia_en_cache(sqlite_sessions, monkeypatch):
    appels = []

    def faux_chat(messages, tools=None, *, num_predict=None):
        appels.append((messages, num_predict))
        return {"role": "assistant", "content": "Complétez d'abord votre téléphone. Ensuite soumettez."}

    monkeypatch.setattr(service.llm_client, "chat", faux_chat)
    redis = MemoryRedis()
    with sqlite_sessions() as db:
        user = _utilisateur(db)
        _preinscription(db, user)
        notifications = service.analyser_dossier(db, user, MAINTENANT)

    conseil, messages = service.conseil(redis, user, notifications)
    assert conseil["source"] == "regles"
    assert "dossier de préinscription incomplet" in conseil["message"]
    assert messages is not None and "Ghofrane" in messages[1]["content"]

    # Deuxième visite pendant le calcul : pas de second appel demandé.
    assert service.conseil(redis, user, notifications)[1] is None

    cle = service.cle_conseil(user, service.signature(user, notifications))
    service.generer_conseil_ia(redis, cle, messages)
    assert len(appels) == 1 and appels[0][1] == 120

    conseil, messages = service.conseil(redis, user, notifications)
    assert conseil == {
        "message": "Complétez d'abord votre téléphone. Ensuite soumettez.",
        "source": "ia",
    }
    assert messages is None


def test_conseil_change_quand_le_dossier_change(sqlite_sessions):
    with sqlite_sessions() as db:
        user = _utilisateur(db)
        avant = service.analyser_dossier(db, user, MAINTENANT)
        _preinscription(db, user)
        apres = service.analyser_dossier(db, user, MAINTENANT)
    assert service.signature(user, avant) != service.signature(user, apres)


def test_modele_indisponible_garde_le_conseil_par_regles(sqlite_sessions, monkeypatch):
    def panne(*args, **kwargs):
        raise LLMUnavailableError("Ollama arrêté")

    monkeypatch.setattr(service.llm_client, "chat", panne)
    redis = MemoryRedis()
    with sqlite_sessions() as db:
        user = _utilisateur(db)
        notifications = service.analyser_dossier(db, user, MAINTENANT)
    conseil, messages = service.conseil(redis, user, notifications)
    cle = service.cle_conseil(user, service.signature(user, notifications))
    service.generer_conseil_ia(redis, cle, messages)  # ne lève pas d'erreur
    assert redis.get(cle) is None
    assert service.conseil(redis, user, notifications)[0]["source"] == "regles"


def test_dossier_a_jour_ne_demande_pas_le_modele(sqlite_sessions):
    with sqlite_sessions() as db:
        user = _utilisateur(db, profil={"diplome": "Licence"})
        conseil, messages = service.conseil(MemoryRedis(), user, [])
    assert messages is None
    assert "à jour" in conseil["message"]


# --------------------------------------------------------------------------
# Route
# --------------------------------------------------------------------------

def test_route_notifications_securite_et_contenu(epic23_app, fake_redis, sqlite_sessions, monkeypatch):
    appels = []
    monkeypatch.setattr(
        service.llm_client, "chat",
        lambda messages, tools=None, *, num_predict=None: appels.append(1) or {"content": "Conseil IA."},
    )
    client = epic23_app(fake_redis)
    assert client.get("/api/candidate/notifications").status_code == 401

    resp = register_candidate(client, "resp-notif@example.com")
    set_user_role(sqlite_sessions, resp["user_id"], "responsable_nau")
    resp_token = login_candidate(client, "resp-notif@example.com")["access_token"]
    assert client.get(
        "/api/candidate/notifications", headers=jwt_headers(resp_token)
    ).status_code == 403

    cand = register_candidate(client, "cand-notif@example.com")
    token = login_candidate(client, "cand-notif@example.com")["access_token"]
    with sqlite_sessions() as db:
        user = db.get(User, cand["user_id"])
        _preinscription(db, user, programme_id=3)

    premiere = client.get("/api/candidate/notifications", headers=jwt_headers(token))
    assert premiere.status_code == 200, premiere.text
    corps = premiere.json()
    assert corps["compteur"]["total"] == len(corps["notifications"]) == 2
    assert corps["notifications"][0]["priorite"] == "haute"
    assert corps["notifications"][0]["action"] == {
        "libelle": "Compléter mon dossier",
        "lien": "/candidate/pre-registration?formation=3",
    }
    assert corps["conseil"]["source"] == "regles"
    assert appels == [1]  # calculé en arrière-plan, après la réponse

    seconde = client.get("/api/candidate/notifications", headers=jwt_headers(token)).json()
    assert seconde["conseil"] == {"message": "Conseil IA.", "source": "ia"}
    assert appels == [1]  # servi depuis le cache, sans nouvel appel
