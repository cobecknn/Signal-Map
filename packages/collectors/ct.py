import json
import time
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests

DEFAULT_CACHE_DIR = Path(__file__).resolve().parents[2] / ".cache" / "crt"
DEFAULT_MAX_ATTEMPTS = 30
IMMEDIATE_ATTEMPTS = 10
INITIAL_BACKOFF_SECONDS = 1.0
MAX_BACKOFF_SECONDS = 60.0
DEFAULT_HISTORY_DAYS = 365 * 3

def fetch_crt_data(
    domain: str,
    *,
    history_days: int | None = DEFAULT_HISTORY_DAYS,
    cache_dir: str | Path = DEFAULT_CACHE_DIR,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
    immediate_attempts: int = IMMEDIATE_ATTEMPTS,
    initial_backoff: float = INITIAL_BACKOFF_SECONDS,
    max_backoff: float = MAX_BACKOFF_SECONDS,
    timeout: float = 30.0,
) -> list[dict[str, Any]]:
    """
    Fetches certificate transparency data for a given domain using the crt.sh API.

    Args:
        domain (str): The domain to query.

    Returns:
        list: A list of certificate transparency entries for the domain.
    """
    if not domain or not domain.strip():
        raise ValueError("domain must not be empty")
    if max_attempts < 1 or immediate_attempts < 0:
        raise ValueError("max_attempts must be positive and immediate_attempts non-negative")
    if history_days is not None and history_days < 0:
        raise ValueError("history_days must be non-negative or None")
    if initial_backoff < 0 or max_backoff < 0 or timeout <= 0:
        raise ValueError("backoff values must be non-negative and timeout positive")

    normalized_domain = domain.strip().lower().rstrip(".")
    cache_path = Path(cache_dir) / f"{normalized_domain}.json"
    if cache_path.exists():
        print(f"Loading cached CT data from {cache_path}")
        with cache_path.open() as cache_file:
            cached_data = json.load(cache_file)
        if not isinstance(cached_data, list):
            raise ValueError(f"cached CT data must be a list: {cache_path}")
        return cached_data

    url = f"https://crt.sh/?q=%20.{normalized_domain}&output=json"
    last_error: Exception | None = None
    for attempt in range(max_attempts):
        print(f"Fetching CT data from {url} — attempt {attempt + 1} of {max_attempts}")
        try:
            response = requests.get(url, timeout=timeout)
        except requests.exceptions.RequestException as exc:
            # crt.sh can be slow/unstable, so treat timeouts and connection
            # errors as transient failures just like a 502 response.
            last_error = exc
            response = None
        else:
            last_error = None
            if response.status_code == 200:
                data = response.json()
                if not isinstance(data, list):
                    raise ValueError("crt.sh response must be a JSON list")
                cache_path.parent.mkdir(parents=True, exist_ok=True)
                with cache_path.open("w") as cache_file:
                    json.dump(data, cache_file)
                return data

            if response.status_code != 502:
                response.raise_for_status()

        if attempt == max_attempts - 1:
            break

        failed_attempts = attempt + 1
        # crt.sh can return a transient 502 repeatedly, so keep the first
        # ten attempts instant before slowing down and reducing API pressure.
        if failed_attempts >= immediate_attempts:
            delay = min(
                initial_backoff * 2 ** (failed_attempts - immediate_attempts),
                max_backoff,
            )
            time.sleep(delay)

    if last_error is not None:
        raise requests.HTTPError(
            f"crt.sh requests failed after {max_attempts} attempts"
        ) from last_error
    raise requests.HTTPError(
        f"crt.sh returned HTTP 502 after {max_attempts} attempts", response=response
    )


def compile_raw_observations(
    crt_data: Sequence[Mapping[str, Any]],
    *,
    profile_id: str = "",
    domain: str | None = None,
    observed_at: str | None = None,
    raw_record_ref: str | None = None,
    history_days: int | None = DEFAULT_HISTORY_DAYS,
    as_of: datetime | None = None,
) -> list[dict[str, Any]]:
    """Convert crt.sh certificate records into hostname observations.

    A hostname is emitted once, even when it appears in multiple certificates.
    The complete set of matching certificate metadata is retained in the
    payload so the observation remains useful for filtering and citation.
    """
    if not isinstance(crt_data, Sequence) or isinstance(crt_data, (str, bytes)):
        raise TypeError("crt_data must be a sequence of certificate records")
    if history_days is not None and history_days < 0:
        raise ValueError("history_days must be non-negative or None")
    if as_of is not None and as_of.tzinfo is None:
        raise ValueError("as_of must be timezone-aware")

    cutoff = None
    if history_days is not None:
        reference_time = as_of or datetime.now(timezone.utc)
        cutoff = reference_time - timedelta(days=history_days)

    observed_at = observed_at or datetime.now(timezone.utc).isoformat().replace(
        "+00:00", "Z"
    )
    source_url = f"https://crt.sh/?q=%20.{domain}&output=json" if domain else ""
    hostname_data: dict[str, dict[str, Any]] = {}
    
    print("Compiling raw observations from crt.sh data for domain:", domain)

    for record in crt_data:
        if not isinstance(record, Mapping):
            raise TypeError("each CT record must be a mapping")

        timestamp = record.get("entry_timestamp")
        if not isinstance(timestamp, str) or not timestamp:
            raise ValueError("each CT record must have an entry_timestamp")
        entry_time = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        if entry_time.tzinfo is None:
            entry_time = entry_time.replace(tzinfo=timezone.utc)
        if cutoff is not None and entry_time < cutoff:
            continue

        names = record.get("name_value", "")
        if not isinstance(names, str):
            raise TypeError("CT record name_value must be a string")

        certificate = {
            "id": record.get("id"),
            "commonName": record.get("common_name"),
            "entryTimestamp": timestamp,
            "notBefore": record.get("not_before"),
            "notAfter": record.get("not_after"),
            "issuer": record.get("issuer_name"),
            "serialNumber": record.get("serial_number"),
        }
        for raw_hostname in names.splitlines():
            hostname = raw_hostname.strip().lower().rstrip(".")
            if not hostname:
                continue

            current = hostname_data.setdefault(
                hostname,
                {"firstSeen": timestamp, "certificates": []},
            )
            current["firstSeen"] = min(current["firstSeen"], timestamp)
            current["certificates"].append(certificate)

    observations = []
    for hostname, data in sorted(hostname_data.items()):
        record_ref = (
            f"{raw_record_ref}#{hostname}" if raw_record_ref else ""
        )
        observations.append(
            {
                "obsId": f"ct:{hostname}",
                "profileId": profile_id,
                "source": "ct",
                "observedAt": observed_at,
                "firstSeen": data["firstSeen"],
                "payload": {
                    "hostname": hostname,
                    "wildcard": hostname.startswith("*."),
                    "certificates": data["certificates"],
                },
                "sourceUrl": source_url,
                "rawRecordRef": record_ref,
            }
        )

    print("Compiled", len(observations), "raw observations for domain:", domain)
    return observations


def collect_ct_observations(
    domain: str,
    *,
    history_days: int | None = DEFAULT_HISTORY_DAYS,
    **fetch_options: Any,
) -> list[dict[str, Any]]:
    """Fetch and compile CT observations for the requested history window."""
    crt_data = fetch_crt_data(
        domain,
        history_days=history_days,
        **fetch_options,
    )
    return compile_raw_observations(
        crt_data,
        domain=domain,
        history_days=history_days,
    )


if __name__ == "__main__":
    domain = "notion.com"
    raw_observations = collect_ct_observations(domain, history_days=DEFAULT_HISTORY_DAYS)
    # save raw observations to a file
    with open(".cache/raw_observations.json", "w") as f:
        import json
        json.dump(raw_observations, f, indent=4)
    # print(raw_observations)
