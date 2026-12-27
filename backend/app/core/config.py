from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    PROJECT_NAME: str = "SmartCampus AI"
    API_VERSION: str = "1.0.0"

    # Sessions visiteurs et mémoire des conversations (Epic 23)
    redis_url: str = "redis://localhost:6379/0"
    guest_session_ttl_hours: int = 24
    guest_session_max_messages: int = 50
    guest_session_max_per_ip: int = 5
    chat_message_max_length: int = 4000

    # Modèle de langage (SA-36)
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "gemma4:e4b"
    ollama_timeout_seconds: int = 180
    ollama_load_timeout_seconds: int = 900
    equivalence_upload_max_bytes: int = 10 * 1024 * 1024
    equivalence_storage_dir: Path = (
        Path.home() / ".smartcampus" / "equivalence-documents"
    )
    equivalence_ocr_languages: str = "fra+eng"
    equivalence_ocr_tesseract_cmd: str = "tesseract"
    equivalence_ocr_dpi: int = 200
    equivalence_ocr_max_pixels: int = 20_000_000
    equivalence_ocr_timeout_seconds: int = 30

    # Service RAG (SA-83). Empty keeps the existing in-process document search.
    rag_service_url: str = ""
    rag_timeout_seconds: int = 120
    rag_top_k: int = 4
    rag_min_score: float = 0.0

    # Gestion documentaire (SA-41, SA-42)
    documents_storage_dir: str = "uploads/documents"
    documents_max_file_size_mb: int = 20


settings = Settings()
