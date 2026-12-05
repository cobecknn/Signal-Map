"""Simple topic scoring owned by Andrew.

The current stub returns a fixed score so the report work can use the shared
format. Clear keyword and pattern rules will replace it later.
"""

SCORER_VERSION = "0.1.0-stub"


def score(signal: dict, topic: str) -> dict:
    """Score ``signal`` against ``topic`` and return a ScoredSignal dict."""
    if "obsId" not in signal:
        raise ValueError("signal is missing required field 'obsId'")
    if not isinstance(topic, str) or not topic.strip():
        raise ValueError("topic must be a non-empty string")

    return {
        "obsId": signal["obsId"],
        "topic": topic,
        "relevanceScore": 0.5,
        "confidence": 0.0,
        "reasoning": "stub scorer: fixed mid-band score, no rules evaluated yet",
        "scorerVersion": SCORER_VERSION,
        "ruleHits": [],
    }
