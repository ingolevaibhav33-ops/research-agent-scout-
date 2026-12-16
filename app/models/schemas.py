from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SearchQuery(StrictModel):
    query: str = Field(min_length=3, max_length=300)
    intent: str = Field(max_length=80)


class ResearchPlan(StrictModel):
    objective: str = Field(min_length=1, max_length=500)
    queries: list[SearchQuery] = Field(min_length=1, max_length=12)
    plan_summary: str = Field(min_length=1, max_length=500)


class EvidenceCitation(StrictModel):
    source_id: int
    quote: str = Field(min_length=8, max_length=600)


class FindingDraft(StrictModel):
    statement: str = Field(min_length=12, max_length=1200)
    classification: Literal["verified_fact", "interpretation", "uncertain"]
    evidence: list[EvidenceCitation] = Field(min_length=1, max_length=6)
    topic_fit: int = Field(ge=0, le=35)
    novelty: int = Field(ge=0, le=20)
    evidence_quality: int = Field(ge=0, le=20)
    freshness: int = Field(ge=0, le=15)
    significance: int = Field(ge=0, le=10)
    confidence: Literal["high", "medium", "low"]
    explanation: str = Field(min_length=1, max_length=500)

    @property
    def relevance(self) -> int:
        return self.topic_fit + self.novelty + self.evidence_quality + self.freshness + self.significance


class AnalysisOutput(StrictModel):
    findings: list[FindingDraft] = Field(max_length=40)
    reasoning_summary: str = Field(min_length=1, max_length=1200)
    limitations: list[str] = Field(default_factory=list, max_length=20)


class ReportCitation(StrictModel):
    source_id: int
    title: str
    url: str
    quote: str
    published_at: str | None = None
    retrieved_at: str


class FindingReport(StrictModel):
    statement: str
    classification: Literal["verified_fact", "interpretation", "uncertain"]
    evidence: list[ReportCitation]
    relevance: int = Field(ge=0, le=100)
    confidence: Literal["high", "medium", "low"]
    explanation: str


class ReportStatement(StrictModel):
    statement: str
    classification: Literal["verified_fact", "interpretation", "uncertain"]
    evidence: list[ReportCitation] = Field(default_factory=list)


class Report(StrictModel):
    title: str
    topic: str
    status: Literal["completed", "partial"]
    executive_summary: list[ReportStatement]
    verified_facts: list[FindingReport]
    interpretations: list[FindingReport]
    uncertain_information: list[FindingReport]
    limitations: list[str]
    source_count: int = Field(ge=0)
    generated_at: str

    @classmethod
    def validate_report(cls, value: dict):
        report = cls.model_validate(value)
        for statement in report.executive_summary + report.verified_facts:
            if statement.classification == "verified_fact" and not statement.evidence:
                raise ValueError("Verified factual report statements require evidence")
        return report


class ScoutCreate(StrictModel):
    topic: str = Field(min_length=3, max_length=250)
    interval_hours: int = Field(default=24, ge=1, le=720)


class ScoutRead(StrictModel):
    id: int
    topic: str
    interval_hours: int
    active: bool
    next_run_at: str | None


class RunRead(StrictModel):
    id: int
    scout_id: int
    status: str
    trigger: str
    started_at: str | None
    finished_at: str | None
    error: str | None
    report: dict | None
    reasoning_summary: str | None
    coverage: dict | None


class SourceRead(StrictModel):
    id: int
    title: str
    url: HttpUrl | str
    published_at: str | None
    retrieved_at: str

