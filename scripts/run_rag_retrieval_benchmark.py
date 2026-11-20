import json
import os
import time
import urllib.request
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

API_URL = "http://localhost:8000/api/v1/retrieval/search"
TOKEN = os.environ.get("RAG_TOKEN")

if not TOKEN:
    raise SystemExit("RAG_TOKEN is missing. Export it before running this script.")

QUERIES = [
    {"id": "H01", "topic": "health", "query": "health misinformation and misleading medical claims"},
    {"id": "H02", "topic": "health", "query": "false claims about vaccines and their safety"},
    {"id": "H03", "topic": "health", "query": "misleading information about diseases and treatments"},
    {"id": "H04", "topic": "health", "query": "false medical advice and unproven health remedies"},
    {"id": "H05", "topic": "health", "query": "misinformation about nutrition and healthy diets"},

    {"id": "P01", "topic": "politics", "query": "political misinformation and false election claims"},
    {"id": "P02", "topic": "politics", "query": "false claims about election results and voting"},
    {"id": "P03", "topic": "politics", "query": "political propaganda and misleading government statements"},
    {"id": "P04", "topic": "politics", "query": "misinformation about political leaders and public policies"},
    {"id": "P05", "topic": "politics", "query": "false news about international political conflicts"},

    {"id": "T01", "topic": "technology", "query": "technology misinformation and misleading artificial intelligence claims"},
    {"id": "T02", "topic": "technology", "query": "false information about cybersecurity and data breaches"},
    {"id": "T03", "topic": "technology", "query": "misleading claims about social media and technology companies"},
    {"id": "T04", "topic": "technology", "query": "false claims about new scientific and technological inventions"},
    {"id": "T05", "topic": "technology", "query": "misinformation about artificial intelligence capabilities and risks"},

    {"id": "G01", "topic": "general", "query": "viral misinformation and fake news circulating online"},
    {"id": "G02", "topic": "general", "query": "misleading news reports and fabricated stories"},
    {"id": "G03", "topic": "general", "query": "fact checking false claims and online misinformation"},
    {"id": "G04", "topic": "general", "query": "misinformation spread through social media platforms"},

    {"id": "E01", "topic": "environment", "query": "environmental misinformation and false climate change claims"},
]

def search(item):
    payload = json.dumps({
        "query": item["query"],
        "top_k": 20,
        "score_threshold": None
    }).encode()

    request = urllib.request.Request(
        API_URL,
        data=payload,
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Content-Type": "application/json"
        },
        method="POST"
    )

    start = time.perf_counter()
    with urllib.request.urlopen(request, timeout=120) as response:
        data = json.loads(response.read().decode())
        elapsed = time.perf_counter() - start

    return {
        **item,
        "latency_seconds": round(elapsed, 6),
        "total": data.get("total", 0),
        "results": data.get("results", [])
    }

runs = []
for index, item in enumerate(QUERIES, 1):
    try:
        result = search(item)
        runs.append(result)
        print(
            f"[{index:02}/{len(QUERIES)}] {item['id']} "
            f"| results={result['total']} "
            f"| latency={result['latency_seconds']:.3f}s"
        )
    except Exception as exc:
        print(f"[{index:02}/{len(QUERIES)}] {item['id']} FAILED: {exc}")
        runs.append({
            **item,
            "error": str(exc),
            "results": [],
            "total": 0
        })

output = {
    "benchmark_id": "rag_eval_v1",
    "run_type": "baseline",
    "created_at": datetime.now(timezone.utc).isoformat(),
    "api_url": API_URL,
    "top_k": 20,
    "score_threshold": None,
    "query_count": len(QUERIES),
    "successful_queries": sum("error" not in r for r in runs),
    "runs": runs
}

path = Path("datasets/reports/rag_evaluation/baseline_run.json")
path.write_text(json.dumps(output, indent=2, ensure_ascii=False), encoding="utf-8")

print("\n======================================")
print("BASELINE RETRIEVAL RUN COMPLETED")
print("Successful queries:", output["successful_queries"], "/", len(QUERIES))
print("Saved to:", path)
print("======================================")
