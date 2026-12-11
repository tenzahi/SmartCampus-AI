"""SA-58 : faire passer l'examen au RAG et calculer ses notes.

Lit eval/questions_test.csv, pose chaque question, puis calcule :
- Bonne recherche : le bon passage (source_attendue) est-il parmi les passages trouvés ?
- Bonne réponse   : la réponse contient-elle les mots-clés attendus ?
- Bons refus      : pour les questions hors données, dit-il bien « je n'ai pas trouvé » ?
- Temps moyen par question.

Exemples (depuis le dossier rag-service) :
  python scripts/evaluer.py --sans-llm          # seulement la recherche : rapide (1 à 2 min)
  python scripts/evaluer.py --limite 5          # les 5 premières questions, pour essayer
  python scripts/evaluer.py --nom "base"        # tout l'examen (peut prendre 20 à 40 min avec Gemma)

Résultats :
- eval/resultats_<date>.csv : le détail question par question ;
- eval/historique.csv       : une ligne de notes par essai (pour le tableau avant / après).
"""
import argparse
import csv
import sys
import time
import unicodedata
from datetime import datetime
from pathlib import Path

import psycopg

RAG_SERVICE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAG_SERVICE))

from rag.embeddings import EmbeddingError  # noqa: E402
from rag.llm import LLMError, est_sans_reponse, generer_reponse  # noqa: E402
from rag.search import search  # noqa: E402

DOSSIER_EVAL = RAG_SERVICE / "eval"


def normaliser(texte: str) -> str:
    """Minuscules et sans accents, pour comparer « Génie » et « genie »."""
    sans_accents = unicodedata.normalize("NFD", (texte or "").lower())
    return "".join(c for c in sans_accents if unicodedata.category(c) != "Mn")


def contient_mots_cles(texte: str, mots_cles: str) -> bool:
    """« 556&778 » = les deux ; « six|6 » = l'un ou l'autre."""
    texte = normaliser(texte)
    groupes = [g for g in mots_cles.split("&") if g.strip()]
    return bool(groupes) and all(
        any(normaliser(alt.strip()) in texte for alt in groupe.split("|") if alt.strip())
        for groupe in groupes
    )


def rang_bonne_source(passages, source_attendue: str) -> int | None:
    """Position (1, 2, 3...) du premier passage venant de la bonne source, ou None."""
    attendues = [normaliser(s) for s in source_attendue.split("|") if s.strip()]
    for rang, p in enumerate(passages, start=1):
        if any(a in normaliser(p.titre_document) for a in attendues):
            return rang
    return None


def pourcentage(n: int, total: int) -> str:
    return f"{100 * n / total:.0f} %" if total else "-"


def main() -> None:
    parser = argparse.ArgumentParser(description="Évaluer le RAG (SA-58)")
    parser.add_argument("--questions", default=str(DOSSIER_EVAL / "questions_test.csv"))
    parser.add_argument("--k", type=int, default=4, help="Nombre de passages (défaut : 4)")
    parser.add_argument("--min-score", type=float, default=0.0)
    parser.add_argument("--limite", type=int, help="Ne poser que les N premières questions")
    parser.add_argument("--sans-llm", action="store_true", help="Évaluer seulement la recherche (rapide)")
    parser.add_argument("--nom", default="essai", help="Nom de l'essai, pour l'historique")
    args = parser.parse_args()

    with open(args.questions, encoding="utf-8-sig", newline="") as f:
        questions = list(csv.DictReader(f, delimiter=";"))
    if args.limite:
        questions = questions[: args.limite]
    print(f"{len(questions)} questions | k={args.k} | min_score={args.min_score} | "
          f"{'recherche seulement' if args.sans_llm else 'recherche + LLM'}\n")

    lignes = []
    for q in questions:
        debut = time.perf_counter()
        passages = search(q["question"], top_k=args.k, min_score=args.min_score)
        reponse = "" if args.sans_llm else generer_reponse(q["question"], passages)
        duree = time.perf_counter() - debut

        hors_donnees = q["type"] == "hors_donnees"
        rang = None if hors_donnees else rang_bonne_source(passages, q["source_attendue"])
        if args.sans_llm:
            reponse_ok = ""
        elif hors_donnees:
            reponse_ok = est_sans_reponse(reponse)  # bon refus
        else:
            reponse_ok = (not est_sans_reponse(reponse)) and contient_mots_cles(reponse, q["mots_cles"])

        lignes.append({
            "id": q["id"], "question": q["question"], "langue": q["langue"], "type": q["type"],
            "recherche_ok": "" if hors_donnees else rang is not None,
            "rang_bonne_source": rang or "",
            "reponse_ok": reponse_ok,
            "faux_refus": (not hors_donnees and not args.sans_llm and est_sans_reponse(reponse)),
            "temps_s": round(duree, 1),
            "reponse": reponse,
            "sources_trouvees": " || ".join(p.titre_document for p in passages),
        })

        etat_recherche = "-" if hors_donnees else ("✅" if rang else "❌")
        etat_reponse = "" if args.sans_llm else (" réponse " + ("✅" if reponse_ok else "❌"))
        print(f"{q['id']} [{q['langue']:7}] recherche {etat_recherche}{etat_reponse}  ({duree:.1f}s)  {q['question'][:60]}")

    # ---------- Les notes ----------
    avec_reponse = [l for l in lignes if l["type"] != "hors_donnees"]
    hors = [l for l in lignes if l["type"] == "hors_donnees"]
    notes = {
        "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "essai": args.nom,
        "k": args.k,
        "min_score": args.min_score,
        "questions": len(lignes),
        "bonne_recherche": pourcentage(sum(l["recherche_ok"] is True for l in avec_reponse), len(avec_reponse)),
        "bonne_reponse": "-" if args.sans_llm else pourcentage(sum(l["reponse_ok"] is True for l in avec_reponse), len(avec_reponse)),
        "bons_refus": "-" if args.sans_llm else pourcentage(sum(l["reponse_ok"] is True for l in hors), len(hors)),
        "faux_refus": "-" if args.sans_llm else sum(l["faux_refus"] is True for l in avec_reponse),
        "temps_moyen_s": round(sum(l["temps_s"] for l in lignes) / len(lignes), 1) if lignes else 0,
    }

    print("\n========== NOTES ==========")
    print(f"Bonne recherche : {notes['bonne_recherche']}  (bon passage trouvé, {len(avec_reponse)} questions)")
    if not args.sans_llm:
        print(f"Bonne réponse   : {notes['bonne_reponse']}")
        print(f"Bons refus      : {notes['bons_refus']}  ({len(hors)} questions hors données)")
        print(f"Faux refus      : {notes['faux_refus']}  (a dit « pas trouvé » alors que la réponse existe)")
        for langue in sorted({l["langue"] for l in avec_reponse}):
            groupe = [l for l in avec_reponse if l["langue"] == langue]
            print(f"  - réponses en {langue:7}: {pourcentage(sum(l['reponse_ok'] is True for l in groupe), len(groupe))}")
    print(f"Temps moyen     : {notes['temps_moyen_s']} s par question")

    # ---------- Les fichiers de résultats ----------
    DOSSIER_EVAL.mkdir(exist_ok=True)
    fichier = DOSSIER_EVAL / f"resultats_{datetime.now():%Y%m%d_%H%M}.csv"
    with open(fichier, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(lignes[0].keys()), delimiter=";")
        w.writeheader()
        w.writerows(lignes)

    historique = DOSSIER_EVAL / "historique.csv"
    nouveau = not historique.exists()
    with open(historique, "a", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(notes.keys()), delimiter=";")
        if nouveau:
            w.writeheader()
        w.writerow(notes)

    print(f"\nDétail : {fichier.relative_to(RAG_SERVICE)}")
    print(f"Historique : {historique.relative_to(RAG_SERVICE)}")


if __name__ == "__main__":
    try:
        main()
    except psycopg.OperationalError as exc:
        sys.exit(f"Impossible de se connecter à la base. Vérifie : docker compose up -d\nDétail : {exc}")
    except (EmbeddingError, LLMError, ValueError) as exc:
        sys.exit(f"Erreur : {exc}")