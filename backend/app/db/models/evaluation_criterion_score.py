from datetime import datetime

from sqlalchemy import (
    DateTime,
    Float,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class EvaluationCriterionScore(Base):
    """Note et commentaire d'un critère pour une évaluation donnée."""

    __tablename__ = "evaluation_criterion_scores"
    __table_args__ = (
        UniqueConstraint(
            "evaluation_id",
            "criterion_id",
            name="uq_evaluation_criterion_scores_eval_criterion",
        ),
        Index(
            "ix_evaluation_criterion_scores_criterion_id",
            "criterion_id",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    evaluation_id: Mapped[int] = mapped_column(
        ForeignKey("interview_evaluations.id", ondelete="CASCADE"),
        nullable=False,
    )
    criterion_id: Mapped[int] = mapped_column(
        ForeignKey("evaluation_criteria.id", ondelete="CASCADE"),
        nullable=False,
    )
    # Snapshot du critère au moment de l'évaluation afin que le rapport
    # historique reste lisible si le critère est renommé ou désactivé.
    criterion_name: Mapped[str] = mapped_column(String(150), nullable=False)
    max_score: Mapped[float] = mapped_column(Float, nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
