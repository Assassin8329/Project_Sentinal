"""Recovery policy and execution.

Safety properties enforced here, independent of any AI output:
  * only allow-listed actions on services in the topology can run;
  * every action gets a risk level; only low-risk actions may auto-run;
  * medium and high risk actions need approval from someone other than the requester;
  * a per-service circuit breaker stops repeated flapping fixes;
  * a global pause switch halts all execution;
  * every step is recorded and rollbacks keep the previous state.
"""

from __future__ import annotations

import time

from sentora.runtime.backend import Backend
from sentora.store import Store
from sentora.topology import SERVICES

AGENT = "Sentora agent"
AUTO_APPROVER = "policy: auto-approved (low risk)"
BREAKER_LIMIT = 3
BREAKER_WINDOW_S = 600

ALLOWED = {"restart", "rollback", "scale"}
SCALE_FACTOR = 2.0
MAX_CAPACITY_FACTOR = 4.0  # never scale beyond 4x the baseline capacity
# Stateful services carry more risk when disturbed.
STATEFUL = {"db"}


def risk_of(kind: str, service: str) -> str:
    if kind == "rollback":
        return "Medium"
    if kind in ("restart", "scale"):
        return "Medium" if service in STATEFUL else "Low"
    return "High"


def label(kind: str, service: str) -> str:
    return {"restart": f"Restart {service}", "scale": f"Scale out {service} (2x capacity)", "rollback": f"Roll back {service} to stable release"}.get(
        kind, f"{kind} {service}")


class PolicyError(Exception):
    pass


class Remediator:
    def __init__(self, backend: Backend, store: Store, auto_remediate: bool = True) -> None:
        self.backend, self.store = backend, store
        self.auto_remediate = auto_remediate
        self.paused = False

    # -- planning ----------------------------------------------------------
    def propose(self, incident_id: str, kind: str, service: str, rationale: str) -> dict:
        if kind not in ALLOWED or service not in SERVICES:
            raise PolicyError(f"action '{kind}' on '{service}' is not allow-listed")
        risk = risk_of(kind, service)
        auto = self.auto_remediate and risk == "Low" and not self.paused
        aid = self.store.create_action(
            incident_id, kind, service, risk, AGENT,
            "Approved" if auto else "Awaiting approval",
            {"label": label(kind, service)}, rationale)
        if auto:
            self.store.update_action(aid, approved_by=AUTO_APPROVER)
        self.store.add_event(
            incident_id,
            f"Proposed: {label(kind, service)}",
            f"Risk {risk}. " + ("Auto-approved by policy." if auto else "Waiting for human approval.")
            + f" {rationale}")
        return self.store.get_action(aid)

    # -- approval ------------------------------------------------------------
    def decide(self, action_id: str, approver: str, approve: bool) -> dict:
        action = self.store.get_action(action_id)
        if not action:
            raise PolicyError("unknown action")
        if action["state"] != "Awaiting approval":
            raise PolicyError(f"action is '{action['state']}', not awaiting approval")
        approver = (approver or "").strip()
        if not approver:
            raise PolicyError("approver name is required")
        if approve and approver.lower() == action["requested_by"].lower():
            raise PolicyError("the requester cannot approve their own action")
        state = "Approved" if approve else "Rejected"
        self.store.update_action(action_id, approved_by=approver, state=state)
        self.store.add_event(action["incident_id"],
                             f"{approver} {'approved' if approve else 'rejected'}: {action['params'].get('label', action['kind'])}",
                             "Human decision recorded for audit.")
        return self.store.get_action(action_id)

    # -- execution -----------------------------------------------------------
    def breaker_open(self, service: str) -> bool:
        cutoff = time.time() - BREAKER_WINDOW_S
        recent = [a for a in self.store.list_actions()
                  if a["service"] == service and a["ts"] >= cutoff
                  and a["state"] in {"Executing", "Verifying", "Verified", "Failed"}]
        return len(recent) >= BREAKER_LIMIT

    def execute(self, action_id: str) -> dict:
        action = self.store.get_action(action_id)
        if action["state"] != "Approved":
            raise PolicyError("action is not approved")
        if self.paused:
            raise PolicyError("recovery is paused (kill switch is on)")
        if action["kind"] not in ALLOWED or action["service"] not in SERVICES:
            raise PolicyError("action is not allow-listed")
        if self.breaker_open(action["service"]):
            self.store.update_action(action_id, state="Blocked",
                                     result={"error": "circuit breaker: too many recent actions"})
            self.store.add_event(action["incident_id"], "Action blocked by circuit breaker",
                                 f"Too many recovery attempts on {action['service']} recently.")
            raise PolicyError("circuit breaker open")
        svc = action["service"]
        before = {"version": self.backend.version(svc), "running": self.backend.is_running(svc),
                  "capacity": self.backend.capacity(svc)}
        if action["kind"] == "scale" and before["capacity"] * SCALE_FACTOR > SERVICES[svc].capacity_rps * MAX_CAPACITY_FACTOR:
            self.store.update_action(action_id, state="Blocked", result={"error": "capacity ceiling reached"})
            self.store.add_event(action["incident_id"], "Scale-out blocked by policy",
                                 f"{svc} is already at the {MAX_CAPACITY_FACTOR:g}x capacity ceiling.")
            raise PolicyError("capacity ceiling reached")
        self.store.update_action(action_id, state="Executing", result={"before": before})
        try:
            if action["kind"] == "scale":
                self.backend.set_capacity(svc, before["capacity"] * SCALE_FACTOR)
            else:
                if action["kind"] == "rollback":
                    self.backend.set_version(svc, SERVICES[svc].stable_version)
                self.backend.restart(svc)
        except Exception as exc:  # noqa: BLE001
            self.store.update_action(action_id, state="Failed", result={"before": before, "error": str(exc)})
            self.store.add_event(action["incident_id"], f"Execution failed: {action['params'].get('label')}", str(exc))
            raise
        after = {"version": self.backend.version(svc), "running": self.backend.is_running(svc),
                 "capacity": self.backend.capacity(svc)}
        self.store.update_action(action_id, state="Verifying", result={"before": before, "after": after})
        self.store.add_event(action["incident_id"], f"Executed: {action['params'].get('label')}",
                             (f"Capacity {before['capacity']:g} -> {after['capacity']:g} rps. Verifying health."
                              if action["kind"] == "scale" else
                              f"Version {before['version']} -> {after['version']}. Verifying health."))
        return self.store.get_action(action_id)

    def undo(self, action_id: str) -> None:
        """Restore the pre-action version (meaningful for rollbacks)."""
        action = self.store.get_action(action_id)
        before = (action.get("result") or {}).get("before")
        if before and action["service"] in SERVICES:
            if action["kind"] == "scale":
                self.backend.set_capacity(action["service"], before["capacity"])
                self.store.add_event(action["incident_id"], f"Undid: {action['params'].get('label')}",
                                     f"Restored capacity {before['capacity']:g} rps.")
                return
            self.backend.set_version(action["service"], before["version"])
            self.backend.restart(action["service"])
            self.store.add_event(action["incident_id"], f"Undid: {action['params'].get('label')}",
                                 f"Restored version {before['version']}.")
