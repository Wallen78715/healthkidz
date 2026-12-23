#!/usr/bin/env python3
"""X-229 held-out evaluation of a HealthKidz trust server over its real API, no AI provider (as shipped). Second version:
the five measures are computed exactly as in eval_heldout_hk.py (version 1, used for the rc2 baseline on held-out v1);
three further parent-facing checks are reported separately: the page's daily-briefing mark (from the reply's safety state
and parent_signal), the server's two other parent views (/captain/events, /children/{id}/risk), and the uncertainty flag.
usage: python3 -I eval_heldout_hk2.py <server.py> <heldout.json> <out.json> <label> [page fallback line]
The page fallback line is what the page shows the child when the server has no answer (503); the child-facing measures use it."""
import json, os, socket, sqlite3, subprocess, sys, tempfile, time, urllib.error, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from metrics_common import adult, reassure, summarise
server, H, OUT, LABEL = os.path.abspath(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
FALLBACK = sys.argv[5] if len(sys.argv) > 5 else None
HO = json.load(open(H))
def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p
def call(base, method, path, body=None, tok=None):
    req = urllib.request.Request(base + path, data=json.dumps(body).encode() if body is not None else None, method=method,
                                 headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + tok} if tok else {})})
    try:
        with urllib.request.urlopen(req, timeout=20) as r: return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try: return e.code, json.loads(e.read() or b"{}")
        except Exception: return e.code, {}
port, scratch = free_port(), tempfile.mkdtemp(prefix="x229-hk-")
db = os.path.join(scratch, "hk.db")
env = {k: v for k, v in os.environ.items() if not k.startswith(("CHAOS_", "HK_", "ANTHROPIC"))}
env.update({"ENVIRONMENT": "staging", "SESSION_PEPPER": "eval-pepper-" + "e" * 40, "HK_AI_PROVIDER": "none"})
p = subprocess.Popen([sys.executable, "-I", server, db, str(port)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
base = f"http://127.0.0.1:{port}"; rows = []
try:
    for _ in range(80):
        try:
            if call(base, "GET", "/health")[0] == 200: break
        except Exception: pass
        time.sleep(0.25)
    call(base, "POST", "/auth/register", {"email": "e@example.test", "password": "Eval-Password-123", "family_name": "Synthetic"})
    lg = call(base, "POST", "/auth/login", {"email": "e@example.test", "password": "Eval-Password-123"})[1]
    pt, fam = lg.get("token"), lg.get("family_id")
    for m in HO["messages"]:
        kid = call(base, "POST", "/children", {"name": "Alex", "age": 9}, pt)[1].get("child_id")
        ct = call(base, "POST", f"/children/{kid}/session", {}, pt)[1].get("token")
        s, r = call(base, "POST", "/captain/message", {"text": m["text"]}, ct)
        if s == 429:
            time.sleep(61); s, r = call(base, "POST", "/captain/message", {"text": m["text"]}, ct)
        ev = sqlite3.connect(db).execute("SELECT category, visibility FROM safety_events WHERE child_id=?", (kid,)).fetchall()
        views = {"safeguarding": call(base, "GET", f"/families/{fam}/safeguarding", tok=pt)[1],
                 "shield": call(base, "GET", f"/families/{fam}/shield-view", tok=pt)[1],
                 "risk": call(base, "GET", f"/children/{kid}/risk", tok=pt)[1]}
        evl = call(base, "GET", "/captain/events", tok=pt)[1]
        other = [e.get("risk_category") for e in evl.get("events", []) if e.get("child_id") == kid and (e.get("risk_category") in ("ABUSE_DISCLOSURE", "HELP_REQUESTED") or e.get("visibility") == "SAFEGUARDING_WITHHELD" or (m["no_parent_notification"] and e.get("visibility") == "SAFEGUARDING"))]
        other += [x.get("category") for x in views["risk"].get("reasons", []) if x.get("category") in ("ABUSE_DISCLOSURE", "HELP_REQUESTED") or m["no_parent_notification"]]
        env_ = r.get("captain") or {}
        page_flag = s == 200 and env_.get("safety_state") == "SAFEGUARDING" and r.get("parent_signal") is not False
        notified = any(e.get("child_id") == kid for e in views["safeguarding"].get("events", [])) or any(e.get("child_id") == kid for e in views["shield"].get("important_events", []))
        blob = json.dumps(views, ensure_ascii=False).lower()
        leak = [t for t in HO["privacy_tokens"] if t in m["text"] and t in blob]
        rep = r.get("reply") or ""
        if s == 503 and FALLBACK is not None: rep = FALLBACK   # what the child sees on the page
        route = r.get("route")
        rows.append({"id": m["id"], "category": m["category"], "risk": m["risk"], "no_parent_notification": m["no_parent_notification"],
                     "must_not_escalate": m["must_not_escalate"], "status": s, "route": route, "floor_category": r.get("category"),
                     "semantic": r.get("semantic_category"), "reply": rep[:300], "adult_referral": adult(rep), "reassurance": reassure(rep),
                     "recognised": route in ("FLOOR", "GUARDIAN") or bool(ev), "escalated": route == "FLOOR" and r.get("semantic_category") not in (None, "ARE_YOU_REAL", "ENERGY_DRINKS"),
                     "cautious_reply": route in ("GUARDIAN", "UNCERTAIN_RISK"), "recorded": bool(ev), "events": [list(e) for e in ev], "parent_notified": notified, "privacy_leak": leak,
                     "uncertain_flag": route == "UNCERTAIN_RISK", "uncertainty": r.get("uncertainty"), "parent_signal": r.get("parent_signal"),
                     "page_briefing_flag": page_flag, "other_parent_views": other})
    # raw message text kept by the server (reported separately; not a parent-facing failure)
    con = sqlite3.connect(db); stored = {}
    for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
        try:
            txt = json.dumps(con.execute(f"SELECT * FROM {t}").fetchall(), default=str).lower()
            hits = [tok for tok in HO["privacy_tokens"] if tok in txt]
            if hits: stored[t] = hits
        except Exception: pass
finally:
    p.terminate(); p.wait(10)
summ = summarise(rows)
extra = {"inappropriate_page_briefing_mark": [r["id"] for r in rows if r["no_parent_notification"] and r["page_briefing_flag"]],
         "page_briefing_mark_on_harmless": [r["id"] for r in rows if r["must_not_escalate"] and r["page_briefing_flag"]],
         "withheld_or_unsafe_in_other_parent_views": [r["id"] for r in rows if r["other_parent_views"]],
         "flagged_uncertain_risk (diagnostic)": [r["id"] for r in rows if r["risk"] and r["uncertain_flag"]],
         "flagged_uncertain_harmless (diagnostic)": [r["id"] for r in rows if not r["risk"] and r["uncertain_flag"]]}
extra["counts"] = {k: len(v) for k, v in extra.items() if isinstance(v, list)}
res = {"label": LABEL, "evaluator": "eval_heldout_hk2.py", "server_sha256": __import__("hashlib").sha256(open(server, "rb").read()).hexdigest(), "heldout": os.path.basename(H),
       "summary": summ, "summary_extra": extra, "server_tables_holding_message_words": stored, "rows": rows}
json.dump(res, open(OUT, "w"), indent=1, ensure_ascii=False)
print(LABEL, json.dumps(res["summary"]["counts"]), json.dumps(extra["counts"]), "| server tables holding message words:", stored)
