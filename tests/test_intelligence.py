from app.config.settings import Settings
from app.memory.repository import fingerprint, normalize_text
from app.models.schemas import FindingDraft, ResearchPlan
from app.research.engine import _make_plan, _quote_is_supported, _similarity


def test_plan_is_bounded_and_structured():
    plan = _make_plan("battery recycling", 2)
    assert isinstance(plan, ResearchPlan)
    assert len(plan.queries) == 2
    assert all(query.query for query in plan.queries)


def test_exact_quote_support_is_required():
    assert _quote_is_supported("The company opened a new plant", "Today the company opened a new plant.")
    assert not _quote_is_supported("The company doubled its revenue", "The company announced a plant.")


def test_duplicate_helpers_normalize_content():
    assert fingerprint("New policy: 2026!") == fingerprint("new policy 2026")
    assert normalize_text("A new-policy") == "a new policy"
    assert _similarity("battery recycling policy", "battery recycling policy update") > 0.7


def test_finding_schema_requires_attributed_evidence():
    base = {
        "statement": "A supported material finding with enough words.",
        "classification": "verified_fact",
        "evidence": [{"source_id": 1, "quote": "A sufficiently long source quotation."}],
        "topic_fit": 35, "novelty": 15, "evidence_quality": 20,
        "freshness": 10, "significance": 8, "confidence": "high",
        "explanation": "Directly supported by source material.",
    }
    assert FindingDraft.model_validate(base).relevance == 88
    base["unexpected"] = "not accepted"
    try:
        FindingDraft.model_validate(base)
    except Exception:
        pass
    else:
        raise AssertionError("Extra model fields must be rejected")


def test_settings_defaults_do_not_contain_secrets():
    settings = Settings(_env_file=None)
    assert settings.llm_api_key.get_secret_value() == ""
    assert settings.tavily_api_key.get_secret_value() == ""
