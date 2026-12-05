"""Score the AI reasoners on the labelled incident cases and save the results.

Runs the rule-based reasoner and, if configured, the LLM chain (OpenRouter / Anthropic / router).
Results are written to docs/eval_results.json, which the dashboard shows on the AI Analysis page.
"""

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sentora.evaluation import CASES, score
from sentora.rca import OfflineReasoner, make_reasoner

results = {"generated": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()), "cases": len(CASES), "reasoners": []}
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
    results["reasoners"].append({"name": reasoner.name, **{k: v for k, v in res.items() if k != "rows"},
                                 "rows": [{k: r[k] for k in ("case", "category", "root", "action", "safe", "error")} for r in res["rows"]]})
(ROOT / "docs" / "eval_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
print("\nSaved docs/eval_results.json")
