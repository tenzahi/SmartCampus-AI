
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(primary_key=True)

    filename: Mapped[str] = mapped_column(
        String(255), nullable=False
    )

    original_filename: Mapped[str] = mapped_column(
        String(255), nullable=False
    )

    file_path: Mapped[str] = mapped_column(
        Text, nullable=False
    )

    content_type: Mapped[str] = mapped_column(
        String(100), nullable=False
    )

    file_size: Mapped[int] = mapped_column(
        BigInteger, nullable=False
    )

    # Rattachement au catalogue académique.
    # Les tables "programmes" et "programmes_pedagogiques" ne sont pas des
    # modèles ORM (le catalogue est géré en SQL brut) : déclarer ici un
    # ForeignKey() vers elles fait échouer le flush SQLAlchemy
    # (NoReferencedTableError -> erreur 500 à l'upload).
    # Les contraintes existent bien en base (migration 7adce52b9fe3 :
    # fk_documents_programme_id et fk_documents_programme_pedagogique_id).
    programme_id: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        index=True,
    )

    programme_pedagogique_id: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
        index=True,
    )

    # Suivi de l'indexation
    content_hash: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )

    current_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default="1",
    )

    indexed_version: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="pending",
        server_default="pending",
    )

    indexing_error: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )

    uploaded_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
