"""Create message_feedbacks table for chatbot answer feedback.

Revision ID: b8e1c2d3f4a5
Revises: c7e2a91d4f30
Create Date: 2026-03-13 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "b8e1c2d3f4a5"
down_revision: Union[str, Sequence[str], None] = "c7e2a91d4f30"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "message_feedbacks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("message_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("rating", sa.String(length=20), nullable=False),
        sa.Column("reason_code", sa.String(length=30), nullable=True),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "rating IN ('useful', 'not_useful')",
            name="ck_message_feedbacks_rating",
        ),
        sa.CheckConstraint(
            "reason_code IS NULL OR reason_code IN ('incorrect', 'incomplete', 'irrelevant')",
            name="ck_message_feedbacks_reason_code",
        ),
        sa.CheckConstraint(
            "(rating = 'useful' AND reason_code IS NULL AND comment IS NULL) OR (rating = 'not_useful' AND reason_code IS NOT NULL)",
            name="ck_message_feedbacks_rating_fields",
        ),
        sa.ForeignKeyConstraint(["message_id"], ["messages.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("message_id", "user_id", name="uq_message_feedbacks_message_user"),
    )
    op.create_index("ix_message_feedbacks_message_id", "message_feedbacks", ["message_id"])
    op.create_index("ix_message_feedbacks_user_id", "message_feedbacks", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_message_feedbacks_user_id", table_name="message_feedbacks")
    op.drop_index("ix_message_feedbacks_message_id", table_name="message_feedbacks")
    op.drop_table("message_feedbacks")
