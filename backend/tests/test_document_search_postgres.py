"""SA-65 : la recherche de l'agent sur une vraie base PostgreSQL + pgvector.

On vérifie la requête SQL elle-même : ordre par similarité, version indexée seulement,
filtre par établissement. L'embedding de la question est remplacé par un vecteur connu.
"""
import pytest
from sqlalchemy import text

from app.services import document_search


def vecteur(*positions: int) -> list[float]:
    """1024 zéros avec des 1 aux positions données."""
    v = [0.0] * 1024
    for p in positions:
        v[p] = 1.0
    return v


@pytest.fixture
def pg(test_postgres_engine):
    with test_postgres_engine.connect() as connection:
        connection = connection.execution_options(schema_translate_map={None: "public"})
        transaction = connection.begin()
        try:
            yield connection
        finally:
            transaction.rollback()


def ajouter_document(pg, programme_id: int, version: int, indexed_version: int | None) -> int:
    return pg.execute(
        text(
            """
            INSERT INTO public.documents (filename, original_filename, file_path, content_type, file_size,
                                          programme_id, current_version, indexed_version, status)
            VALUES ('f.txt', 'f.txt', '/tmp/f.txt', 'text/plain', 10, :pid, :v, :iv, 'indexed')
            RETURNING id
            """
        ),
        {"pid": programme_id, "v": version, "iv": indexed_version},
    ).scalar_one()


def ajouter_morceau(pg, document_id: int, version: int, etab: str, titre: str, vec: list[float], index: int = 0):
    pg.execute(
        text(
            """
            INSERT INTO public.document_chunks (document_id, document_version, etablissement, titre_document,
                                                chunk_index, contenu, embedding, content_hash)
            VALUES (:d, :v, :e, :t, :i, :c, CAST(:vec AS vector), md5(:c))
            """
        ),
        {"d": document_id, "v": version, "e": etab, "t": titre, "i": index, "c": f"contenu {titre} v{version}",
         "vec": document_search.vecteur_sql(vec)},
    )


def test_recherche_ordre_version_active_et_etablissement(pg, monkeypatch):
    programme_id = pg.execute(
        text("INSERT INTO public.programmes (etablissement, nom, niveau) VALUES ('IIT', 'Test SA-65', 'Licence') "
             "RETURNING id")
    ).scalar_one()

    doc_iit = ajouter_document(pg, programme_id, version=2, indexed_version=2)
    ajouter_morceau(pg, doc_iit, 1, "IIT", "ancienne_version", vecteur(0), index=0)   # version 1 : à ignorer
    ajouter_morceau(pg, doc_iit, 2, "IIT", "proche", vecteur(0), index=1)
    ajouter_morceau(pg, doc_iit, 2, "IIT", "moyen", vecteur(0, 1), index=2)

    doc_isb = ajouter_document(pg, programme_id, version=1, indexed_version=1)
    ajouter_morceau(pg, doc_isb, 1, "ISB", "isb", vecteur(0, 2), index=0)

    pas_indexe = ajouter_document(pg, programme_id, version=1, indexed_version=None)
    ajouter_morceau(pg, pas_indexe, 1, "IIT", "pas_indexe", vecteur(0), index=0)

    monkeypatch.setattr(document_search, "generate_embedding", lambda q: vecteur(0))

    passages = document_search.rechercher_passages(pg, "question", top_k=10)
    titres = [p["titre_document"] for p in passages]
    assert titres[0] == "proche" and passages[0]["score"] == pytest.approx(1.0)
    assert "ancienne_version" not in titres and "pas_indexe" not in titres
    assert set(titres) == {"proche", "moyen", "isb"}

    seulement_isb = document_search.rechercher_passages(pg, "question", top_k=10, etablissement="isb")
    assert [p["titre_document"] for p in seulement_isb] == ["isb"]

    assert len(document_search.rechercher_passages(pg, "question", top_k=1)) == 1


def test_question_vide_refusee():
    with pytest.raises(ValueError):
        document_search.rechercher_passages(None, "   ")
