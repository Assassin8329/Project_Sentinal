"""The autonomous operations loop: detect -> investigate -> plan -> act -> verify."""

from __future__ import annotations

import threading
import time

from sentora.collector import Collector, LoadGenerator
from sentora.detection import Anomaly, ServiceDetector, Z_LIMIT
from sentora.incidents import IncidentManager
from sentora.rca import Candidate, Diagnosis, diagnose, gather_evidence
from sentora.remediation import PolicyError, Remediator, label
from sentora.runtime.backend import Backend
from sentora.store import Store
from sentora.topology import SERVICES, start_order

BASE_RPS = 5.0

SETTLE_TICKS = 2       # let correlated alerts arrive before investigating
VERIFY_HEALTHY = 5     # consecutive healthy ticks needed to call a fix verified
VERIFY_TIMEOUT = 25    # ticks before declaring a fix unsuccessful


class Engine:
    def __init__(self, backend: Backend, store: Store | None = None, reasoner=None,
                 auto_remediate: bool = True, tick_s: float = 1.0, baseline_ticks: int = 20) -> None:
        self.backend = backend
        self.store = store or Store()
        self.collector = Collector()
        self.detectors = {n: ServiceDetector() for n in SERVICES}
        self.incidents = IncidentManager(self.store)
        self.remediator = Remediator(backend, self.store, auto_remediate)
        self.reasoner = reasoner
        self.tick_s, self.baseline_ticks = tick_s, baseline_ticks
        self.ticks = 0
        self.learning = True
        self.lock = threading.RLock()
        self._ctx: dict[str, dict] = {}
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.load = LoadGenerator()

    # -- lifecycle -----------------------------------------------------------
    def start(self) -> None:
        self.load.start()
        self._thread = threading.Thread(target=self._run, daemon=True, name="sentora-engine")
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self.load.stop()

    def _run(self) -> None:
        while not self._stop.is_set():
            started = time.time()
            try:
                self.tick()
            except Exception as exc:  # noqa: BLE001 - the loop must survive
                print(f"[engine] tick error: {type(exc).__name__}: {exc}")
            self._stop.wait(max(0.0, self.tick_s - (time.time() - started)))

    # -- one iteration ---------------------------------------------------------
    def tick(self) -> None:
        with self.lock:
            self.ticks += 1
            self.collector.poll_all()
            if self.learning:
                if self.ticks >= self.baseline_ticks:
                    self._learn_baseline()
                return
            anomalies = self._detect()
            if anomalies:
                self.incidents.ingest(anomalies)
            for inc in self.store.list_incidents(only_open=True):
                self._advance(inc)

    def _learn_baseline(self) -> None:
        for name, det in self.detectors.items():
            det.fit(self.collector.recent(name, self.baseline_ticks))
        self.learning = False

    def retrain(self) -> None:
        with self.lock:
            self._learn_baseline()

    def _detect(self) -> list[Anomaly]:
        found = []
        for name, det in self.detectors.items():
            sample = self.collector.latest(name)
            if sample:
                a = det.evaluate(sample)
                if a:
                    found.append(a)
        return found

    # -- incident state machine ------------------------------------------------
    def _advance(self, inc: dict) -> None:
        iid, status = inc["id"], inc["status"]
        ctx = self._ctx.setdefault(iid, {"age": 0, "verify": 0, "healthy": 0, "tried": []})
        ctx["age"] += 1
        if status == "Open" and ctx["age"] > SETTLE_TICKS:
            self._investigate(inc, ctx)
        elif status == "Awaiting approval":
            self._check_decision(inc, ctx)
        elif status == "Recovering":
            self._execute_next(inc, ctx)
        elif status == "Monitoring":
            self._verify(inc, ctx)

    def _investigate(self, inc: dict, ctx: dict) -> None:
        iid = inc["id"]
        self.store.update_incident(iid, status="Investigating")
        anomalies = [Anomaly(s, "degradation", "warning", 0, {}, "") for s in inc["affected"]]
        ev = gather_evidence(inc["affected"], anomalies, self.collector, self.backend)
        self.store.add_event(iid, "Investigation started",
                             f"Collected logs and metrics for {', '.join(inc['affected'])} and the dependency graph.")
        probe = self.reasoner
        history_sig = None
        d: Diagnosis = diagnose(ev, [], probe)
        history = self.store.successful_resolutions(f"{d.root_service}:{d.category}")
        if history:
            d = diagnose(ev, history, probe)
        sig = f"{d.root_service}:{d.category}"
        self.store.update_incident(iid, diagnosis=d.to_dict(), signature=sig, service=d.root_service,
                                   title=f"{d.root_service}: {d.category.replace('_', ' ')}")
        self.store.add_event(iid, "Root cause identified",
                             f"{d.summary} Confidence {round(d.confidence * 100)}% ({d.reasoner}).")
        ctx["candidates"] = list(d.candidates)
        self._propose_next(inc, ctx)

    def _propose_next(self, inc: dict, ctx: dict) -> None:
        iid = inc["id"]
        remaining = [c for c in ctx.get("candidates", []) if (c.kind, c.service) not in ctx["tried"]]
        if not remaining and ctx["tried"]:
            # The AI's own suggestions are used up. Fall back to a fixed, safe ladder of alternatives.
            root = inc["service"]
            ladder = [Candidate("restart", root, "Alternative: restart the root service."),
                      Candidate("rollback", root, "Alternative: revert to the last known-good release and configuration.")]
            remaining = [c for c in ladder if (c.kind, c.service) not in ctx["tried"]]
            if remaining:
                self.store.add_event(inc["id"], "Previous strategy failed; trying an alternative",
                                     f"Next: {remaining[0].kind} {remaining[0].service}.")
        if not remaining:
            self.store.update_incident(iid, status="Escalated")
            self.store.add_event(iid, "Escalated to a human", "No further safe recovery strategies are available.")
            return
        cand = remaining[0]
        ctx["tried"].append((cand.kind, cand.service))
        try:
            action = self.remediator.propose(iid, cand.kind, cand.service, cand.rationale)
        except PolicyError as exc:
            self.store.add_event(iid, "Proposal rejected by policy", str(exc))
            return self._propose_next(inc, ctx)
        ctx["action"] = action["id"]
        self.store.update_incident(iid, status="Recovering" if action["state"] == "Approved" else "Awaiting approval")

    def _check_decision(self, inc: dict, ctx: dict) -> None:
        action = self.store.get_action(ctx["action"])
        if action["state"] == "Approved":
            self.store.update_incident(inc["id"], status="Recovering")
        elif action["state"] == "Rejected":
            self.store.add_event(inc["id"], "Rejected by human; trying an alternative", action["params"].get("label", ""))
            self._propose_next(inc, ctx)

    def _execute_next(self, inc: dict, ctx: dict) -> None:
        try:
            action = self.remediator.execute(ctx["action"])
        except PolicyError as exc:
            if self.remediator.paused:
                return  # stay in Recovering until resumed
            self.store.update_incident(inc["id"], status="Escalated")
            self.store.add_event(inc["id"], "Escalated to a human", str(exc))
            return
        for name in inc["affected"]:
            self.detectors[name].reset()
        ctx.update(verify=0, healthy=0)
        self.store.update_incident(inc["id"], status="Monitoring")

    def _service_healthy(self, name: str) -> bool:
        s = self.collector.latest(name)
        if not s or not s.up or not s.ready:
            return False
        z = self.detectors[name].z_scores(s)
        return max(v for k, v in z.items() if k != "rps") < Z_LIMIT  # demand alone is not unhealthy

    def _verify(self, inc: dict, ctx: dict) -> None:
        ctx["verify"] += 1
        if all(self._service_healthy(n) for n in inc["affected"]):
            ctx["healthy"] += 1
        else:
            ctx["healthy"] = 0
        iid, aid = inc["id"], ctx["action"]
        if ctx["healthy"] >= VERIFY_HEALTHY:
            self.store.update_action(aid, state="Verified")
            self.store.update_incident(iid, status="Resolved", closed=time.time())
            self.store.add_event(iid, "Recovery verified",
                                 f"{', '.join(inc['affected'])} healthy for {VERIFY_HEALTHY} consecutive checks.")
            return
        if ctx["verify"] >= VERIFY_TIMEOUT:
            self.store.update_action(aid, state="Failed")
            self.store.add_event(iid, "Recovery did not resolve the incident",
                                 "Services did not return to baseline in time. Trying an alternative strategy.")
            self._propose_next(inc, ctx)

    # -- helpers for the API -----------------------------------------------------
    def approve(self, action_id: str, approver: str, approve: bool) -> dict:
        with self.lock:
            return self.remediator.decide(action_id, approver, approve)

    def reset_environment(self) -> None:
        """Return the demo services to a clean, stable state (demo environment only)."""
        with self.lock:
            for name in SERVICES:
                self.backend.set_version(name, SERVICES[name].stable_version)
            for name in start_order():
                self.backend.restart(name)
            for det in self.detectors.values():
                det.reset()
            self.collector._last_counts.clear()
            for name in SERVICES:
                self.backend.set_capacity(name, SERVICES[name].capacity_rps)
            self.load.set_rps(BASE_RPS)
            for inc in self.store.list_incidents(only_open=True):
                self.store.update_incident(inc["id"], status="Resolved", closed=time.time())
                self.store.add_event(inc["id"], "Closed by environment reset", "Demo environment was reset.")
