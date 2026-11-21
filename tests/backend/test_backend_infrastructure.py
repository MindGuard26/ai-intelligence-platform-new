import subprocess
import urllib.request
import urllib.error
import json

BASE_URLS = {
    "RAG API": "http://localhost:8000/health",
    "Platform API": "http://localhost:8001/health",
    "Agent 1 Service": "http://localhost:8100/health",
    "Qdrant API": "http://localhost:6333/collections",
}

EXPECTED_SERVICES = [
    "valkey",
    "qdrant",
    "rag-api",
    "rag-worker",
    "agent1",
    "platform-api",
    "platform-worker",
    "outbox-dispatcher",
    "scheduler",
]

passed = 0
failed = 0


def report(name, success, detail=""):
    global passed, failed

    if success:
        passed += 1
        print(f"PASS: {name}")
    else:
        failed += 1
        print(f"FAIL: {name} {detail}")


def check_http(name, url):
    try:
        request = urllib.request.Request(url)
        with urllib.request.urlopen(request, timeout=10) as response:
            report(name, 200 <= response.status < 300)
    except Exception as exc:
        report(name, False, str(exc))


print("\n========== BACKEND INFRASTRUCTURE TEST ==========\n")

# 1. API and service availability
print("1. SERVICE HEALTH CHECKS")

for name, url in BASE_URLS.items():
    check_http(name, url)

# 2. Valkey connectivity
print("\n2. VALKEY CONNECTIVITY")

try:
    result = subprocess.run(
        ["docker", "compose", "exec", "-T", "valkey",
         "valkey-cli", "ping"],
        capture_output=True,
        text=True,
        timeout=15,
    )
    report(
        "Valkey connection",
        result.returncode == 0 and "PONG" in result.stdout,
        result.stderr.strip(),
    )
except Exception as exc:
    report("Valkey connection", False, str(exc))

# 3. Docker container status
print("\n3. DOCKER CONTAINER STATUS")

try:
    result = subprocess.run(
        ["docker", "compose", "ps", "--services", "--status", "running"],
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
    )

    running = set(result.stdout.split())

    for service in EXPECTED_SERVICES:
        report(
            f"{service} container running",
            service in running,
        )

except Exception as exc:
    report("Docker service inspection", False, str(exc))

# 4. Qdrant collection response
print("\n4. VECTOR DATABASE CHECK")

try:
    with urllib.request.urlopen(
        BASE_URLS["Qdrant API"], timeout=10
    ) as response:
        data = json.loads(response.read().decode())

    collections = data.get("result", {}).get("collections", [])
    report("Qdrant collection response", True)
    print(f"    Collections found: {len(collections)}")

except Exception as exc:
    report("Qdrant collection response", False, str(exc))

# 5. Final summary
print("\n========== TEST SUMMARY ==========")
print(f"Total checks: {passed + failed}")
print(f"Passed:       {passed}")
print(f"Failed:       {failed}")

if failed == 0:
    print("\nRESULT: ALL INFRASTRUCTURE CHECKS PASSED")
else:
    print("\nRESULT: SOME INFRASTRUCTURE CHECKS FAILED")

print("==================================")
