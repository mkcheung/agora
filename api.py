from fastapi import FastAPI

api = FastAPI(title="Agora API")

@api.get("/api/health")
def health():
    return {
        'status':'ok'
    }