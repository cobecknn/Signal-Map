"""Competitor profile CRUD — slice 3 (Zhuotong)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from uuid import uuid4

PROFILE_FIELDS = {
    "profileId",
    "companyName",
    "aliases",
    "rootDomains",
    "githubOrgs",
    "careersEndpoints",
    "createdAt",
}
LIST_FIELDS = {"aliases", "rootDomains", "githubOrgs", "careersEndpoints"}


class ProfileStore:
    """In-memory profile store for the first slice 3 prototype."""

    def __init__(self) -> None:
        self._profiles: dict[str, dict] = {}

    def create(
        self,
        company_name: str,
        *,
        aliases: list[str] | None = None,
        root_domains: list[str] | None = None,
        github_orgs: list[str] | None = None,
        careers_endpoints: list[str] | None = None,
        profile_id: str | None = None,
    ) -> dict:
        """Create and return a CompetitorProfile contract dictionary."""
        if not isinstance(company_name, str) or not company_name.strip():
            raise ValueError("companyName must be a non-empty string")

        resolved_id = profile_id or str(uuid4())
        if resolved_id in self._profiles:
            raise ValueError(f"profileId already exists: {resolved_id}")

        profile = {
            "profileId": resolved_id,
            "companyName": company_name.strip(),
            "aliases": list(aliases or []),
            "rootDomains": list(root_domains or []),
            "githubOrgs": list(github_orgs or []),
            "careersEndpoints": list(careers_endpoints or []),
            "createdAt": datetime.now(timezone.utc).isoformat(),
        }
        self._profiles[resolved_id] = profile
        return profile.copy()

    def get(self, profile_id: str) -> dict:
        """Return one profile by ID."""
        if profile_id not in self._profiles:
            raise KeyError(f"profile not found: {profile_id}")
        return self._profiles[profile_id].copy()

    def list_all(self) -> list[dict]:
        """Return every stored profile."""
        return [profile.copy() for profile in self._profiles.values()]

    def export_json(self) -> str:
        """Export all profiles as JSON."""
        return json.dumps({"profiles": self.list_all()}, indent=2, sort_keys=True)

    def import_json(self, content: str) -> list[dict]:
        """Import profiles from an exported JSON document."""
        try:
            profiles = json.loads(content)["profiles"]
        except (json.JSONDecodeError, KeyError, TypeError) as error:
            raise ValueError("invalid profile JSON") from error
        if not isinstance(profiles, list):
            raise ValueError("profiles must be a list")  # noqa: TRY004 - public validation contract

        imported: dict[str, dict] = {}
        for profile in profiles:
            validated = _validate_profile(profile)
            profile_id = validated["profileId"]
            if profile_id in self._profiles or profile_id in imported:
                raise ValueError(f"profileId already exists: {profile_id}")
            imported[profile_id] = validated

        self._profiles.update(imported)
        return [profile.copy() for profile in imported.values()]

    def find_by_name(self, name: str) -> dict | None:
        """Find a profile by company name or alias, ignoring case."""
        target = name.strip().casefold()
        for profile in self._profiles.values():
            names = [profile["companyName"], *profile["aliases"]]
            if any(value.strip().casefold() == target for value in names):
                return profile.copy()
        return None

    def find_by_domain(self, hostname: str) -> dict | None:
        """Find a profile whose root domain owns the hostname."""
        target = hostname.strip().lower().rstrip(".")
        for profile in self._profiles.values():
            for domain in profile["rootDomains"]:
                root = domain.strip().lower().rstrip(".")
                if target == root or target.endswith(f".{root}"):
                    return profile.copy()
        return None

    def find_by_github_org(self, organisation: str) -> dict | None:
        """Find a profile by a current or previous GitHub organisation name."""
        target = organisation.strip().casefold()
        for profile in self._profiles.values():
            if any(
                value.strip().casefold() == target
                for value in profile["githubOrgs"]
            ):
                return profile.copy()
        return None

    def update(self, profile_id: str, changes: dict) -> dict:
        """Update editable CompetitorProfile fields."""
        current = self.get(profile_id)
        editable = {
            "companyName",
            "aliases",
            "rootDomains",
            "githubOrgs",
            "careersEndpoints",
        }
        unknown = set(changes) - editable
        if unknown:
            raise ValueError(f"fields cannot be updated: {sorted(unknown)}")

        if "companyName" in changes:
            name = changes["companyName"]
            if not isinstance(name, str) or not name.strip():
                raise ValueError("companyName must be a non-empty string")
            changes = {**changes, "companyName": name.strip()}

        updated = {**current, **changes}
        self._profiles[profile_id] = updated
        return updated.copy()

    def delete(self, profile_id: str) -> None:
        """Delete one profile by ID."""
        self.get(profile_id)
        del self._profiles[profile_id]


def _validate_profile(profile: object) -> dict:
    if not isinstance(profile, dict) or set(profile) != PROFILE_FIELDS:
        raise ValueError("profile fields do not match CompetitorProfile")
    if any(
        not isinstance(profile[field], str) or not profile[field].strip()
        for field in ("profileId", "companyName", "createdAt")
    ):
        raise ValueError("profileId, companyName and createdAt are required")
    if any(
        not isinstance(profile[field], list)
        or not all(isinstance(value, str) for value in profile[field])
        for field in LIST_FIELDS
    ):
        raise ValueError("profile list fields must contain strings")
    return {
        **profile,
        **{field: list(profile[field]) for field in LIST_FIELDS},
    }
