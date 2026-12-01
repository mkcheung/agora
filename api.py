from fastapi import FastAPI
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
)
from philosophy_query import app as philo_graph

api = FastAPI(title="Agora API")
from agora_service import run_request

class InquiryRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    prompt:str = Field(min_length=1)

@api.get("/api/health")
def health():
    return {
        'status':'ok'
    }

@api.post("/api/inquiry")
def inquiry(req_body: InquiryRequest):
    return run_request(
        prompt=req_body.prompt,
        runner=philo_graph,
    )