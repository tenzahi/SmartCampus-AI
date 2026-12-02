-- Tables de TEST pour SA-53.
-- document_chunks = le format convenu avec Rim (SA-46).
-- documents = version minimale pour tester ; la vraie table vient de Rim (SA-42).

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS documents (
  id            SERIAL PRIMARY KEY,
  titre         VARCHAR(255) NOT NULL,
  etablissement VARCHAR(10)  NOT NULL,   -- 'IIT' ou 'ISB'
  fichier       VARCHAR(500),
  created_at    TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS document_chunks (
  id             SERIAL PRIMARY KEY,
  document_id    INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  etablissement  VARCHAR(10)  NOT NULL,   -- 'IIT' ou 'ISB'
  programme      VARCHAR(100),            -- 'Licence', 'Prépa', 'Ingénierie'...
  titre_document VARCHAR(255) NOT NULL,
  page           INTEGER,
  chunk_index    INTEGER      NOT NULL,
  contenu        TEXT         NOT NULL,
  embedding      vector(1024) NOT NULL,   -- bge-m3
  content_hash   VARCHAR(64),
  created_at     TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS document_chunks_embedding_idx
  ON document_chunks USING hnsw (embedding vector_cosine_ops);

CREATE INDEX IF NOT EXISTS document_chunks_etablissement_idx
  ON document_chunks (etablissement);