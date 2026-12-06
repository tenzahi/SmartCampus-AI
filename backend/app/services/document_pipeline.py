import hashlib

from sqlalchemy.orm import Session

from app.db.models import Document
from app.services.document_chunk_service import DocumentChunkService
from app.services.document_chunking import chunk_pages
from app.services.document_extraction import extract_document
from app.services.embedding_service import generate_embeddings
from app.services.formation_service import FormationService


class DocumentPipelineError(Exception):
    """Erreur pendant le traitement et l'indexation d'un document."""


class DocumentPipeline:

    @staticmethod
    def process_document(
        db: Session,
        document: Document,
    ) -> int:
        """
        Extrait, découpe, vectorise et enregistre un document.
        Retourne le nombre de chunks créés.
        """

        try:
            document.status = "processing"
            document.indexing_error = None
            db.commit()

            # 1. Calculer l'empreinte du fichier
            with open(document.file_path, "rb") as file:
                file_hash = hashlib.sha256(file.read()).hexdigest()

            # 2. Récupérer les informations de la formation
            formation = FormationService.get_formation_by_id(
                document.programme_id
            )

            if formation is None:
                raise DocumentPipelineError(
                    "Formation associée au document introuvable."
                )

            etablissement = formation["etablissement"]
            programme = formation["nom"]

            # 3. Extraire le texte
            pages = extract_document(document.file_path)

            if not pages:
                raise DocumentPipelineError(
                    "Aucun texte exploitable trouvé dans le document."
                )

            # 4. Découper le texte
            chunks = chunk_pages(pages)

            if not chunks:
                raise DocumentPipelineError(
                    "Aucun chunk n'a été généré."
                )

            # 5. Générer les embeddings
            texts = [chunk["contenu"] for chunk in chunks]
            embeddings = generate_embeddings(texts)

            if len(embeddings) != len(chunks):
                raise DocumentPipelineError(
                    "Le nombre d'embeddings ne correspond pas "
                    "au nombre de chunks."
                )

            # 6. Supprimer les anciens chunks de cette version
            DocumentChunkService.delete_document_chunks(
                db,
                document.id,
                document.current_version,
            )

            # 7. Préparer les données à enregistrer
            chunk_records = []

            for chunk, embedding in zip(chunks, embeddings):
                chunk_hash = hashlib.sha256(
                    chunk["contenu"].encode("utf-8")
                ).hexdigest()

                chunk_records.append({
                    "document_id": document.id,
                    "document_version": document.current_version,
                    "etablissement": etablissement,
                    "programme": programme,
                    "titre_document": document.original_filename,
                    "page": chunk["page"],
                    "chunk_index": chunk["chunk_index"],
                    "contenu": chunk["contenu"],
                    "embedding": embedding,
                    "content_hash": chunk_hash,
                })

            # 8. Enregistrer les chunks et les métadonnées
            DocumentChunkService.create_chunks(
                db,
                chunk_records,
            )

            document.content_hash = file_hash
            document.indexed_version = document.current_version
            document.status = "indexed"
            document.indexing_error = None

            db.commit()

            return len(chunk_records)

        except Exception as exc:
            db.rollback()

            document = db.get(Document, document.id)

            if document is not None:
                document.status = "failed"
                document.indexing_error = str(exc)[:4000]

                try:
                    db.commit()
                except Exception:
                    db.rollback()

            raise DocumentPipelineError(
                f"Échec de l'indexation du document : {exc}"
            ) from exc
