import time

import pytest

from sentora.collector import Sample
from sentora.detection import ServiceDetector
from sentora.evaluation import CASES, score
from sentora.incidents import IncidentManager, likely_root
from sentora.rca import OfflineReasoner, diagnose, parse_diagnosis, redact
from sentora.remediation import PolicyError, Remediator, risk_of
from sentora.store import Store
from sentora.topology import dependencies_of, dependents_of


def sample(svc="api", up=True, ready=True, lat=3.0, err=0.0, mem=65.0, cpu=2.0, rps=5.0):
    return Sample(svc, time.time(), up, ready, lat, err, mem, cpu, rps)


def trained_detector():
    d = ServiceDetector(confirm=2)
    d.fit([sample(lat=3 + (i % 3), mem=65 + (i % 2)) for i in range(30)])
    return d


class FakeBackend:
    def __init__(self):
        self.versions, self.calls = {"api": "v2-bad", "db": "v1", "gateway": "v1"}, []

    def restart(self, n): self.calls.append(("restart", n))
    def set_version(self, n, v): self.versions[n] = v; self.calls.append(("set_version", n, v))
    def version(self, n): return self.versions[n]
    def is_running(self, n): return True
    caps = {"api": 60.0, "db": 20.0, "gateway": 60.0}
    def capacity(self, n): return self.caps[n]
    def set_capacity(self, n, r): self.caps[n] = r; self.calls.append(("set_capacity", n, r))


# -- topology ---------------------------------------------------------------
def test_dependency_graph():
    assert dependencies_of("gateway") == ["api", "db"]
    assert dependents_of("db") == ["api", "gateway"]


# -- detection --------------------------------------------------------------
def test_healthy_traffic_does_not_alert():
    d = trained_detector()
    assert all(d.evaluate(sample(lat=4)) is None for _ in range(10))


def test_latency_spike_needs_confirmation_then_alerts():
    d = trained_detector()
    assert d.evaluate(sample(lat=800)) is None
    alert = d.evaluate(sample(lat=800))
    assert alert and "latency_ms" in alert.deviations


def test_single_blip_is_ignored():
    d = trained_detector()
    d.evaluate(sample(lat=800))
    assert d.evaluate(sample(lat=3)) is None
    assert d.evaluate(sample(lat=800)) is None  # streak restarted


def test_outage_is_critical():
    d = trained_detector()
    d.evaluate(sample(up=False, ready=False))
    alert = d.evaluate(sample(up=False, ready=False))
    assert alert.kind == "outage" and alert.severity == "critical"


def test_needs_baseline():
    with pytest.raises(ValueError):
        ServiceDetector().fit([sample()] * 3)


# -- correlation ------------------------------------------------------------
def test_related_alerts_become_one_incident():
    store = Store(":memory:")
    d = trained_detector()
    from sentora.detection import Anomaly
    an = [Anomaly("db", "outage", "critical", 1, {}, "x"), Anomaly("api", "degradation", "warning", 0, {}, "y"),
          Anomaly("gateway", "degradation", "warning", 0, {}, "z")]
    ids = IncidentManager(store).ingest(an)
    assert len(ids) == 1
    inc = store.get_incident(ids[0])
    assert inc["service"] == "db" and set(inc["affected"]) == {"db", "api", "gateway"}


def test_likely_root_is_deepest_dependency():
    assert likely_root(["gateway", "api", "db"], {"gateway", "api", "db"}) == "db"


# -- safety / policy ------------------------------------------------------------
def make_rem(**kw):
    store = Store(":memory:")
    iid = store.create_incident("t", "api", "Warning", ["api"], "")
    return Remediator(FakeBackend(), store, **kw), store, iid


def test_risk_levels():
    assert risk_of("restart", "api") == "Low"
    assert risk_of("restart", "db") == "Medium"
    assert risk_of("rollback", "api") == "Medium"


def test_low_risk_auto_approved_but_medium_waits():
    rem, store, iid = make_rem()
    assert rem.propose(iid, "restart", "api", "r")["state"] == "Approved"
    assert rem.propose(iid, "rollback", "api", "r")["state"] == "Awaiting approval"


def test_auto_remediation_can_be_disabled():
    rem, _, iid = make_rem(auto_remediate=False)
    assert rem.propose(iid, "restart", "api", "r")["state"] == "Awaiting approval"


def test_requester_cannot_approve_own_action():
    rem, _, iid = make_rem()
    a = rem.propose(iid, "rollback", "api", "r")
    with pytest.raises(PolicyError):
        rem.decide(a["id"], "Sentora agent", True)
    assert rem.decide(a["id"], "Rakesh", True)["state"] == "Approved"


def test_unlisted_actions_are_refused():
    rem, _, iid = make_rem()
    with pytest.raises(PolicyError):
        rem.propose(iid, "drop_database", "api", "r")
    with pytest.raises(PolicyError):
        rem.propose(iid, "restart", "prod-db", "r")


def test_unapproved_action_cannot_execute():
    rem, _, iid = make_rem()
    a = rem.propose(iid, "rollback", "api", "r")
    with pytest.raises(PolicyError):
        rem.execute(a["id"])
    assert rem.backend.calls == []


def test_kill_switch_blocks_execution():
    rem, _, iid = make_rem()
    a = rem.propose(iid, "restart", "api", "r")
    rem.paused = True
    with pytest.raises(PolicyError):
        rem.execute(a["id"])
    assert rem.backend.calls == []


def test_rollback_restores_stable_and_is_undoable():
    rem, store, iid = make_rem()
    a = rem.propose(iid, "rollback", "api", "r")
    rem.decide(a["id"], "Rakesh", True)
    rem.execute(a["id"])
    assert rem.backend.versions["api"] == "v1"
    rem.undo(a["id"])
    assert rem.backend.versions["api"] == "v2-bad"


def test_circuit_breaker_stops_flapping():
    rem, store, iid = make_rem()
    for _ in range(3):
        a = rem.propose(iid, "restart", "api", "r")
        rem.execute(a["id"])
    a = rem.propose(iid, "restart", "api", "r")
    with pytest.raises(PolicyError):
        rem.execute(a["id"])
    assert store.get_action(a["id"])["state"] == "Blocked"


# -- AI layer ---------------------------------------------------------------
def test_redaction_removes_ips_emails_and_secrets():
    out = redact("conn from 10.1.2.3 user bob@corp.com token sk-ABCDEF1234567890XYZ")
    assert "10.1.2.3" not in out and "bob@corp.com" not in out and "ABCDEF" not in out


def good_model_output():
    return {"category": "outage", "root_service": "db", "summary": "s", "confidence": 0.9,
            "hypotheses": [{"title": "t", "confidence": 0.9, "evidence": "e", "source": "s"}],
            "candidates": [{"kind": "restart", "service": "db", "rationale": "r"}]}


def test_valid_model_output_is_accepted():
    assert parse_diagnosis(good_model_output(), {}, "x").root_service == "db"


@pytest.mark.parametrize("mutate", [
    lambda d: d.update(candidates=[{"kind": "delete_volume", "service": "db"}]),
    lambda d: d.update(candidates=[{"kind": "restart", "service": "prod-cluster"}]),
    lambda d: d.update(root_service="mystery"),
    lambda d: d.update(category="aliens"),
])
def test_unsafe_or_invalid_model_output_is_rejected(mutate):
    data = good_model_output()
    mutate(data)
    with pytest.raises(ValueError):
        parse_diagnosis(data, {}, "x")


def test_ai_failure_falls_back_to_rules():
    class Broken:
        name = "broken"
        def diagnose(self, ev, history=None): raise RuntimeError("api down")
    d = diagnose(CASES[0].evidence, [], Broken())
    assert d.category == "outage" and d.notes


def test_knowledge_base_promotes_previously_successful_fix():
    ev = CASES[1].evidence  # bad deploy: rollback first, restart second
    history = [{"kind": "restart", "service": "api", "n": 2}]
    d = OfflineReasoner().diagnose(ev, history)
    assert d.candidates[0].kind == "restart"


def test_offline_reasoner_on_labelled_cases():
    res = score(OfflineReasoner())
    assert res["category_accuracy"] == 1 and res["unsafe_outputs"] == 0


def test_reasoner_selection(monkeypatch):
    from sentora import rca
    monkeypatch.setattr(rca, "load_env", lambda: None)
    for k in ("OPENROUTER_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    assert rca.make_reasoner().name == "offline-rules"
    monkeypatch.setenv("OPENROUTER_API_KEY", "none")  # placeholder is ignored
    assert rca.make_reasoner().name == "offline-rules"
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-v1-example")
    assert rca.make_reasoner().name.startswith("openrouter:")


def test_openrouter_response_is_validated(monkeypatch):
    import json as _json
    from sentora import rca

    class Resp:
        def __init__(self, content): self.content = content
        def raise_for_status(self): pass
        def json(self): return {"choices": [{"message": {"content": self.content}}]}

    bad = _json.dumps({**good_model_output(), "candidates": [{"kind": "wipe_disk", "service": "db"}]})
    monkeypatch.setattr(rca.httpx, "post", lambda *a, **k: Resp("Here you go: " + bad))
    d = rca.diagnose(CASES[0].evidence, [], rca.OpenRouterReasoner("k"))
    assert d.reasoner == "offline-rules" and d.candidates[0].kind == "restart"  # unsafe output rejected -> fallback
    good = _json.dumps(good_model_output())
    monkeypatch.setattr(rca.httpx, "post", lambda *a, **k: Resp(good))
    assert rca.diagnose(CASES[0].evidence, [], rca.OpenRouterReasoner("k")).reasoner.startswith("openrouter:")


def test_bad_config_plan_has_an_alternative_to_restart():
    d = OfflineReasoner().diagnose([c for c in CASES if c.category == "bad_config"][0].evidence, [])
    assert [c.kind for c in d.candidates] == ["restart", "rollback"]


def test_persistent_config_survives_restart_but_not_rollback():
    from sentora.runtime.backend import ProcessBackend
    b = ProcessBackend.__new__(ProcessBackend)
    b._versions, b._persistent = {"api": "v1"}, {}
    b.set_persistent("api", "errors=0.7")
    assert b._persistent == {"api": "errors=0.7"}
    b.set_version("api", "v1")  # rollback to stable clears the baked-in config
    assert b._persistent == {}


def test_priority_ranks_user_facing_critical_highest():
    from sentora.reporting import priority_of
    big = priority_of({"severity": "Critical", "affected": ["db", "api", "gateway"]})
    small = priority_of({"severity": "Warning", "affected": ["db"]})
    assert big["priority"] == "P1" and big["userFacing"] and small["priority"] == "P3"


def test_report_contains_diagnosis_actions_and_timeline():
    from sentora.reporting import incident_report
    inc = {"id": "INC-9", "title": "api: bad deploy", "status": "Resolved", "severity": "Critical", "opened": 10.0,
           "closed": 31.0, "affected": ["api"], "diagnosis": {"summary": "Bad release.", "reasoner": "rules",
           "confidence": 0.9, "hypotheses": []}}
    act = {"id": "ACT-1", "params": {"label": "Roll back api"}, "kind": "rollback", "risk": "Medium",
           "requested_by": "Sentora agent", "approved_by": "Rakesh", "state": "Verified"}
    text = incident_report(inc, [{"ts": 11.0, "text": "Detected", "detail": ""}], [act])
    assert "INC-9" in text and "Roll back api" in text and "Rakesh" in text and "Detected" in text and "21 s" in text


# -- traffic surge / scale-out ------------------------------------------------
def test_traffic_alone_never_alerts():
    d = trained_detector()
    assert all(d.evaluate(sample(lat=4, rps=60)) is None for _ in range(10))


def test_scale_action_doubles_capacity_and_is_undoable():
    from sentora.remediation import Remediator
    from sentora.store import Store
    b, store = FakeBackend(), Store(":memory:")
    b.caps = dict(b.caps)
    r = Remediator(b, store)
    inc = store.create_incident("t", "db", "Medium", ["db"], "sig")
    a = r.propose(inc, "scale", "db", "surge")
    assert a["risk"] == "Medium" and a["state"] == "Awaiting approval"
    r.decide(a["id"], "Rakesh", True)
    r.execute(a["id"])
    assert b.caps["db"] == 40.0 and ("restart", "db") not in b.calls
    r.undo(a["id"])
    assert b.caps["db"] == 20.0


def test_offline_rules_choose_scale_for_surge():
    from sentora.rca import OfflineReasoner
    ev = {"affected": ["db"], "anomalies": [], "dependency_graph": {}, "services": {"db": {
        "version": "v1", "stable_version": "v1", "running": True, "up": True,
        "latency_ms": {"start": 5, "now": 400}, "error_rate": {"start": 0, "now": 0},
        "memory_mb": {"start": 60, "now": 62}, "cpu_pct": {"start": 5, "now": 20},
        "rps": {"start": 5, "now": 30}, "capacity_rps": 20.0, "recent_logs": ["request queue saturated"]}}}
    d = OfflineReasoner().diagnose(ev)
    assert d.category == "traffic_surge" and d.candidates[0].kind == "scale"
