"""Poser une question au RAG complet (recherche + LLM) et afficher la réponse avec ses sources.

Exemples (depuis le dossier rag-service) :
  python scripts/test_ask.py "Combien d'années dure la prépa ?"
  python scripts/test_ask.py "Quels métiers après la licence ?" --etab ISB
"""
import argparse
import sys
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rag.ask import ask  # noqa: E402
from rag.embeddings import EmbeddingError  # noqa: E402
from rag.llm import LLMError  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Tester le RAG complet (SA-54)")
    parser.add_argument("question", help="La question du candidat, entre guillemets")
    parser.add_argument("--k", type=int, default=4, help="Nombre de passages donnés au LLM")
    parser.add_argument("--etab", help="Filtrer : IIT ou ISB")
    parser.add_argument("--min-score", type=float, default=0.0, help="Score minimum (0 à 1)")
    args = parser.parse_args()

    print("Recherche des passages puis rédaction de la réponse (peut prendre quelques secondes)...")
    resultat = ask(args.question, top_k=args.k, etablissement=args.etab, min_score=args.min_score)

    print(f"\nQuestion : {resultat['question']}")
    print(f"\nRéponse :\n{resultat['reponse']}")
    print("\nSources :")
    if not resultat["sources"]:
        print("  (aucune)")
    for s in resultat["sources"]:
        page = f", page {s['page']}" if s["page"] else ""
        print(f"  [{s['numero']}] {s['document']}{page} | {s['etablissement']} | score {s['score']:.3f}")


if __name__ == "__main__":
    try:
        main()
    except psycopg.OperationalError as exc:
        sys.exit(f"Impossible de se connecter à la base. Vérifie : docker compose up -d\nDétail : {exc}")
    except (EmbeddingError, LLMError, ValueError) as exc:
        sys.exit(f"Erreur : {exc}")