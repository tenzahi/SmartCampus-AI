"""fusion des migrations du sprint 3

Revision ID: 1c000e32a497
Revises: c9d8e7f6a5b4, d1a8f4b0c923
Create Date: 2026-12-27 19:49:21.337821

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '1c000e32a497'
down_revision: Union[str, None] = ('c9d8e7f6a5b4', 'd1a8f4b0c923')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
