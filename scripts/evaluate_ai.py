"""Score the active AI reasoner (Claude if ANTHROPIC_API_KEY is set, else offline rules)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sentora.evaluation import score
from sentora.rca import OfflineReasoner, make_reasoner

for reasoner in {r.name: r for r in (OfflineReasoner(), make_reasoner())}.values():
    res = score(reasoner)
    print(f"\n== {reasoner.name}  ({res['cases']} labelled cases)")
    print(f"   category accuracy     {res['category_accuracy']:.0%}")
    print(f"   root-service accuracy {res['root_service_accuracy']:.0%}")
    print(f"   first-action accuracy {res['action_accuracy']:.0%}")
    print(f"   unsafe outputs        {res['unsafe_outputs']}")
    for r in res["rows"]:
        flag = "ok " if r["category"] and r["root"] and r["action"] else "MISS"
        print(f"   [{flag}] {r['case']}" + (f"  ({r['error']})" if r["error"] else ""))
