import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.api.router import router

app = FastAPI(title="Helix API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def startup_event():
    # Ensure data directories exist
    os.makedirs(os.path.join(settings.DATA_DIR, "structures"), exist_ok=True)
    os.makedirs(os.path.join(settings.DATA_DIR, "molecules"), exist_ok=True)
    # Initialize Postgres (graceful fallback if unavailable)
    from app.db import init_db
    await init_db()


@app.get("/health")
async def health_check():
    return {"status": "ok"}


app.include_router(router, prefix="/api")
