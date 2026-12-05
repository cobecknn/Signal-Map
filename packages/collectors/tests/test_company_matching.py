from pathlib import Path

import pytest

from packages.collectors.signalmap_collectors.company_graph import (
    load_automotive_graph,
    matches_company,
    resolve_name,
)

GRAPH = load_automotive_graph(Path(__file__).parents[3] / "config/automotive-universe.json")


@pytest.mark.parametrize(
    ("applicant", "company_id"),
    [
        ("Ford Motor Company", "ford"),
        ("General Motors Research Corporation", "general-motors"),
        ("Lincoln Motor Company", "ford"),
        ("Chevrolet Motor Division", "general-motors"),
        ("MIT Lincoln Laboratory", None),
        ("Stanford University", None),
        ("Ashford Mfg", None),
        ("Lincoln Electric Holdings", None),
    ],
)
def test_brands_only_match_when_the_name_is_that_company(applicant: str, company_id: str | None) -> None:
    company = resolve_name(applicant, GRAPH)

    assert (company.company_id if company else None) == company_id


def stored(source_id: str, observed_name: str, company_id: str = "ford") -> dict:
    return {"sourceId": source_id, "entities": [{"entity_ref": f"us-manufacturer:{company_id}", "observed_name": observed_name}]}


def test_records_saved_by_older_collectors_are_rechecked() -> None:
    assert matches_company(stored("us_nhtsa_vpic", "FORD"), GRAPH)
    assert matches_company(stored("us_nhtsa_vpic", "LINCOLN"), GRAPH)
    assert not matches_company(stored("us_nhtsa_vpic", "STANFORD CUSTOMS"), GRAPH)
    assert not matches_company(stored("us_nhtsa_vpic", "EAGLE FORD TANKS"), GRAPH)
    assert not matches_company(stored("us_fcc_experimental", "MIT Lincoln Laboratory"), GRAPH)
    assert matches_company(stored("us_fcc_experimental", "Ford Motor Company"), GRAPH)
    # Domain and name-searched sources are left as they are.
    assert matches_company(stored("global_certificate_transparency", "ford.com"), GRAPH)


def test_a_company_added_by_name_is_found_in_the_sec_list() -> None:
    from packages.collectors.signalmap_collectors.automotive_live import find_sec_cik
    from packages.collectors.signalmap_collectors.company_graph import CompanyEntity

    listing = {
        "0": {"cik_str": 1094517, "ticker": "TM", "title": "TOYOTA MOTOR CORP/"},
        "1": {"cik_str": 37996, "ticker": "F", "title": "FORD MOTOR CO"},
        "2": {"cik_str": 1, "ticker": "TMX", "title": "Toyota Motor Credit Corp"},
    }

    def company(name: str) -> CompanyEntity:
        return CompanyEntity(name.lower().replace(" ", "-"), name, (name,), (name,), (), ())

    assert find_sec_cik(company("Toyota Motor Corporation"), listing) == "1094517"
    assert find_sec_cik(company("Ford Motor Company"), listing) == "37996"
    assert find_sec_cik(company("Northwind Robotics"), listing) is None
