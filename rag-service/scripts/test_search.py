"""Poser une question à search() et afficher les passages trouvés.

Exemples (depuis le dossier rag-service) :
  python scripts/test_search.py "Combien d'années dure la prépa ?"
  python scripts/test_search.py "Quels métiers après la licence ?" --etab ISB
  python scripts/test_search.py "conditions d'accès" --k 3 --min-score 0.5
"""
import argparse
import sys
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rag.embeddings import EmbeddingError  # noqa: E402
from rag.search import search  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Tester la recherche RAG (SA-53)")
    parser.add_argument("question", help="La question du candidat, entre guillemets")
    parser.add_argument("--k", type=int, default=3, help="Nombre de passages (défaut : 3)")
    parser.add_argument("--etab", help="Filtrer : IIT ou ISB")
    parser.add_argument("--prog", help="Filtrer : Licence, Prépa, Ingénierie...")
    parser.add_argument("--min-score", type=float, default=0.0, help="Score minimum (0 à 1)")
    args = parser.parse_args()

    resultats = search(
        args.question,
        top_k=args.k,
        etablissement=args.etab,
        programme=args.prog,
        min_score=args.min_score,
    )

    print(f"\nQuestion : {args.question}")
    if not resultats:
        print("Aucun passage trouvé.")
        return

    for i, r in enumerate(resultats, start=1):
        source = f"{r.titre_document}, page {r.page}" if r.page else r.titre_document
        print(f"\n[{i}] score {r.score:.3f} | {r.etablissement} | {r.programme or '-'}")
        print(f"    Source : {source}")
        print(f"    {r.contenu}")


if __name__ == "__main__":
    try:
        main()
    except psycopg.OperationalError as exc:
        sys.exit(f"Impossible de se connecter à la base. Vérifie : docker compose up -d\nDétail : {exc}")
    except (EmbeddingError, ValueError) as exc:
        sys.exit(f"Erreur : {exc}")