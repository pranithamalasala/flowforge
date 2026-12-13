import hashlib
import json

from uuid import UUID, uuid4
from datetime import datetime, timezone
from typing import Literal

from fastapi import (
    Depends, APIRouter, Header,
    HTTPException, Query, Response
)
from pydantic import BaseModel, Field, ConfigDict
from sqlalchemy import select, func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.database import engine
from app.models import Job, Attempt
from app.security import protect


router = APIRouter(
    prefix="/jobs",
    tags=["jobs"],
    dependencies=[Depends(protect)]
)


class Submission(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_type: Literal["echo", "generate_report", "cpu_hash"]
    payload: dict
    scheduled_at: datetime | None = None
    priority: int = Field(default=0, ge=0, le=100)
    max_attempts: int = Field(default=3, ge=1, le=10)


class JobView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    job_type: str
    status: str
    priority: int
    attempts: int
    max_attempts: int
    created_at: datetime
    available_at: datetime
    result: dict | None


class BatchStatusRequest(BaseModel):
    job_ids: list[UUID] = Field(
        min_length=1,
        max_length=100
    )


class AttemptView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    number: int
    started_at: datetime
    finished_at: datetime | None
    error: str | None


# Submit a new job
@router.post("", response_model=JobView, status_code=201)
def submit(
    body: Submission,
    response: Response,
    idempotency_key: str | None = Header(
        default=None,
        min_length=1,
        max_length=128
    )
):
    if (
        body.scheduled_at is not None
        and body.scheduled_at.utcoffset() is None
    ):
        raise HTTPException(
            422,
            "scheduled_at must include a timezone"
        )

    data = body.model_dump(mode="json")

    if data["scheduled_at"] is None:
        data.pop("scheduled_at")

    encoded = json.dumps(
        data,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False
    )

    if len(encoded.encode()) > 65536:
        raise HTTPException(413, "Job payload too large")

    digest = hashlib.sha256(
        encoded.encode()
    ).hexdigest()

    with Session(engine) as session, session.begin():

        data.pop("scheduled_at", None)

        if body.scheduled_at is not None:
            data["available_at"] = (
                body.scheduled_at.astimezone(timezone.utc)
            )

        stmt = insert(Job).values(
            id=uuid4(),
            **data,
            idempotency_key=idempotency_key,
            request_hash=digest
        )

        if idempotency_key is not None:
            stmt = stmt.on_conflict_do_nothing(
                index_elements=[Job.idempotency_key]
            )

        job = session.execute(
            stmt.returning(Job)
        ).scalar_one_or_none()

        if job is None:
            job = session.scalar(
                select(Job).where(
                    Job.idempotency_key == idempotency_key
                )
            )

            if job.request_hash != digest:
                raise HTTPException(
                    409,
                    "Idempotency key already used for different request"
                )

            response.status_code = 200

        response.headers["Location"] = f"/jobs/{job.id}"

        return JobView.model_validate(job)


# Get overall job statistics
@router.get("/stats")
def stats():
    with Session(engine) as session:

        counts = dict(
            session.execute(
                select(Job.status, func.count())
                .group_by(Job.status)
            ).all()
        )

        return {
            status: counts.get(status, 0)
            for status in (
                "PENDING",
                "RUNNING",
                "RETRY_WAIT",
                "COMPLETED",
                "FAILED",
                "CANCELLED"
            )
        }


# NEW: Get multiple job statuses in one request
@router.post("/batch-status")
def batch_status(body: BatchStatusRequest):

    with Session(engine) as session:

        rows = session.execute(
            select(Job.id, Job.status)
            .where(Job.id.in_(body.job_ids))
        ).all()

        return {
            "statuses": {
                str(job_id): status
                for job_id, status in rows
            }
        }


@router.post("/batch-timing")
def batch_timing(body: BatchStatusRequest):
    first = (select(Attempt.job_id, func.min(Attempt.started_at).label("first_started"))
             .where(Attempt.job_id.in_(body.job_ids))
             .group_by(Attempt.job_id).subquery())
    with Session(engine) as session:
        rows = session.execute(
            select(Job.id, Job.created_at, first.c.first_started,
                   Attempt.started_at, Attempt.finished_at)
            .join(first, first.c.job_id == Job.id)
            .join(Attempt, (Attempt.job_id == Job.id) & (Attempt.number == Job.attempts))
            .where(Job.id.in_(body.job_ids), Job.status == "COMPLETED",
                   Attempt.finished_at.is_not(None))
        ).all()
        return {"timings": {str(r[0]): {
            "created_at": r[1], "first_started_at": r[2],
            "final_started_at": r[3], "finished_at": r[4]
        } for r in rows}}


# Cancel a job
@router.post("/{job_id}/cancel", response_model=JobView)
def cancel(job_id: UUID):

    with Session(engine) as session, session.begin():

        job = session.scalar(
            select(Job)
            .where(Job.id == job_id)
            .with_for_update()
        )

        if job is None:
            raise HTTPException(404, "Job not found")

        if job.status not in (
            "PENDING",
            "RETRY_WAIT",
            "CANCELLED"
        ):
            raise HTTPException(
                409,
                "Job cannot be cancelled"
            )

        job.status = "CANCELLED"

        session.flush()

        return JobView.model_validate(job)


# Get an individual job
@router.get("/{job_id}", response_model=JobView)
def get_job(job_id: UUID):

    with Session(engine) as session:

        job = session.get(Job, job_id)

        if job is None:
            raise HTTPException(404, "Job not found")

        return JobView.model_validate(job)


# List recent jobs
@router.get("", response_model=list[JobView])
def list_jobs(
    limit: int = Query(20, ge=1, le=100)
):

    with Session(engine) as session:

        return [
            JobView.model_validate(job)
            for job in session.scalars(
                select(Job)
                .order_by(
                    Job.created_at.desc(),
                    Job.id.desc()
                )
                .limit(limit)
            )
        ]


# Get job attempt history
@router.get(
    "/{job_id}/attempts",
    response_model=list[AttemptView]
)
def history(job_id: UUID):

    with Session(engine) as session:

        if session.get(Job, job_id) is None:
            raise HTTPException(404, "Job not found")

        return [
            AttemptView.model_validate(attempt)
            for attempt in session.scalars(
                select(Attempt)
                .where(Attempt.job_id == job_id)
                .order_by(Attempt.number)
            )
        ]


# List permanently failed jobs
@router.get(
    "/dead-letter/list",
    response_model=list[JobView]
)
def dead_letter(
    limit: int = Query(20, ge=1, le=100)
):

    with Session(engine) as session:

        return [
            JobView.model_validate(job)
            for job in session.scalars(
                select(Job)
                .where(Job.status == "FAILED")
                .order_by(Job.created_at.desc(), Job.id.desc())
                .limit(limit)
            )
        ]


# Replay a failed job
@router.post(
    "/{job_id}/replay",
    response_model=JobView,
    status_code=201
)
def replay(job_id: UUID, response: Response):

    with Session(engine) as session, session.begin():

        original = session.get(Job, job_id)

        if original is None:
            raise HTTPException(404, "Job not found")

        if original.status != "FAILED":
            raise HTTPException(
                409,
                "Only failed jobs can be replayed"
            )

        job = Job(
            id=uuid4(),
            job_type=original.job_type,
            payload=original.payload,
            priority=original.priority,
            max_attempts=original.max_attempts,
            request_hash=original.request_hash
        )

        session.add(job)
        session.flush()
        session.refresh(job)

        response.headers["Location"] = f"/jobs/{job.id}"

        return JobView.model_validate(job)
