from alembic import op
revision = '0002_cancel'
down_revision = '0001_jobs'

def upgrade():
    op.drop_constraint('jobs_status_check', 'jobs', type_='check')
    op.create_check_constraint('jobs_status_check', 'jobs', "status IN ('PENDING','RUNNING','RETRY_WAIT','COMPLETED','FAILED','CANCELLED')")

def downgrade():
    # Refuse downgrade if cancelled rows exist rather than silently changing them.
    op.drop_constraint('jobs_status_check', 'jobs', type_='check')
    op.create_check_constraint('jobs_status_check', 'jobs', "status IN ('PENDING','RUNNING','RETRY_WAIT','COMPLETED','FAILED')")
