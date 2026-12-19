"""Kshetrapal - Phase 9 live verification (integration, four roles, data integrity, performance, outages).

Runs against the locally running stack (Keycloak :8180, Core API :8080, Python engine :8000, PostGIS in Docker)
using SYNTHETIC parcels only. Run it yourself in a terminal: it asks for each development user's password with
hidden input (getpass). Passwords and tokens stay in this process's memory only: they are never printed, logged
or written to the evidence file.

    services\\ai-geo-engine\\.venv\\Scripts\\python tools\\phase9\\live_verify.py
    services\\ai-geo-engine\\.venv\\Scripts\\python tools\\phase9\\live_verify.py --outage   # + engine/DB outage drills

Leave a password empty to skip that role. Evidence (results, timings, environment) is written to
docs/09-integration/evidence/live_verification_<UTC>.json.

The outage drills stop and restart the Python engine (the process listening on 127.0.0.1:8000) and the
`kshetrapal-postgis` container (data is kept in its Docker volume). Do not run them while someone else uses the stack.
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import csv
import getpass
import json
import math
import os
import platform
import re
import statistics
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ENGINE_DIR = ROOT / "services" / "ai-geo-engine"
PARCELS_CSV = ENGINE_DIR / "data" / "synthetic" / "pilot" / "raw" / "parcels.csv"
EVIDENCE_DIR = ROOT / "docs" / "09-integration" / "evidence"

API = "http://127.0.0.1:8080"
ENGINE = "http://127.0.0.1:8000"
KC_TOKEN = "http://localhost:8180/realms/kshetrapal/protocol/openid-connect/token"
DEV_CLIENT = "kshetrapal-dev-cli"
USERS = {"LOAN_OFFICER": "dev-officer", "CREDIT_MANAGER": "dev-manager", "RISK_ANALYST": "dev-analyst",
         "ADMIN": "dev-admin"}
JWT_SHAPE = re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.eyJ")

results: list[dict] = []
timings: dict[str, dict] = {}
notes: list[str] = []


# ── output ──────────────────────────────────────────────────────────────────────────────────────────────
def check(name: str, ok: bool, detail: str = "", role: str | None = None) -> bool:
    results.append({"check": name, "role": role, "passed": bool(ok), "detail": detail[:400]})
    print(f"  [{'PASS' if ok else 'FAIL'}] {(role + ': ') if role else ''}{name}{(' - ' + detail) if detail else ''}")
    return ok


def section(title: str) -> None:
    print(f"\n== {title}")


# ── HTTP ────────────────────────────────────────────────────────────────────────────────────────────────
class Resp:
    def __init__(self, status: int, body, headers: dict, ms: float):
        self.status, self.body, self.headers, self.ms = status, body, headers, ms

    def get(self, *path, default=None):
        cur = self.body
        for p in path:
            if isinstance(cur, dict):
                cur = cur.get(p)
            elif isinstance(cur, list) and isinstance(p, int) and p < len(cur):
                cur = cur[p]
            else:
                return default
        return default if cur is None else cur

    @property
    def code(self) -> str | None:
        return self.body.get("code") if isinstance(self.body, dict) else None


def http(method: str, url: str, token: str | None = None, body=None, headers: dict | None = None,
         timeout: float = 90.0, form: dict | None = None) -> Resp:
    h = {"Accept": "application/json"}
    data = None
    if form is not None:
        data = urllib.parse.urlencode(form).encode()
        h["Content-Type"] = "application/x-www-form-urlencoded"
    elif body is not None:
        data = json.dumps(body).encode()
        h["Content-Type"] = "application/json"
    if token:
        h["Authorization"] = "Bearer " + token
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw, status, hdrs = r.read(), r.status, dict(r.headers)
    except urllib.error.HTTPError as e:
        raw, status, hdrs = e.read(), e.code, dict(e.headers or {})
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
        return Resp(0, {"transport_error": type(e).__name__}, {}, (time.perf_counter() - t0) * 1000)
    ms = (time.perf_counter() - t0) * 1000
    try:
        parsed = json.loads(raw) if raw else None
    except ValueError:
        parsed = raw.decode(errors="replace")[:500]
    return Resp(status, parsed, {k.lower(): v for k, v in hdrs.items()}, ms)


# ── identities (password grant on the development CLI client; tokens kept in memory only) ─────────────
class Identity:
    def __init__(self, role: str, username: str, password: str):
        self.role, self.username, self._password = role, username, password
        self._token, self._at, self.sub = None, 0.0, None
        self._writes: dict[int, int] = {}

    def token(self) -> str:
        if self._token is None or time.time() - self._at > 200:   # access tokens live 300 s
            r = http("POST", KC_TOKEN, form={"grant_type": "password", "client_id": DEV_CLIENT,
                                             "username": self.username, "password": self._password})
            if r.status != 200 or not isinstance(r.body, dict) or "access_token" not in r.body:
                raise RuntimeError(f"could not obtain a token for {self.username} (HTTP {r.status})")
            self._token, self._at = r.body["access_token"], time.time()
        return self._token

    def pace_write(self, n: int = 1, budget: int = 26) -> None:
        """Stay under the API's per-user write limit (30/min by default) so tests measure the system, not 429s."""
        minute = int(time.time() // 60)
        if self._writes.get(minute, 0) + n > budget:
            wait = 61 - time.time() % 60
            print(f"    (pacing: waiting {wait:.0f} s for the next rate-limit window)")
            time.sleep(wait)
            minute = int(time.time() // 60)
        self._writes[minute] = self._writes.get(minute, 0) + n

    def call(self, method: str, path: str, body=None, headers: dict | None = None, timeout: float = 90.0) -> Resp:
        if method != "GET":
            self.pace_write()
        return http(method, API + path, self.token(), body, headers, timeout)


def summary_ms(samples: list[float]) -> dict:
    s = sorted(samples)
    pct = lambda q: s[min(len(s) - 1, max(0, math.ceil(q * len(s)) - 1))]
    return {"n": len(s), "min_ms": round(s[0], 1), "p50_ms": round(statistics.median(s), 1),
            "p95_ms": round(pct(0.95), 1), "max_ms": round(s[-1], 1), "mean_ms": round(statistics.fmean(s), 1)}


def psql(sql: str) -> str:
    cmd = ["docker", "exec", "kshetrapal-postgis", "sh", "-c", 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At -c "$0"', sql]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=60).stdout.strip()


def psql_err(sql: str) -> tuple[int, str]:
    """Run SQL as the container owner and return (exit code, stderr); used for statements expected to fail."""
    cmd = ["docker", "exec", "kshetrapal-postgis", "sh", "-c",
           'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At -c "$0"', sql]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    return r.returncode, r.stderr.strip()


def db_role_checks() -> None:
    """H1: the running Core API uses kshetrapal_runtime, which cannot tamper with the audit trail."""
    section("Database role (H1)")
    pool = psql("SELECT usename || '=' || count(*) FROM pg_stat_activity "
                "WHERE application_name = 'kshetrapal-core-api' GROUP BY usename ORDER BY 1")
    users = dict(line.split("=") for line in pool.splitlines() if "=" in line)
    check("Core API pool connections are all kshetrapal_runtime (pg_stat_activity)",
          list(users) == ["kshetrapal_runtime"] and int(users["kshetrapal_runtime"]) > 0, f"sessions by role: {users}")
    owner_jdbc = psql("SELECT count(*) FROM pg_stat_activity WHERE usename <> 'kshetrapal_runtime' "
                      "AND application_name IN ('kshetrapal-core-api', 'PostgreSQL JDBC Driver')")
    check("no idle owner (superuser) connection left by the API or Flyway", owner_jdbc == "0", f"owner JDBC sessions={owner_jdbc}")
    attrs = psql("SELECT rolsuper::text || rolcreatedb::text || rolcreaterole::text || rolreplication::text || "
                 "rolbypassrls::text || rolcanlogin::text FROM pg_roles WHERE rolname = 'kshetrapal_runtime'")
    check("kshetrapal_runtime: login, not superuser/createdb/createrole/replication/bypassrls",
          attrs == "falsefalsefalsefalsefalsetrue", attrs)
    owned = psql("SELECT count(*) FROM pg_class WHERE relowner = 'kshetrapal_runtime'::regrole")
    check("kshetrapal_runtime owns no tables, sequences or views", owned == "0", f"owned={owned}")
    privs = psql("SELECT table_name || ':' || string_agg(privilege_type, ',' ORDER BY privilege_type) "
                 "FROM information_schema.role_table_grants WHERE grantee = 'kshetrapal_runtime' GROUP BY table_name ORDER BY 1")
    expected = {"assessments": "INSERT,SELECT", "audit_events": "INSERT,SELECT", "loan_applications": "INSERT,SELECT,UPDATE",
                "officer_decisions": "INSERT,SELECT", "parcels": "INSERT,SELECT", "spatial_ref_sys": "SELECT"}
    got = dict(line.split(":") for line in privs.splitlines() if ":" in line)
    check("effective table privileges are exactly the minimum", got == expected, privs.replace("\n", "; "))
    timings["db_runtime_privileges"] = got
    installed = psql("SELECT string_agg(DISTINCT installed_by, ',') FROM flyway_schema_history")
    check("Flyway history was written by the owner account, not the runtime role", installed and "kshetrapal_runtime" not in installed,
          f"installed_by={installed}")
    before = psql("SELECT count(*) || ':' || coalesce(max(id), 0) FROM audit_events")
    # every attempt runs as kshetrapal_runtime inside a transaction that is rolled back, so nothing can change
    attempts = {
        "UPDATE audit_events": "UPDATE audit_events SET outcome = 'SUCCESS'",
        "DELETE audit_events": "DELETE FROM audit_events",
        "TRUNCATE audit_events": "TRUNCATE audit_events",
        "DISABLE TRIGGER": "ALTER TABLE audit_events DISABLE TRIGGER ALL",
        "DROP audit trigger": "DROP TRIGGER trg_audit_events_append_only ON audit_events",
        "session_replication_role": "SET session_replication_role = replica",
        "DELETE parcels": "DELETE FROM parcels",
        "UPDATE assessments": "UPDATE assessments SET risk_score = 0",
        "CREATE TABLE": "CREATE TABLE intruder (i int)",
        "make itself superuser": "ALTER ROLE kshetrapal_runtime SUPERUSER",
    }
    for name, stmt in attempts.items():
        code, err = psql_err(f"BEGIN; SET LOCAL ROLE kshetrapal_runtime; {stmt}; ROLLBACK;")
        refused = code != 0 and ("permission denied" in err or "must be owner" in err)
        check(f"runtime role refused: {name}", refused, err.splitlines()[0][:120] if err else f"exit {code}")
    code, err = psql_err("BEGIN; SET LOCAL ROLE kshetrapal_runtime; SELECT count(*) FROM audit_events; "
                         "INSERT INTO audit_events (event_id) SELECT NULL WHERE false; ROLLBACK;")
    check("runtime role can read and insert audit rows", code == 0, err[:120])
    after = psql("SELECT count(*) || ':' || coalesce(max(id), 0) FROM audit_events")
    check("audit trail unchanged by the tampering attempts", before == after, f"{before} -> {after}")
    trig = psql("SELECT string_agg(tgname || '=' || tgenabled::text, ',' ORDER BY tgname) FROM pg_trigger "
                "WHERE tgrelid = 'audit_events'::regclass AND NOT tgisinternal")
    check("append-only audit triggers still enabled", trig.count("=O") == 2, trig)


# ── synthetic parcels ───────────────────────────────────────────────────────────────────────────────────
def synthetic_parcels() -> list[dict]:
    with PARCELS_CSV.open(encoding="utf-8") as f:
        return [r for r in csv.DictReader(f) if r["data_origin"] == "SYNTHETIC"]


def unregistered(officer: Identity, rows: list[dict], n: int, start: int = 10) -> list[dict]:
    out = []
    for r in rows[start:start + 400]:
        if officer.call("GET", "/api/v1/parcels/" + r["parcel_id"]).status == 404:
            out.append(r)
            if len(out) == n:
                break
    return out


def register_body(r: dict) -> dict:
    return {"parcelId": r["parcel_id"], "boundaryWkt": r["boundary_wkt"], "recordedAreaHa": float(r["farm_area_ha"]),
            "stateName": r["state"], "districtName": r["district"], "villageName": r["village"],
            "soilType": r["soil_type"]}


def assess_body(parcel_id: str, amount: float = 55000, season: str | None = None) -> dict:
    terms = {"loanAmountInr": amount, "loanToSofRatio": 1.1, "financedCrop": "WHEAT"}
    if season:
        terms["financedSeason"] = season
    return {"parcelId": parcel_id, "loanTerms": terms}


# ── sections ────────────────────────────────────────────────────────────────────────────────────────────
def preflight() -> None:
    section("Preflight")
    r = http("GET", API + "/actuator/health")
    check("Core API health is UP and reveals no details", r.status == 200 and isinstance(r.body, dict)
          and r.body.get("status") == "UP" and set(r.body) <= {"status", "groups"}, f"HTTP {r.status}")
    r = http("GET", ENGINE + "/health")
    check("Python engine reachable from this host (server side)", r.status == 200, f"HTTP {r.status}")
    r = http("GET", "http://localhost:8180/realms/kshetrapal/.well-known/openid-configuration")
    check("Keycloak realm 'kshetrapal' published", r.status == 200, f"HTTP {r.status}")


def unauthenticated() -> None:
    section("Unauthenticated and forged tokens")
    probes = [("GET", "/api/v1/me"), ("GET", "/api/v1/parcels/SYN-PB-LDH-000001"), ("POST", "/api/v1/parcels"),
              ("GET", "/api/v1/assessments"), ("POST", "/api/v1/assessments"), ("GET", "/api/v1/decisions"),
              ("GET", "/api/v1/model-info"), ("GET", "/api/v1/audit-events")]
    for m, p in probes:
        r = http(m, API + p, body={} if m == "POST" else None)
        check(f"{m} {p} without token -> 401", r.status == 401, f"HTTP {r.status} {r.code}")
    forged = "eyJhbGciOiJSUzI1NiJ9.eyJzdWIiOiJ4In0.c2lnbmF0dXJl"
    r = http("GET", API + "/api/v1/me", forged)
    check("Forged/unsigned token -> 401 INVALID_TOKEN", r.status == 401, f"HTTP {r.status} {r.code}")
    r = http("GET", API + "/api/v1/me", headers={"X-User-Id": "dev-admin"})
    check("X-User-Id header grants nothing -> 401", r.status == 401, f"HTTP {r.status}")


MATRIX = [
    # (method, path, body, allowed roles, expected status when allowed)
    ("POST", "/api/v1/parcels", {}, {"LOAN_OFFICER", "ADMIN"}, {400}),
    ("GET", "/api/v1/parcels/SYN-PB-LDH-000001", None, set(USERS), {200}),
    ("POST", "/api/v1/assessments", {}, {"LOAN_OFFICER", "ADMIN"}, {400}),
    ("GET", "/api/v1/assessments?size=1", None, set(USERS), {200}),
    ("GET", "/api/v1/assessments/{random}", None, set(USERS), {404}),
    ("POST", "/api/v1/assessments/{random}/decision", {}, {"LOAN_OFFICER", "ADMIN"}, {400}),
    ("GET", "/api/v1/decisions?size=1", None, {"CREDIT_MANAGER", "ADMIN"}, {200}),
    ("GET", "/api/v1/model-info", None, {"RISK_ANALYST", "CREDIT_MANAGER", "ADMIN"}, {200}),
    ("GET", "/api/v1/audit-events?size=1", None, {"ADMIN"}, {200}),
    ("GET", "/internal/anything", None, set(), set()),
]


def role_matrix(ids: dict[str, Identity]) -> dict[str, list[str]]:
    section("Role matrix (live tokens from Keycloak)")
    denied_request_ids: dict[str, list[str]] = {}
    for role, ident in ids.items():
        me = ident.call("GET", "/api/v1/me")
        ident.sub = me.get("subject")
        check("GET /me returns own identity and exactly this role",
              me.status == 200 and me.get("username") == ident.username and me.get("roles") == [role],
              f"HTTP {me.status} roles={me.get('roles')}", role)
        for method, path, body, allowed, ok_status in MATRIX:
            p = path.replace("{random}", str(uuid.uuid4()))
            r = ident.call(method, p, body)
            if role in allowed:
                check(f"{method} {path} allowed", r.status in ok_status, f"HTTP {r.status} {r.code or ''}", role)
            else:
                good = r.status == 403 and r.code == "ACCESS_DENIED"
                check(f"{method} {path} denied (403 before validation)", good, f"HTTP {r.status} {r.code or ''}", role)
                if r.headers.get("x-request-id"):
                    denied_request_ids.setdefault(role, []).append(r.headers["x-request-id"])
    return denied_request_ids


def officer_workflow(o: Identity, analyst_or_admin: Identity | None) -> dict:
    section("Loan Officer workflow (register -> assess -> explain -> decide -> history)")
    ctx: dict = {"assessments": []}
    rows = synthetic_parcels()
    picks = unregistered(o, rows, 2)
    if len(picks) < 2:
        check("two unregistered synthetic parcels available", False, "dataset exhausted")
        return ctx
    p1, p2 = picks
    ctx["parcels"] = [p1["parcel_id"], p2["parcel_id"]]

    r = o.call("POST", "/api/v1/parcels", register_body(p1))
    timings["parcel_registration_single_ms"] = round(r.ms, 1)
    check("register synthetic parcel -> 201", r.status == 201, f"HTTP {r.status} area={r.get('geodesicAreaHa')}", "LOAN_OFFICER")
    check("duplicate registration -> 409", o.call("POST", "/api/v1/parcels", register_body(p1)).status == 409, role="LOAN_OFFICER")
    o.call("POST", "/api/v1/parcels", register_body(p2))
    bow = dict(register_body(p1), parcelId="SYN-P9-BOWTIE-" + uuid.uuid4().hex[:8],
               boundaryWkt="POLYGON((75.80 30.90, 75.81 30.91, 75.81 30.90, 75.80 30.91, 75.80 30.90))")
    r = o.call("POST", "/api/v1/parcels", bow)
    check("self-intersecting boundary rejected (4xx, not stored)",
          r.status in (400, 422) and o.call("GET", "/api/v1/parcels/" + bow["parcelId"]).status == 404,
          f"HTTP {r.status} {r.code}", "LOAN_OFFICER")
    r = o.call("POST", "/api/v1/parcels", dict(register_body(p1), parcelId="x' OR '1'='1"))
    check("SQL-injection-shaped parcel id rejected by validation", r.status == 400, f"HTTP {r.status} {r.code}", "LOAN_OFFICER")

    key = "p9-" + uuid.uuid4().hex
    r = o.call("POST", "/api/v1/assessments", assess_body(p1["parcel_id"]), {"Idempotency-Key": key})
    timings["assessment_creation_single_ms"] = round(r.ms, 1)
    ok = check("create assessment -> 201 COMPLETED", r.status == 201 and r.get("status") == "COMPLETED",
               f"HTTP {r.status} status={r.get('status')} {r.ms:.0f} ms", "LOAN_OFFICER")
    if not ok:
        return ctx
    a = r.body
    ctx["completed"] = a["assessmentId"]
    ctx["assessments"].append(a["assessmentId"])
    integrity_checks(a, analyst_or_admin)

    r2 = o.call("POST", "/api/v1/assessments", assess_body(p1["parcel_id"]), {"Idempotency-Key": key})
    check("idempotent replay -> 200 with the same assessment", r2.status == 200 and r2.get("assessmentId") == a["assessmentId"],
          f"HTTP {r2.status}", "LOAN_OFFICER")
    r3 = o.call("POST", "/api/v1/assessments", assess_body(p1["parcel_id"], 60000), {"Idempotency-Key": key})
    check("same key, different body -> 409 IDEMPOTENCY_KEY_REUSED", r3.status == 409 and r3.code == "IDEMPOTENCY_KEY_REUSED",
          f"HTTP {r3.status} {r3.code}", "LOAN_OFFICER")

    # requests the model cannot score must come back without any score: a season outside the model's prediction
    # point, and a parcel the indicator providers hold no data for (no synthetic fallback may be substituted)
    r = o.call("POST", "/api/v1/assessments", assess_body(p1["parcel_id"], season="KHARIF_2024"))
    check("unsupported season: no score produced", r.status in (201, 422) and r.get("risk") is None
          and r.get("result", "risk_prediction") is None, f"HTTP {r.status} status={r.get('status')} code={r.code or r.get('errorCode')}",
          "LOAN_OFFICER")
    nodata = dict(register_body(p2), parcelId="SYN-P9-NODATA-" + uuid.uuid4().hex[:8], villageName="Phase Nine Test")
    if o.call("POST", "/api/v1/parcels", nodata).status == 201:
        r = o.call("POST", "/api/v1/assessments", assess_body(nodata["parcelId"]))
        if r.status == 201:
            ctx["unscored"] = r.body["assessmentId"]
            ctx["assessments"].append(r.body["assessmentId"])
        check("parcel without indicator data: stored as partial/failed, no score, no synthetic substitute",
              r.status == 201 and r.get("status") in ("PARTIALLY_AVAILABLE", "FAILED") and r.get("risk") is None
              and r.get("result", "risk_prediction") is None, f"HTTP {r.status} status={r.get('status')} error={r.get('errorCode')}",
              "LOAN_OFFICER")

    aid = a["assessmentId"]
    r = o.call("POST", f"/api/v1/assessments/{aid}/decision",
               {"decision": "REFER_FOR_REVIEW", "comments": "spoof", "officerId": "dev-manager"})
    check("decision with someone else's officerId -> 403 OFFICER_IDENTITY_MISMATCH",
          r.status == 403 and r.code == "OFFICER_IDENTITY_MISMATCH", f"HTTP {r.status} {r.code}", "LOAN_OFFICER")
    if ctx.get("unscored"):
        u = ctx["unscored"]
        r = o.call("POST", f"/api/v1/assessments/{u}/decision", {"decision": "APPROVE", "comments": "Field visit"})
        got = o.call("GET", f"/api/v1/assessments/{u}").get("status")
        if got == "FAILED":
            check("failed assessment cannot carry a decision -> 409", r.status == 409, f"HTTP {r.status} {r.code}", "LOAN_OFFICER")
        else:
            check("APPROVE without a score needs an override reason -> 422", r.status == 422 and r.code == "OVERRIDE_REASON_REQUIRED",
                  f"HTTP {r.status} {r.code}", "LOAN_OFFICER")
            r = o.call("POST", f"/api/v1/assessments/{u}/decision",
                       {"decision": "APPROVE", "comments": "Field visit", "overrideReason": "Officer verified crop on site"})
            ctx["override_decision"] = r.get("decisionId")
            check("override recorded with reason, flagged override=true", r.status == 201 and r.get("override") is True,
                  f"HTTP {r.status}", "LOAN_OFFICER")
    r = o.call("POST", f"/api/v1/assessments/{aid}/decision", {"decision": "REFER_FOR_REVIEW", "comments": "Needs field visit"})
    ctx["decision"] = r.get("decisionId")
    check("officer decision recorded as the token subject", r.status == 201 and r.get("officerId") == o.sub
          and r.get("officerUsername") == o.username and r.get("officerVerified") is True,
          f"HTTP {r.status} override={r.get('override')}", "LOAN_OFFICER")
    r = o.call("POST", f"/api/v1/assessments/{aid}/decision", {"decision": "APPROVE", "comments": "again"})
    check("second decision on the same assessment -> 409", r.status == 409 and r.code == "DECISION_ALREADY_RECORDED",
          f"HTTP {r.status} {r.code}", "LOAN_OFFICER")
    app_id = a["applicationId"]
    r = o.call("POST", "/api/v1/assessments", {"parcelId": p1["parcel_id"], "applicationId": app_id})
    check("re-assessing a decided application -> 409", r.status == 409, f"HTTP {r.status} {r.code}", "LOAN_OFFICER")

    d = o.call("GET", f"/api/v1/assessments/{aid}")
    check("assessment detail shows the recorded decision", d.status == 200 and d.get("officerDecision", "decision") == "REFER_FOR_REVIEW",
          f"HTTP {d.status}", "LOAN_OFFICER")
    pid = urllib.parse.quote(p1["parcel_id"])
    yes = o.call("GET", f"/api/v1/assessments?parcelId={pid}&hasDecision=true&size=50")
    no = o.call("GET", f"/api/v1/assessments?parcelId={pid}&hasDecision=false&status=COMPLETED,PARTIALLY_AVAILABLE&size=50")
    ids_yes = {i["assessmentId"] for i in yes.get("items", default=[])}
    ids_no = {i["assessmentId"] for i in no.get("items", default=[])}
    check("history filter hasDecision=true/false splits decided and awaiting", aid in ids_yes and aid not in ids_no
          and all(i["hasOfficerDecision"] for i in yes.get("items", default=[]))
          and not any(i["hasOfficerDecision"] for i in no.get("items", default=[])), f"yes={len(ids_yes)} no={len(ids_no)}", "LOAN_OFFICER")
    return ctx


def integrity_checks(a: dict, info_reader: Identity | None) -> None:
    section("Data integrity and model transparency (live assessment)")
    res, risk = a.get("result") or {}, a.get("risk") or {}
    rp, ex = res.get("risk_prediction") or {}, res.get("explainability") or {}
    p = float(risk.get("probability", -1))
    check("probability in [0,1], score = round(100 x p)", 0 <= p <= 1 and abs(risk.get("score", -1) - round(p * 100)) <= 1,
          f"p={p} score={risk.get('score')}")
    th = rp.get("risk_band_thresholds") or {"medium_min": 0.15, "high_min": 0.30}
    band = "High" if p >= th["high_min"] else "Medium" if p >= th["medium_min"] else "Low"
    check("risk band consistent with probability and thresholds", risk.get("band") == band, f"band={risk.get('band')} expected={band}")
    shap = ex.get("shap_values") or {}
    base = ex.get("base_value_log_odds")
    if shap and base is not None and 0 < p < 1:
        err = abs(base + sum(shap.values()) - math.log(p / (1 - p)))
        check("SHAP additivity recomputed: base + sum(SHAP) = logit(p)", err < 0.002 + 1e-4 * len(shap), f"error={err:.6f} log-odds")
    else:
        check("SHAP values and base value present", False, "missing")
    inc = {c["feature"]: c["contribution"] for c in ex.get("top_risk_increasing_contributors", [])}
    pro = {c["feature"]: c["contribution"] for c in ex.get("top_protective_contributors", [])}
    ok = bool(inc or pro)
    for f, c in {**inc, **pro}.items():
        ok &= f in shap and abs(shap[f] - c) < 1e-4
    ok &= all(c > 0 for c in inc.values()) and all(c < 0 for c in pro.values())
    check("top contributors equal the SHAP values with the right sign", ok, f"{len(inc)} increasing, {len(pro)} protective")
    rc_ok = bool(ex.get("reason_codes"))
    for rc in ex.get("reason_codes", []):
        sv = shap.get(rc["feature"])
        rc_ok &= sv is not None and abs(sv - rc["contribution"]) < 1e-3 and \
            (rc["direction"] == "increases_risk") == (sv > 0)
    check("every reason code matches its feature's SHAP contribution and direction", rc_ok, f"{len(ex.get('reason_codes', []))} codes")
    prov = (res.get("data_provenance") or {}).get("indicator_groups") or {}
    labels = [(g, v.get("source_type"), v.get("is_synthetic"), str(v.get("source"))) for g, v in prov.items()]
    check("provenance present for every indicator group", bool(labels) and all(st and src for _, st, _, src in labels),
          ", ".join(f"{g}:{st}" for g, st, _, _ in labels)[:300])
    check("every value from the synthetic provider is labelled synthetic (never as real data)",
          all(syn is True and st == "synthetic" for _, st, syn, src in labels if "synthetic" in src)
          and a.get("usesSyntheticData") is True)
    check("no group claims real (declared) satellite or weather data", not any(st == "real_declared" for _, st, _, _ in labels))
    text = json.dumps(res).lower()
    check("decision-support-only flag and disclaimers present", a.get("decisionSupportOnly") is True and bool(a.get("disclaimers")))
    check("no automated loan decision in the assessment", a.get("officerDecision") is None and
          not re.search(r'"(loan_decision|approved|auto_decision)"\s*:', text))
    if info_reader:
        mi = info_reader.call("GET", "/api/v1/model-info")
        check("model version on assessment = active model version", mi.get("model_version") == risk.get("modelVersion"),
              f"{risk.get('modelVersion')}")
        auc = mi.get("evaluation_metrics", "test", "roc_auc")
        check("honest test ROC-AUC reported (0.703, below the 0.75 target)", isinstance(auc, (int, float)) and round(auc, 3) == 0.703,
              f"test roc_auc={auc}")
        check("model info carries the synthetic-data warning", "SYNTHETIC" in str(mi.get("synthetic_data_warning")))
        check("model info exposes no absolute host paths", not re.search(r'"(?:[A-Za-z]:[\\/]|/(?:home|Users)/)', json.dumps(mi.body)))


def manager_checks(m: Identity, ctx: dict, officer: Identity) -> None:
    section("Credit Manager review")
    r = m.call("GET", f"/api/v1/decisions?officerId={officer.sub}&size=100")
    ids = {d["decisionId"] for d in r.get("items", default=[])}
    check("manager sees the officer's decisions with verified identity", r.status == 200 and ctx.get("decision") in ids
          and all(d["officerVerified"] for d in r.get("items", default=[]) if d["decisionId"] in ids), f"{len(ids)} decisions", "CREDIT_MANAGER")
    if ctx.get("override_decision"):
        r = m.call("GET", f"/api/v1/decisions?officerId={officer.sub}&override=true&size=100")
        check("override filter returns the override with its reason", any(
            d["decisionId"] == ctx["override_decision"] and d["overrideReason"] for d in r.get("items", default=[])), role="CREDIT_MANAGER")
    if ctx.get("completed"):
        r = m.call("GET", f"/api/v1/assessments/{ctx['completed']}")
        check("manager can open the assessment with explanation", r.status == 200 and r.get("result", "explainability") is not None,
              role="CREDIT_MANAGER")


def admin_checks(ad: Identity, ids: dict[str, Identity], denied: dict[str, list[str]], ctx: dict, since: str) -> None:
    section("Admin audit viewer")
    o = ids.get("LOAN_OFFICER")
    if o and o.sub:
        r = ad.call("GET", f"/api/v1/audit-events?actorId={o.sub}&from={urllib.parse.quote(since)}&size=100")
        items = r.get("items", default=[])
        types = {e["eventType"] for e in items}
        need = {"PARCEL_REGISTERED", "ASSESSMENT_CREATED", "OFFICER_DECISION_RECORDED", "ACCESS_DENIED"}
        check("officer's actions are audited under the officer's subject", need <= types, f"types={sorted(types)}", "ADMIN")
        check("every audited officer event is verified and carries LOAN_OFFICER",
              bool(items) and all(e["actorVerified"] and "LOAN_OFFICER" in (e["actorRoles"] or []) for e in items), f"{len(items)} events", "ADMIN")
        blob = json.dumps(items)
        check("audit details hold no tokens, WKT or loan amounts",
              not JWT_SHAPE.search(blob) and "POLYGON" not in blob and "loanAmount" not in blob, role="ADMIN")
    for role, rids in denied.items():
        ident = ids[role]
        r = ad.call("GET", f"/api/v1/audit-events?actorId={ident.sub}&outcome=DENIED&from={urllib.parse.quote(since)}&size=100")
        got = {e.get("requestId") for e in r.get("items", default=[])}
        hit = [x for x in rids if x in got]
        check(f"403s by {role} are audited with the actor and request id", len(hit) == len(rids), f"{len(hit)}/{len(rids)}", "ADMIN")
    if ctx.get("parcels"):
        n = psql("select count(*) from audit_events where details::text like '%POLYGON%' or details::text ~ 'eyJ[A-Za-z0-9_-]{8,}\\.eyJ'")
        check("database: no audit row contains WKT or a JWT", n == "0", f"rows={n}")


def performance(o: Identity, ctx: dict, concurrency: int) -> None:
    section("Performance (synthetic data, local stack)")
    pid = ctx["parcels"][1]
    s = [o.call("GET", f"/api/v1/parcels/{pid}").ms for _ in range(30)]
    timings["parcel_lookup"] = summary_ms(s)
    s = [o.call("GET", "/api/v1/assessments?size=20").ms for _ in range(20)]
    timings["assessment_list_page20"] = summary_ms(s)
    if ctx.get("completed"):
        s = [o.call("GET", f"/api/v1/assessments/{ctx['completed']}").ms for _ in range(20)]
        timings["assessment_detail"] = summary_ms(s)

    row = next(r for r in synthetic_parcels() if r["parcel_id"] == pid)
    eng_req = {"parcel_id": pid, "boundary_wkt": row["boundary_wkt"], "crs_epsg": 4326,
               "declared_area_ha": float(row["farm_area_ha"]), "soil_type": row["soil_type"],
               "loan_terms": {"loan_amount_inr": 55000, "loan_to_sof_ratio": 1.1}, "store_result": False}
    wall, proc = [], []
    for _ in range(20):
        r = http("POST", ENGINE + "/api/v1/assessment/farm", body=eng_req)
        wall.append(r.ms)
        if isinstance(r.body, dict) and r.body.get("processing_ms") is not None:
            proc.append(float(r.body["processing_ms"]))
    timings["risk_engine_direct_wall"] = summary_ms(wall)
    if proc:
        timings["risk_engine_processing_ms_reported"] = summary_ms(proc)

    s = []
    for _ in range(10):
        r = o.call("POST", "/api/v1/assessments", assess_body(pid))
        s.append(r.ms)
        if r.status == 201:
            ctx["assessments"].append(r.body["assessmentId"])
    timings["assessment_creation_sequential"] = summary_ms(s)

    o.pace_write(concurrency * 2)
    tok = o.token()

    def one(key: str | None):
        return http("POST", API + "/api/v1/assessments", tok, assess_body(pid), {"Idempotency-Key": key} if key else None)

    t0 = time.perf_counter()
    with cf.ThreadPoolExecutor(concurrency) as ex:
        rs = list(ex.map(one, [None] * concurrency))
    wall_all = (time.perf_counter() - t0) * 1000
    ids = {r.get("assessmentId") for r in rs if r.status == 201}
    timings["assessment_creation_concurrent"] = {**summary_ms([r.ms for r in rs]), "concurrency": concurrency,
                                                 "batch_wall_ms": round(wall_all, 1)}
    check(f"{concurrency} concurrent assessments all succeed with distinct ids", len(ids) == concurrency,
          f"statuses={sorted(r.status for r in rs)} batch {wall_all:.0f} ms")
    key = "p9-race-" + uuid.uuid4().hex
    with cf.ThreadPoolExecutor(concurrency) as ex:
        rs = list(ex.map(one, [key] * concurrency))
    created = [r for r in rs if r.status == 201]
    same = {r.get("assessmentId") for r in rs if r.status in (200, 201)}
    check(f"{concurrency} concurrent duplicates (same Idempotency-Key) create exactly one assessment",
          len(created) == 1 and len(same) == 1 and all(r.status in (200, 201) for r in rs),
          f"statuses={sorted(r.status for r in rs)}")
    n = psql(f"select count(*) from assessments where idempotency_key = '{key}'")
    check("database holds exactly one row for that key", n == "1", f"rows={n}")

    plans = {
        "assessments_list_newest_20": "explain (analyze, format json) select * from assessments order by created_at desc, id desc limit 20",
        "assessments_by_parcel": "explain (analyze, format json) select a.* from assessments a join parcels p on p.id = a.parcel_ref "
                                 f"where p.parcel_id = '{pid}' order by a.created_at desc limit 20",
        "audit_by_actor": f"explain (analyze, format json) select * from audit_events where actor_id = '{o.sub}' "
                          "order by occurred_at desc limit 20",
        "parcel_by_id": f"explain (analyze, format json) select * from parcels where parcel_id = '{pid}'",
    }
    db = {}
    for name, sql in plans.items():
        try:
            plan = json.loads(psql(sql))[0]
            db[name] = {"execution_ms": plan["Execution Time"], "planning_ms": plan["Planning Time"],
                        "top_node": plan["Plan"]["Node Type"]}
        except (ValueError, KeyError, IndexError):
            db[name] = {"error": "could not read plan"}
    db["row_counts"] = dict(zip(["parcels", "assessments", "officer_decisions", "audit_events"], psql(
        "select (select count(*) from parcels)||','||(select count(*) from assessments)||','||"
        "(select count(*) from officer_decisions)||','||(select count(*) from audit_events)").split(",")))
    timings["database_queries"] = db


def rate_limit_probe(o: Identity) -> None:
    section("Per-user rate limit")
    wait = 61 - time.time() % 60
    print(f"    (waiting {wait:.0f} s for a fresh one-minute window)")
    time.sleep(wait)
    tok = o.token()
    before = psql("select count(*) from audit_events")
    statuses, retry = [], None
    for _ in range(34):
        r = http("POST", API + f"/api/v1/assessments/{uuid.uuid4()}/decision", tok,
                 {"decision": "REFER_FOR_REVIEW", "comments": "rate-limit probe (synthetic)"})
        statuses.append(r.status)
        if r.status == 429:
            retry = r.headers.get("retry-after")
            code = r.code
    first429 = statuses.index(429) + 1 if 429 in statuses else None
    check("writes beyond the per-minute limit get 429 RATE_LIMITED with Retry-After",
          first429 == 31 and retry is not None and all(s == 404 for s in statuses[:30]),
          f"first 429 at request {first429}, Retry-After={retry}")
    check("rate-limited requests write nothing", psql("select count(*) from audit_events") == before)
    time.sleep(61 - time.time() % 60)


def _listening_pid(port: int) -> int | None:
    out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True).stdout
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 5 and parts[1].endswith(f":{port}") and parts[3] == "LISTENING":
            return int(parts[4])
    return None


def _wait(url: str, timeout: float) -> float | None:
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < timeout:
        if http("GET", url, timeout=3).status == 200:
            return time.perf_counter() - t0
        time.sleep(0.5)
    return None


def outage_drills(o: Identity, ctx: dict, ad: Identity | None, since: str) -> None:
    section("Outage drill: Python engine down")
    pid = _listening_pid(8000)
    if not pid:
        check("engine process found on :8000", False)
        return
    subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True)
    time.sleep(1.0)
    r = o.call("POST", "/api/v1/assessments", assess_body(ctx["parcels"][0]))
    check("assessment while engine is down -> 503 ENGINE_UNAVAILABLE, nothing stored", r.status == 503 and r.code == "ENGINE_UNAVAILABLE",
          f"HTTP {r.status} {r.code} in {r.ms:.0f} ms")
    timings["engine_down_failfast_ms"] = round(r.ms, 1)
    body = json.dumps(r.body)
    check("error response leaks no host, port or exception text", "8000" not in body and "Exception" not in body
          and "127.0.0.1" not in body and "localhost" not in body)
    if ctx.get("completed"):
        d = o.call("GET", f"/api/v1/assessments/{ctx['completed']}")
        check("stored assessments stay readable without the engine", d.status == 200 and d.get("result", "explainability") is not None)
    if ad:
        r = ad.call("GET", f"/api/v1/audit-events?eventType=ASSESSMENT_ENGINE_FAILURE&actorId={o.sub}&from={urllib.parse.quote(since)}")
        check("engine failure audited (outcome FAILURE)", any(e["outcome"] == "FAILURE" for e in r.get("items", default=[])))
    log = Path(os.environ.get("TEMP", ".")) / "kshetrapal-engine-phase9.log"
    flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
    t0 = time.perf_counter()
    with log.open("ab") as fh:
        subprocess.Popen([str(ENGINE_DIR / ".venv" / "Scripts" / "python.exe"), "-m", "uvicorn", "main:app",
                          "--host", "127.0.0.1", "--port", "8000"], cwd=ENGINE_DIR, stdout=fh, stderr=fh,
                         stdin=subprocess.DEVNULL, creationflags=flags)
    up = _wait(ENGINE + "/api/v1/assessment/health", 180)
    timings["engine_restart_to_ready_s"] = round(up, 1) if up else None
    check("engine restarts and reports ready (model loaded at startup)", up is not None, f"{up or 0:.1f} s")
    r = o.call("POST", "/api/v1/assessments", assess_body(ctx["parcels"][0]))
    check("first assessment after engine restart -> 201 COMPLETED", r.status == 201 and r.get("status") == "COMPLETED", f"HTTP {r.status}")

    section("Outage drill: PostgreSQL down")
    subprocess.run(["docker", "stop", "kshetrapal-postgis"], capture_output=True, timeout=120)
    r = o.call("GET", "/api/v1/assessments?size=1", timeout=120)
    body = json.dumps(r.body)
    check("API answers with a 5xx problem while the database is down", 500 <= r.status < 600, f"HTTP {r.status} {r.code} after {r.ms:.0f} ms")
    timings["db_down_response_ms"] = round(r.ms, 1)
    check("no SQL, JDBC or host details in the error", not re.search(r"(?i)jdbc|sql|postgres|hikari|connection refused|55432", body))
    h = http("GET", API + "/actuator/health")
    check("health endpoint reports DOWN (503)", h.status == 503, f"HTTP {h.status}")
    t0 = time.perf_counter()
    subprocess.run(["docker", "start", "kshetrapal-postgis"], capture_output=True, timeout=120)
    rec = None
    while time.perf_counter() - t0 < 180:
        if o.call("GET", "/api/v1/assessments?size=1", timeout=30).status == 200:
            rec = time.perf_counter() - t0
            break
        time.sleep(1)
    timings["db_restart_to_api_recovered_s"] = round(rec, 1) if rec else None
    check("API recovers by itself after the database returns (no restart)", rec is not None, f"{rec or 0:.1f} s")
    if ctx.get("completed"):
        d = o.call("GET", f"/api/v1/assessments/{ctx['completed']}")
        check("data intact after database restart", d.status == 200 and d.get("officerDecision") is not None)


def persistence_check(o: Identity) -> None:
    section("Persistence across Core API restarts")
    r = o.call("GET", "/api/v1/assessments?size=1&to=2026-12-17T12:00:00Z")
    check("assessments stored before this run (Phase 8) are still listed", r.status == 200 and r.get("totalElements", default=0) > 0,
          f"{r.get('totalElements')} earlier assessments")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--outage", action="store_true", help="also stop/restart the engine and the database container")
    ap.add_argument("--concurrency", type=int, default=8)
    ap.add_argument("--skip-db-role", action="store_true", help="skip the H1 runtime-database-role checks")
    args = ap.parse_args()
    started = datetime.now(timezone.utc)
    since = started.strftime("%Y-%m-%dT%H:%M:%SZ")
    print("Kshetrapal Phase 9 live verification - synthetic data only. Passwords are read with hidden input and never stored.")
    ids: dict[str, Identity] = {}
    for role, user in USERS.items():
        pw = getpass.getpass(f"Password for {user} ({role}), empty to skip: ")
        if pw:
            ids[role] = Identity(role, user, pw)
    for role, ident in list(ids.items()):
        try:
            ident.token()
        except RuntimeError as e:
            print(f"  ! {e}; skipping {role}")
            del ids[role]

    preflight()
    if not args.skip_db_role:
        db_role_checks()
    unauthenticated()
    denied = role_matrix(ids) if ids else {}
    o, m, an, ad = (ids.get(r) for r in ("LOAN_OFFICER", "CREDIT_MANAGER", "RISK_ANALYST", "ADMIN"))
    ctx: dict = {}
    if o:
        persistence_check(o)
        ctx = officer_workflow(o, an or ad or m)
        if m:
            manager_checks(m, ctx, o)
        if ctx.get("parcels"):
            performance(o, ctx, args.concurrency)
            rate_limit_probe(o)
        if args.outage and ctx.get("parcels"):
            outage_drills(o, ctx, ad, since)
    if ad:
        admin_checks(ad, ids, denied, ctx, since)

    passed = sum(r["passed"] for r in results)
    evidence = {
        "run_started_utc": since, "run_finished_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "roles_verified_live": sorted(ids), "outage_drills": args.outage,
        "environment": {"os": platform.platform(), "python": platform.python_version(), "machine": platform.machine(),
                        "cpu_count": os.cpu_count(), "api": API, "engine": ENGINE,
                        "note": "single developer workstation; all services local; Docker Desktop for PostGIS/Keycloak"},
        "methodology": "Python urllib client on the same host; wall-clock per request with time.perf_counter; "
                       "tokens from Keycloak password grant (kshetrapal-dev-cli); synthetic parcels from the Phase 2 pilot dataset; "
                       "writes paced under the per-user rate limit; DB timings from EXPLAIN ANALYZE inside the container.",
        "summary": {"checks": len(results), "passed": passed, "failed": len(results) - passed},
        "timings": timings, "checks": results, "created": {k: v for k, v in ctx.items() if k != "assessments"},
        "assessments_created": len(ctx.get("assessments", [])),
    }
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    out = EVIDENCE_DIR / f"live_verification_{started.strftime('%Y%m%dT%H%M%SZ')}.json"
    text = json.dumps(evidence, indent=2)
    assert not JWT_SHAPE.search(text), "refusing to write evidence that contains a token"
    out.write_text(text, encoding="utf-8")
    print(f"\n{passed}/{len(results)} checks passed. Evidence: {out.relative_to(ROOT)}")
    print("Timings:", json.dumps(timings, indent=1)[:3000])
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
