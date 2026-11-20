
import json
from pathlib import Path

from decimal import Decimal

def json_serializer(value):
    if isinstance(value, Decimal):
        return float(value)
    raise TypeError(f"Type {type(value).__name__} is not JSON serializable")


ROOT = Path(__file__).resolve().parents[1]

INPUT_FILE = ROOT / "datasets/processed/false_only.jsonl"

LOW_FILE = ROOT / "datasets/processed/false_low_disturbing.jsonl"
HIGH_FILE = ROOT / "datasets/processed/false_high_disturbing.jsonl"
UNCLASSIFIED_FILE = ROOT / "datasets/processed/false_unclassified.jsonl"

REPORT_FILE = ROOT / "datasets/reports/disturbing_split_report.json"

THRESHOLD = 0.60


def main():
    LOW_FILE.parent.mkdir(parents=True, exist_ok=True)
    REPORT_FILE.parent.mkdir(parents=True, exist_ok=True)

    total = 0
    low_count = 0
    high_count = 0
    unclassified_count = 0

    with (
        INPUT_FILE.open("r", encoding="utf-8") as source,
        LOW_FILE.open("w", encoding="utf-8") as low_output,
        HIGH_FILE.open("w", encoding="utf-8") as high_output,
        UNCLASSIFIED_FILE.open("w", encoding="utf-8") as unknown_output,
    ):
        for line in source:
            if not line.strip():
                continue

            record = json.loads(line)
            total += 1

            labels = record.get("labels")
            score = labels.get("disturbing") if isinstance(labels, dict) else None

            try:
                score = float(score)
                if not 0 <= score <= 1:
                    raise ValueError("Score outside 0-1 range")
            except (TypeError, ValueError):
                unknown_output.write(
                    json.dumps(
                        record,
                        ensure_ascii=False,
                        default=json_serializer
                    ) + "\n"
                )
                unclassified_count += 1
                continue

            if score >= THRESHOLD:
                high_output.write(
                    json.dumps(
                        record,
                        ensure_ascii=False,
                        default=json_serializer
                    ) + "\n"
                )
                high_count += 1
            else:
                low_output.write(
                    json.dumps(
                        record,
                        ensure_ascii=False,
                        default=json_serializer
                    ) + "\n"
                )
                low_count += 1

    report = {
        "input_file": str(INPUT_FILE),
        "threshold": THRESHOLD,
        "total_false_records": total,
        "low_disturbing": low_count,
        "high_disturbing": high_count,
        "unclassified": unclassified_count,
    }

    REPORT_FILE.write_text(
        json.dumps(report, indent=4),
        encoding="utf-8",
    )

    print("\n======= DISTURBING CONTENT REPORT =======")
    print(f"Total false records:       {total}")
    print(f"Low disturbing (<0.60):    {low_count}")
    print(f"High disturbing (>=0.60):  {high_count}")
    print(f"Unclassified:              {unclassified_count}")
    print("=========================================")
    print(f"\nLow dataset: {LOW_FILE}")
    print(f"High dataset: {HIGH_FILE}")
    print(f"Unclassified: {UNCLASSIFIED_FILE}")
    print(f"Report: {REPORT_FILE}")


if __name__ == "__main__":
    main()

