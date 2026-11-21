import csv, json, sys
from pathlib import Path

if len(sys.argv) != 2:
    raise SystemExit("Usage: python scripts/create_rag_250_relevance_review.py <benchmark_run.json>")
source = Path(sys.argv[1])
if not source.is_file():
    raise SystemExit(f"Run file not found: {source}")
data = json.loads(source.read_text(encoding="utf-8"))
out = source.with_name(source.stem + "_relevance_review.csv")
fields = ["query_id","topic","fear_profile","query_type","query","rank",
          "record_id","similarity_score","record_topic","source","text","relevance"]
count = 0
with out.open("w", newline="", encoding="utf-8-sig") as f:
    writer = csv.DictWriter(f, fieldnames=fields)
    writer.writeheader()
    for run in data.get("runs", []):
        for rank, record in enumerate(run.get("results", [])[:10], 1):
            writer.writerow({
                "query_id": run.get("id",""), "topic": run.get("topic",""),
                "fear_profile": run.get("fear_profile",""), "query_type": run.get("query_type",""),
                "query": run.get("query",""), "rank": rank,
                "record_id": record.get("record_id",""),
                "similarity_score": record.get("similarity_score",""),
                "record_topic": record.get("topic",""), "source": record.get("source",""),
                "text": record.get("text",""), "relevance": ""
            })
            count += 1
print(f"Review rows created: {count}")
print("Maximum expected: 2500 (if every query returns at least 10 results)")
print(f"Output: {out}")
