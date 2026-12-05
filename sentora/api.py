"""HTTP API for the dashboard. Shapes match frontend/src/services/api.js."""

from __future__ import annotations

import os
from pathlib import Path
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone

import numpy as np
import collections
import csv
import io
import logging

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from ai_engine.prediction import predict_risk
from sentora.demo.scenarios import SCENARIOS, inject
from sentora.engine import Engine
from sentora.rca import make_reasoner
from sentora.reporting import ROLES, actor_of, incident_report, priority_of
from sentora.remediation import PolicyError
from sentora.runtime.backend import ProcessBackend
from sentora.topology import SERVICES

MEMORY_LIMIT_MB = 256.0
REGION = os.environ.get("SENTORA_REGION", "local-demo")
state: dict = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    backend = ProcessBackend()
    backend.start_all()
    engine = Engine(backend, auto_remediate=os.environ.get("SENTORA_AUTO_REMEDIATE", "1") == "1")
    engine.start()
    state.update(backend=backend, engine=engine)
    yield
    engine.stop()
    backend.stop_all()


app = FastAPI(title="SENTORA", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("SENTORA_CORS", "http://localhost:5173,http://127.0.0.1:5173").split(","),
    allow_methods=["GET", "POST"], allow_headers=["*"],
)


# -- enterprise hardening -------------------------------------------------------
RATE_LIMIT = int(os.environ.get("SENTORA_RATE_LIMIT", "30"))  # state-changing requests per client per minute
_hits: dict[str, collections.deque] = collections.defaultdict(collections.deque)


@app.middleware("http")
async def harden(request: Request, call_next):
    if request.method == "POST":
        ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "?").split(",")[0].strip()
        now, q = time.monotonic(), _hits[ip]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= RATE_LIMIT:
            return JSONResponse({"detail": "rate limit exceeded; try again shortly"}, status_code=429,
                                headers={"Retry-After": "30"})
        q.append(now)
    response = await call_next(request)
    response.headers.update({
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "no-referrer",
        "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
        "Cross-Origin-Opener-Policy": "same-origin",
    })
    return response


def engine() -> Engine:
    return state["engine"]


def require_token(x_sentora_token: str | None = Header(default=None)) -> None:
    expected = os.environ.get("SENTORA_API_TOKEN")
    if expected and x_sentora_token != expected:
        raise HTTPException(401, "missing or invalid token")


def iso(ts: float | None) -> str | None:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if ts else None


def clock(ts: float, seconds: bool = True) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%H:%M:%S UTC" if seconds else "%H:%M UTC")


def service_states() -> dict[str, str]:
    states = {n: "Healthy" for n in SERVICES}
    if engine().learning:
        return {n: "Learning" for n in SERVICES}
    for inc in engine().store.list_incidents(only_open=True):
        tone = "Critical" if inc["severity"] == "Critical" else "Warning"
        for s in inc["affected"]:
            if states.get(s) != "Critical":
                states[s] = tone
    return states


# -- read endpoints ------------------------------------------------------------

@app.get("/api/v1/health")
def health() -> dict:
    reasoner = (engine().reasoner or make_reasoner()).name
    return {"status": "ok", "learning": engine().learning, "paused": engine().remediator.paused,
            "ai_reasoner": reasoner, "ai_enabled": not reasoner.startswith("offline"),
            "auto_remediate": engine().remediator.auto_remediate, "ticks": engine().ticks,
            "token_required": bool(os.environ.get("SENTORA_API_TOKEN"))}


@app.get("/api/v1/services")
def services() -> list[dict]:
    states, rows = service_states(), []
    for name in SERVICES:
        s = engine().collector.latest(name)
        if not s:
            continue
        rows.append({
            "name": name, "region": REGION, "cpu": round(s.cpu_pct), "memory": round(s.memory_mb / MEMORY_LIMIT_MB * 100),
            "latency": round(s.latency_ms), "errors": round(s.error_rate * 100, 1), "state": states[name],
            "seen": f"{max(0, round(time.time() - s.ts))} sec ago" if s.up else "no response",
        })
    return rows


def _series(metric: str, n: int = 8) -> list[float]:
    cols = []
    for name in SERVICES:
        vals = [getattr(s, metric) for s in engine().collector.recent(name, n)]
        if vals:
            cols.append(vals)
    if not cols:
        return []
    width = min(len(c) for c in cols)
    return [round(float(np.mean([c[-width + i] for c in cols])), 1) for i in range(width)]


@app.get("/api/v1/overview")
def overview() -> dict:
    states = list(service_states().values())
    def card(name, metric, unit, scale=1.0, warn=None):
        vals = [round(v * scale, 1) for v in _series(metric)]
        now = vals[-1] if vals else 0
        delta = round(now - vals[0], 1) if vals else 0
        tone = "warning" if warn is not None and now >= warn else "normal"
        return {"name": name, "value": now, "unit": unit, "change": f"{delta:+g}{unit}", "tone": tone, "values": vals}
    return {
        "services": len(SERVICES), "healthy": states.count("Healthy") + states.count("Learning"),
        "warning": states.count("Warning"), "critical": states.count("Critical"),
        "openIncidents": len(engine().store.list_incidents(only_open=True)),
        "metrics": [card("CPU utilization", "cpu_pct", "%", warn=70),
                    card("Memory usage", "memory_mb", " MB", warn=150),
                    card("Request latency", "latency_ms", " ms", warn=300),
                    card("Error rate", "error_rate", "%", 100, warn=5),
                    card("Request rate", "rps", " rps")],
    }


@app.get("/api/v1/predictions")
def predictions() -> list[dict]:
    out = []
    tick_min = engine().tick_s / 60
    for name in SERVICES:
        recent = engine().collector.recent(name, 20)
        if len(recent) < 5 or engine().learning:
            continue
        for metric, label, threshold in (("memory_mb", "Memory usage", 250.0), ("latency_ms", "Request latency", 500.0)):
            hist = [getattr(s, metric) for s in recent]
            try:
                p = predict_risk(label, hist, threshold, interval_minutes=max(tick_min, 1e-3), horizon_minutes=2)
            except ValueError:
                continue
            x = np.arange(len(hist))
            r2 = float(np.corrcoef(x, hist)[0, 1] ** 2) if np.std(hist) > 0 else 0.3
            out.append({"service": name, "metric": label, "risk": p.risk_level.capitalize(),
                        "likelihood": round(p.risk_score * 100), "horizon": "next 2 min",
                        "evidence": (f"{label} on {name} went from {hist[0]:.0f} to {hist[-1]:.0f} over the last "
                                     f"{len(hist)} samples; linear projection is {p.risk_score * threshold:.0f} against a "
                                     f"threshold of {threshold:.0f}."), "confidence": round(max(0.3, min(0.9, r2 if r2 == r2 else 0.3)), 2)})
    rank = {"High": 0, "Medium": 1, "Low": 2}
    return sorted(out, key=lambda r: (rank[r["risk"]], -r["likelihood"]))[:6]


def _incident_row(i: dict) -> dict:
    pr = priority_of(i)
    return {"id": i["id"], "title": i["title"], "service": i["service"], "severity": i["severity"],
            "status": i["status"], "opened": iso(i["opened"]), "owner": i["owner"],
            "priority": pr["priority"], "impact": pr["impact"]}


@app.get("/api/v1/incidents")
def incidents() -> list[dict]:
    return [_incident_row(i) for i in engine().store.list_incidents()]


@app.get("/api/v1/analysis")
def analysis(incident: str | None = None) -> dict:
    store = engine().store
    inc = store.get_incident(incident) if incident else next(
        (i for i in store.list_incidents() if i["diagnosis"]), None)
    if not inc or not inc["diagnosis"]:
        return {"incident": "None", "summary": "No incident has been analysed yet. Analysis appears here "
                "when an anomaly is detected and investigated.", "confidence": 0, "hypotheses": [], "timeline": []}
    d = inc["diagnosis"]
    return {
        "incident": inc["id"], "title": inc["title"], "status": inc["status"], "reasoner": d["reasoner"],
        "summary": d["summary"], "confidence": d["confidence"], "notes": d.get("notes", []),
        "category": d["category"], "rootService": d["root_service"], "status": inc["status"],
        "candidates": [{"kind": c["kind"], "service": c["service"], "rationale": c["rationale"]} for c in d["candidates"]],
        "hypotheses": [{"title": h["title"], "confidence": h["confidence"], "evidence": h["evidence"],
                        "source": h["source"]} for h in d["hypotheses"]],
        "timeline": [{"time": clock(e["ts"]), "text": e["text"], "detail": e["detail"], "actor": actor_of(e["text"])} for e in store.events(inc["id"])],
        "roles": ROLES,
    }


def _action_row(a: dict) -> dict:
    return {"id": a["id"], "name": a["params"].get("label", a["kind"]), "service": a["service"], "risk": a["risk"],
            "requestedBy": a["requested_by"], "approvedBy": a["approved_by"] or "Pending",
            "state": a["state"], "time": clock(a["ts"], seconds=False), "incident": a["incident_id"],
            "rationale": a["rationale"]}


@app.get("/api/v1/ai/evaluation")
def ai_evaluation() -> dict:
    """Saved results of scripts/evaluate_ai.py (labelled-case scoring of each AI reasoner)."""
    path = Path(__file__).resolve().parents[1] / "docs" / "eval_results.json"
    if not path.is_file():
        return {"available": False}
    import json as _json
    return {"available": True, **_json.loads(path.read_text(encoding="utf-8"))}


@app.get("/api/v1/insights/cost")
def cost_insights() -> dict:
    """Heuristic efficiency findings from observed usage. No billing data is involved."""
    store, out = engine().store, []
    resolved = [i for i in store.list_incidents() if i["status"] == "Resolved"]
    for name in SERVICES:
        samples = [x for x in engine().collector.recent(name, 300) if x.up]
        if len(samples) < 60:
            continue
        cpu = [x.cpu_pct for x in samples]; mem = [x.memory_mb for x in samples]
        p95_cpu = float(np.percentile(cpu, 95)); mem_pct = float(np.mean(mem)) / MEMORY_LIMIT_MB * 100
        if p95_cpu < 25 and mem_pct < 40:
            out.append({"service": name, "finding": "Large unused headroom",
                        "evidence": f"p95 CPU {p95_cpu:.0f}%, average memory {mem_pct:.0f}% of its limit over {len(samples)} samples.",
                        "recommendation": "A smaller instance size would likely be enough. Validate against peak load before changing."})
        if mem[-1] - mem[0] > 40:
            out.append({"service": name, "finding": "Memory growing",
                        "evidence": f"Memory grew {mem[-1] - mem[0]:.0f} MB across the window.",
                        "recommendation": "Unbounded growth forces larger instances or restarts. Investigate the leak."})
        repeats = [i for i in resolved if i["service"] == name]
        if len(repeats) >= 2:
            out.append({"service": name, "finding": "Recurring incidents",
                        "evidence": f"{len(repeats)} resolved incidents on {name}.",
                        "recommendation": "Auto-restarts hide a recurring fault and waste capacity. Fix the root cause."})
    return {"insights": out, "disclaimer": "Heuristics over the demo environment's observed usage. No billing or real cost data is used.",
            "windowSamples": max((len(engine().collector.recent(n, 300)) for n in SERVICES), default=0)}


@app.get("/api/v1/recovery/actions")
def actions() -> list[dict]:
    return [_action_row(a) for a in engine().store.list_actions()]


@app.get("/api/v1/audit")
def audit(format: str = "json"):
    """Full audit trail of every incident event and recovery action (JSON or CSV) for compliance export."""
    store = engine().store
    rows = []
    for inc in store.list_incidents():
        for ev in store.events(inc["id"]):
            rows.append({"time": iso(ev["ts"]), "incident": inc["id"], "service": inc["service"],
                         "actor": actor_of(ev["text"]), "event": ev["text"], "detail": ev["detail"] or ""})
    rows.sort(key=lambda r: r["time"] or "")
    if format == "csv":
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=["time", "incident", "service", "actor", "event", "detail"])
        w.writeheader()
        w.writerows(rows)
        return Response(buf.getvalue(), media_type="text/csv",
                        headers={"Content-Disposition": 'attachment; filename="sentora-audit.csv"'})
    return {"entries": rows, "count": len(rows)}


@app.get("/api/v1/reports")
def reports() -> list[dict]:
    store = engine().store
    allinc = store.list_incidents()
    resolved = [i for i in allinc if i["status"] == "Resolved" and i["closed"]]
    samples = [s for n in SERVICES for s in engine().collector.history[n]]
    avail = (sum(1 for s in samples if s.up and s.ready) / len(samples) * 100) if samples else 100.0
    mttr = np.mean([i["closed"] - i["opened"] for i in resolved]) if resolved else None
    acts = store.list_actions()
    human = [a for a in acts if a["approved_by"] and not a["approved_by"].startswith("policy")]
    fmt = lambda s: "no data yet" if s is None else f"{int(s // 60)}m {int(s % 60):02d}s"
    return [
        {"name": "Service availability", "value": f"{avail:.2f}%", "note": "Since monitoring started (measured)", "progress": round(avail, 1)},
        {"name": "Mean time to recover", "value": fmt(mttr), "note": "Detection to verified recovery, resolved incidents", "progress": 0 if mttr is None else max(5, round(100 - mttr / 3))},
        {"name": "Incidents resolved", "value": f"{len(resolved)} of {len(allinc)}", "note": "Verified recoveries", "progress": round(len(resolved) / len(allinc) * 100) if allinc else 0},
        {"name": "Human-approved actions", "value": f"{len(human)} of {len(acts)}", "note": "Remaining actions were low risk and auto-approved by policy", "progress": round(len(human) / len(acts) * 100) if acts else 0},
    ]


@app.get("/api/v1/metrics/history")
def metrics_history(points: int = 90) -> dict:
    """Recent samples per service for time-series charts, plus incident windows."""
    points = max(10, min(points, 600))
    series = {}
    for name in SERVICES:
        series[name] = [{"t": int(s.ts * 1000), "latency": round(s.latency_ms, 1), "memory": round(s.memory_mb, 1),
                         "cpu": round(s.cpu_pct, 1), "rps": round(s.rps, 1), "errors": round(s.error_rate * 100, 1), "up": s.up and s.ready}
                        for s in engine().collector.recent(name, points)]
    windows = [{"id": i["id"], "title": i["title"], "severity": i["severity"], "start": int(i["opened"] * 1000),
                "end": int(i["closed"] * 1000) if i["closed"] else None, "services": i["affected"]}
               for i in engine().store.list_incidents()]
    return {"series": series, "incidents": windows, "intervalSeconds": engine().tick_s}


@app.get("/api/v1/topology")
def topology() -> dict:
    states = service_states()
    return {"nodes": [{"name": n, "state": states[n], "dependsOn": list(spec.depends_on), "port": spec.port}
                      for n, spec in SERVICES.items()]}


@app.get("/api/v1/incidents/{incident_id}/report")
def report(incident_id: str) -> Response:
    store = engine().store
    inc = store.get_incident(incident_id)
    if not inc:
        raise HTTPException(404, "unknown incident")
    body = incident_report(inc, store.events(incident_id), store.list_actions(incident_id))
    return Response(body, media_type="text/markdown; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{incident_id}-report.md"'})


@app.get("/api/v1/incidents/{incident_id}")
def incident_detail(incident_id: str) -> dict:
    store = engine().store
    inc = store.get_incident(incident_id)
    if not inc:
        raise HTTPException(404, "unknown incident")
    return {**_incident_row(inc), "affected": inc["affected"], "diagnosis": inc["diagnosis"],
            "closed": iso(inc["closed"]),
            "durationSeconds": round((inc["closed"] or time.time()) - inc["opened"]),
            "timeline": [{"time": clock(e["ts"]), "text": e["text"], "detail": e["detail"], "actor": actor_of(e["text"])} for e in store.events(incident_id)],
            "actions": [_action_row(a) for a in store.list_actions(incident_id)]}


@app.get("/metrics", include_in_schema=False)
def self_metrics() -> Response:
    """Prometheus metrics about SENTORA itself (incidents, recoveries, MTTR)."""
    from prometheus_client import CollectorRegistry, Gauge, generate_latest
    reg = CollectorRegistry()
    store = engine().store
    incs, acts = store.list_incidents(), store.list_actions()
    g = Gauge("sentora_incidents", "Incidents by status", ("status",), registry=reg)
    for status in {i["status"] for i in incs}:
        g.labels(status).set(sum(1 for i in incs if i["status"] == status))
    Gauge("sentora_actions_total", "Recovery actions proposed", registry=reg).set(len(acts))
    Gauge("sentora_actions_verified_total", "Recovery actions verified successful", registry=reg).set(
        sum(1 for a in acts if a["state"] == "Verified"))
    done = [i["closed"] - i["opened"] for i in incs if i["status"] == "Resolved" and i["closed"]]
    Gauge("sentora_mean_time_to_recover_seconds", "Mean time to recover", registry=reg).set(sum(done) / len(done) if done else 0)
    Gauge("sentora_learning", "1 while learning the baseline", registry=reg).set(1 if engine().learning else 0)
    return Response(generate_latest(reg), media_type="text/plain; version=0.0.4")


# -- control endpoints (token protected when SENTORA_API_TOKEN is set) -----------------

class Decision(BaseModel):
    approver: str


@app.post("/api/v1/recovery/actions/{action_id}/approve", dependencies=[Depends(require_token)])
def approve(action_id: str, body: Decision) -> dict:
    try:
        return _action_row(engine().approve(action_id, body.approver, True))
    except PolicyError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.post("/api/v1/recovery/actions/{action_id}/reject", dependencies=[Depends(require_token)])
def reject(action_id: str, body: Decision) -> dict:
    try:
        return _action_row(engine().approve(action_id, body.approver, False))
    except PolicyError as exc:
        raise HTTPException(409, str(exc)) from exc


class Scenario(BaseModel):
    scenario: str
    service: str


@app.get("/api/v1/demo/scenarios")
def list_scenarios() -> dict:
    return {"scenarios": SCENARIOS, "services": list(SERVICES)}


@app.post("/api/v1/demo/scenarios", dependencies=[Depends(require_token)])
def run_scenario(body: Scenario) -> dict:
    """Injects a failure into the demo environment only."""
    if engine().learning:
        raise HTTPException(409, "still learning baseline; try again in a few seconds")
    try:
        return {"message": inject(body.scenario, body.service, state["backend"], engine().load)}
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/v1/demo/reset", dependencies=[Depends(require_token)])
def reset_demo() -> dict:
    if engine().learning:
        raise HTTPException(409, "still learning baseline")
    engine().reset_environment()
    return {"message": "Demo environment reset to the stable release."}


@app.post("/api/v1/control/{mode}", dependencies=[Depends(require_token)])
def control(mode: str) -> dict:
    if mode not in {"pause", "resume"}:
        raise HTTPException(404, "unknown control")
    engine().remediator.paused = mode == "pause"
    return {"paused": engine().remediator.paused}


# -- serve the built dashboard (single-container deployment) -----------------------
_dist = Path(__file__).resolve().parents[1] / "frontend" / "dist"
if _dist.is_dir():
    app.mount("/", StaticFiles(directory=_dist, html=True), name="dashboard")
