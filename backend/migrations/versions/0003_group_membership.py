"""Keep the exact job selected by each group, including shared historical results."""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


# Older groups could reuse another group's completed job for a selected record.
SNAPSHOT = """
    UPDATE backfills b SET job_ids = (
        SELECT coalesce(json_agg(chosen.id), '[]'::json)
        FROM json_array_elements_text(b.record_ids) selected(record_id)
        JOIN LATERAL (
            SELECT j.id FROM jobs j
            WHERE j.record_id = selected.record_id AND j.workspace_id = b.workspace_id
                AND j.config = b.config AND j.origin != 'analysis'
            ORDER BY (j.batch_id = b.id) DESC NULLS LAST, j.run
            LIMIT 1
        ) chosen ON true
    )
"""


def upgrade() -> None:
    op.add_column("backfills", sa.Column("request_identity", sa.String()))
    op.create_unique_constraint(
        "uq_batch_request", "backfills", ["workspace_id", "request_identity"]
    )
    op.add_column("backfills", sa.Column("job_ids", sa.JSON()))
    op.execute(SNAPSHOT)
    op.alter_column("backfills", "job_ids", nullable=False, server_default=sa.text("'[]'::json"))

    # An API still on 0002 inserts its group before inserting the jobs it owns.
    # At commit the selected jobs exist, including any reused from an earlier group.
    op.execute(
        f"""
        CREATE FUNCTION freeze_legacy_group_jobs() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            {SNAPSHOT} WHERE b.id = NEW.id AND json_array_length(b.job_ids) = 0;
            RETURN NULL;
        END;
        $$
        """
    )
    op.execute(
        """
        CREATE CONSTRAINT TRIGGER freeze_legacy_group
        AFTER INSERT ON backfills DEFERRABLE INITIALLY DEFERRED
        FOR EACH ROW WHEN (NEW.request_identity IS NULL AND json_array_length(NEW.job_ids) = 0)
        EXECUTE FUNCTION freeze_legacy_group_jobs()
        """
    )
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
    op.execute("DROP TRIGGER freeze_legacy_group ON backfills")
    op.execute("DROP FUNCTION freeze_legacy_group_jobs()")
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
