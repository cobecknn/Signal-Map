"""Adapt public CT events to the shared hostname noise-filter contract."""

from importlib import import_module

# The repository's slice directory contains a hyphen. Import it without changing
# sys.path so API requests and command-line collection use the same rules.
_filter = import_module("packages.noise-filter.noise_filter")


def event_noise_decision(event):
    if event.get("sourceId") != "global_certificate_transparency":
        return {"kept": True, "filterReasons": [], "filterVersion": "not-applicable"}
    fields = event.get("evidence", {}).get("capturedFields", {})
    names = fields.get("DNS names", fields.get("dns_names", []))
    if not isinstance(names, list):
        names = []
    if not names:
        names = [fields.get("hostname") or fields.get("domain") or ""]
    decisions = [
        _filter.filter_observation({
            "obsId": event["eventId"],
            "payload": {
                "hostname": name,
                "wildcard": isinstance(name, str) and name.strip().startswith("*."),
                "certificates": fields.get("certificates", []),
            },
        })
        for name in names
    ]
    # A certificate may cover both routine and useful hostnames. Retain it if
    # any hostname survives; an issuer name is not a certificate common name.
    kept = any(decision["kept"] for decision in decisions)
    return {
        "kept": kept,
        "filterReasons": [] if kept else list(dict.fromkeys(
            reason for decision in decisions for reason in decision["filterReasons"]
        )),
        "filterVersion": _filter.FILTER_VERSION,
    }
