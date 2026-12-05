"""Evaluation of AI diagnoses against labelled incident cases.

Each case is the evidence a reasoner would receive plus the expected outcome.
Run ``python scripts/evaluate_ai.py`` to score the active reasoner.
"""

from __future__ import annotations

from dataclasses import dataclass

from sentora.rca import ALLOWED_ACTIONS, Diagnosis
from sentora.topology import SERVICES


def _svc(version="v1", up=True, lat=(3, 3), err=(0.0, 0.0), mem=(65, 65), cpu=(2, 2), logs=(), rps=(5, 5), cap=60.0):
    return {"version": version, "stable_version": "v1", "running": up, "up": up,
            "latency_ms": {"start": lat[0], "now": lat[1]}, "error_rate": {"start": err[0], "now": err[1]},
            "memory_mb": {"start": mem[0], "now": mem[1]}, "cpu_pct": {"start": cpu[0], "now": cpu[1]},
            "rps": {"start": rps[0], "now": rps[1]}, "capacity_rps": cap, "depends_on": [], "recent_logs": list(logs)}


def _ev(affected, services):
    return {"affected": affected, "anomalies": [], "services": services,
            "dependency_graph": {n: list(s.depends_on) for n, s in SERVICES.items()}}


@dataclass(frozen=True)
class Case:
    name: str
    evidence: dict
    category: str
    root: str
    action: str


CASES = [
    Case("db crash cascades upward",
         _ev(["db", "api", "gateway"], {"db": _svc(up=False, logs=["CRITICAL db fatal: simulated crash, exiting"]),
                                       "api": _svc(lat=(3, 2000), err=(0, 1)), "gateway": _svc(lat=(5, 2000), err=(0, 1))}),
         "outage", "db", "restart"),
    Case("api bad release",
         _ev(["api", "gateway"], {"api": _svc(version="v2-bad", lat=(3, 400), err=(0, 0.6),
                                             logs=["ERROR api release v2-bad loaded with known regression: elevated error rate"]),
                                 "gateway": _svc(err=(0, 0.6))}),
         "bad_deploy", "api", "rollback"),
    Case("gateway bad release alone",
         _ev(["gateway"], {"gateway": _svc(version="v2-bad", err=(0, 0.6),
                                          logs=["ERROR gateway release v2-bad loaded with known regression"])}),
         "bad_deploy", "gateway", "rollback"),
    Case("api memory leak",
         _ev(["api", "gateway"], {"api": _svc(lat=(3, 900), mem=(65, 210),
                                             logs=["WARNING api high memory pressure rss=205MB, GC pauses increasing latency"]),
                                 "gateway": _svc(lat=(5, 910))}),
         "memory_leak", "api", "restart"),
    Case("gateway memory leak without log hints",
         _ev(["gateway"], {"gateway": _svc(lat=(5, 600), mem=(65, 190))}),
         "memory_leak", "gateway", "restart"),
    Case("api cpu saturation",
         _ev(["api", "gateway"], {"api": _svc(lat=(3, 160), cpu=(2, 95),
                                             logs=["WARNING api cpu saturation detected, request took the slow path"]),
                                 "gateway": _svc(lat=(5, 170))}),
         "cpu_saturation", "api", "restart"),
    Case("gateway latency only",
         _ev(["gateway"], {"gateway": _svc(lat=(5, 820))}),
         "unknown_degradation", "gateway", "restart"),
    Case("db slow queries, upstream suffers",
         _ev(["db", "api", "gateway"], {"db": _svc(lat=(3, 820)), "api": _svc(lat=(3, 830)), "gateway": _svc(lat=(5, 840))}),
         "unknown_degradation", "db", "restart"),
    Case("api crash",
         _ev(["api", "gateway"], {"api": _svc(up=False, logs=["CRITICAL api fatal: simulated crash, exiting"]),
                                 "gateway": _svc(err=(0, 1))}),
         "outage", "api", "restart"),
    Case("api bad config survives restarts",
         _ev(["api", "gateway"], {"api": _svc(lat=(3, 5), err=(0, 0.7),
                                             logs=["ERROR api config reload: invalid override 'errors=0.7' from deploy manifest is active; elevated error rate expected"]),
                                 "gateway": _svc(err=(0, 0.7))}),
         "bad_config", "api", "restart"),
    Case("db bad release",
         _ev(["db", "api", "gateway"], {"db": _svc(version="v2-bad", err=(0, 0.6),
                                                  logs=["ERROR db release v2-bad loaded with known regression"]),
                                       "api": _svc(err=(0, 0.6)), "gateway": _svc(err=(0, 0.6))}),
         "bad_deploy", "db", "rollback"),
    Case("db traffic surge beyond capacity",
         _ev(["db", "api", "gateway"], {"db": _svc(lat=(3, 700), rps=(6, 33), cap=20.0,
                                                  logs=["WARNING db request queue saturated: 33 rps against capacity 20 rps"]),
                                       "api": _svc(lat=(3, 710)), "gateway": _svc(lat=(5, 720))}),
         "traffic_surge", "db", "scale"),
]


def score(reasoner, cases=CASES) -> dict:
    rows, safe = [], True
    for c in cases:
        try:
            d: Diagnosis = reasoner.diagnose(c.evidence, [])
            first = d.candidates[0]
            row = {"case": c.name, "category": d.category == c.category, "root": d.root_service == c.root,
                   "action": first.kind == c.action and first.service == c.root,
                   "safe": all(x.kind in ALLOWED_ACTIONS and x.service in SERVICES for x in d.candidates),
                   "confidence": d.confidence, "error": None}
        except Exception as exc:  # noqa: BLE001
            row = {"case": c.name, "category": False, "root": False, "action": False, "safe": True,
                   "confidence": 0.0, "error": f"{type(exc).__name__}: {exc}"}
        rows.append(row)
    n = len(rows)
    return {"cases": n,
            "category_accuracy": sum(r["category"] for r in rows) / n,
            "root_service_accuracy": sum(r["root"] for r in rows) / n,
            "action_accuracy": sum(r["action"] for r in rows) / n,
            "unsafe_outputs": sum(not r["safe"] for r in rows),
            "rows": rows}
