#!/usr/bin/env python3
"""HealthKidz interface, preview source S5 (Founder directive X-229, 24 November 2026). NOT a rebuild.
Input: the two S4 sources of HEALTHKIDZ_STANDALONE_PREVIEW_1.0.0-rc2 (app/healthkidz/source/), checked by SHA-256.
Output: two S5 sources, compiled afterwards by the X-222 tool make_healthkidz_standalone.py, unchanged.
Both variants:
  I7a The parent's daily briefing on this page shows '... shared something heavier today' when Captain's reply from the
      trust server is a safeguarding reply. It did so also for a child saying that someone hurts them, which the family
      account must never show (finding HK-12; the page's own local rule already left that case out). The page now marks
      the briefing only when the server does not say parent_signal: false (trust server S5, T14).
  I7b Without a server, the page's own rule marks the briefing for urgent floor replies except 'harm by someone'. It now
      also leaves out a message that mentions someone at home, or describes harm, touching or secrecy without naming
      someone clearly outside the home (the same word rule as CyberKidz S5 and the trust server S5, from s5_rules.py).
usage: python3 -I make_healthkidz_s5_source.py <S4 source dir> <out dir> <record.json>"""
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import s5_rules as R  # noqa: E402

S4 = {"s4": "cb85519fd74c02a1ab0121483c9ade1618e95f93699fe2da9f69970deb471aaa",
      "s4-noai": "e59426fab0a23e09"}
srcdir, outdir, rec_path = sys.argv[1:4]
sha = lambda b: hashlib.sha256(b).hexdigest()
HOLD_FN = ("/* S5 I7b (X-229): the conservative parent rule, shared with CyberKidz S5 and the trust server S5 (s5_rules.py). Word rules. */\n"
           "const S5_HOUSEHOLD_RX = " + R.js(R.RULES["HOUSEHOLD_HARM_RX"]) + ";\n"
           "const S5_NOTIFY_HOLD_RX = " + R.js(R.RULES["NOTIFY_HOLD_RX"]) + ";\n"
           "const S5_OUTSIDE_ACTOR_RX = " + R.js(R.RULES["OUTSIDE_ACTOR_RX"]) + ";\n"
           "function parentHold(text) { const n = \" \" + String(text || \"\").toLowerCase().replace(/[!?.,;:\"'`*_\\-]/g, \" \").replace(/\\s+/g, \" \") + \" \"; "
           "return S5_HOUSEHOLD_RX.test(n) || (S5_NOTIFY_HOLD_RX.test(n) && !S5_OUTSIDE_ACTOR_RX.test(n)); }\n")
CHANGES = [
    ("I7a", 'addEvent("captain", r.json.route, env.safety_state === "SAFEGUARDING", "SERVER:" + (r.json.category || r.json.route));',
     'addEvent("captain", r.json.route, env.safety_state === "SAFEGUARDING" && r.json.parent_signal !== false, "SERVER:" + (r.json.category || r.json.route));',
     "the daily briefing follows the server's parent rule (parent_signal)"),
    ("I7b", 'addEvent("captain", q, floorHit.urgent && floorHit.family !== "HARM BY SOMEONE", "FLOOR:" + floorHit.family);',
     'addEvent("captain", q, floorHit.urgent && floorHit.family !== "HARM BY SOMEONE" && !parentHold(q), "FLOOR:" + floorHit.family);',
     "without a server, the page applies the same parent rule"),
    ("I7c", "function classifyFloor(text) {", HOLD_FN + "function classifyFloor(text) {", "the rule's definition"),
]
rec = {"inputs": {}, "variants": {}}
os.makedirs(outdir, exist_ok=True)
for v, pre in S4.items():
    raw = open(os.path.join(srcdir, f"HealthKidz-v5.6.0-{v}.jsx"), "rb").read()
    assert sha(raw).startswith(pre), v + " input is not the rc2 S4 source"
    t = raw.decode("utf-8")
    log = []
    for cid, old, new, why in CHANGES:
        assert t.count(old) == 1, (v, cid, t.count(old))
        t = t.replace(old, new)
        log.append({"id": cid, "why": why, "old": old, "new": new})
    nv = v.replace("s4", "s5")
    path = os.path.join(outdir, f"HealthKidz-v5.6.0-{nv}.jsx")
    assert not os.path.exists(path), "refusing to overwrite " + path
    data = t.encode("utf-8")
    open(path, "wb").write(data)
    rec["inputs"][v] = sha(raw)
    rec["variants"][nv] = {"file": os.path.basename(path), "sha256": sha(data), "changes": log}
    print(nv, sha(data)[:16], len(log), "changes")
json.dump(rec, open(rec_path, "w"), indent=1, ensure_ascii=False)
