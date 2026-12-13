"""SA-67 : réglages et journal des outils de l'agent.

Revision ID: c7e2a91d4f30
Revises: 118213245cac
Create Date: 2026-12-13 16:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c7e2a91d4f30"
down_revision: Union[str, Sequence[str], None] = "118213245cac"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "agent_tool_configs",
        sa.Column("tool_name", sa.String(length=64), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("roles", sa.JSON(), nullable=False),
        sa.Column("max_calls_per_hour", sa.Integer(), server_default="30", nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("updated_by_email", sa.String(length=255), nullable=True),
        sa.CheckConstraint(
            "max_calls_per_hour BETWEEN 1 AND 500",
            name="ck_agent_tool_configs_max_calls",
        ),
        sa.PrimaryKeyConstraint("tool_name"),
    )

    op.create_table(
        "agent_tool_calls",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("conversation_id", sa.String(length=64), nullable=True),
        sa.Column("tool_name", sa.String(length=64), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("decision", sa.String(length=32), nullable=False),
        sa.Column("duration_ms", sa.Integer(), server_default="0", nullable=False),
        sa.Column("arguments", sa.JSON(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_agent_tool_calls_created_at", "agent_tool_calls", ["created_at"])
    op.create_index("ix_agent_tool_calls_tool_name", "agent_tool_calls", ["tool_name"])


def downgrade() -> None:
    op.drop_index("ix_agent_tool_calls_tool_name", table_name="agent_tool_calls")
    op.drop_index("ix_agent_tool_calls_created_at", table_name="agent_tool_calls")
    op.drop_table("agent_tool_calls")
    op.drop_table("agent_tool_configs")
