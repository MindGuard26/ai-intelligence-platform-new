import json, os, time
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parents[1]
QUERY_FILE = ROOT / "rag_queries_250_round2.json"
API_URL = os.getenv("RAG_API_URL", "http://localhost:8000/api/v1/retrieval/search")
TOKEN = os.getenv("RAG_TOKEN")
TOP_K = 20

if not TOKEN:
    raise SystemExit("RAG_TOKEN is missing. Set it in PowerShell first.")
payload = json.loads(QUERY_FILE.read_text(encoding="utf-8"))
queries = payload["queries"]
if len(queries) != 250:
    raise SystemExit(f"Expected 250 queries; found {len(queries)}.")

runs = []
for i, item in enumerate(queries, 1):
    body = json.dumps({"query": item["query"], "top_k": TOP_K, "score_threshold": None}).encode()
    req = Request(API_URL, data=body, headers={
        "Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"
    }, method="POST")
    started = time.perf_counter()
    try:
        with urlopen(req, timeout=120) as response:
            result = json.loads(response.read().decode("utf-8"))
        elapsed = time.perf_counter() - started
        rows = result.get("results", [])
        runs.append({**item, "latency_seconds": round(elapsed, 6), "http_status": 200,
                     "total": result.get("total", len(rows)), "results": rows})
        print(f"[{i:03}/250] {item['id']} | {len(rows)} results | {elapsed:.3f}s")
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        runs.append({**item, "error": f"HTTP {exc.code}: {detail}", "http_status": exc.code,
                     "latency_seconds": round(time.perf_counter()-started, 6), "total": 0, "results": []})
        print(f"[{i:03}/250] {item['id']} FAILED: HTTP {exc.code}")
    except (URLError, TimeoutError, OSError, ValueError) as exc:
        runs.append({**item, "error": str(exc), "http_status": None,
                     "latency_seconds": round(time.perf_counter()-started, 6), "total": 0, "results": []})
        print(f"[{i:03}/250] {item['id']} FAILED: {exc}")

out = {
    "benchmark_id": payload["benchmark_id"], "run_type": "expanded_round2",
    "created_at": datetime.now(timezone.utc).isoformat(), "api_url": API_URL,
    "top_k": TOP_K, "score_threshold": None, "query_count": len(queries),
    "successful_queries": sum("error" not in r for r in runs),
    "failed_queries": sum("error" in r for r in runs), "runs": runs
}
out_dir = ROOT / "datasets" / "reports" / "rag_evaluation"
out_dir.mkdir(parents=True, exist_ok=True)
stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
out_path = out_dir / f"expanded_250_round2_run_{stamp}.json"
out_path.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"\nSuccessful: {out['successful_queries']}/250")
print(f"Failed: {out['failed_queries']}/250")
print(f"Saved: {out_path}")
