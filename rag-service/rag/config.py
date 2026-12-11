"""Réglages lus dans le fichier .env (ou valeurs par défaut)."""
import os

from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql://smartcampus:smartcampus@localhost:5440/smartcampus"
)
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "bge-m3")
EMBEDDING_DIM = int(os.getenv("EMBEDDING_DIM", "1024"))

# SA-54 : le LLM qui écrit la réponse (servi par Ollama)
LLM_MODEL = os.getenv("LLM_MODEL", "gemma4:e4b")
LLM_TEMPERATURE = float(os.getenv("LLM_TEMPERATURE", "0.1"))

# SA-58 : réglages trouvés pendant l'évaluation
# false = Gemma répond directement, sans "réfléchir" (environ 3 fois plus rapide)
LLM_THINK = os.getenv("LLM_THINK", "false").lower() == "true"
# Longueur maximale de la réponse (en tokens) : 2 à 4 phrases en utilisent ~150
LLM_MAX_TOKENS = int(os.getenv("LLM_MAX_TOKENS", "400"))
# Temps maximum d'attente d'une réponse de Gemma (en secondes)
LLM_TIMEOUT = int(os.getenv("LLM_TIMEOUT", "300"))
