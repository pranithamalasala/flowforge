from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg

revision = "0001_jobs"
down_revision = None

def upgrade():
    op.create_table("jobs",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("job_type", sa.String(64), nullable=False),
        sa.Column("payload", pg.JSONB(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="PENDING"),
        sa.Column("priority", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("idempotency_key", sa.String(128), unique=True),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("lease_until", sa.DateTime(timezone=True)),
        sa.Column("lease_token", pg.UUID(as_uuid=True)),
        sa.Column("result", pg.JSONB()),
        sa.CheckConstraint("status IN ('PENDING','RUNNING','RETRY_WAIT','COMPLETED','FAILED')"),
        sa.CheckConstraint("attempts >= 0 AND attempts <= max_attempts"),
        sa.CheckConstraint("max_attempts BETWEEN 1 AND 10"))
    op.create_index("ix_jobs_claim", "jobs", ["status", sa.text("priority DESC"), "available_at", "id"])
    op.create_table("job_attempts",
        sa.Column("job_id", pg.UUID(as_uuid=True), sa.ForeignKey("jobs.id"), primary_key=True),
        sa.Column("number", sa.Integer(), primary_key=True),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("error", sa.String(2048)))

def downgrade():
    op.drop_table("job_attempts")
    op.drop_table("jobs")
