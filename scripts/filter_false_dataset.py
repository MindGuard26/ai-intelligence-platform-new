
import json
import sys
from pathlib import Path

import ijson

from decimal import Decimal

def json_serializer(value):
    if isinstance(value, Decimal):
        return float(value)
    raise TypeError(f"Type {type(value).__name__} is not JSON serializable")


ROOT = Path(__file__).resolve().parents[1]

INPUT_FILE = ROOT / "datasets/raw/original_dataset.json"
OUTPUT_FILE = ROOT / "datasets/processed/false_only.jsonl"
REPORT_FILE = ROOT / "datasets/reports/false_filter_report.json"


def main():
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    REPORT_FILE.parent.mkdir(parents=True, exist_ok=True)

    total = 0
    false_count = 0
    true_count = 0
    unknown_verdict_count = 0

    with INPUT_FILE.open("rb") as source, OUTPUT_FILE.open(
        "w", encoding="utf-8"
    ) as output:

        for record in ijson.items(source, "item"):
            total += 1

            if not isinstance(record, dict):
                unknown_verdict_count += 1
                continue

            verdict = str(record.get("verdict", "")).strip().lower()

            if verdict == "false":
                output.write(
                    json.dumps(
                        record,
                        ensure_ascii=False,
                        default=json_serializer
                    ) + "\n"
                )
                false_count += 1

            elif verdict == "true":
                true_count += 1

            else:
                unknown_verdict_count += 1

    report = {
        "input_file": str(INPUT_FILE),
        "output_file": str(OUTPUT_FILE),
        "total_records": total,
        "false_records_retained": false_count,
        "true_records_excluded": true_count,
        "unknown_verdict_records": unknown_verdict_count,
    }

    REPORT_FILE.write_text(
        json.dumps(report, indent=4),
        encoding="utf-8",
    )

    print("\n========== DATASET FILTER REPORT ==========")
    print(f"Total records:             {total}")
    print(f"False records retained:    {false_count}")
    print(f"True records excluded:     {true_count}")
    print(f"Unknown verdict records:   {unknown_verdict_count}")
    print("============================================")
    print(f"\nFiltered dataset: {OUTPUT_FILE}")
    print(f"Report: {REPORT_FILE}")


if __name__ == "__main__":
    main()
