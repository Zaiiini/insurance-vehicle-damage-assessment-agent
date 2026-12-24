import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import jobs
from api.auth_routes import router as auth_router
from api.claims import media_router, meta_router
from api.claims import router as claims_router
from config import settings
from db.session import SessionLocal, init_db

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("api")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.ensure_dirs()
    init_db()
    if not settings.SMTP_HOST:
        logging.getLogger("agent.email").warning(
            "SMTP_HOST is not set: decision emails will be saved to %s instead of being sent. "
            "Configure SMTP_* in backend/.env.", settings.OUTBOX_DIR)

    stop = threading.Event()
    thread = None
    if settings.EMBEDDED_WORKER:
        # Convenience for single-process dev; production should run `python worker.py` separately
        thread = threading.Thread(target=jobs.work_forever, args=(stop,), name="embedded-worker", daemon=True)
        thread.start()
    else:
        log.info("Jobs are processed by a separate worker: run `python worker.py` "
                 "(or set EMBEDDED_WORKER=true to process them inside the API).")
    yield
    stop.set()
    if thread is not None:
        thread.join(timeout=10)


app = FastAPI(title="Insurance Vehicle Damage Assessment Agent", version="1.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Total-Count"],
)

app.include_router(auth_router)
app.include_router(claims_router)
app.include_router(meta_router)
# Photos are served only to the claim's owner or an adjuster (no static mount: nothing in DATA_DIR is public)
app.include_router(media_router)


@app.get("/health", tags=["meta"])
def health():
    db = SessionLocal()
    try:
        queued = jobs.queued_count(db)
    finally:
        db.close()
    return {"status": "ok", "mock_models": settings.MOCK_MODELS, "embedded_worker": settings.EMBEDDED_WORKER,
            "queued_jobs": queued}
