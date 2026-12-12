"""Initialise le premier compte administrateur de SmartCampus AI.

Cette commande est volontairement distincte de l'inscription publique et
refuse les cibles de test afin d'éviter toute création accidentelle.
"""

from __future__ import annotations

from collections.abc import Callable
from getpass import getpass
from typing import Any

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import select, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import engine
from app.core.security import get_password_hash
from app.db.models import User
from app.db.session import SessionLocal


ADVISORY_LOCK_KEY = 839_241_607_114
TEST_DATABASE_NAME = "smartcampus_test"
TEST_DATABASE_PORT = 5435
_email_adapter = TypeAdapter(EmailStr)


class BootstrapError(RuntimeError):
    """Erreur contrôlée pendant l'initialisation du premier Admin."""


def safe_database_target(database_engine: Engine) -> str:
    """Retourne une description de cible sans identifiants de connexion."""

    url = database_engine.url
    backend = url.get_backend_name()
    host = url.host or "(local)"
    port = url.port or "(défaut)"
    database = url.database or "(inconnue)"
    return f"{backend}://{host}:{port}/{database}"


def validate_database_target(database_engine: Engine) -> None:
    """Refuse les cibles non PostgreSQL et toutes les cibles de test."""

    url = database_engine.url
    if url.get_backend_name() != "postgresql":
        raise BootstrapError("La cible doit être une base PostgreSQL.")
    if (url.database or "").casefold() == TEST_DATABASE_NAME:
        raise BootstrapError("La base smartcampus_test est interdite.")
    if url.port == TEST_DATABASE_PORT:
        raise BootstrapError("Le port PostgreSQL de test 5435 est interdit.")


def validate_inputs(full_name: str, email: str, password: str, confirmation: str) -> tuple[str, str]:
    """Valide les données saisies sans jamais retourner le mot de passe."""

    normalized_name = full_name.strip()
    if not normalized_name or len(normalized_name) > 200:
        raise BootstrapError("Le nom complet est obligatoire et limité à 200 caractères.")

    try:
        normalized_email = str(_email_adapter.validate_python(email.strip()))
    except ValidationError as exc:
        raise BootstrapError("L'adresse email est invalide.") from exc

    if len(password) < 8:
        raise BootstrapError("Le mot de passe doit contenir au moins 8 caractères.")
    if password != confirmation:
        raise BootstrapError("Les mots de passe ne correspondent pas.")
    return normalized_name, normalized_email


def bootstrap_admin(
    *,
    database_engine: Engine = engine,
    session_factory: sessionmaker[Session] = SessionLocal,
    input_fn: Callable[[str], str] = input,
    password_fn: Callable[[str], str] = getpass,
) -> None:
    """Crée exactement un premier compte Admin après confirmation explicite."""

    target = safe_database_target(database_engine)
    print(f"Base ciblée : {target}")
    validate_database_target(database_engine)
    if input_fn("Confirmer la création du premier administrateur ? [oui/non] ").strip().casefold() != "oui":
        raise BootstrapError("Création annulée.")

    full_name = input_fn("Nom complet : ")
    email = input_fn("Adresse email : ")
    password = password_fn("Mot de passe : ")
    confirmation = password_fn("Confirmer le mot de passe : ")
    normalized_name, normalized_email = validate_inputs(
        full_name,
        email,
        password,
        confirmation,
    )

    try:
        with session_factory.begin() as db:
            # Le verrou transactionnel rend la vérification et l'insertion
            # exclusives entre deux processus CLI concurrents.
            db.execute(
                text("SELECT pg_advisory_xact_lock(:lock_key)"),
                {"lock_key": ADVISORY_LOCK_KEY},
            )
            if db.scalar(select(User.id).where(User.role == "admin").limit(1)) is not None:
                raise BootstrapError("Un compte administrateur existe déjà.")

            user = User(
                email=normalized_email,
                password_hash=get_password_hash(password),
                full_name=normalized_name,
                role="admin",
                is_active=True,
            )
            db.add(user)
            db.flush()
    except IntegrityError as exc:
        raise BootstrapError("La création a échoué : l'adresse email est déjà utilisée.") from exc

    print("Le premier compte administrateur a été créé.")


def main() -> int:
    try:
        bootstrap_admin()
    except (BootstrapError, OSError) as exc:
        print(f"Création refusée : {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
