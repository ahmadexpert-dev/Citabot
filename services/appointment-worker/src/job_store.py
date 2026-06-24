import uuid
from dataclasses import dataclass, field
from typing import Any, Literal

JobStatus = Literal["queued", "running", "completed", "failed"]


@dataclass
class Job:
    id: str
    status: JobStatus = "queued"
    logs: list[str] = field(default_factory=list)
    result: dict[str, Any] | None = None
    error: str | None = None


_jobs: dict[str, Job] = {}


def create_job() -> Job:
    job = Job(id=uuid.uuid4().hex)
    _jobs[job.id] = job
    return job


def get_job(job_id: str) -> Job | None:
    return _jobs.get(job_id)


def append_log(job_id: str, line: str) -> None:
    job = _jobs.get(job_id)
    if job:
        job.logs.append(line)


def set_status(job_id: str, status: JobStatus) -> None:
    job = _jobs.get(job_id)
    if job:
        job.status = status


def set_result(job_id: str, result: dict[str, Any]) -> None:
    job = _jobs.get(job_id)
    if job:
        job.result = result
        job.status = "completed"


def set_error(job_id: str, error: str) -> None:
    job = _jobs.get(job_id)
    if job:
        job.error = error
        job.status = "failed"
