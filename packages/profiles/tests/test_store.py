import pytest
from profiles import ProfileStore

PROFILE_FIELDS = {
    "profileId",
    "companyName",
    "aliases",
    "rootDomains",
    "githubOrgs",
    "careersEndpoints",
    "createdAt",
}


def test_create_returns_every_competitor_profile_contract_field():
    store = ProfileStore()
    profile = store.create(
        "Example Company",
        profile_id="profile-1",
        aliases=["Example"],
        root_domains=["example.com"],
    )

    assert set(profile) == PROFILE_FIELDS
    assert profile["profileId"] == "profile-1"
    assert profile["companyName"] == "Example Company"
    assert profile["createdAt"]


def test_profile_crud_flow():
    store = ProfileStore()
    store.create("Example Company", profile_id="profile-1")

    updated = store.update("profile-1", {"githubOrgs": ["example-org"]})
    assert updated["githubOrgs"] == ["example-org"]
    assert store.list_all() == [updated]

    store.delete("profile-1")
    with pytest.raises(KeyError):
        store.get("profile-1")


def test_export_and_import_round_trip_preserves_profiles():
    source = ProfileStore()
    expected = source.create(
        "General Motors",
        profile_id="gm",
        aliases=["GM"],
        root_domains=["gm.com", "onstar.com"],
        github_orgs=["gm"],
    )

    destination = ProfileStore()
    imported = destination.import_json(source.export_json())

    assert imported == [expected]
    assert destination.get("gm") == expected


def test_imports_multiple_profiles():
    source = ProfileStore()
    source.create("General Motors", profile_id="gm")
    source.create("Ford", profile_id="ford")

    destination = ProfileStore()
    destination.import_json(source.export_json())

    assert [profile["profileId"] for profile in destination.list_all()] == [
        "gm",
        "ford",
    ]


def test_import_rejects_invalid_profile_json():
    store = ProfileStore()

    with pytest.raises(ValueError):
        store.import_json('{"profiles": [{"profileId": "missing-fields"}]}')

    with pytest.raises(ValueError):
        store.import_json("not json")


def test_import_rejects_duplicate_profile_id_without_partial_import():
    store = ProfileStore()
    store.create("Existing", profile_id="existing")
    source = ProfileStore()
    source.create("New", profile_id="new")
    source.create("Duplicate", profile_id="existing")

    with pytest.raises(ValueError, match="profileId already exists"):
        store.import_json(source.export_json())

    assert [profile["profileId"] for profile in store.list_all()] == ["existing"]


def test_rejects_empty_company_name_and_duplicate_profile_id():
    store = ProfileStore()
    with pytest.raises(ValueError):
        store.create("   ")

    store.create("Example Company", profile_id="profile-1")
    with pytest.raises(ValueError):
        store.create("Another Company", profile_id="profile-1")


def test_created_at_cannot_be_changed():
    store = ProfileStore()
    store.create("Example Company", profile_id="profile-1")

    with pytest.raises(ValueError):
        store.update("profile-1", {"createdAt": "changed"})


def test_finds_profile_by_company_name_or_alias():
    store = ProfileStore()
    store.create(
        "General Motors",
        profile_id="gm",
        aliases=["GM", "Chevrolet"],
    )

    assert store.find_by_name("general motors")["profileId"] == "gm"
    assert store.find_by_name(" CHEVROLET ")["profileId"] == "gm"
    assert store.find_by_name("Ford") is None


def test_finds_profile_by_multiple_root_domains_and_subdomain():
    store = ProfileStore()
    store.create(
        "General Motors",
        profile_id="gm",
        root_domains=["gm.com", "onstar.com"],
    )

    assert store.find_by_domain("gm.com")["profileId"] == "gm"
    assert store.find_by_domain("developer.onstar.com.")["profileId"] == "gm"
    assert store.find_by_domain("notonstar.com") is None


def test_finds_profile_by_current_or_previous_github_org():
    store = ProfileStore()
    store.create(
        "Example Company",
        profile_id="example",
        github_orgs=["old-example-org", "example-org"],
    )

    assert store.find_by_github_org("OLD-EXAMPLE-ORG")["profileId"] == "example"
    assert store.find_by_github_org("example-org")["profileId"] == "example"
    assert store.find_by_github_org("unknown-org") is None
