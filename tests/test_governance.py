from conftest import ROOT

REQUIRED_SECTIONS = [
    "Model Details",
    "Intended Use",
    "Factors",
    "Metrics",
    "Training Data",
    "Evaluation Data",
    "Ethical Considerations",
    "Caveats and Recommendations",
]


def test_model_card_has_required_sections():
    text = (ROOT / "docs/model-card.md").read_text(encoding="utf-8")
    for title in REQUIRED_SECTIONS:
        assert f"## {title}" in text


def test_governance_has_eu_ai_act_risk_tier():
    text = (ROOT / "docs/governance.md").read_text(encoding="utf-8")
    assert "EU AI Act" in text
    assert "Rizikos lygis" in text
