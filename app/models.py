import uuid
from sqlalchemy import String, Integer, DateTime, CheckConstraint, Index, ForeignKey, func, text
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import DeclarativeBase, mapped_column

class Base(DeclarativeBase):
    pass

class Job(Base):
    __tablename__ = "jobs"
    id = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    job_type = mapped_column(String(64), nullable=False)
    payload = mapped_column(JSONB, nullable=False)
    status = mapped_column(String(16), nullable=False, server_default="PENDING")
    priority = mapped_column(Integer, nullable=False, server_default="0")
    attempts = mapped_column(Integer, nullable=False, server_default="0")
    max_attempts = mapped_column(Integer, nullable=False)
    idempotency_key = mapped_column(String(128), unique=True)
    request_hash = mapped_column(String(64), nullable=False)
    created_at = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    available_at = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    lease_until = mapped_column(DateTime(timezone=True))
    lease_token = mapped_column(UUID(as_uuid=True))
    result = mapped_column(JSONB)
    __table_args__ = (
        CheckConstraint("status IN ('PENDING','RUNNING','RETRY_WAIT','COMPLETED','FAILED','CANCELLED')"),
        CheckConstraint("attempts >= 0 AND attempts <= max_attempts"),
        CheckConstraint("max_attempts BETWEEN 1 AND 10"),
        Index("ix_jobs_claim", "status", priority.desc(), "available_at", "id"),
        Index("ix_jobs_eligible", priority.desc(), "available_at", "id", postgresql_where=text("status IN ('PENDING','RETRY_WAIT') AND attempts < max_attempts")),
        Index("ix_jobs_expired", "lease_until", postgresql_where=text("status = 'RUNNING'")),
    )

class Attempt(Base):
    __tablename__ = "job_attempts"
    job_id = mapped_column(ForeignKey("jobs.id"), primary_key=True)
    number = mapped_column(Integer, primary_key=True)
    started_at = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    finished_at = mapped_column(DateTime(timezone=True))
    error = mapped_column(String(2048))
