import pytest
from relevance import SCORER_VERSION, score

SCORED_SIGNAL_FIELDS = {
    "obsId",
    "topic",
    "relevanceScore",
    "confidence",
    "reasoning",
    "scorerVersion",
    "ruleHits",
}


def test_returns_every_scored_signal_contract_field():
    result = score({"obsId": "obs-1", "source": "ct"}, "payments")
    assert set(result) == SCORED_SIGNAL_FIELDS


def test_is_deterministic():
    signal = {"obsId": "obs-1"}
    assert score(signal, "payments") == score(signal, "payments")


def test_score_and_confidence_are_in_range():
    result = score({"obsId": "obs-1"}, "payments")
    assert 0.0 <= result["relevanceScore"] <= 1.0
    assert 0.0 <= result["confidence"] <= 1.0


def test_stamps_scorer_version_and_explanation():
    result = score({"obsId": "obs-1"}, "payments")
    assert result["scorerVersion"] == SCORER_VERSION
    assert result["reasoning"]
    assert isinstance(result["ruleHits"], list)


def test_rejects_signal_without_obs_id():
    with pytest.raises(ValueError):
        score({"source": "ct"}, "payments")


def test_rejects_empty_topic():
    with pytest.raises(ValueError):
        score({"obsId": "obs-1"}, "   ")
