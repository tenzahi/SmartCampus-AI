"""fusion des migrations du sprint 2

Revision ID: 118213245cac
Revises: d4e5f6a7b8c9, a41e9c72bd08, d4a1c7e9b2f0
Create Date: 2026-12-11 19:07:01.335067

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '118213245cac'
down_revision: Union[str, None] = ('d4e5f6a7b8c9', 'a41e9c72bd08', 'd4a1c7e9b2f0')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
