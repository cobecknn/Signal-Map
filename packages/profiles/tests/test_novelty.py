import pytest
from profiles import HostnameBaseline, check_novelty

NOVELTY_RESULT_FIELDS = {
    "obsId",
    "isNovel",
    "baselineVersion",
    "similarKnown",
}


def test_returns_every_novelty_result_contract_field():
    baseline = HostnameBaseline()
    baseline.set("profile-1", ["example.com"], "baseline-v1")

    result = check_novelty(
        baseline,
        profile_id="profile-1",
        obs_id="obs-1",
        hostname="new.example.com",
    )

    assert set(result) == NOVELTY_RESULT_FIELDS
    assert result["obsId"] == "obs-1"
    assert result["baselineVersion"] == "baseline-v1"


def test_detects_known_and_novel_hostnames_for_one_company():
    baseline = HostnameBaseline()
    baseline.set("profile-1", ["www.example.com"], "baseline-v1")

    known = check_novelty(
        baseline,
        profile_id="profile-1",
        obs_id="obs-1",
        hostname="WWW.EXAMPLE.COM.",
    )
    novel = check_novelty(
        baseline,
        profile_id="profile-1",
        obs_id="obs-2",
        hostname="careers.example.com",
    )

    assert known["isNovel"] is False
    assert novel["isNovel"] is True


def test_baselines_are_company_specific():
    baseline = HostnameBaseline()
    baseline.set("profile-1", ["shop.example.com"], "profile-1-v1")
    baseline.set("profile-2", ["www.example.com"], "profile-2-v1")

    result = check_novelty(
        baseline,
        profile_id="profile-2",
        obs_id="obs-1",
        hostname="shop.example.com",
    )

    assert result["isNovel"] is True
    assert result["baselineVersion"] == "profile-2-v1"


def test_rejects_check_when_profile_has_no_baseline():
    baseline = HostnameBaseline()

    with pytest.raises(KeyError):
        check_novelty(
            baseline,
            profile_id="missing",
            obs_id="obs-1",
            hostname="www.example.com",
        )


def test_reviewed_hostname_moves_from_novel_to_known():
    baseline = HostnameBaseline()
    baseline.set("profile-1", ["example.com"], "baseline-v1")

    before = check_novelty(
        baseline,
        profile_id="profile-1",
        obs_id="obs-1",
        hostname="new.example.com",
    )
    baseline.promote("profile-1", "new.example.com", "baseline-v2")
    after = check_novelty(
        baseline,
        profile_id="profile-1",
        obs_id="obs-2",
        hostname="new.example.com",
    )

    assert before["isNovel"] is True
    assert after["isNovel"] is False
    assert after["baselineVersion"] == "baseline-v2"


def test_promoting_known_hostname_does_not_change_version():
    baseline = HostnameBaseline()
    baseline.set("profile-1", ["example.com"], "baseline-v1")

    changed = baseline.promote("profile-1", "EXAMPLE.COM.", "baseline-v2")

    assert changed is False
    assert baseline.version_for("profile-1") == "baseline-v1"
