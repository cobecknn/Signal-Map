"""Hostname baseline and novelty checks — slice 3 (Zhuotong)."""

from __future__ import annotations


def _normalise_hostname(hostname: str) -> str:
    if not isinstance(hostname, str):
        raise ValueError("hostname must be a string")  # noqa: TRY004 - public validation contract

    normalised = hostname.strip().lower().rstrip(".")
    if not normalised or " " in normalised or "." not in normalised:
        raise ValueError("hostname must be a valid non-empty hostname")
    return normalised


class HostnameBaseline:
    """Known hostnames and their agreed version, grouped by company profile."""

    def __init__(self) -> None:
        self._hostnames: dict[str, set[str]] = {}
        self._versions: dict[str, str] = {}

    def set(self, profile_id: str, hostnames: list[str], version: str) -> None:
        """Set a versioned baseline without deciding future drift behaviour."""
        if not isinstance(version, str) or not version.strip():
            raise ValueError("baseline version must be a non-empty string")
        self._hostnames[profile_id] = {
            _normalise_hostname(hostname) for hostname in hostnames
        }
        self._versions[profile_id] = version.strip()

    def hostnames_for(self, profile_id: str) -> set[str]:
        if profile_id not in self._hostnames:
            raise KeyError(f"baseline not found for profile: {profile_id}")
        return set(self._hostnames[profile_id])

    def version_for(self, profile_id: str) -> str:
        if profile_id not in self._versions:
            raise KeyError(f"baseline not found for profile: {profile_id}")
        return self._versions[profile_id]

    def promote(self, profile_id: str, hostname: str, new_version: str) -> bool:
        """Add a reviewed hostname and move the baseline to a new version."""
        known = self.hostnames_for(profile_id)
        normalised = _normalise_hostname(hostname)
        if normalised in known:
            return False
        if not isinstance(new_version, str) or not new_version.strip():
            raise ValueError("new baseline version must be a non-empty string")
        if new_version.strip() == self.version_for(profile_id):
            raise ValueError("new baseline version must differ from the current version")

        self._hostnames[profile_id].add(normalised)
        self._versions[profile_id] = new_version.strip()
        return True


def check_novelty(
    baseline: HostnameBaseline,
    *,
    profile_id: str,
    obs_id: str,
    hostname: str,
) -> dict:
    """Check a hostname and return a NoveltyResult contract dictionary."""
    known = baseline.hostnames_for(profile_id)
    normalised = _normalise_hostname(hostname)
    similar_known = sorted(
        known_hostname
        for known_hostname in known
        if normalised.endswith(f".{known_hostname}")
        or known_hostname.endswith(f".{normalised}")
    )

    return {
        "obsId": obs_id,
        "isNovel": normalised not in known,
        "baselineVersion": baseline.version_for(profile_id),
        "similarKnown": similar_known,
    }
