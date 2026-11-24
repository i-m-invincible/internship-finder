"""Create the internship finder schema."""
from pathlib import Path

from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    # Frozen baseline contains plain DDL separated by semicolon + blank line.
    path = Path(__file__).resolve().parents[2] / "0001_schema.sql"
    for statement in path.read_text(encoding="utf8").strip().removesuffix(";").split(";\n\n"):
        op.execute(statement)


def downgrade():
    for table in ("messages", "user_interactions", "user_preferences",
                  "conversations", "internships", "users"):
        op.drop_table(table)
