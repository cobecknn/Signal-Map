import pytest
from noise_filter.evaluation import evaluate_records, parse_expected_kept


def labelled_record(hostname, expected_kept, wildcard=False):
    return {
        "obsId": f"ct:{hostname}",
        "source": "ct",
        "expectedKept": expected_kept,
        "payload": {
            "hostname": hostname,
            "wildcard": wildcard,
            "certificates": [],
        },
    }


def test_keep_label_is_parsed():
    assert parse_expected_kept("KEEP") is True
    assert parse_expected_kept("keep") is True


def test_discard_label_is_parsed():
    assert parse_expected_kept("DISCARD") is False
    assert parse_expected_kept("discard") is False


def test_boolean_labels_are_parsed():
    assert parse_expected_kept(True) is True
    assert parse_expected_kept(False) is False


def test_invalid_label_raises_value_error():
    bad_labels = ["", None, "UNKNOWN", "MAYBE"]

    for label in bad_labels:
        with pytest.raises(ValueError, match="expectedKept must be KEEP or DISCARD"):
            parse_expected_kept(label)


def test_missing_expected_kept_raises_value_error():
    record = labelled_record("academy.example.com", "KEEP")
    del record["expectedKept"]

    with pytest.raises(ValueError, match="expectedKept must be KEEP or DISCARD"):
        evaluate_records([record])


def test_true_positive_is_counted():
    result = evaluate_records([labelled_record("academy.example.com", "KEEP")])

    assert result["tp"] == 1
    assert result["fp"] == 0
    assert result["tn"] == 0
    assert result["fn"] == 0


def test_false_positive_is_counted():
    result = evaluate_records([labelled_record("academy.example.com", "DISCARD")])

    assert result["tp"] == 0
    assert result["fp"] == 1
    assert result["tn"] == 0
    assert result["fn"] == 0


def test_true_negative_is_counted():
    result = evaluate_records([labelled_record("mail.example.com", "DISCARD")])

    assert result["tp"] == 0
    assert result["fp"] == 0
    assert result["tn"] == 1
    assert result["fn"] == 0


def test_false_negative_is_counted():
    result = evaluate_records([labelled_record("mail.example.com", "KEEP")])

    assert result["tp"] == 0
    assert result["fp"] == 0
    assert result["tn"] == 0
    assert result["fn"] == 1


def test_precision_is_calculated():
    result = evaluate_records(
        [
            labelled_record("academy.example.com", "KEEP"),
            labelled_record("blog.example.com", "DISCARD"),
        ]
    )

    assert result["precision"] == 0.5


def test_recall_is_calculated():
    result = evaluate_records(
        [
            labelled_record("academy.example.com", "KEEP"),
            labelled_record("mail.example.com", "KEEP"),
        ]
    )

    assert result["recall"] == 0.5


def test_accuracy_is_calculated():
    result = evaluate_records(
        [
            labelled_record("academy.example.com", "KEEP"),
            labelled_record("blog.example.com", "DISCARD"),
            labelled_record("mail.example.com", "DISCARD"),
            labelled_record("email.example.com", "KEEP"),
        ]
    )

    assert result["accuracy"] == 0.5


def test_zero_denominator_returns_zero():
    result = evaluate_records([labelled_record("mail.example.com", "DISCARD")])

    assert result["precision"] == 0.0
    assert result["recall"] == 0.0


def test_false_positive_details_are_returned():
    result = evaluate_records([labelled_record("academy.example.com", "DISCARD")])

    assert result["falsePositives"] == [
        {
            "obsId": "ct:academy.example.com",
            "hostname": "academy.example.com",
            "expectedKept": False,
            "predictedKept": True,
            "filterReasons": [],
        }
    ]


def test_false_negative_details_are_returned():
    result = evaluate_records([labelled_record("mail.example.com", "KEEP")])

    assert result["falseNegatives"] == [
        {
            "obsId": "ct:mail.example.com",
            "hostname": "mail.example.com",
            "expectedKept": True,
            "predictedKept": False,
            "filterReasons": ["email infrastructure: mail.example.com"],
        }
    ]
