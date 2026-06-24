import asyncio
from pathlib import Path

from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import job_store
from .otp_listener import app
from .worker import run_booking

STATIC_DIR = Path(__file__).parent / "static"

_background_tasks: set[asyncio.Task] = set()


class BookingRequest(BaseModel):
    applicant: dict


@app.post("/api/bookings")
async def create_booking(request: BookingRequest):
    job = job_store.create_job()

    async def _run() -> None:
        job_store.set_status(job.id, "running")
        try:
            result = await run_booking(
                request.applicant, on_log=lambda line: job_store.append_log(job.id, line)
            )
            job_store.set_result(job.id, result)
        except Exception as exc:  # noqa: BLE001 - surfaced to the UI, not swallowed
            job_store.append_log(job.id, f"ERROR: {exc}")
            job_store.set_error(job.id, str(exc))

    task = asyncio.create_task(_run())
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)

    return {"job_id": job.id}


@app.get("/api/bookings/{job_id}")
async def get_booking(job_id: str):
    job = job_store.get_job(job_id)
    if job is None:
        return {"error": "job not found"}
    return {
        "id": job.id,
        "status": job.status,
        "logs": job.logs,
        "result": job.result,
        "error": job.error,
    }


@app.get("/")
async def control_panel():
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
