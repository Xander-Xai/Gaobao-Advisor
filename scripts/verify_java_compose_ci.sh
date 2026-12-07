#!/usr/bin/env bash
# Integration smoke for the standard Java/MySQL/Redis topology on CI runners.
set -euo pipefail

if ! docker compose version >/dev/null 2>&1; then
  echo "Docker Compose v2 is required" >&2
  exit 2
fi

GAOBAO_ADMIN_PASSWORD="ci-java-$(python3 -c 'import secrets;print(secrets.token_hex(8))')" python scripts/setup_full_env.py --force >/dev/null
# Test-only limits allow measuring backend capacity rather than rate limiter 429.
# The Compose overlay defaults remain 20/s and 40 burst for local demo.
export PUBLIC_API_RATE_PER_SECOND=3000
export PUBLIC_API_RATE_BURST=3000
export CATALOG_RATE_PER_SECOND=3000
export CATALOG_RATE_BURST=3000

compose=(docker compose --project-name gaobao-java-smoke --env-file .env.full
  -f docker-compose.yml -f docker-compose.full.yml -f docker-compose.java.yml
  --profile full --profile java)

cleanup() {
  local rc=$?
  if ((rc != 0)); then
    "${compose[@]}" ps || true
    "${compose[@]}" logs --tail=120 catalog-db-init java-catalog java-gateway api mysql redis nginx || true
  fi
  "${compose[@]}" down -v --remove-orphans >/dev/null 2>&1 || true
  exit "$rc"
}
trap cleanup EXIT

"${compose[@]}" config --quiet
python3 scripts/compose_standard.py config --format json >/tmp/gaobao-java-compose.json
python3 - <<'PY'
import json
with open("/tmp/gaobao-java-compose.json", encoding="utf-8") as f:
    cfg = json.load(f)
for name in ("api", "frontend"):
    assert not cfg["services"][name].get("ports"), f"{name} bypasses gateway on host"
assert cfg["services"]["nginx"].get("ports"), "Nginx has no public port"
assert {"mysql", "redis", "worker", "java-gateway", "java-catalog", "catalog-db-init"} <= set(cfg["services"])
api_env = cfg["services"]["api"]["environment"]
assert api_env["GAOBAO_CHAT_COMPACTION_ENABLED"] == "true"
assert api_env["GAOBAO_CHAT_SNAPSHOT_ENABLED"] == "true"
assert api_env["DATABASE_URL"].startswith("mysql+pymysql://")
assert api_env["REDIS_URL"].startswith("redis://")
print("Java overlay host port isolation: PASS")
PY
"${compose[@]}" up --build --detach

# Public paths must pass through Nginx -> Java gateway.
ready=0
for i in $(seq 1 90); do
  if curl --silent --fail --max-time 4 http://127.0.0.1/api/v1/health >/dev/null &&
     curl --silent --fail --max-time 4 'http://127.0.0.1/api/v1/catalog/schools?limit=2' >/tmp/gaobao-java-schools.json; then
    ready=1
    break
  fi
  sleep 3
done
if ((ready != 1)); then
  echo "Gateway/Catalog readiness timed out" >&2
  exit 1
fi

python3 - <<'PY'
import json
import urllib.error
import urllib.parse
import urllib.request

with open("/tmp/gaobao-java-schools.json", encoding="utf-8") as fp:
    result = json.load(fp)
assert isinstance(result["items"], list) and result["items"], result
assert result["count"] == len(result["items"]), result
assert result["total"] >= result["count"], result
assert any(row.get("is_synthetic") is True for row in result["items"]), result

base = "http://127.0.0.1"
with urllib.request.urlopen(base + "/api/v1/data/overview", timeout=10) as response:
    overview = json.load(response)
assert overview["data_profile"] == "SYNTHETIC_DEMO", overview

try:
    urllib.request.urlopen(base + "/api/v1/catalog/schools?limit=201", timeout=10)
except urllib.error.HTTPError as exc:
    assert exc.code == 400, exc.code
else:
    raise AssertionError("expected 400 for invalid limit")

try:
    urllib.request.urlopen(base + "/api/v1/catalog/schools/99999999", timeout=10)
except urllib.error.HTTPError as exc:
    assert exc.code == 404, exc.code
else:
    raise AssertionError("expected 404 for unknown school")

with urllib.request.urlopen(base + "/api/v1/catalog/admissions?year=2025&limit=2", timeout=10) as response:
    admissions = json.load(response)
assert admissions["count"] == len(admissions["items"]), admissions
assert admissions["total"] >= admissions["count"], admissions
assert all("school_name" in row and row["year"] == 2025 for row in admissions["items"]), admissions

scope = dict(province="示例省·甲", subject_type="物理类", batch="本科批",
             from_year=2023, to_year=2025, limit=2)

def rank_page(**extra):
    query = urllib.parse.urlencode({**scope, **extra})
    with urllib.request.urlopen(base + "/api/v1/catalog/rank-comparison?" + query, timeout=10) as response:
        return json.load(response)

first = rank_page()
assert len(first["items"]) == 2 and first["has_more"], first
second = rank_page(cursor=first["next_cursor"])
assert second["items"] and first["total"] == second["total"], second
assert first["missing_rank_count"] == second["missing_rank_count"], second
assert min(row["id"] for row in second["items"]) > first["next_cursor"], second
for row in first["items"] + second["items"]:
    assert row["batch"] == scope["batch"] and row["min_rank"] is not None and row["synthetic"], row

with urllib.request.urlopen(base + "/api/v1/catalog/meta", timeout=10) as response:
    meta = json.load(response)
assert meta["profile"] == "SYNTHETIC_DEMO", meta
assert meta["synthetic"] is True, meta

try:
    urllib.request.urlopen(base + "/api/v1/catalog/admissions", timeout=10)
except urllib.error.HTTPError as exc:
    assert exc.code == 400, exc.code
else:
    raise AssertionError("expected 400 for missing admissions scope")
print("Java admissions + provenance smoke: PASS")
print("Java + MySQL/Redis + Python public API smoke: PASS")
PY

# Full admin write chain through Nginx -> Gateway -> Java Catalog -> MySQL.
# The Java write domain uses a dedicated least-privilege token + writer account.
python3 - <<'PY'
import json
import urllib.parse
import urllib.request

base = "http://127.0.0.1"


def env_value(name):
    for line in open(".env.full", encoding="utf-8"):
        line = line.strip()
        if line.startswith(name + "="):
            value = line.split("=", 1)[1].strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
                value = value[1:-1]
            return value
    raise AssertionError(f"{name} missing from .env.full")


tokens = json.loads(env_value("CATALOG_ADMIN_TOKENS"))
token = next(iter(tokens))
headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json"}

# Use a real (school, major) pair from the seeded admissions data so import
# validation proves the write path, not a fixture mismatch.
with urllib.request.urlopen(base + "/api/v1/catalog/admissions?year=2025&limit=50", timeout=10) as response:
    admissions = json.load(response)
pairs = [row for row in admissions["items"] if row.get("major_id") is not None]
assert pairs, admissions
school_id = pairs[0]["school_id"]
major_id = pairs[0]["major_id"]

payload = {
    "title": "CI synthetic write chain",
    "source_note": "SYNTHETIC_DEMO",
    "records": [
        {
            "school_id": school_id,
            "major_id": major_id,
            "province": "示例省·写入验证",
            "year": 2025,
            "batch": "本科批",
            "subject_type": "物理类",
            "min_score": 500,
            "avg_score": 540,
            "max_score": 580,
            "min_rank": 12345,
            "plan_count": 30,
        }
    ],
}


def call(method, path, body=None, idem=None):
    data = None if body is None else json.dumps(body).encode()
    req_headers = dict(headers)
    if idem:
        req_headers["Idempotency-Key"] = idem
    req = urllib.request.Request(base + path, data=data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        raise AssertionError(f"{method} {path} -> {exc.code}: {exc.read().decode()[:500]}") from exc


detail = call("POST", "/api/v1/admin/admissions/import-batches", payload, idem="ci-write-chain-1")
batch_id = detail["batch"]["id"]
assert detail["batch"]["state"] == "DRAFT", detail
detail = call("POST", f"/api/v1/admin/admissions/import-batches/{batch_id}/validate")
assert detail["batch"]["state"] == "VALIDATED" and detail["batch"]["valid_count"] == 1, detail

# Unreviewed staged data must not be visible to the read API.
with urllib.request.urlopen(
    base + "/api/v1/catalog/admissions?province=" + urllib.parse.quote("示例省·写入验证") + "&year=2025", timeout=10
) as response:
    assert json.load(response)["total"] == 0, "staged row leaked before publish"

detail = call("POST", f"/api/v1/admin/admissions/import-batches/{batch_id}/approve")
assert detail["batch"]["state"] == "APPROVED", detail
outcome = call("POST", f"/api/v1/admin/admissions/import-batches/{batch_id}/publish")
assert outcome["published_records"] == 1, outcome
with urllib.request.urlopen(
    base + "/api/v1/catalog/admissions?province=" + urllib.parse.quote("示例省·写入验证") + "&year=2025", timeout=10
) as response:
    page = json.load(response)
assert page["total"] == 1 and page["items"][0]["min_score"] == 500, page
# Cross-language closure: the row Java just published must be consumable by the
# Python catalog over the same MySQL, not only by the Java reader.
py_query = urllib.parse.urlencode(
    {"school_name": pairs[0]["school_name"], "province": "示例省·写入验证", "year": 2025}
)
with urllib.request.urlopen(base + "/api/v1/data/scores?" + py_query, timeout=10) as response:
    py_page = json.load(response)
py_rows = [row for row in py_page.get("items", []) if row.get("province") == "示例省·写入验证"]
assert py_rows, py_page
assert (
    py_rows[0]["min_score"] == 500
    and py_rows[0]["avg_score"] == 540
    and py_rows[0]["max_score"] == 580
    and py_rows[0]["min_rank"] == 12345
), py_page
print("Java publish -> MySQL -> Python catalog: PASS")
print("Java admissions write chain (Nginx -> Gateway -> Catalog -> MySQL): PASS")
PY

# SSE and HMAC/session ownership across the real Nginx -> Java -> Python hop.
python3 scripts/verify_java_distributed_ci.py sse
# Compare Java read model with existing Python response semantics on live MySQL.
python3 scripts/verify_java_distributed_ci.py parity
# SQL-level read-only proof: allowed table SELECTs and denied private table/write/DDL.
python3 scripts/verify_java_distributed_ci.py reader

# Real Locust load profiles; all artifacts use SYNTHETIC_DEMO and a no-key AI path.
# The one->two comparison is a topology experiment, not a guaranteed speedup.
if [[ "${RUN_LOAD_BENCHMARK:-1}" == "1" ]]; then
  # Amplify only the synthetic CI MySQL dataset; never import real records.
  "${compose[@]}" exec -T api python -m benchmarks.load.seed_scale --schools 500 --confirm-synthetic-only
  python3 scripts/verify_java_distributed_ci.py parity
  python3 benchmarks/load/run_suite.py --scenario catalog --tiers 50 --duration 20 --label single-gateway --informational
  "${compose[@]}" up --no-deps --detach --scale java-gateway=2 java-gateway
  sleep 5
  python3 benchmarks/load/run_suite.py --scenario catalog --tiers 50,100,200 --duration 20 --label dual-gateway --informational
  python3 benchmarks/load/run_suite.py --scenario python --tiers 50,100,200 --duration 20 --label dual-gateway --informational
  # All load tiers are observational: no calibrated performance SLO exists.
  # Zero/all-failed/partially-failed samples remain visible in uploaded JSON/CSV.
  # Functional API, SSE, permission and failure-injection checks remain hard gates.
  # Measurement windows must exceed the per-request client timeout, otherwise a
  # slow aggregate is recorded as zero samples instead of a measurable result.
  python3 benchmarks/load/run_suite.py --scenario python-overview --tiers 50 --duration 30 --label dual-gateway --informational
  python3 benchmarks/load/run_suite.py --scenario chat --tiers 5,10 --duration 45 --label dual-gateway --informational

  # Recovery is a hard functional gate even though throughput/latency is not:
  # informational load must not be able to leave the service wedged.
  recovered=0
  for i in $(seq 1 30); do
    if curl --silent --fail --max-time 5 http://127.0.0.1/api/v1/health/ready >/dev/null &&
       curl --silent --fail --max-time 5 http://127.0.0.1/api/v1/data/overview >/dev/null; then
      recovered=1
      break
    fi
    sleep 2
  done
  if ((recovered != 1)); then
    echo "API did not recover after informational load (readiness + overview failed for 60s)" >&2
    "${compose[@]}" ps || true
    "${compose[@]}" logs --tail=120 api nginx || true
    exit 1
  fi
fi

# Scale the same live cluster to two gateways with a deliberately tiny shared
# Redis budget, making cross-replica 429 behavior observable.
export CATALOG_RATE_PER_SECOND=1
export CATALOG_RATE_BURST=4
"${compose[@]}" up --no-deps --detach --scale java-gateway=2 --force-recreate java-gateway
"${compose[@]}" restart nginx
python3 scripts/verify_java_distributed_ci.py distributed
# Verify Nginx actually fans out to 2 backends, fails over after node stop,
# and re-discovers its IP without Nginx restart (dynamic upstream DNS).
python3 scripts/verify_java_distributed_ci.py ha

# A Redis or MySQL failure must not produce a successful catalog response.
"${compose[@]}" stop redis
python3 scripts/verify_java_distributed_ci.py redis-down
"${compose[@]}" start redis
python3 scripts/verify_java_distributed_ci.py redis-restored

sleep 6
"${compose[@]}" stop mysql
python3 scripts/verify_java_distributed_ci.py mysql-down
"${compose[@]}" start mysql
python3 scripts/verify_java_distributed_ci.py mysql-restored
