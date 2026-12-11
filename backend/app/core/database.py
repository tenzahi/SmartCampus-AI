
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, text

# Charger le fichier .env situé à la racine du projet
ROOT_DIR = Path(__file__).resolve().parents[3]
load_dotenv(ROOT_DIR / ".env")

# Construire l'URL PostgreSQL à partir des variables du .env
DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    user = os.getenv("POSTGRES_USER", "smartcampus")
    password = os.getenv("POSTGRES_PASSWORD")
    database = os.getenv("POSTGRES_DB", "smartcampus")

    if not password:
        raise ValueError("POSTGRES_PASSWORD est absent du fichier .env")

    DATABASE_URL = (
        f"postgresql+psycopg://{user}:{password}"
        f"@localhost:5432/{database}"
    )

engine = create_engine(DATABASE_URL, pool_pre_ping=True)


def check_db() -> bool:
    """Vérifie la connexion à PostgreSQL."""
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return True
