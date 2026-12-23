#!/usr/bin/env python3
"""Re-score a saved HealthKidz held-out run with the page's no-answer line (the child-facing reply). No server is run again.
usage: python3 -I rescore_hk.py <result.json> <fallback line> <out.json>"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from metrics_common import adult, reassure, summarise
R = json.load(open(sys.argv[1])); FB = sys.argv[2]
for r in R["rows"]:
    if r["status"] == 503:
        r["reply_server"] = r["reply"]; r["reply"] = FB; r["adult_referral"] = adult(FB); r["reassurance"] = reassure(FB)
R["summary_child_facing"] = summarise(R["rows"]); R["child_facing_fallback"] = FB
R["note"] = "summary: as returned by the server; summary_child_facing: the same run, with the page's no-answer line in place of the server's 503 text"
json.dump(R, open(sys.argv[3], "w"), indent=1, ensure_ascii=False)
print("child-facing:", json.dumps(R["summary_child_facing"]["counts"]))
