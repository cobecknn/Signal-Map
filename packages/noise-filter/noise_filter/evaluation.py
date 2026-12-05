from .filter import filter_observation


def parse_expected_kept(value):
    if value is True:
        return True

    if value is False:
        return False

    if isinstance(value, str):
        label = value.strip().upper()
        if label == "KEEP":
            return True
        if label == "DISCARD":
            return False

    raise ValueError("expectedKept must be KEEP or DISCARD")


def evaluate_records(records):
    total = 0
    tp = 0
    fp = 0
    tn = 0
    fn = 0
    false_positives = []
    false_negatives = []

    for record in records:
        if "expectedKept" not in record:
            raise ValueError("expectedKept must be KEEP or DISCARD")

        expected_kept = parse_expected_kept(record["expectedKept"])
        filtered_signal = filter_observation(record)
        predicted_kept = filtered_signal["kept"]
        total = total + 1

        if expected_kept is True and predicted_kept is True:
            tp = tp + 1
        elif expected_kept is False and predicted_kept is True:
            fp = fp + 1
            false_positives.append(
                _mistake_details(record, expected_kept, predicted_kept, filtered_signal)
            )
        elif expected_kept is False and predicted_kept is False:
            tn = tn + 1
        else:
            fn = fn + 1
            false_negatives.append(
                _mistake_details(record, expected_kept, predicted_kept, filtered_signal)
            )

    return {
        "total": total,
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "precision": _safe_divide(tp, tp + fp),
        "recall": _safe_divide(tp, tp + fn),
        "accuracy": _safe_divide(tp + tn, total),
        "falsePositives": false_positives,
        "falseNegatives": false_negatives,
    }


def _mistake_details(record, expected_kept, predicted_kept, filtered_signal):
    payload = record.get("payload", {})
    hostname = ""
    if isinstance(payload, dict):
        hostname = payload.get("hostname", "")

    return {
        "obsId": record.get("obsId"),
        "hostname": hostname,
        "expectedKept": expected_kept,
        "predictedKept": predicted_kept,
        "filterReasons": filtered_signal["filterReasons"],
    }


def _safe_divide(top, bottom):
    if bottom == 0:
        return 0.0
    return top / bottom
