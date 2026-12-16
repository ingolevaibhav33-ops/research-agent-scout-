import logging
from datetime import datetime, timedelta, timezone

from apscheduler.schedulers.blocking import BlockingScheduler
from sqlalchemy import select

from app.config.settings import get_settings
from app.database.session import SessionLocal, init_db
from app.models.entities import ResearchRun, Scout

logging.basicConfig(level=get_settings().log_level.upper())
logger = logging.getLogger(__name__)


def enqueue_due_runs() -> int:
    now = datetime.now(timezone.utc)
    count = 0
    with SessionLocal() as session:
        scouts = session.scalars(
            select(Scout).where(Scout.active.is_(True), Scout.next_run_at.is_not(None), Scout.next_run_at <= now)
        ).all()
        for scout in scouts:
            slot = scout.next_run_at
            # Run once after downtime; do not enqueue a backlog of missed intervals.
            active_run = session.scalar(select(ResearchRun.id).where(
                ResearchRun.scout_id == scout.id,
                ResearchRun.status.in_(["queued", "claimed", "running"]),
            ).limit(1))
            if active_run is None:
                session.add(ResearchRun(
                    scout_id=scout.id, status="queued", trigger="scheduled", scheduled_slot=slot,
                    topic_snapshot=scout.topic, config_version=scout.config_version,
                ))
                count += 1
            scout.next_run_at = now + timedelta(hours=scout.interval_hours)
        session.commit()
    if count:
        logger.info("Scheduled research runs queued", extra={"count": count})
    return count


def serve() -> None:
    init_db()
    scheduler = BlockingScheduler(timezone="UTC")
    scheduler.add_job(enqueue_due_runs, "interval", seconds=30, id="enqueue-due-scouts", max_instances=1)
    logger.info("APScheduler started")
    scheduler.start()


if __name__ == "__main__":
    serve()
