"""add unique constraint on interview_answers (session_id, question_id)

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
Create Date: 2024-12-03
"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c3d4e5f6a7b8"
down_revision: Union[str, Sequence[str], None] = "b2c3d4e5f6a7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add unique constraint to prevent duplicate answers for same question in same session
    op.execute("""
        CREATE UNIQUE INDEX uq_interview_answers_session_question
        ON interview_answers (session_id, question_id)
    """)


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_interview_answers_session_question")
