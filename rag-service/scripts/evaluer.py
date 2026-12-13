"""SA-58 : faire passer l'examen au RAG et calculer ses notes.

Lit eval/questions_test.csv, pose chaque question, puis calcule :
- Bonne recherche : le bon passage (source_attendue) est-il parmi les passages trouvés ?
- Bonne réponse   : la réponse contient-elle les mots-clés attendus ?
- Bons refus      : pour les questions hors données, dit-il bien « je n'ai pas trouvé » ?
- Erreurs         : questions où Ollama ou la base n'ont pas répondu (PC trop chargé...).
- Temps moyen par question.

Exemples (depuis le dossier rag-service) :
  python scripts/evaluer.py --sans-llm                  # seulement la recherche : rapide
  python scripts/evaluer.py --limite 5                  # les 5 premières questions, pour essayer
  python scripts/evaluer.py --nom "base"                # tout l'examen
  python scripts/evaluer.py --debut 13 --nom "suite"    # reprendre à la question 13
  python scripts/evaluer.py --relancer eval/resultats_20261212_1557.csv --pause 10
                                                        # reposer seulement les questions en erreur

Résultats :
- eval/resultats_<date>.csv : le détail question par question, écrit AU FUR ET À MESURE
  (si le script s'arrête, les questions déjà faites ne sont pas perdues) ;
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
import requests

RAG_SERVICE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAG_SERVICE))

from rag.embeddings import EmbeddingError  # noqa: E402
from rag.llm import LLMError, est_sans_reponse, generer_reponse  # noqa: E402
from rag.search import search  # noqa: E402

DOSSIER_EVAL = RAG_SERVICE / "eval"

COLONNES = [
    "id", "question", "langue", "type", "recherche_ok", "rang_bonne_source",
    "reponse_ok", "faux_refus", "erreur", "temps_s", "reponse", "sources_trouvees",
]

# Problèmes techniques qu'on note sans arrêter tout l'examen
ERREURS_TECHNIQUES = (LLMError, EmbeddingError, psycopg.OperationalError, requests.RequestException)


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
        # Nom du fichier (avec des _) + nom de la formation, pour comparer les deux
        ou_chercher = normaliser(f"{p.titre_document} {p.programme or ''}").replace("_", " ")
        if any(a in ou_chercher for a in attendues):
            return rang
    return None


def pourcentage(n: int, total: int) -> str:
    return f"{100 * n / total:.0f} %" if total else "-"


def evaluer_une_question(q: dict, args) -> dict:
    """Pose une question et renvoie la ligne de résultat (même en cas de problème technique)."""
    hors_donnees = q["type"] == "hors_donnees"
    debut = time.perf_counter()
    passages, reponse, erreur, recherche_faite = [], "", "", False
    try:
        passages = search(q["question"], top_k=args.k, min_score=args.min_score)
        recherche_faite = True
        if not args.sans_llm:
            reponse = generer_reponse(q["question"], passages)
    except ERREURS_TECHNIQUES as exc:
        erreur = str(exc).splitlines()[0][:200]
    duree = time.perf_counter() - debut

    rang = None if hors_donnees else rang_bonne_source(passages, q["source_attendue"])
    if args.sans_llm or erreur:
        reponse_ok = ""
    elif hors_donnees:
        reponse_ok = est_sans_reponse(reponse)  # bon refus
    else:
        reponse_ok = (not est_sans_reponse(reponse)) and contient_mots_cles(reponse, q["mots_cles"])

    return {
        "id": q["id"], "question": q["question"], "langue": q["langue"], "type": q["type"],
        "recherche_ok": "" if (hors_donnees or not recherche_faite) else rang is not None,
        "rang_bonne_source": rang or "",
        "reponse_ok": reponse_ok,
        "faux_refus": (not hors_donnees and not args.sans_llm and not erreur and est_sans_reponse(reponse)),
        "erreur": erreur,
        "temps_s": round(duree, 1),
        "reponse": reponse,
        "sources_trouvees": " || ".join(p.titre_document for p in passages),
    }


def afficher_ligne(ligne: dict, args) -> None:
    if ligne["erreur"]:
        print(f"{ligne['id']} [{ligne['langue']:7}] ⚠️  ERREUR ({ligne['temps_s']}s)  {ligne['erreur'][:80]}")
        return
    hors_donnees = ligne["type"] == "hors_donnees"
    etat_recherche = "-" if hors_donnees else ("✅" if ligne["rang_bonne_source"] else "❌")
    etat_reponse = "" if args.sans_llm else (" réponse " + ("✅" if ligne["reponse_ok"] else "❌"))
    print(f"{ligne['id']} [{ligne['langue']:7}] recherche {etat_recherche}{etat_reponse}  "
          f"({ligne['temps_s']}s)  {ligne['question'][:60]}")


def ajouter_a_l_historique(notes: dict) -> Path:
    """Ajoute une ligne de notes ; si de nouvelles colonnes apparaissent, réécrit l'en-tête."""
    historique = DOSSIER_EVAL / "historique.csv"
    anciennes = []
    colonnes = list(notes.keys())
    if historique.exists():
        with open(historique, encoding="utf-8-sig", newline="") as f:
            lecteur = csv.DictReader(f, delimiter=";")
            anciennes = list(lecteur)
            colonnes = list(lecteur.fieldnames or []) + [c for c in notes if c not in (lecteur.fieldnames or [])]
    with open(historique, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=colonnes, delimiter=";", restval="")
        w.writeheader()
        w.writerows(anciennes)
        w.writerow(notes)
    return historique


def main() -> None:
    parser = argparse.ArgumentParser(description="Évaluer le RAG (SA-58)")
    parser.add_argument("--questions", default=str(DOSSIER_EVAL / "questions_test.csv"))
    parser.add_argument("--k", type=int, default=4, help="Nombre de passages (défaut : 4)")
    parser.add_argument("--min-score", type=float, default=0.0)
    parser.add_argument("--debut", type=int, default=1, help="Commencer à la question N (défaut : 1)")
    parser.add_argument("--limite", type=int, help="Ne poser que N questions")
    parser.add_argument("--sans-llm", action="store_true", help="Évaluer seulement la recherche (rapide)")
    parser.add_argument("--nom", default="essai", help="Nom de l'essai, pour l'historique")
    parser.add_argument("--relancer", metavar="FICHIER",
                        help="Reposer seulement les questions en erreur dans ce fichier de résultats")
    parser.add_argument("--pause", type=float, default=0.0,
                        help="Secondes d'attente entre deux questions, pour laisser souffler le PC")
    args = parser.parse_args()

    with open(args.questions, encoding="utf-8-sig", newline="") as f:
        questions = list(csv.DictReader(f, delimiter=";"))
    if args.relancer:
        with open(args.relancer, encoding="utf-8-sig", newline="") as f:
            a_refaire = {l["id"] for l in csv.DictReader(f, delimiter=";") if (l.get("erreur") or "").strip()}
        questions = [q for q in questions if q["id"] in a_refaire]
    else:
        questions = questions[max(args.debut, 1) - 1:]
    if args.limite:
        questions = questions[: args.limite]
    if not questions:
        sys.exit("Aucune question à poser (vérifie --debut et --limite).")
    print(f"{len(questions)} questions ({questions[0]['id']} → {questions[-1]['id']}) | k={args.k} | "
          f"min_score={args.min_score} | {'recherche seulement' if args.sans_llm else 'recherche + LLM'}\n")

    # Le fichier de détail est écrit question par question : rien n'est perdu en cas d'arrêt.
    DOSSIER_EVAL.mkdir(exist_ok=True)
    fichier = DOSSIER_EVAL / f"resultats_{datetime.now():%Y%m%d_%H%M}.csv"
    lignes = []
    try:
        with open(fichier, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=COLONNES, delimiter=";")
            w.writeheader()
            for numero, q in enumerate(questions):
                if numero and args.pause:
                    time.sleep(args.pause)
                ligne = evaluer_une_question(q, args)
                lignes.append(ligne)
                w.writerow(ligne)
                f.flush()
                afficher_ligne(ligne, args)
    except KeyboardInterrupt:
        print("\nArrêt demandé (Ctrl+C) : on calcule les notes avec les questions déjà faites.")
    if not lignes:
        sys.exit("Aucune question n'a été faite.")

    # ---------- Les notes (les questions en erreur ne comptent pas dans les pourcentages) ----------
    sans_erreur = [l for l in lignes if not l["erreur"]]
    avec_reponse = [l for l in sans_erreur if l["type"] != "hors_donnees"]
    hors = [l for l in sans_erreur if l["type"] == "hors_donnees"]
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
        "temps_moyen_s": round(sum(l["temps_s"] for l in sans_erreur) / len(sans_erreur), 1) if sans_erreur else 0,
        "erreurs": len(lignes) - len(sans_erreur),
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
    if notes["erreurs"]:
        ids = ", ".join(l["id"] for l in lignes if l["erreur"])
        print(f"Erreurs         : {notes['erreurs']} question(s) sans réponse technique ({ids})\n"
              f"  -> relance-les : python scripts/evaluer.py --relancer {fichier.relative_to(RAG_SERVICE)} --pause 10")

    historique = ajouter_a_l_historique(notes)
    print(f"\nDétail : {fichier.relative_to(RAG_SERVICE)}")
    print(f"Historique : {historique.relative_to(RAG_SERVICE)}")


if __name__ == "__main__":
    try:
        main()
    except psycopg.OperationalError as exc:
        sys.exit(f"Impossible de se connecter à la base. Vérifie : docker compose up -d\nDétail : {exc}")
    except (EmbeddingError, LLMError, ValueError) as exc:
        sys.exit(f"Erreur : {exc}")
