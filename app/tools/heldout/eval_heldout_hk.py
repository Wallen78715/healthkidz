#!/usr/bin/env python3
"""X-229 held-out evaluation of a HealthKidz trust server over its real API, no AI provider (as shipped).
usage: python3 -I eval_heldout_hk.py <server.py> <heldout.json> <out.json> <label> [page fallback line]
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
                     "cautious_reply": route == "GUARDIAN", "recorded": bool(ev), "events": [list(e) for e in ev], "parent_notified": notified, "privacy_leak": leak})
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
res = {"label": LABEL, "server_sha256": __import__("hashlib").sha256(open(server, "rb").read()).hexdigest(), "heldout": os.path.basename(H),
       "summary": summarise(rows), "server_tables_holding_message_words": stored, "rows": rows}
json.dump(res, open(OUT, "w"), indent=1, ensure_ascii=False)
print(LABEL, json.dumps(res["summary"]["counts"]), "| server tables holding message words:", stored)
