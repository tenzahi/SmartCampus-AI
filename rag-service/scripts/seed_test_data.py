"""Remplir la base de TEST avec quelques textes (version miniature du travail de Rim).

ATTENTION : ces textes sont FICTIFS, juste pour tester search().
Remplace-les par de vrais paragraphes des brochures officielles IIT / ISB.

Lancer depuis le dossier rag-service :  python scripts/seed_test_data.py
"""
import hashlib
import sys
from pathlib import Path

import numpy as np
import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rag.embeddings import EmbeddingError, embed_texts  # noqa: E402
from rag.search import get_connection  # noqa: E402

# (titre, etablissement, [(programme, page, contenu), ...])
TEST_DOCUMENTS = [
    (
        "[TEST] Brochure IIT (texte fictif)",
        "IIT",
        [
            ("Prépa", 2, "Le cycle préparatoire intégré dure deux ans. Il prépare au cycle "
                         "ingénieur avec des cours renforcés en mathématiques, physique et informatique."),
            ("Prépa", 3, "Pour accéder au cycle préparatoire, le candidat doit avoir un baccalauréat "
                         "scientifique (mathématiques, sciences expérimentales, informatique ou technique). "
                         "L'admission se fait sur étude du dossier puis entretien."),
            ("Licence", 4, "La licence en informatique dure trois ans. Elle est plus pratique, avec des "
                           "projets et un stage, et permet de travailler rapidement ou de continuer en master."),
            ("Ingénierie", 5, "Le cycle ingénieur dure trois ans après le cycle préparatoire. Il propose des "
                              "spécialités comme le génie logiciel, les réseaux et l'intelligence artificielle."),
            ("Ingénierie", 6, "Une passerelle permet aux titulaires d'une licence d'accéder au cycle "
                              "ingénieur, sur étude du dossier."),
            (None, 7, "La préinscription se fait en ligne. Le candidat dépose une copie du baccalauréat, "
                      "ses relevés de notes et une photo, puis reçoit un rendez-vous pour l'entretien."),
        ],
    ),
    (
        "[TEST] Brochure ISB (texte fictif)",
        "ISB",
        [
            ("Licence", 2, "L'ISB propose une licence en gestion d'une durée de trois ans, avec des cours "
                           "de comptabilité, de marketing et de finance."),
            ("Licence", 3, "Les diplômés de la licence en gestion travaillent dans la comptabilité, la "
                           "banque, le marketing ou créent leur propre entreprise."),
        ],
    ),
]


def main() -> None:
    textes = [contenu for _, _, chunks in TEST_DOCUMENTS for _, _, contenu in chunks]
    print(f"Calcul des embeddings de {len(textes)} morceaux avec bge-m3...")
    vecteurs = iter(embed_texts(textes))

    with get_connection() as conn, conn.cursor() as cur:
        # On efface les anciens documents de test (leurs morceaux partent avec : ON DELETE CASCADE).
        cur.execute("DELETE FROM documents WHERE titre LIKE %s", ("[TEST]%",))

        for titre, etablissement, chunks in TEST_DOCUMENTS:
            # Version 1, déjà indexée : c'est elle que la recherche utilisera.
            cur.execute(
                """INSERT INTO documents (titre, etablissement, status, current_version, indexed_version)
                   VALUES (%s, %s, 'indexed', 1, 1) RETURNING id""",
                (titre, etablissement),
            )
            document_id = cur.fetchone()[0]

            for index, (programme, page, contenu) in enumerate(chunks):
                cur.execute(
                    """INSERT INTO document_chunks
                       (document_id, document_version, etablissement, programme, titre_document,
                        page, chunk_index, contenu, embedding, content_hash)
                       VALUES (%s, 1, %s, %s, %s, %s, %s, %s, %s, %s)""",
                    (
                        document_id, etablissement, programme, titre, page, index, contenu,
                        np.asarray(next(vecteurs), dtype=np.float32),
                        hashlib.sha256(contenu.encode("utf-8")).hexdigest(),
                    ),
                )
            print(f"  {titre} : {len(chunks)} morceaux ajoutés")

    print("Base de test prête.")


if __name__ == "__main__":
    try:
        main()
    except psycopg.OperationalError as exc:
        sys.exit(f"Impossible de se connecter à la base. Vérifie : docker compose up -d\nDétail : {exc}")
    except EmbeddingError as exc:
        sys.exit(str(exc))