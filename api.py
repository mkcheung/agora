from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from agora_service import AgoraServiceError, ServiceResult, run_request
from philosophy_query import app as philo_graph

api = FastAPI(title="Agora API")


class InquiryRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    prompt: str = Field(min_length=1)


@api.exception_handler(AgoraServiceError)
def service_error(request: Request, exc: AgoraServiceError) -> JSONResponse:
    # Pydantic rejects bad input with a 422 before the service runs, so a service error here is a server fault.
    return JSONResponse(status_code=500, content={"code": exc.code, "message": exc.message})


@api.get("/api/health")
def health():
    return {"status": "ok"}


# Sync on purpose: FastAPI runs it in a worker thread, so the blocking graph call doesn't stall other requests.
@api.post("/api/inquiry")
def inquiry(req_body: InquiryRequest) -> ServiceResult:
    return run_request(req_body.prompt, runner=philo_graph)
