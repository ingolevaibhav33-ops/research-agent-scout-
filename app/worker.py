import logging
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.config.settings import get_settings
from app.database.session import SessionLocal, init_db
from app.models.entities import ResearchRun
from app.research.engine import execute_run

logging.basicConfig(level=get_settings().log_level.upper())
logger = logging.getLogger(__name__)


def claim_run() -> int | None:
    """Atomically claim one queued run; PostgreSQL supports multiple workers safely."""
    with SessionLocal() as session:
        statement = (
            select(ResearchRun)
            .where(
                (ResearchRun.status == "queued")
                | ((ResearchRun.status.in_(["claimed", "running"])) & (ResearchRun.lease_until < datetime.now(timezone.utc)))
            )
            .order_by(ResearchRun.created_at)
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        run = session.scalar(statement)
        if run is None:
            return None
        if run.attempt >= 3:
            run.status = "failed"
            run.error = "Worker lease expired after maximum recovery attempts"
            run.finished_at = datetime.now(timezone.utc)
            session.commit()
            return None
        run.status = "claimed"
        run.attempt += 1
        run.lease_until = datetime.now(timezone.utc) + timedelta(minutes=10)
        session.commit()
        return run.id


def serve() -> None:
    settings = get_settings()
    init_db()
    logger.info("Research worker started")
    while True:
        run_id = claim_run()
        if run_id is None:
            time.sleep(settings.worker_poll_seconds)
            continue
        try:
            with SessionLocal() as session:
                execute_run(session, run_id, settings)
        except Exception:
            logger.exception("Worker could not process run", extra={"run_id": run_id})


if __name__ == "__main__":
    serve()
