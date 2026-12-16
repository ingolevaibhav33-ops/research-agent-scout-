import hashlib
import re
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import Finding, ResearchRun, Scout, Source
from app.tools.research import SearchResult


def fingerprint(text: str) -> str:
    normalized = re.sub(r"\W+", " ", text.casefold()).strip()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def normalize_text(text: str) -> str:
    return " ".join(re.sub(r"\W+", " ", text.casefold()).split())


def store_sources(session: Session, run_id: int, results: list[SearchResult]) -> tuple[list[Source], dict[int, str]]:
    stored: list[Source] = []
    content_by_id: dict[int, str] = {}
    seen_urls: set[str] = set()
    for item in results:
        url = item.url.strip()
        if url in seen_urls:
            continue
        seen_urls.add(url)
        source = session.scalar(select(Source).where(Source.run_id == run_id, Source.url == url))
        if source is None:
            source = Source(
                run_id=run_id,
                title=item.title,
                url=url,
                snippet=item.content[:3000],
                published_at=item.published_at,
                retrieved_at=datetime.now(timezone.utc),
            )
            session.add(source)
            session.flush()
        stored.append(source)
        content_by_id[source.id] = item.content
    return stored, content_by_id


def seen_before(session: Session, scout_id: int, candidate_text: str) -> bool:
    key = fingerprint(candidate_text)
    stmt = select(Finding.id).join(ResearchRun).where(
        ResearchRun.scout_id == scout_id,
        Finding.fingerprint == key,
    )
    return session.scalar(stmt) is not None


def store_finding(session: Session, run_id: int, scout_id: int, data: dict) -> Finding | None:
    key = fingerprint(data["statement"])
    current = session.scalar(
        select(Finding).where(Finding.run_id == run_id, Finding.fingerprint == key)
    )
    if current is not None:
        return current
    if seen_before(session, scout_id, data["statement"]):
        return None
    finding = Finding(
        run_id=run_id,
        fingerprint=key,
        statement=data["statement"],
        classification=data["classification"],
        relevance=data["relevance"],
        confidence=data["confidence"],
        evidence=data["evidence"],
    )
    session.add(finding)
    session.flush()
    return finding


def load_memory(session: Session, scout_id: int, limit: int = 30) -> list[str]:
    stmt = (
        select(Finding.statement)
        .join(ResearchRun)
        .where(ResearchRun.scout_id == scout_id)
        .order_by(Finding.id.desc())
        .limit(limit)
    )
    return list(session.scalars(stmt))
