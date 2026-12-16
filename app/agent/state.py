from typing import Any, TypedDict


class ScoutState(TypedDict, total=False):
    run_id: int
    scout_id: int
    topic: str
    memory: list[str]
    plan: dict[str, Any]
    search_results: list[dict[str, Any]]
    sources: list[dict[str, Any]]
    content_by_id: dict[int, str]
    analysis: dict[str, Any]
    validated_findings: list[dict[str, Any]]
    stored_findings: list[dict[str, Any]]
    report: dict[str, Any]
    reasoning_summary: str
    coverage: dict[str, Any]
    status: str
    error: str
