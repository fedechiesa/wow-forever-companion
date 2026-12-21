"""Local capture dashboard API. No SQL/import routes or database settings."""
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.capture import router

app = FastAPI(title="WoW Forever Companion · Captura local")
app.add_middleware(CORSMiddleware, allow_origins=[os.environ.get("CAPTURE_FRONTEND_ORIGIN", "http://127.0.0.1:5179")],
                   allow_methods=["GET"], allow_headers=["*"])
app.include_router(router)


@app.get("/health")
def health():
    return {"status": "ok", "mode": "local_capture_read_only", "sql_enabled": False}
