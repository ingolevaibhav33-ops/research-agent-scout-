import logging
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

from fastapi import Depends, FastAPI, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config.settings import get_settings
from app.database.session import get_db, init_db
from app.models.entities import ResearchRun, Scout, Source
from app.models.schemas import RunRead, ScoutCreate, ScoutRead, SourceRead

settings = get_settings()
logging.basicConfig(level=settings.log_level.upper())
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    if settings.research_topic.strip():
        from datetime import timedelta

        from app.database.session import SessionLocal

        with SessionLocal() as db:
            if db.scalar(select(Scout.id).limit(1)) is None:
                db.add(Scout(
                    topic=settings.research_topic.strip(),
                    interval_hours=settings.research_interval_hours,
                    next_run_at=datetime.now(timezone.utc) + timedelta(hours=settings.research_interval_hours),
                ))
                db.commit()
    yield


app = FastAPI(title="MIVRA Scout", version="0.1.0", lifespan=lifespan)


def _iso(value):
    return value.isoformat() if value else None


@app.get("/health")
def health():
    return {"status": "ok", "service": "mivra-scout"}


@app.post("/scout", response_model=ScoutRead, status_code=201)
def create_scout(payload: ScoutCreate, db: Session = Depends(get_db)):
    if db.scalar(select(Scout.id).limit(1)) is not None:
        raise HTTPException(status_code=409, detail="V1 supports one Scout; update the existing Scout")
    scout = Scout(
        topic=payload.topic.strip(),
        interval_hours=payload.interval_hours,
        active=True,
        next_run_at=datetime.now(timezone.utc) + timedelta(hours=payload.interval_hours),
    )
    db.add(scout)
    db.commit()
    db.refresh(scout)
    return ScoutRead(id=scout.id, topic=scout.topic, interval_hours=scout.interval_hours,
                     active=scout.active, next_run_at=_iso(scout.next_run_at))


@app.get("/scout", response_model=ScoutRead)
def get_scout(db: Session = Depends(get_db)):
    scout = db.scalar(select(Scout).order_by(Scout.id).limit(1))
    if scout is None:
        raise HTTPException(status_code=404, detail="No Scout is configured")
    return ScoutRead(id=scout.id, topic=scout.topic, interval_hours=scout.interval_hours,
                     active=scout.active, next_run_at=_iso(scout.next_run_at))


@app.put("/scout", response_model=ScoutRead)
def update_scout(payload: ScoutCreate, db: Session = Depends(get_db)):
    scout = db.scalar(select(Scout).order_by(Scout.id).limit(1))
    if scout is None:
        raise HTTPException(status_code=404, detail="No Scout is configured")
    scout.topic = payload.topic.strip()
    scout.interval_hours = payload.interval_hours
    scout.config_version += 1
    scout.next_run_at = datetime.now(timezone.utc) + timedelta(hours=payload.interval_hours)
    db.commit()
    db.refresh(scout)
    return ScoutRead(id=scout.id, topic=scout.topic, interval_hours=scout.interval_hours,
                     active=scout.active, next_run_at=_iso(scout.next_run_at))


@app.post("/scout/pause", response_model=ScoutRead)
def pause_scout(db: Session = Depends(get_db)):
    scout = db.scalar(select(Scout).order_by(Scout.id).limit(1))
    if scout is None:
        raise HTTPException(status_code=404, detail="No Scout is configured")
    scout.active = False
    db.commit()
    db.refresh(scout)
    return ScoutRead(id=scout.id, topic=scout.topic, interval_hours=scout.interval_hours,
                     active=scout.active, next_run_at=_iso(scout.next_run_at))


@app.post("/scout/resume", response_model=ScoutRead)
def resume_scout(db: Session = Depends(get_db)):
    scout = db.scalar(select(Scout).order_by(Scout.id).limit(1))
    if scout is None:
        raise HTTPException(status_code=404, detail="No Scout is configured")
    scout.active = True
    scout.next_run_at = datetime.now(timezone.utc) + timedelta(hours=scout.interval_hours)
    db.commit()
    db.refresh(scout)
    return ScoutRead(id=scout.id, topic=scout.topic, interval_hours=scout.interval_hours,
                     active=scout.active, next_run_at=_iso(scout.next_run_at))


@app.delete("/scout", status_code=204)
def delete_scout(db: Session = Depends(get_db)):
    scout = db.scalar(select(Scout).order_by(Scout.id).limit(1))
    if scout is None:
        return Response(status_code=204)
    active_run = db.scalar(select(ResearchRun.id).where(
        ResearchRun.scout_id == scout.id,
        ResearchRun.status.in_(["queued", "claimed", "running"]),
    ).limit(1))
    if active_run is not None:
        raise HTTPException(status_code=409, detail="Wait for the active research run before deleting the Scout")
    db.delete(scout)
    db.commit()
    return Response(status_code=204)


@app.post("/scout/run", response_model=RunRead, status_code=202)
def request_run(db: Session = Depends(get_db)):
    scout = db.scalar(select(Scout).order_by(Scout.id).limit(1))
    if scout is None:
        raise HTTPException(status_code=404, detail="No Scout is configured")
    if not scout.active:
        raise HTTPException(status_code=409, detail="Scout is paused")
    active_run = db.scalar(
        select(ResearchRun.id).where(
            ResearchRun.scout_id == scout.id,
            ResearchRun.status.in_(["queued", "claimed", "running"]),
        ).limit(1)
    )
    if active_run is not None:
        raise HTTPException(status_code=409, detail="A research run is already queued or in progress")
    run = ResearchRun(
        scout_id=scout.id, trigger="manual", status="queued",
        topic_snapshot=scout.topic, config_version=scout.config_version,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return _run_read(run)


def _run_read(run: ResearchRun) -> RunRead:
    return RunRead(
        id=run.id, scout_id=run.scout_id, status=run.status, trigger=run.trigger,
        started_at=_iso(run.started_at), finished_at=_iso(run.finished_at), error=run.error,
        report=run.report, reasoning_summary=run.reasoning_summary, coverage=run.coverage,
    )


@app.get("/runs", response_model=list[RunRead])
def list_runs(limit: int = 20, db: Session = Depends(get_db)):
    limit = max(1, min(limit, 100))
    runs = db.scalars(select(ResearchRun).order_by(ResearchRun.id.desc()).limit(limit)).all()
    return [_run_read(run) for run in runs]


@app.get("/runs/{run_id}", response_model=RunRead)
def get_run(run_id: int, db: Session = Depends(get_db)):
    run = db.get(ResearchRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Research run not found")
    return _run_read(run)


@app.get("/runs/{run_id}/sources", response_model=list[SourceRead])
def list_sources(run_id: int, db: Session = Depends(get_db)):
    if db.get(ResearchRun, run_id) is None:
        raise HTTPException(status_code=404, detail="Research run not found")
    sources = db.scalars(select(Source).where(Source.run_id == run_id).order_by(Source.id)).all()
    return [SourceRead(id=s.id, title=s.title, url=s.url, published_at=s.published_at,
                       retrieved_at=_iso(s.retrieved_at)) for s in sources]
