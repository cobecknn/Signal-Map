import pytest
from noise_filter import FILTER_VERSION, filter_observation


def raw_observation(hostname="api.example.test", wildcard=False, certificates=None):
    if certificates is None:
        certificates = []

    return {
        "obsId": f"ct:{hostname}",
        "source": "ct",
        "payload": {
            "hostname": hostname,
            "wildcard": wildcard,
            "certificates": certificates,
        },
    }


def test_normal_observation_is_kept():
    result = filter_observation(raw_observation())

    assert result["kept"] is True
    assert result["filterReasons"] == []


def test_wildcard_observation_is_discarded():
    result = filter_observation(raw_observation("*.example.test", wildcard=True))

    assert result["kept"] is False


def test_wildcard_result_has_reason():
    result = filter_observation(raw_observation("*.example.test", wildcard=True))

    assert result["filterReasons"] == ["wildcard certificate: *.example.test"]


def test_email_infrastructure_is_discarded():
    result = filter_observation(raw_observation("mail.notion.com"))

    assert result["kept"] is False
    assert result["filterReasons"] == ["email infrastructure: mail.notion.com"]


def test_marketing_infrastructure_is_discarded():
    result = filter_observation(raw_observation("mg.updates.notion.com"))

    assert result["kept"] is False
    assert result["filterReasons"] == [
        "marketing infrastructure: mg.updates.notion.com"
    ]


def test_marketing_vendor_certificate_is_discarded():
    result = filter_observation(
        raw_observation(
            "image.email.shopify.com",
            certificates=[{"commonName": "akamai-san25.exacttarget.com"}],
        )
    )

    assert result["kept"] is False
    assert "marketing vendor certificate: exacttarget.com" in result["filterReasons"]


def test_known_cdn_hostname_is_discarded():
    result = filter_observation(raw_observation("cdn.shopify.com"))

    assert result["kept"] is False
    assert result["filterReasons"] == ["known CDN/vendor hostname: cdn.shopify.com"]


def test_fastly_certificate_is_discarded():
    result = filter_observation(
        raw_observation(
            "cdn.shopify.com",
            certificates=[{"commonName": "shopify.map.fastly.net"}],
        )
    )

    assert result["kept"] is False
    assert "known CDN/vendor certificate: fastly.net" in result["filterReasons"]


def test_cdngc_certificate_is_discarded():
    result = filter_observation(
        raw_observation(
            "cdn.shopify.com",
            certificates=[{"commonName": "ssl.cdngc.net"}],
        )
    )

    assert result["kept"] is False
    assert "known CDN/vendor certificate: cdngc.net" in result["filterReasons"]


def test_third_party_saas_certificate_is_discarded():
    result = filter_observation(
        raw_observation(
            "status.shopify.com",
            certificates=[{"commonName": "statuspage.io"}],
        )
    )

    assert result["kept"] is False
    assert result["filterReasons"] == ["third-party SaaS certificate: statuspage.io"]


def test_similar_non_matching_hostname_is_kept():
    mailbox = filter_observation(raw_observation("mailbox.example.test"))
    status = filter_observation(raw_observation("status.shopify.com"))

    assert mailbox["kept"] is True
    assert mailbox["filterReasons"] == []
    assert status["kept"] is True
    assert status["filterReasons"] == []


def test_multiple_rules_can_return_multiple_reasons():
    result = filter_observation(raw_observation("*.mail.notion.com", wildcard=True))

    assert result["kept"] is False
    assert result["filterReasons"] == [
        "wildcard certificate: *.mail.notion.com",
        "email infrastructure: *.mail.notion.com",
    ]


def test_output_matches_filtered_signal_contract():
    result = filter_observation(raw_observation())

    assert set(result) == {"obsId", "kept", "filterReasons", "filterVersion"}


def test_filter_version_is_present():
    result = filter_observation(raw_observation())

    assert result["filterVersion"] == FILTER_VERSION
    assert result["filterVersion"] == "v2"


def test_missing_obs_id_raises_value_error():
    with pytest.raises(ValueError):
        filter_observation({"payload": {"hostname": "api.example.test"}})


def test_missing_or_malformed_payload_is_kept():
    missing_payload = filter_observation({"obsId": "ct:missing-payload.example.test"})
    bad_payload = filter_observation(
        {"obsId": "ct:bad-payload.example.test", "payload": "not a dict"}
    )

    assert missing_payload["kept"] is True
    assert bad_payload["kept"] is True
