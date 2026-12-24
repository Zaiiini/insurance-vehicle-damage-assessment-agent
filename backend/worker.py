"""Job worker: runs the damage-assessment pipeline and sends emails.

    cd backend
    python worker.py

Run it next to `uvicorn main:app`. Several workers can run at once (on one or more machines sharing the
same DATABASE_URL); each job is taken by exactly one of them.
"""
import logging
import threading

import jobs
from config import settings
from db.session import init_db

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def main() -> None:
    settings.ensure_dirs()
    init_db()
    if not settings.MOCK_MODELS:
        from models.loader import preload

        logging.getLogger("worker").info("loading models...")
        preload()                                  # the worker owns the models, not the API
    stop = threading.Event()
    try:
        jobs.work_forever(stop)
    except KeyboardInterrupt:
        stop.set()
        logging.getLogger("worker").info("stopped")


if __name__ == "__main__":
    main()
