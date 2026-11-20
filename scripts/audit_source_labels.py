
import csv
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path

import ijson

ROOT = Path(__file__).resolve().parents[1]

INPUT_FILE = ROOT / "datasets/raw/original_dataset.json"
OUTPUT_FILE = ROOT / "datasets/reports/source_label_audit.csv"


def main():
    counts = Counter()

    with INPUT_FILE.open("rb") as source:
        for record in ijson.items(source, "item"):
            if not isinstance(record, dict):
                continue

            verdict = str(record.get("verdict", "")).strip().lower()
            source_name = str(record.get("source") or "<missing>")
            topic = str(record.get("topic") or "<missing>")

            labels = record.get("labels")
            labels = labels if isinstance(labels, dict) else {}

            def get_score(name):
                try:
                    value = float(labels.get(name))
                    if 0 <= value <= 1:
                        return value
                except (TypeError, ValueError):
                    pass
                return None

            misinformation = get_score("misinformation")
            disturbing = get_score("disturbing")
            fear = get_score("fear_inducing")

            profile = (
                misinformation,
                disturbing,
                fear,
            )

            counts[
                (source_name, verdict, topic, profile)
            ] += 1

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    with OUTPUT_FILE.open(
        "w", newline="", encoding="utf-8-sig"
    ) as output:
        writer = csv.writer(output)

        writer.writerow([
            "source",
            "verdict",
            "topic",
            "misinformation",
            "disturbing",
            "fear_inducing",
            "record_count",
        ])

        for (source, verdict, topic, profile), count in sorted(
            counts.items(),
            key=lambda item: (item[0][0], item[0][1], -item[1]),
        ):
            writer.writerow([
                source,
                verdict,
                topic,
                *profile,
                count,
            ])

    print("\n========== SOURCE LABEL AUDIT ==========")
    print(f"Unique source/verdict/topic/profile groups: {len(counts)}")
    print(f"Report: {OUTPUT_FILE}")

    print("\nMost common label profiles by source:")

    source_profiles = Counter()

    for (source, verdict, topic, profile), count in counts.items():
        source_profiles[(source, verdict, profile)] += count

    for (source, verdict, profile), count in sorted(
        source_profiles.items(),
        key=lambda item: (item[0][0], item[0][1], -item[1]),
    ):
        print(
            f"{source} | {verdict} | "
            f"profile={profile} | records={count}"
        )


if __name__ == "__main__":
    main()

