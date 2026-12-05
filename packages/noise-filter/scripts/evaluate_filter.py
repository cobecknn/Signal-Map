import json
import sys
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE_ROOT))

from noise_filter.evaluation import evaluate_records
from noise_filter.filter import FILTER_VERSION


def main():
    if len(sys.argv) != 2:
        print("Usage: python evaluate_filter.py labelled_records.json", file=sys.stderr)
        return 1

    json_path = Path(sys.argv[1])
    try:
        records = load_records(json_path)
        results = evaluate_records(records)
    except ValueError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    print_results(results, json_path)
    return 0


def load_records(json_path):
    try:
        data = json.loads(json_path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise ValueError(f"file not found: {json_path}") from error
    except json.JSONDecodeError as error:
        raise ValueError(f"invalid JSON: {json_path}") from error

    if isinstance(data, list):
        return data

    if isinstance(data, dict) and isinstance(data.get("records"), list):
        return data["records"]

    raise ValueError("input JSON must be a list or an object with a records list")


def print_results(results, json_path):
    print("Noise Filter Evaluation")
    print("-----------------------")
    print(f"Filter version: {FILTER_VERSION}")
    print(f"Corpus: {json_path.name}")
    print(f"Records: {results['total']}")
    print(f"TP: {results['tp']}")
    print(f"FP: {results['fp']}")
    print(f"TN: {results['tn']}")
    print(f"FN: {results['fn']}")
    print()
    print(f"Precision: {results['precision']:.6f}")
    print(f"Recall: {results['recall']:.6f}")
    print(f"Accuracy: {results['accuracy']:.6f}")
    print()
    print_mistakes("False Positives", results["falsePositives"])
    print()
    print_mistakes("False Negatives", results["falseNegatives"])


def print_mistakes(title, mistakes):
    print(title)
    print("-" * len(title))

    if not mistakes:
        print("None")
        return

    for mistake in mistakes:
        print(f"obsId: {mistake['obsId']}")
        print(f"hostname: {mistake['hostname']}")
        print(f"expectedKept: {mistake['expectedKept']}")
        print(f"predictedKept: {mistake['predictedKept']}")
        print(f"filterReasons: {mistake['filterReasons']}")
        print()


if __name__ == "__main__":
    raise SystemExit(main())
