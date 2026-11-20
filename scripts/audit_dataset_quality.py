
import hashlib
import json
import random
import re
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
from statistics import mean

import ijson


ROOT = Path(__file__).resolve().parents[1]

INPUT_FILE = ROOT / "datasets/raw/original_dataset.json"
REPORT_FILE = ROOT / "datasets/reports/dataset_quality_report.json"
SAMPLE_FILE = ROOT / "datasets/processed/manual_review_sample.jsonl"

SAMPLE_SIZE_PER_GROUP = 15
RANDOM_SEED = 42

LABEL_NAMES = [
    "misinformation",
    "disturbing",
    "fear_inducing",
]


def normalize_text(text):
    return re.sub(r"\s+", " ", text.strip().lower())


def score_bucket(score):
    if score is None:
        return "missing_or_invalid"
    if score < 0.2:
        return "0.0-0.19"
    if score < 0.4:
        return "0.2-0.39"
    if score < 0.6:
        return "0.4-0.59"
    if score < 0.8:
        return "0.6-0.79"
    return "0.8-1.0"


def json_default(value):
    if isinstance(value, Decimal):
        return float(value)
    raise TypeError(f"Unsupported type: {type(value).__name__}")


class ScoreStats:
    def __init__(self):
        self.count = 0
        self.total = 0.0
        self.minimum = None
        self.maximum = None
        self.buckets = Counter()

    def add(self, value):
        value = float(value)
        self.count += 1
        self.total += value
        self.minimum = value if self.minimum is None else min(self.minimum, value)
        self.maximum = value if self.maximum is None else max(self.maximum, value)
        self.buckets[score_bucket(value)] += 1

    def result(self):
        return {
            "count": self.count,
            "mean": round(self.total / self.count, 4) if self.count else None,
            "min": self.minimum,
            "max": self.maximum,
            "distribution": dict(self.buckets),
        }


def main():
    if not INPUT_FILE.exists():
        raise FileNotFoundError(f"Dataset not found: {INPUT_FILE}")

    REPORT_FILE.parent.mkdir(parents=True, exist_ok=True)
    SAMPLE_FILE.parent.mkdir(parents=True, exist_ok=True)

    random.seed(RANDOM_SEED)

    total = 0
    invalid_records = 0
    missing_fields = Counter()
    invalid_verdicts = Counter()
    invalid_scores = Counter()

    verdict_counts = Counter()
    source_counts = Counter()
    topic_counts = Counter()

    score_stats = defaultdict(ScoreStats)
    label_profiles = defaultdict(Counter)

    ids_seen = set()
    duplicate_ids = 0

    text_hashes_seen = set()
    duplicate_texts = 0

    text_lengths = []
    text_length_groups = Counter()
    short_text_count = 0

    # Reservoir samples for manual review:
    # true/false × low/high disturbing.
    samples = defaultdict(list)
    sample_seen = Counter()

    with INPUT_FILE.open("rb") as source:
        for record in ijson.items(source, "item"):
            total += 1

            if not isinstance(record, dict):
                invalid_records += 1
                continue

            # Required-field checks
            for field in ("id", "text", "verdict", "source", "topic", "labels"):
                if field not in record or record[field] is None or record[field] == "":
                    missing_fields[field] += 1

            # ID duplicate check
            record_id = record.get("id")
            if record_id is not None:
                record_id = str(record_id)
                if record_id in ids_seen:
                    duplicate_ids += 1
                else:
                    ids_seen.add(record_id)

            # Verdict check
            verdict = str(record.get("verdict", "")).strip().lower()

            if verdict not in ("true", "false"):
                invalid_verdicts[verdict or "<missing>"] += 1
                continue

            verdict_counts[verdict] += 1

            # Source and topic distributions
            source_name = str(record.get("source") or "<missing>")
            topic_name = str(record.get("topic") or "<missing>")

            source_counts[source_name] += 1
            topic_counts[topic_name] += 1

            # Text checks
            text = record.get("text")

            if isinstance(text, str):
                cleaned_text = normalize_text(text)
                text_length = len(cleaned_text)

                text_lengths.append(text_length)

                if text_length < 50:
                    short_text_count += 1

                if text_length < 100:
                    text_length_groups["below_100"] += 1
                elif text_length < 500:
                    text_length_groups["100-499"] += 1
                elif text_length < 2000:
                    text_length_groups["500-1999"] += 1
                else:
                    text_length_groups["2000_or_more"] += 1

                if cleaned_text:
                    digest = hashlib.sha256(
                        cleaned_text.encode("utf-8")
                    ).hexdigest()

                    if digest in text_hashes_seen:
                        duplicate_texts += 1
                    else:
                        text_hashes_seen.add(digest)

            # Label checks
            labels = record.get("labels")
            labels = labels if isinstance(labels, dict) else {}

            profile = []

            for label_name in LABEL_NAMES:
                raw_score = labels.get(label_name)

                try:
                    score = float(raw_score)

                    if not 0 <= score <= 1:
                        raise ValueError("Score outside 0-1")

                    score_stats[(verdict, label_name)].add(score)
                    profile.append(round(score, 4))

                except (TypeError, ValueError):
                    invalid_scores[f"{verdict}.{label_name}"] += 1
                    profile.append(None)

            # Track repeated label combinations
            label_profiles[verdict][str(profile)] += 1

            # Manual review sampling
            disturbing = None

            try:
                disturbing = float(labels.get("disturbing"))
                if not 0 <= disturbing <= 1:
                    disturbing = None
            except (TypeError, ValueError):
                pass

            if disturbing is None:
                group = f"{verdict}_unknown_disturbing"
            elif disturbing >= 0.60:
                group = f"{verdict}_high_disturbing"
            else:
                group = f"{verdict}_low_disturbing"

            sample_seen[group] += 1
            current = samples[group]

            sample_item = {
                "id": record.get("id"),
                "verdict": verdict,
                "source": source_name,
                "topic": topic_name,
                "labels": labels,
                "text": text,
                "evidence": record.get("evidence"),
            }

            if len(current) < SAMPLE_SIZE_PER_GROUP:
                current.append(sample_item)
            else:
                position = random.randrange(sample_seen[group])
                if position < SAMPLE_SIZE_PER_GROUP:
                    current[position] = sample_item

    # Build score summaries
    score_report = {}

    for verdict in ("true", "false"):
        score_report[verdict] = {}

        for label_name in LABEL_NAMES:
            score_report[verdict][label_name] = (
                score_stats[(verdict, label_name)].result()
            )

    # Repeated label profiles
    profile_report = {}

    for verdict, profiles in label_profiles.items():
        profile_report[verdict] = {
            "unique_profiles": len(profiles),
            "most_common_profiles": [
                {"profile": profile, "count": count}
                for profile, count in profiles.most_common(10)
            ],
        }

    report = {
        "input_file": str(INPUT_FILE),
        "total_records": total,
        "invalid_non_object_records": invalid_records,
        "verdict_counts": dict(verdict_counts),
        "invalid_verdicts": dict(invalid_verdicts),
        "missing_fields": dict(missing_fields),
        "duplicate_ids_after_first_occurrence": duplicate_ids,
        "duplicate_texts_after_first_occurrence": duplicate_texts,
        "text_quality": {
            "short_texts_below_50_characters": short_text_count,
            "length_groups": dict(text_length_groups),
            "average_length": round(mean(text_lengths), 2) if text_lengths else None,
            "minimum_length": min(text_lengths) if text_lengths else None,
            "maximum_length": max(text_lengths) if text_lengths else None,
        },
        "source_distribution": dict(source_counts.most_common()),
        "topic_distribution": dict(topic_counts.most_common()),
        "invalid_scores": dict(invalid_scores),
        "score_statistics_by_verdict": score_report,
        "label_profile_repetition": profile_report,
        "manual_review_sample_groups": {
            group: {
                "available_records": sample_seen[group],
                "sampled_records": len(items),
            }
            for group, items in samples.items()
        },
    }

    REPORT_FILE.write_text(
        json.dumps(report, indent=4, ensure_ascii=False, default=json_default),
        encoding="utf-8",
    )

    with SAMPLE_FILE.open("w", encoding="utf-8") as output:
        for group, items in samples.items():
            for item in items:
                item["review_group"] = group
                output.write(
                    json.dumps(
                        item,
                        ensure_ascii=False,
                        default=json_default,
                    ) + "\n"
                )

    print("\n========== DATASET QUALITY AUDIT ==========")
    print(f"Total records:             {total}")
    print(f"True records:              {verdict_counts['true']}")
    print(f"False records:             {verdict_counts['false']}")
    print(f"Invalid records:           {invalid_records}")
    print(f"Invalid verdicts:          {sum(invalid_verdicts.values())}")
    print(f"Duplicate IDs:             {duplicate_ids}")
    print(f"Duplicate texts:           {duplicate_texts}")
    print(f"Missing fields:            {sum(missing_fields.values())}")
    print(f"Invalid label scores:      {sum(invalid_scores.values())}")
    print(f"Short texts (<50 chars):   {short_text_count}")
    print("-------------------------------------------")

    for verdict in ("true", "false"):
        print(f"\n{verdict.upper()} LABEL STATISTICS")

        for label_name in LABEL_NAMES:
            stats = score_stats[(verdict, label_name)].result()
            print(
                f"{label_name}: "
                f"count={stats['count']}, "
                f"mean={stats['mean']}, "
                f"min={stats['min']}, "
                f"max={stats['max']}"
            )

    print("\n===========================================")
    print(f"Full report: {REPORT_FILE}")
    print(f"Manual review sample: {SAMPLE_FILE}")


if __name__ == "__main__":
    main()
