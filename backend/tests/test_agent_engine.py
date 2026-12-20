from app.agent_engine import run_agent_pipeline, test_gemini_connection as gemini_connection_status


def test_pipeline_fallback_keeps_human_approval(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    result = run_agent_pipeline(
        "I need 15 laptops for the development department with a budget of INR 750000.",
        lambda data: ("REVIEW", "Budget above threshold requires finance approval."),
    )
    assert result["provider"] == "deterministic_fallback"
    assert result["extraction"]["quantity"] == 15
    assert result["extraction"]["budget"] == 750000
    assert result["policy"]["status"] == "REVIEW"
    assert result["requires_human_approval"] is True
    assert result["execution_mode"] == "simulation_only"
    assert result["agents"][-1]["status"] == "waiting_for_human"


def test_pipeline_does_not_claim_vendor_research_without_connector(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    result = run_agent_pipeline(
        "I need 15 laptops for IT with a budget of INR 750000.",
        lambda data: ("REVIEW", "Human review required."),
    )
    assert result["vendor_research"]["status"] == "not_connected"
    assert "not invent" in result["vendor_research"]["message"]


def test_gemini_health_reports_unconfigured_without_leaking_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    result = gemini_connection_status()
    assert result["configured"] is False
    assert result["connected"] is False
    assert "GEMINI_API_KEY" in result["message"]
    assert "key" not in result
