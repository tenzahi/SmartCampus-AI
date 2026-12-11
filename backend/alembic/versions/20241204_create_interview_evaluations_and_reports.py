"""create interview evaluations, criterion scores and competency reports

Revision ID: d4e5f6a7b8c9
Revises: c3d4e5f6a7b8
Create Date: 2024-12-04
"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d4e5f6a7b8c9"
down_revision: Union[str, Sequence[str], None] = (
    "c3d4e5f6a7b8"
)
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. interview_evaluations : évaluation globale d'une session terminée.
    op.execute("""
        CREATE TABLE interview_evaluations (
            id SERIAL PRIMARY KEY,
            session_id INTEGER NOT NULL,
            candidate_id INTEGER NOT NULL,
            evaluator_id INTEGER NOT NULL,
            overall_score NUMERIC(6,2) NOT NULL,
            strengths TEXT,
            areas_for_improvement TEXT,
            comments TEXT,
            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
            CONSTRAINT uq_interview_evaluations_session_id
                UNIQUE (session_id),
            CONSTRAINT fk_interview_evaluations_session
                FOREIGN KEY (session_id)
                REFERENCES interview_sessions(id) ON DELETE CASCADE,
            CONSTRAINT fk_interview_evaluations_candidate
                FOREIGN KEY (candidate_id)
                REFERENCES users(id) ON DELETE CASCADE,
            CONSTRAINT fk_interview_evaluations_evaluator
                FOREIGN KEY (evaluator_id)
                REFERENCES users(id) ON DELETE CASCADE
        )
    """)
    op.execute("""
        CREATE INDEX ix_interview_evaluations_candidate_id
        ON interview_evaluations (candidate_id)
    """)
    op.execute("""
        CREATE INDEX ix_interview_evaluations_evaluator_id
        ON interview_evaluations (evaluator_id)
    """)

    # 2. evaluation_criterion_scores : note et commentaire par critère.
    op.execute("""
        CREATE TABLE evaluation_criterion_scores (
            id SERIAL PRIMARY KEY,
            evaluation_id INTEGER NOT NULL,
            criterion_id INTEGER NOT NULL,
            criterion_name VARCHAR(150) NOT NULL,
            max_score NUMERIC(6,2) NOT NULL,
            score NUMERIC(6,2) NOT NULL,
            comment TEXT,
            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
            CONSTRAINT uq_evaluation_criterion_scores_eval_criterion
                UNIQUE (evaluation_id, criterion_id),
            CONSTRAINT fk_evaluation_criterion_scores_evaluation
                FOREIGN KEY (evaluation_id)
                REFERENCES interview_evaluations(id) ON DELETE CASCADE,
            CONSTRAINT fk_evaluation_criterion_scores_criterion
                FOREIGN KEY (criterion_id)
                REFERENCES evaluation_criteria(id) ON DELETE CASCADE
        )
    """)
    op.execute("""
        CREATE INDEX ix_evaluation_criterion_scores_criterion_id
        ON evaluation_criterion_scores (criterion_id)
    """)

    # 3. competency_reports : rapport persisté (instantané de l'évaluation).
    op.execute("""
        CREATE TABLE competency_reports (
            id SERIAL PRIMARY KEY,
            evaluation_id INTEGER NOT NULL,
            session_id INTEGER NOT NULL,
            candidate_id INTEGER NOT NULL,
            evaluator_id INTEGER NOT NULL,
            overall_score NUMERIC(6,2) NOT NULL,
            report_data JSON NOT NULL,
            generated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
            CONSTRAINT uq_competency_reports_evaluation_id
                UNIQUE (evaluation_id),
            CONSTRAINT uq_competency_reports_session_id
                UNIQUE (session_id),
            CONSTRAINT fk_competency_reports_evaluation
                FOREIGN KEY (evaluation_id)
                REFERENCES interview_evaluations(id) ON DELETE CASCADE,
            CONSTRAINT fk_competency_reports_session
                FOREIGN KEY (session_id)
                REFERENCES interview_sessions(id) ON DELETE CASCADE,
            CONSTRAINT fk_competency_reports_candidate
                FOREIGN KEY (candidate_id)
                REFERENCES users(id) ON DELETE CASCADE,
            CONSTRAINT fk_competency_reports_evaluator
                FOREIGN KEY (evaluator_id)
                REFERENCES users(id) ON DELETE CASCADE
        )
    """)
    op.execute("""
        CREATE INDEX ix_competency_reports_candidate_id
        ON competency_reports (candidate_id)
    """)


def downgrade() -> None:
    # Ordre inverse des dépendances : le rapport référence l'évaluation,
    # qui référence les notes de critères.
    op.execute("DROP TABLE IF EXISTS competency_reports")
    op.execute("DROP TABLE IF EXISTS evaluation_criterion_scores")
    op.execute("DROP TABLE IF EXISTS interview_evaluations")
