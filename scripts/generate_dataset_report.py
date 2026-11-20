
import csv
import json
import argparse
from pathlib import Path
from collections import Counter, defaultdict
from datetime import datetime, timezone
from statistics import mean

import ijson


HIGH_THRESHOLD = 0.60
SHORT_TEXT_LIMIT = 50

SOURCE_FIELD = "source"
TOPIC_FIELD = "topic"
VERDICT_FIELD = "verdict"
TEXT_FIELD = "text"

SCORE_FIELDS = {
    "fear_inducing": "fear_inducing",
    "disturbing": "disturbing",
    "misinformation": "misinformation",
}


def normalize(value):
    if value is None:
        return ""
    return str(value).strip().lower()


def parse_score(value):
    try:
        score = float(value)
        if 0.0 <= score <= 1.0:
            return score
    except (TypeError, ValueError):
        pass
    return None


def percentage(count, total):
    return round((count / total) * 100, 2) if total else 0.0


def write_counter_csv(path, counter, total, name):
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow([name, "count", "percentage"])

        for key, count in counter.most_common():
            writer.writerow([
                key,
                count,
                percentage(count, total),
            ])


def main():
    parser = argparse.ArgumentParser(
        description="Generate a comprehensive dataset report."
    )
    parser.add_argument(
        "--input",
        default="datasets/raw/original_dataset.json",
        help="Path to the original JSON dataset",
    )
    parser.add_argument(
        "--output",
        default="datasets/reports/dataset_report",
        help="Output directory for reports",
    )
    args = parser.parse_args()

    input_path = Path(args.input)
    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)

    if not input_path.exists():
        raise FileNotFoundError(input_path)

    total_records = 0
    verdict_counts = Counter()
    source_counts = Counter()
    topic_counts = Counter()

    source_verdict = defaultdict(Counter)
    topic_verdict = defaultdict(Counter)

    score_stats = {
        name: {
            "high": 0,
            "low": 0,
            "unclassified": 0,
            "sum": 0.0,
            "valid_count": 0,
        }
        for name in SCORE_FIELDS
    }

    score_by_verdict = {
        name: defaultdict(Counter)
        for name in SCORE_FIELDS
    }

    score_profiles = Counter()

    missing_fields = Counter()
    duplicate_ids = 0
    duplicate_texts = 0
    seen_ids = set()
    seen_texts = set()

    invalid_score_counts = Counter()
    text_lengths = []
    short_text_count = 0

    min_text_length = None
    max_text_length = 0

    print(f"Reading dataset: {input_path}")

    with input_path.open("rb") as file:
        for record in ijson.items(file, "item"):
            if not isinstance(record, dict):
                missing_fields["invalid_record"] += 1
                continue

            total_records += 1

            # Verdict statistics
            verdict = normalize(record.get(VERDICT_FIELD))

            if verdict in {"true", "false"}:
                verdict_counts[verdict] += 1
            else:
                verdict = "unknown"
                verdict_counts["unknown"] += 1

            # Source statistics
            source = normalize(record.get(SOURCE_FIELD)) or "unknown"
            source_counts[source] += 1
            source_verdict[source][verdict] += 1

            # Topic statistics
            topic = normalize(record.get(TOPIC_FIELD)) or "unknown"
            topic_counts[topic] += 1
            topic_verdict[topic][verdict] += 1

            # Required field checks
            for field in [
                "id",
                TEXT_FIELD,
                VERDICT_FIELD,
                SOURCE_FIELD,
                TOPIC_FIELD,
                "labels",
            ]:
                value = record.get(field)
                if value is None or value == "":
                    missing_fields[field] += 1

            # Duplicate ID checks
            record_id = record.get("id")
            if record_id is not None:
                record_id = str(record_id)
                if record_id in seen_ids:
                    duplicate_ids += 1
                else:
                    seen_ids.add(record_id)

            # Text length and duplicate text checks
            text = record.get(TEXT_FIELD)
            text = text if isinstance(text, str) else ""

            text_length = len(text)
            text_lengths.append(text_length)

            min_text_length = (
                text_length
                if min_text_length is None
                else min(min_text_length, text_length)
            )
            max_text_length = max(max_text_length, text_length)

            if text_length < SHORT_TEXT_LIMIT:
                short_text_count += 1

            normalized_text = " ".join(text.lower().split())

            if normalized_text:
                if normalized_text in seen_texts:
                    duplicate_texts += 1
                else:
                    seen_texts.add(normalized_text)

            # Label statistics
            labels = record.get("labels")
            labels = labels if isinstance(labels, dict) else {}

            profile = []

            for report_name, field_name in SCORE_FIELDS.items():
                raw_score = labels.get(field_name)
                score = parse_score(raw_score)

                stats = score_stats[report_name]

                if score is None:
                    stats["unclassified"] += 1
                    invalid_score_counts[report_name] += 1
                    profile.append("NA")
                    continue

                stats["valid_count"] += 1
                stats["sum"] += score

                if score >= HIGH_THRESHOLD:
                    stats["high"] += 1
                    category = "high"
                else:
                    stats["low"] += 1
                    category = "low"

                score_by_verdict[report_name][verdict][category] += 1
                profile.append(round(score, 2))

            score_profiles[tuple(profile)] += 1

            if total_records % 10000 == 0:
                print(f"Processed {total_records:,} records...")

    # Build final JSON report
    report = {
        "report_generated_at": datetime.now(timezone.utc).isoformat(),
        "input_file": str(input_path),
        "file_size_mb": round(input_path.stat().st_size / (1024 * 1024), 2),
        "thresholds": {
            "high_score": HIGH_THRESHOLD,
            "short_text_characters": SHORT_TEXT_LIMIT,
        },
        "dataset_overview": {
            "total_records": total_records,
            "total_true": verdict_counts["true"],
            "total_false": verdict_counts["false"],
            "total_unknown_verdict": verdict_counts["unknown"],
            "unique_ids": len(seen_ids),
            "unique_normalized_texts": len(seen_texts),
        },
        "verdict_distribution": {
            key: {
                "count": count,
                "percentage": percentage(count, total_records),
            }
            for key, count in verdict_counts.items()
        },
        "source_distribution": {
            source: {
                "count": count,
                "percentage": percentage(count, total_records),
                "true": source_verdict[source]["true"],
                "false": source_verdict[source]["false"],
                "unknown": source_verdict[source]["unknown"],
            }
            for source, count in source_counts.most_common()
        },
        "topic_distribution": {
            topic: {
                "count": count,
                "percentage": percentage(count, total_records),
                "true": topic_verdict[topic]["true"],
                "false": topic_verdict[topic]["false"],
                "unknown": topic_verdict[topic]["unknown"],
            }
            for topic, count in topic_counts.most_common()
        },
        "score_analysis": {},
        "label_profiles": {
            str(profile): count
            for profile, count in score_profiles.most_common()
        },
        "text_analysis": {
            "minimum_characters": min_text_length or 0,
            "maximum_characters": max_text_length,
            "average_characters": (
                round(mean(text_lengths), 2) if text_lengths else 0
            ),
            "short_text_count": short_text_count,
            "short_text_percentage": percentage(
                short_text_count, total_records
            ),
        },
        "data_quality": {
            "missing_fields": dict(missing_fields),
            "duplicate_ids": duplicate_ids,
            "duplicate_normalized_texts": duplicate_texts,
            "invalid_or_missing_scores": dict(invalid_score_counts),
        },
    }

    for name, stats in score_stats.items():
        valid_count = stats["valid_count"]

        report["score_analysis"][name] = {
            "high_count": stats["high"],
            "high_percentage": percentage(stats["high"], total_records),
            "low_count": stats["low"],
            "low_percentage": percentage(stats["low"], total_records),
            "unclassified_count": stats["unclassified"],
            "unclassified_percentage": percentage(
                stats["unclassified"], total_records
            ),
            "average_score": (
                round(stats["sum"] / valid_count, 4)
                if valid_count else None
            ),
            "valid_score_count": valid_count,
            "by_verdict": {
                verdict: dict(categories)
                for verdict, categories
                in score_by_verdict[name].items()
            },
        }

    # Save JSON report
    json_path = output_dir / "dataset_report.json"
    with json_path.open("w", encoding="utf-8") as file:
        json.dump(report, file, indent=2, ensure_ascii=False)

    # Save source distribution CSV
    write_counter_csv(
        output_dir / "source_distribution.csv",
        source_counts,
        total_records,
        "source",
    )

    # Save topic distribution CSV
    write_counter_csv(
        output_dir / "topic_distribution.csv",
        topic_counts,
        total_records,
        "topic",
    )

    # Save source-wise verdict distribution
    with (output_dir / "source_verdict_distribution.csv").open(
        "w", newline="", encoding="utf-8"
    ) as file:
        writer = csv.writer(file)
        writer.writerow(["source", "true", "false", "unknown", "total"])

        for source, counts in source_verdict.items():
            writer.writerow([
                source,
                counts["true"],
                counts["false"],
                counts["unknown"],
                sum(counts.values()),
            ])

    print("\n========== DATASET REPORT ==========")
    print(f"Total records: {total_records:,}")
    print(f"True records: {verdict_counts['true']:,}")
    print(f"False records: {verdict_counts['false']:,}")
    print(f"Unknown verdict: {verdict_counts['unknown']:,}")

    for name, stats in score_stats.items():
        print(f"\n{name.upper()}")
        print(f"High (>= {HIGH_THRESHOLD}): {stats['high']:,}")
        print(f"Low (< {HIGH_THRESHOLD}): {stats['low']:,}")
        print(f"Unclassified: {stats['unclassified']:,}")

    print("\nSource distribution:")
    for source, count in source_counts.most_common():
        print(
            f"{source}: {count:,} "
            f"({percentage(count, total_records)}%)"
        )

    print("\nText and quality checks:")
    print(f"Duplicate IDs: {duplicate_ids:,}")
    print(f"Duplicate normalized texts: {duplicate_texts:,}")
    print(f"Short texts: {short_text_count:,}")

    print("\nReports saved in:", output_dir)
    print("====================================")


if __name__ == "__main__":
    main()
