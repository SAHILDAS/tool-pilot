"""Create and seed ToolPilot's initial SQLite schema."""

from alembic import op
from toolpilot.store import SCHEMA, seed

revision = "0001"
down_revision = None


def upgrade():
    connection = op.get_bind()
    for statement in SCHEMA:
        connection.exec_driver_sql(statement)
    seed(connection)


def downgrade():
    for table in (
        "evaluation_runs",
        "products",
        "tasks",
        "tool_configuration",
        "settings",
        "tool_executions",
        "approvals",
        "execution_events",
        "runs",
        "messages",
        "sessions",
    ):
        op.drop_table(table)
