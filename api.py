from contextlib import asynccontextmanager
from uuid import UUID
from fastapi import Response
from jobs import JobError, JobManager, JobSnapshot

from fastapi import FastAPI, Request, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from functools import cache

from agora_service import INTERNAL_ERROR, INVALID_REQUEST, AgoraServiceError, Runner, ServiceResult, run_request
import logging
logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    manager = JobManager()
    app.state.jobs = manager
    try:
        yield
    finally:
        manager.shutdown()

api = FastAPI(title="Agora API", lifespan=lifespan)


class InquiryRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    prompt: str = Field(min_length=1, max_length=4000)


@api.exception_handler(AgoraServiceError)
def service_error(request: Request, exc: AgoraServiceError) -> JSONResponse:
    status_code = 400 if exc.code == INVALID_REQUEST else 500
    return JSONResponse(status_code=status_code, content={"code": exc.code, "message": exc.message})

@api.exception_handler(Exception)
def unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    logger.error(
        "Unhandled error on %s",
        request.url.path,
        exc_info=exc,
    )  # full details stay on the server
    return JSONResponse(
        status_code=500,
        content={
            "code": "INTERNAL_ERROR",
            "message": "Agora hit an unexpected error.",
        },
    )


@api.get("/api/health")
def health():
    return {"status": "ok"}

@cache
def get_runner() -> Runner:
    from philosophy_query import app
    return app    

class JobRequest(InquiryRequest):
    request_id: UUID

def get_jobs(request: Request) -> JobManager:
    return request.app.state.jobs

@api.exception_handler(JobError)
def job_error(request:Request, exc: JobError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"code": exc.code, "message": exc.message}
    )


# Sync on purpose: FastAPI runs it in a worker thread, so the blocking graph call doesn't stall other requests.
@api.post("/api/inquiry")
def inquiry(req_body: InquiryRequest, runner: Runner = Depends(get_runner)) -> ServiceResult:
    return run_request(req_body.prompt, runner=runner)

@api.post("/api/jobs")
def create_job(
    body: JobRequest,
    response: Response,
    manager: JobManager = Depends(get_jobs),
    runner: Runner = Depends(get_runner),
) -> JobSnapshot:
    snapshot, created = manager.submit(
        str(body.request_id), body.prompt, runner,
    )
    response.status_code = 202 if created else 200
    return snapshot

@api.get("/api/jobs/{job_id}")
def get_job(
    job_id: UUID,
    manager: JobManager = Depends(get_jobs),
) -> JobSnapshot:
    return manager.get(str(job_id))
