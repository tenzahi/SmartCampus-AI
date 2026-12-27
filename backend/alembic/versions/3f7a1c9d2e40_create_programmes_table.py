"""create the programmes catalogue root table

Revision ID: 3f7a1c9d2e40
Revises: 0b68f51fe976
Create Date: 2026-12-25
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "3f7a1c9d2e40"
down_revision: Union[str, Sequence[str], None] = "0b68f51fe976"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_EXPECTED_COLUMNS = {
    "id": (sa.Integer, None, False),
    "etablissement": (sa.String, 10, False),
    "nom": (sa.String, 150, False),
    "niveau": (sa.String, 50, False),
    "description": (sa.Text, None, True),
}


def _validate_existing_programmes(bind: sa.Connection) -> None:
    inspector = sa.inspect(bind)
    columns = {column["name"]: column for column in inspector.get_columns("programmes")}
    expected_names = set(_EXPECTED_COLUMNS)

    if set(columns) != expected_names:
        raise RuntimeError(
            "La table programmes existe déjà avec des colonnes incompatibles: "
            f"attendu={sorted(expected_names)}, trouvé={sorted(columns)}"
        )

    for name, (expected_type, expected_length, expected_nullable) in _EXPECTED_COLUMNS.items():
        column = columns[name]
        actual_type = column["type"]
        if not isinstance(actual_type, expected_type):
            raise RuntimeError(
                f"La colonne programmes.{name} a un type incompatible: "
                f"attendu={expected_type.__name__}, trouvé={actual_type}"
            )
        if expected_length is not None and getattr(actual_type, "length", None) != expected_length:
            raise RuntimeError(
                f"La colonne programmes.{name} a une longueur incompatible: "
                f"attendu={expected_length}, trouvé={getattr(actual_type, 'length', None)}"
            )
        if column["nullable"] != expected_nullable:
            raise RuntimeError(
                f"La colonne programmes.{name} a une nullabilité incompatible: "
                f"attendu={expected_nullable}, trouvé={column['nullable']}"
            )

    primary_key = inspector.get_pk_constraint("programmes")
    if primary_key.get("constrained_columns") != ["id"]:
        raise RuntimeError(
            "La clé primaire de programmes est incompatible: "
            f"attendu=['id'], trouvé={primary_key.get('constrained_columns')}"
        )

    sequence_name = bind.execute(
        sa.text("SELECT pg_get_serial_sequence(:table_name, :column_name)"),
        {"table_name": "programmes", "column_name": "id"},
    ).scalar_one_or_none()
    if not sequence_name:
        raise RuntimeError(
            "La colonne programmes.id ne possède pas de séquence PostgreSQL "
            "associée, attendue pour une colonne SERIAL"
        )

    sequence_exists = bind.execute(
        sa.text(
            """
            SELECT EXISTS (
                SELECT 1
                FROM pg_class
                WHERE oid = to_regclass(:sequence_name)
                  AND relkind = 'S'
            )
            """
        ),
        {"sequence_name": sequence_name},
    ).scalar_one()
    if not sequence_exists:
        raise RuntimeError(
            f"La séquence associée à programmes.id est introuvable ou invalide: {sequence_name}"
        )

    column_default = bind.execute(
        sa.text(
            """
            SELECT column_default
            FROM information_schema.columns
            WHERE table_schema = current_schema()
              AND table_name = :table_name
              AND column_name = :column_name
            """
        ),
        {"table_name": "programmes", "column_name": "id"},
    ).scalar_one_or_none()
    sequence_basename = str(sequence_name).rsplit(".", 1)[-1].strip('"').lower()
    normalized_default = (column_default or "").lower()
    if "nextval(" not in normalized_default or sequence_basename not in normalized_default:
        raise RuntimeError(
            "La colonne programmes.id ne possède pas le DEFAULT nextval(...) "
            f"compatible avec la séquence {sequence_name}"
        )


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if inspector.has_table("programmes"):
        _validate_existing_programmes(bind)
        return

    op.execute(
        """
        CREATE TABLE programmes (
            id SERIAL PRIMARY KEY,
            etablissement VARCHAR(10) NOT NULL,
            nom VARCHAR(150) NOT NULL,
            niveau VARCHAR(50) NOT NULL,
            description TEXT NULL
        )
        """
    )


def downgrade() -> None:
    # Cette table peut provenir de db/init.sql ou d'une autre installation
    # Alembic. La migration ne conserve pas d'information fiable permettant de
    # distinguer ces cas ; le downgrade reste donc volontairement non destructif.
    # Les données, la séquence et toutes les clés étrangères sont conservées.
    return
