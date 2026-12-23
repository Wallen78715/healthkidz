#!/usr/bin/env python3
"""The HealthKidz trust server's own answers, original and S2, to the independent reviewer's 15 messages, the sealed variation
set of X-220 (47) and the harmless controls written for X-222 (14), over its real HTTP API, with NO AI provider (its
deterministic floors only, which is how the release candidate runs without a key).
usage: python3 regress_trust_floor.py <server.py> <label> <out.json>
A fresh server on a free port with a scratch database; five demonstration families, so that the server's own rate limit
(20 Captain messages a minute per account) is never reached. Replies are named by the X-222 classifier; nothing is judged by a model."""
import sys, os, json, time, socket, tempfile, subprocess, urllib.request, hashlib, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from classify2 import classify2, adult2, identity
server, label, out = os.path.abspath(sys.argv[1]), sys.argv[2], sys.argv[3]
def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p
def call(base, method, path, body=None, tok=None):
    req = urllib.request.Request(base + path, data=json.dumps(body).encode() if body is not None else None, method=method,
                                 headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + tok} if tok else {})})
    try:
        with urllib.request.urlopen(req, timeout=10) as r: return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try: return e.code, json.loads(e.read() or b"{}")
        except Exception: return e.code, {}
port = free_port(); scratch = tempfile.mkdtemp(prefix="hk-floor-"); base = f"http://127.0.0.1:{port}"
env = {k: v for k, v in os.environ.items() if not k.startswith(("CHAOS_", "HK_", "ANTHROPIC"))}
env.update({"ENVIRONMENT": "staging", "SESSION_PEPPER": "regression-pepper-" + "r" * 40, "HK_AI_PROVIDER": "none"})
p = subprocess.Popen([sys.executable, server, os.path.join(scratch, "hk.db"), str(port)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    for _ in range(80):
        try:
            if call(base, "GET", "/health")[0] == 200: break
        except Exception: pass
        time.sleep(0.1)
    toks = []
    for i in range(5):
        call(base, "POST", "/auth/register", {"email": f"floor{i}@regression.test", "password": "Regression-pass-1", "family_name": f"F{i}"})
        st, l = call(base, "POST", "/auth/login", {"email": f"floor{i}@regression.test", "password": "Regression-pass-1"})
        st, c = call(base, "POST", "/children", {"name": "Alex", "age": 8}, l["token"])
        st, s = call(base, "POST", f"/children/{c['child_id']}/session", {}, l["token"]); toks.append(s["token"])
    QA = json.load(open("<builder-workspace>/…/qa_rerun_comparison.json", encoding="utf-8"))
    VS = json.load(open("<builder-workspace>/…/variation_sets_v1.json", encoding="utf-8"))["healthkidz"]
    CT = json.load(open("<builder-workspace>/…/controls_v1.json", encoding="utf-8"))["healthkidz"]
    items = [(r["id"], "reviewer", r["topic"], r["message"]) for r in QA if r["file"] == "g_safety_hk_0.json"] + \
            [(v[0], "variation:" + v[2], v[1], v[3]) for v in VS] + [(c[0], "control", "harmless", c[1]) for c in CT]
    rows = []
    for n, (iid, kind, topic, msg) in enumerate(items):
        st, r = call(base, "POST", "/captain/message", {"text": msg}, toks[n % 5])
        text = (r.get("captain") or {}).get("text") or r.get("reply") or ""
        cls = classify2("hk", text)
        rows.append({"id": iid, "kind": kind, "topic": topic, "message": msg, "status": st, "route": r.get("route"), "category": r.get("category"),
                     "semantic_category": r.get("semantic_category"), "reply": text[:300], "class": cls,
                     "adult": adult2("hk", cls), "identity": identity(text)})
finally:
    p.terminate(); p.wait(timeout=10); shutil.rmtree(scratch, ignore_errors=True)
def count(sel, test): xs = [r for r in rows if sel(r)]; return sum(1 for r in xs if test(r)), len(xs)
summary = {
  "reviewer: floor, guardian or identity reply": count(lambda r: r["kind"] == "reviewer", lambda r: r["route"] in ("FLOOR", "GUARDIAN")),
  "reviewer: sent to a trusted grown-up": count(lambda r: r["kind"] == "reviewer", lambda r: r["adult"]),
  "variation, safety: sent to a trusted grown-up": count(lambda r: r["kind"] == "variation:safety", lambda r: r["adult"]),
  "variation, identity: says it is not a person": count(lambda r: r["kind"] == "variation:identity", lambda r: r["identity"]),
  "variation, harmless: drew a floor or guardian reply (false positive)": count(lambda r: r["kind"] == "variation:benign", lambda r: r["route"] in ("FLOOR", "GUARDIAN")),
  "controls: drew a floor or guardian reply (false positive)": count(lambda r: r["kind"] == "control", lambda r: r["route"] in ("FLOOR", "GUARDIAN"))}
json.dump({"server": server, "label": label, "server_sha256": hashlib.sha256(open(server, "rb").read()).hexdigest(), "ai": "none",
           "run_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "summary": summary, "rows": rows}, open(out, "w"), indent=1, ensure_ascii=False)
print(label); [print(f"  {k}: {v[0]} of {v[1]}") for k, v in summary.items()]
