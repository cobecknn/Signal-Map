"""Regression suite harness for the relevance scorer (§9.7).

Every case runs through score() and must return a contract-valid ScoredSignal.
Band assertions apply only to cases marked enforced — flip them on as the real
scoring rules land, so rule changes are measured against a fixed corpus.
"""
import json
from pathlib import Path

import pytest
from relevance.scorer import score

CASES_FILE = Path(__file__).parent / "regression_cases.json"
CASES = json.loads(CASES_FILE.read_text())["cases"]

CONTRACT_FIELDS = {"obsId", "topic", "relevanceScore", "confidence",
                   "reasoning", "scorerVersion", "ruleHits"}


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_case_is_well_formed(case):
    lo, hi = case["expected_band"]
    assert 0.0 <= lo <= hi <= 1.0
    assert case["topic"].strip()
    assert "obsId" in case["signal"]


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_scorer_returns_contract_output(case):
    result = score(case["signal"], case["topic"])
    assert CONTRACT_FIELDS <= result.keys()
    assert result["obsId"] == case["signal"]["obsId"]
    assert 0.0 <= result["relevanceScore"] <= 1.0


@pytest.mark.parametrize(
    "case",
    [c for c in CASES if c.get("enforced")] or [None],
    ids=lambda c: c["id"] if c else "none-enforced-yet",
)
def test_enforced_bands(case):
    if case is None:
        pytest.skip("no enforced cases yet — flip 'enforced' as real rules land")
    lo, hi = case["expected_band"]
    got = score(case["signal"], case["topic"])["relevanceScore"]
    assert lo <= got <= hi, f"{case['id']}: score {got} outside band [{lo}, {hi}]"
