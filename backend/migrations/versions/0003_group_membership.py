"""Keep the exact job selected by each group, including shared historical results."""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("backfills", sa.Column("request_identity", sa.String()))
    op.create_unique_constraint(
        "uq_batch_request", "backfills", ["workspace_id", "request_identity"]
    )
    op.add_column("backfills", sa.Column("job_ids", sa.JSON()))
    # Historical backfills could reuse a completed job owned by another group.
    op.execute(
        """
        UPDATE backfills b SET job_ids = (
            SELECT coalesce(json_agg(j.id), '[]'::json)
            FROM json_array_elements_text(b.record_ids) selected(record_id)
            JOIN jobs j ON j.record_id = selected.record_id
                AND j.workspace_id = b.workspace_id AND j.config = b.config
                AND j.origin != 'analysis'
        )
        """
    )
    op.alter_column("backfills", "job_ids", nullable=False)
    op.drop_index("uq_job_legacy_config", table_name="jobs")
    op.create_index(
        "uq_live_job_config",
        "jobs",
        ["record_id", "config"],
        unique=True,
        postgresql_where=sa.text("origin = 'live'"),
    )


def downgrade() -> None:
    if op.get_bind().scalar(
        sa.text("SELECT EXISTS (SELECT 1 FROM backfills WHERE request_identity IS NOT NULL)")
    ):
        raise RuntimeError("Cannot downgrade: group request history must be preserved")
    op.drop_index("uq_live_job_config", table_name="jobs")
    op.create_index(
        "uq_job_legacy_config",
        "jobs",
        ["record_id", "config"],
        unique=True,
        postgresql_where=sa.text("origin != 'analysis'"),
    )
    op.drop_constraint("uq_batch_request", "backfills", type_="unique")
    op.drop_column("backfills", "job_ids")
    op.drop_column("backfills", "request_identity")
