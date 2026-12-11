"""create interview questions and evaluation criteria tables

Revision ID: a1b2c3d4e5f6
Revises: c9e6f4a12d30
Create Date: 2024-12-01
"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a1b2c3d4e5f6"
down_revision: Union[str, Sequence[str], None] = "c9e6f4a12d30"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. interview_questions table
    op.execute("""
        CREATE TABLE interview_questions (
            id SERIAL PRIMARY KEY,
            text TEXT NOT NULL,
            category VARCHAR(100),
            type VARCHAR(50),
            score_weight NUMERIC(4,2) NOT NULL DEFAULT 1.0,
            is_active BOOLEAN NOT NULL DEFAULT TRUE,
            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
        )
    """)

    # 2. evaluation_criteria table
    op.execute("""
        CREATE TABLE evaluation_criteria (
            id SERIAL PRIMARY KEY,
            name VARCHAR(150) NOT NULL,
            description TEXT,
            max_score NUMERIC(6,2) NOT NULL,
            is_active BOOLEAN NOT NULL DEFAULT TRUE,
            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
        )
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS evaluation_criteria")
    op.execute("DROP TABLE IF EXISTS interview_questions")