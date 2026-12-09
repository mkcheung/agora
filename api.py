from fastapi import FastAPI, Request, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from functools import cache

from agora_service import INVALID_REQUEST, AgoraServiceError, Runner, ServiceResult, run_request
from philosophy_query import app as philo_graph

api = FastAPI(title="Agora API")


class InquiryRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    prompt: str = Field(min_length=1)


@api.exception_handler(AgoraServiceError)
def service_error(request: Request, exc: AgoraServiceError) -> JSONResponse:
    status_code = 400 if exc.code == INVALID_REQUEST else 500
    return JSONResponse(status_code=status_code, content={"code": exc.code, "message": exc.message})


@api.get("/api/health")
def health():
    return {"status": "ok"}

@cache
def get_runner() -> Runner:
    from philosophy_query import app
    return app    


# Sync on purpose: FastAPI runs it in a worker thread, so the blocking graph call doesn't stall other requests.
@api.post("/api/inquiry")
def inquiry(req_body: InquiryRequest, runner: Runner = Depends(get_runner)) -> ServiceResult:
    return run_request(req_body.prompt, runner=runner)
