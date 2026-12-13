from alembic import op
import sqlalchemy as sa
revision = '0003_worker_indexes'
down_revision = '0002_cancel'

def upgrade():
    op.create_index('ix_jobs_eligible', 'jobs', [sa.text('priority DESC'), 'available_at', 'id'], postgresql_where=sa.text("status IN ('PENDING','RETRY_WAIT') AND attempts < max_attempts"))
    op.create_index('ix_jobs_expired', 'jobs', ['lease_until'], postgresql_where=sa.text("status = 'RUNNING'"))

def downgrade():
    op.drop_index('ix_jobs_expired', table_name='jobs')
    op.drop_index('ix_jobs_eligible', table_name='jobs')
