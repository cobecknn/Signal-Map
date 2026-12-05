"""RDAP domain registration observation normalizer."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any
from urllib.parse import quote

from .http import JsonHttpClient
from .models import RawObservation, normalize_timestamp, observation_id


class RdapCollector:
    def __init__(self, http: JsonHttpClient | None = None) -> None:
        self.http = http or JsonHttpClient()

    def fetch_domain(self, domain: str) -> Mapping[str, Any]:
        result = self.http.get_json(f"https://rdap.org/domain/{quote(domain, safe='')}")
        if not isinstance(result, Mapping):
            raise TypeError("RDAP response must be an object")
        return result


def parse_rdap_domain(
    *, profile_id: str, response: Mapping[str, Any], first_seen: str | None = None
) -> RawObservation:
    domain = str(response.get("ldhName") or "").lower()
    if not domain:
        raise ValueError("RDAP response is missing ldhName")
    registration = _event_date(response, "registration")
    if registration is None:
        raise ValueError("RDAP response has no registration event")
    observed_at = normalize_timestamp(registration)
    handle = str(response.get("handle") or domain)
    return RawObservation(
        obs_id=observation_id("rdap", profile_id, f"domain:{handle}:registration"),
        profile_id=profile_id,
        source="rdap",
        observed_at=observed_at,
        first_seen=normalize_timestamp(first_seen) if first_seen else observed_at,
        payload={
            "eventType": "domain_registered",
            "domain": domain,
            "statuses": sorted(str(status) for status in response.get("status") or []),
            "registrar": _registrar_name(response),
            "attribution": "unverified",
        },
        source_url=f"https://rdap.org/domain/{domain}",
        raw_record_ref=f"rdap:domain:{handle}:{observed_at}",
    )


def _event_date(response: Mapping[str, Any], action: str) -> str | None:
    for event in response.get("events") or []:
        if event.get("eventAction") == action and event.get("eventDate"):
            return str(event["eventDate"])
    return None


def _registrar_name(response: Mapping[str, Any]) -> str | None:
    for entity in response.get("entities") or []:
        if "registrar" not in (entity.get("roles") or []):
            continue
        vcard = entity.get("vcardArray") or []
        if len(vcard) != 2:
            continue
        for entry in vcard[1]:
            if entry and entry[0] == "fn" and len(entry) > 3:
                return str(entry[3])
    return None
