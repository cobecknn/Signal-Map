from pathlib import Path

from packages.collectors.signalmap_collectors.policy import CollectionPolicy

ROOT = Path(__file__).parents[3]


def test_collection_policy_keeps_the_cache_free_and_bounded() -> None:
    policy = CollectionPolicy.load(ROOT / "config" / "collection-policy.json")

    assert policy.allow_paid_sources is False
    assert policy.max_total_bytes == 1_000_000_000
    assert policy.default_batch_size <= 1000
    assert policy.companies_only is True


def test_collection_policy_removes_private_fields() -> None:
    policy = CollectionPolicy.load(ROOT / "config" / "collection-policy.json")

    cleaned = policy.remove_blocked_fields(
        {"company_name": "Example Pty Ltd", "personal_email": "private@example.test"}
    )

    assert cleaned == {"company_name": "Example Pty Ltd"}
