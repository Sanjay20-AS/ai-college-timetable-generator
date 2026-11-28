import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.endpoints import router
from app.database.database import engine
from app import models


logger = logging.getLogger(__name__)

try:
    models.Base.metadata.create_all(bind=engine)
except Exception as exc:  # pragma: no cover - keep local startup resilient when Postgres is unavailable
    logger.warning("Database schema initialization skipped: %s", exc)

app = FastAPI(
    title="Automatic College Timetable Generation System Using AI",
    description="FastAPI backend for timetable generation, explainability, and notifications",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router, prefix="/api")


@app.get("/")
def read_root():
    return {
        "message": "Automatic College Timetable Generation System Using AI",
        "status": "ok",
    }
