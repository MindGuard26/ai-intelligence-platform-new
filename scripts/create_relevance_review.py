import json
import csv
from pathlib import Path

source = Path("datasets/reports/rag_evaluation/baseline_run.json")
output = Path("datasets/reports/rag_evaluation/relevance_review.csv")

data = json.loads(source.read_text(encoding="utf-8"))

with output.open("w", newline="", encoding="utf-8-sig") as f:
    writer = csv.DictWriter(f, fieldnames=[
        "query_id",
        "topic",
        "query",
        "rank",
        "record_id",
        "similarity_score",
        "record_topic",
        "source",
        "text",
        "relevance"
    ])
    writer.writeheader()

    count = 0
    for run in data["runs"]:
        for rank, record in enumerate(run.get("results", [])[:10], 1):
            writer.writerow({
                "query_id": run["id"],
                "topic": run["topic"],
                "query": run["query"],
                "rank": rank,
                "record_id": record.get("record_id", ""),
                "similarity_score": record.get("similarity_score", ""),
                "record_topic": record.get("topic", ""),
                "source": record.get("source", ""),
                "text": record.get("text", ""),
                "relevance": ""
            })
            count += 1

print("Review rows created:", count)
print("Output:", output)
