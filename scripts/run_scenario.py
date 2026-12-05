"""Run one failure scenario end to end and print the incident story.

Usage: python scripts/run_scenario.py <scenario> <service> [--approve NAME]
"""

from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sentora.demo.scenarios import SCENARIOS, inject
from sentora.engine import Engine
from sentora.runtime.backend import ProcessBackend
from sentora.store import Store
from sentora.topology import SERVICES


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("scenario", choices=SCENARIOS)
    p.add_argument("service", choices=list(SERVICES))
    p.add_argument("--approve", default="Rakesh", help="name used to approve medium-risk actions")
    p.add_argument("--timeout", type=int, default=90)
    args = p.parse_args()

    backend = ProcessBackend()
    backend.start_all()
    engine = Engine(backend, Store(":memory:"), tick_s=0.5, baseline_ticks=20)
    engine.start()
    try:
        print("Learning baseline...")
        while engine.learning:
            time.sleep(0.5)
        print(inject(args.scenario, args.service, backend, engine.load))
        t0, approved = time.time(), set()
        while time.time() - t0 < args.timeout:
            time.sleep(0.5)
            for a in engine.store.list_actions():
                if a["state"] == "Awaiting approval" and a["id"] not in approved:
                    print(f"  >> approval needed for {a['params']['label']} (risk {a['risk']}); approving as {args.approve}")
                    engine.approve(a["id"], args.approve, True)
                    approved.add(a["id"])
            incs = engine.store.list_incidents()
            if incs and all(i["status"] in ("Resolved", "Escalated") for i in incs):
                break
        print("\n=== INCIDENT REPORT ===")
        for inc in engine.store.list_incidents():
            print(f"{inc['id']} [{inc['severity']}] {inc['title']} -> {inc['status']}")
            for ev in reversed(engine.store.events(inc["id"])):
                print(f"   {datetime.fromtimestamp(ev['ts']).strftime('%H:%M:%S')}  {ev['text']}")
                if ev["detail"]:
                    print(f"             {ev['detail'][:160]}")
        ok = bool(incs) and all(i["status"] == "Resolved" for i in engine.store.list_incidents())
        print("\nRESULT:", "RECOVERED" if ok else "NOT RECOVERED", f"in {time.time() - t0:.0f}s")
        return 0 if ok else 1
    finally:
        engine.stop()
        backend.stop_all()


if __name__ == "__main__":
    raise SystemExit(main())
