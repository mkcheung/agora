from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import dataclass
import logging
from threading import Lock
from typing import Literal, TypedDict

from agora_service import (
    INTERNAL_ERROR, AgoraServiceError, Runner, ServiceResult, run_request
)

logger = logging.getLogger(__name__)
JobStatus = Literal['queued', 'running', 'succeeded', 'failed']

class JobSnapshot(TypedDict):
    job_id: str
    status: JobStatus
    result: ServiceResult | None
    error: dict[str, str] | None

@dataclass
class JobRecord:
    job_id: str
    prompt: str
    status: JobStatus = 'queued'
    result: ServiceResult | None = None
    error: dict[str, str] | None = None

class JobError(Exception):
    def __init__(self, code:str, message:str, status_code:int):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code

class JobManager:
    def __init__(self):
        self._jobs: dict[str, JobRecord] = {}
        self._lock = Lock()
        self._executor = ThreadPoolExecutor(max_workers=1)
    
    def _snapshot(self, record: JobRecord) -> JobSnapshot:
        return {
            "job_id": record.job_id,
            "status": record.status,
            "result": deepcopy(record.result),
            "error": deepcopy(record.error),
        }

    def submit(self, job_id:str, prompt:str, runner:Runner) -> tuple[JobSnapshot, bool]:
        with self._lock:
            existing = self._jobs.get(job_id)
            if existing is not None:
                if existing.prompt != prompt:
                    raise JobError(
                        "REQUEST_ID_CONFLICT", 
                        "This request ID already belongs to another prompt.",
                        409,
                    )
                return self._snapshot(existing), False
            
            if any(
                job.status in ('queued', 'running')
                for job in self._jobs.values()
            ):
                raise JobError("BUSY", "Another job is still active.", 409)
            
            record = JobRecord(job_id=job_id, prompt=prompt)
            self._jobs[job_id] = record
            admitted = self._snapshot(record)
        
        try:
            self._executor.submit(self._run, job_id, runner)
        except Exception as exc:
            logger.exception("cound not submit job %s", job_id)
            with self._lock:
                record.status = 'failed'
                record.error = {
                    'code': INTERNAL_ERROR,
                    'message': 'Agora could not start the job.',
                }
            
            raise JobError(
                INTERNAL_ERROR, 'Agora could not start the job.', 500,
            ) from exc
        
        return admitted, True

    def get( self, job_id:str) -> JobSnapshot:
        with self._lock:
            record = self._jobs.get(job_id)
            if record is None:
                raise JobError(
                    "JOB_NOT_FOUND",
                    "This server has no record of that job.",
                    404
                )
            return self._snapshot(record)