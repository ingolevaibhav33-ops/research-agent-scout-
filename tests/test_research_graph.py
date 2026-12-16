from app.config.settings import Settings
from app.models.entities import ResearchRun, Scout
from app.research.engine import _run_graph, execute_run
from app.tools.research import SearchResult


class SearchFixture:
    def search(self, query, limit):
        return [SearchResult(
            title="Agency announcement",
            url="https://example.org/solar",
            content="The agency announced a solar energy expansion in 2026.",
            published_at="2026-11-01",
        )]


class LLMFixture:
    def analyze(self, system_prompt, user_prompt, response_schema):
        return {
            "findings": [{
                "statement": "The agency announced a solar energy expansion in 2026.",
                "classification": "verified_fact",
                "evidence": [{"source_id": 1, "quote": "The agency announced a solar energy expansion in 2026."}],
                "topic_fit": 35,
                "novelty": 15,
                "evidence_quality": 18,
                "freshness": 12,
                "significance": 8,
                "confidence": "high",
                "explanation": "The source directly states the development.",
            }],
            "reasoning_summary": "One source directly supports one new development.",
            "limitations": [],
        }


def test_research_graph_persists_validated_finding_and_report(session_factory):
    settings = Settings(_env_file=None, llm_api_key="configured", tavily_api_key="configured")
    with session_factory() as session:
        scout = Scout(topic="solar energy", interval_hours=24, active=True)
        session.add(scout)
        session.flush()
        run = ResearchRun(scout_id=scout.id, status="running", trigger="manual")
        session.add(run)
        session.commit()
        state = _run_graph(session, settings, scout, run, SearchFixture(), LLMFixture())
        assert state["status"] == "completed"
        assert state["coverage"]["findings_accepted"] == 1
        assert state["report"]["verified_facts"][0]["evidence"][0]["url"] == "https://example.org/solar"
        assert state["report"]["verified_facts"][0]["evidence"][0]["source_id"] == 1


def test_missing_real_provider_credentials_fail_without_fabricating_findings(session_factory):
    settings = Settings(_env_file=None)
    with session_factory() as session:
        scout = Scout(topic="solar energy", interval_hours=24, active=True)
        session.add(scout)
        session.flush()
        run = ResearchRun(scout_id=scout.id, status="queued", trigger="manual")
        session.add(run)
        session.commit()
        result = execute_run(session, run.id, settings)
        assert result.status == "failed"
        assert result.report is None
        assert result.sources == []
        assert result.findings == []
