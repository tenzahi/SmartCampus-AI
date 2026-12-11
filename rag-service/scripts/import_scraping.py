"""Remplir la base de TEST avec les VRAIES données IIT récupérées au Sprint 1 (dossier scraping).

Fichier lu : SmartCampus-AI/scraping/data/formations_iit_details.json
- 1 document par formation (Architecture, Génie Civil, Licences...) ;
- 1 morceau par rubrique (présentation, frais, conditions d'admission, débouchés...),
  avec le nom de la formation au début, pour que la recherche sache de quelle formation on parle ;
- les rubriques trop longues sont coupées en plusieurs morceaux.

Les anciens textes fictifs ([TEST]) et les imports précédents ([SITE]) sont effacés avant.

Lancer depuis le dossier rag-service :  python scripts/import_scraping.py
"""
import hashlib
import json
import re
import sys
from pathlib import Path

import numpy as np
import psycopg

RAG_SERVICE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAG_SERVICE))

from rag.embeddings import EmbeddingError, embed_texts  # noqa: E402
from rag.search import get_connection  # noqa: E402

FICHIER = RAG_SERVICE.parent / "scraping" / "data" / "formations_iit_details.json"

# Rubrique du fichier JSON -> titre affiché dans le morceau
RUBRIQUES = {
    "description": "Présentation",
    "prerequis": "Prérequis",
    "langue_formation": "Langue de la formation",
    "organisation_diplome": "Organisation du diplôme",
    "objectifs": "Objectifs",
    "plans_etudes": "Plan d'études",
    "resultats_apprentissage": "Compétences visées",
    "debouches": "Débouchés",
    "conditions_admission_detaillees": "Conditions d'admission et inscription",
}
TAILLE_MAX = 1000  # caractères par morceau (environ 250 à 300 tokens)
LOT_EMBEDDINGS = 16  # nombre de textes envoyés à Ollama en une fois


def nettoyer(texte: str) -> str:
    return re.sub(r"\s+", " ", texte or "").strip()


def couper(texte: str, taille_max: int = TAILLE_MAX) -> list[str]:
    """Coupe un long texte en morceaux, de préférence à la fin d'une phrase."""
    phrases = re.split(r"(?<=[.!?;:])\s+", texte)
    morceaux, courant = [], ""
    for phrase in phrases:
        if courant and len(courant) + len(phrase) + 1 > taille_max:
            morceaux.append(courant)
            courant = phrase
        else:
            courant = f"{courant} {phrase}".strip()
    if courant:
        morceaux.append(courant)
    return morceaux


def deviner_programme(nom: str, url: str) -> str | None:
    """Catégorie de la formation. None quand on n'est pas sûr (la recherche marche quand même)."""
    if nom.lower().startswith("licence"):
        return "Licence"
    if "architecture" in url:
        return "Architecture"
    if "filieres-ingenieur" in url:
        return "Ingénierie"
    return None


def morceaux_formation(formation: dict) -> list[str]:
    """Tous les morceaux de texte d'une formation, chacun commençant par le nom de la formation."""
    nom = nettoyer(formation["nom"])
    entete = f"{nom} ({formation.get('etablissement', 'IIT')})"
    morceaux = []

    frais = [
        f"tarif national : {nettoyer(formation.get('frais_national'))}" if nettoyer(formation.get("frais_national")) else "",
        f"tarif international : {nettoyer(formation.get('frais_international'))}" if nettoyer(formation.get("frais_international")) else "",
    ]
    frais = " ; ".join(f for f in frais if f)
    if frais:
        morceaux.append(f"{entete} - Frais de scolarité : {frais}")

    for champ, titre in RUBRIQUES.items():
        texte = nettoyer(formation.get(champ))
        for partie in couper(texte) if texte else []:
            morceaux.append(f"{entete} - {titre} : {partie}")
    return morceaux


def main() -> None:
    if not FICHIER.exists():
        sys.exit(f"Fichier introuvable : {FICHIER}")
    formations = json.loads(FICHIER.read_text(encoding="utf-8"))

    documents = []  # (titre, titre_source, etablissement, programme, url, morceaux)
    for f in formations:
        morceaux = morceaux_formation(f)
        if not morceaux:
            print(f"  (ignorée, page vide) {f['nom']}")
            continue
        nom, url = nettoyer(f["nom"]), f.get("url", "")
        etablissement = f.get("etablissement", "IIT")
        titre_source = f"Site {etablissement} - {nom} ({url})"[:255]
        documents.append((f"[SITE] {nom}", titre_source, etablissement, deviner_programme(nom, url), url, morceaux))

    textes = [m for doc in documents for m in doc[5]]
    print(f"{len(documents)} formations, {len(textes)} morceaux. Calcul des embeddings avec bge-m3...")
    vecteurs = []
    for i in range(0, len(textes), LOT_EMBEDDINGS):
        vecteurs.extend(embed_texts(textes[i:i + LOT_EMBEDDINGS]))
        print(f"  {len(vecteurs)}/{len(textes)}")
    vecteurs = iter(vecteurs)

    with get_connection() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM documents WHERE titre LIKE %s OR titre LIKE %s", ("[TEST]%", "[SITE]%"))

        for titre, titre_source, etablissement, programme, url, morceaux in documents:
            cur.execute(
                """INSERT INTO documents (titre, etablissement, fichier, status, current_version, indexed_version)
                   VALUES (%s, %s, %s, 'indexed', 1, 1) RETURNING id""",
                (titre, etablissement, url),
            )
            document_id = cur.fetchone()[0]
            for index, contenu in enumerate(morceaux):
                cur.execute(
                    """INSERT INTO document_chunks
                       (document_id, document_version, etablissement, programme, titre_document,
                        page, chunk_index, contenu, embedding, content_hash)
                       VALUES (%s, 1, %s, %s, %s, NULL, %s, %s, %s, %s)""",
                    (
                        document_id, etablissement, programme, titre_source, index, contenu,
                        np.asarray(next(vecteurs), dtype=np.float32),
                        hashlib.sha256(contenu.encode("utf-8")).hexdigest(),
                    ),
                )
            print(f"  {titre[7:]} : {len(morceaux)} morceaux")

    print("Base de test remplie avec les vraies données du site IIT.")


if __name__ == "__main__":
    try:
        main()
    except psycopg.OperationalError as exc:
        sys.exit(f"Impossible de se connecter à la base. Vérifie : docker compose up -d\nDétail : {exc}")
    except EmbeddingError as exc:
        sys.exit(str(exc))