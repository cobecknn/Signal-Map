from datetime import datetime, timezone

from packages.collectors.ct import compile_raw_observations

AS_OF = datetime(2026, 9, 18, tzinfo=timezone.utc)


def record(timestamp: str, hostname: str) -> dict[str, str]:
    return {
        "entry_timestamp": timestamp,
        "name_value": hostname,
        "id": timestamp,
    }


def test_ct_backfill_defaults_to_three_years() -> None:
    observations = compile_raw_observations(
        [
            record("2023-09-17T23:59:59Z", "old.example.com"),
            record("2023-09-19T00:00:00Z", "boundary.example.com"),
            record("2026-01-01T00:00:00Z", "recent.example.com"),
        ],
        as_of=AS_OF,
    )

    assert [item["payload"]["hostname"] for item in observations] == [
        "boundary.example.com",
        "recent.example.com",
    ]


def test_ct_backfill_supports_custom_and_unbounded_windows() -> None:
    data = [
        record("2024-01-01T00:00:00Z", "older.example.com"),
        record("2026-01-01T00:00:00Z", "recent.example.com"),
    ]

    recent = compile_raw_observations(data, history_days=365, as_of=AS_OF)
    all_history = compile_raw_observations(data, history_days=None, as_of=AS_OF)

    assert [item["payload"]["hostname"] for item in recent] == ["recent.example.com"]
    assert [item["payload"]["hostname"] for item in all_history] == [
        "older.example.com",
        "recent.example.com",
    ]