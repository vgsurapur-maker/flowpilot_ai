import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.main import parse_request, evaluate_policy


def test_parse_procurement_request():
    data = parse_request("I need 15 laptops for the development department with a budget of INR 750000.")
    assert data["quantity"] == 15
    assert data["budget"] == 750000
    assert "Development" in data["department"]


def test_high_budget_requires_review():
    status, reason = evaluate_policy({"budget": 750000, "quantity": 15})
    assert status == "REVIEW"
    assert "human finance approval" in reason


def test_standard_request():
    status, _ = evaluate_policy({"budget": 120000, "quantity": 4})
    assert status == "STANDARD"
