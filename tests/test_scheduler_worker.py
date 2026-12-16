from datetime import datetime, timedelta, timezone

from app.models.entities import ResearchRun, Scout
from app.scheduler.service import enqueue_due_runs
from app.worker import claim_run
from app.scheduler import service as scheduler_service
from app import worker as worker_module


def test_scheduler_enqueues_due_run_once(session_factory, monkeypatch):
    with session_factory() as session:
        session.add(Scout(topic="semiconductors", interval_hours=24, active=True, next_run_at=datetime.now(timezone.utc) - timedelta(minutes=1)))
        session.commit()
    monkeypatch.setattr(scheduler_service, "SessionLocal", session_factory)
    assert enqueue_due_runs() == 1
    assert enqueue_due_runs() == 0
    with session_factory() as session:
        run = session.query(ResearchRun).one()
        assert run.trigger == "scheduled"
        assert run.status == "queued"


def test_worker_claims_queued_run(session_factory, monkeypatch):
    with session_factory() as session:
        scout = Scout(topic="semiconductors", interval_hours=24, active=True)
        session.add(scout)
        session.flush()
        session.add(ResearchRun(scout_id=scout.id, trigger="manual", status="queued"))
        session.commit()
    monkeypatch.setattr(worker_module, "SessionLocal", session_factory)
    assert claim_run() == 1
    with session_factory() as session:
        assert session.get(ResearchRun, 1).status == "claimed"
