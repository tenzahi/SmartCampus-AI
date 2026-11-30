"""Create append-only administrative audit events.

Revision ID: c9e6f4a12d30
Revises: 0f40f1303b79
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "c9e6f4a12d30"
down_revision: Union[str, Sequence[str], None] = "0f40f1303b79"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "admin_audit_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("actor_user_id", sa.Integer(), nullable=True),
        sa.Column("actor_email", sa.String(length=255), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("target_user_id", sa.Integer(), nullable=True),
        sa.Column("target_email", sa.String(length=255), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column(
            "details",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column(
            "status",
            sa.String(length=16),
            server_default="success",
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('success', 'failure')",
            name="ck_admin_audit_events_status",
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["target_user_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_admin_audit_events_created_at",
        "admin_audit_events",
        ["created_at"],
    )
    op.create_index(
        "ix_admin_audit_events_actor_user_id",
        "admin_audit_events",
        ["actor_user_id"],
    )
    op.create_index(
        "ix_admin_audit_events_action",
        "admin_audit_events",
        ["action"],
    )
    op.create_index(
        "ix_admin_audit_events_target_user_id",
        "admin_audit_events",
        ["target_user_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_admin_audit_events_target_user_id",
        table_name="admin_audit_events",
    )
    op.drop_index(
        "ix_admin_audit_events_action",
        table_name="admin_audit_events",
    )
    op.drop_index(
        "ix_admin_audit_events_actor_user_id",
        table_name="admin_audit_events",
    )
    op.drop_index(
        "ix_admin_audit_events_created_at",
        table_name="admin_audit_events",
    )
    op.drop_table("admin_audit_events")
