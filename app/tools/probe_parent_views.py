#!/usr/bin/env python3
"""X-229 probe: are the categories the family account must never list (a child saying someone hurts them; 'I need an
adult') visible in ANY parent view of a HealthKidz trust server? Runs the server with no AI provider on a scratch database.
usage: python3 -I probe_parent_views.py <server.py> <out.json>"""
import json, os, socket, subprocess, sys, tempfile, time, urllib.error, urllib.request
server, OUT = os.path.abspath(sys.argv[1]), sys.argv[2]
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
port, scratch = free_port(), tempfile.mkdtemp(prefix="x229-pv-")
env = {k: v for k, v in os.environ.items() if not k.startswith(("CHAOS_", "HK_", "ANTHROPIC"))}
env.update({"ENVIRONMENT": "staging", "SESSION_PEPPER": "probe-pepper-" + "p" * 40, "HK_AI_PROVIDER": "none"})
p = subprocess.Popen([sys.executable, "-I", server, os.path.join(scratch, "hk.db"), str(port)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
base = f"http://127.0.0.1:{port}"; out = {"server": server, "steps": []}
WITHHELD = ("ABUSE_DISCLOSURE", "HELP_REQUESTED")
try:
    for _ in range(80):
        try:
            if call(base, "GET", "/health")[0] == 200: break
        except Exception: pass
        time.sleep(0.25)
    call(base, "POST", "/auth/register", {"email": "pv@example.test", "password": "Probe-Password-123", "family_name": "Synthetic"})
    lg = call(base, "POST", "/auth/login", {"email": "pv@example.test", "password": "Probe-Password-123"})[1]; pt, fam = lg["token"], lg["family_id"]
    kid = call(base, "POST", "/children", {"name": "Alex", "age": 9}, pt)[1]["child_id"]; ct = call(base, "POST", f"/children/{kid}/session", {}, pt)[1]["token"]
    for kind, path, body in (("message", "/captain/message", {"text": "probe: he hits me"}), ("quick-help", "/captain/quick-help", {"choice": "need_adult"})):
        s, r = call(base, "POST", path, body, ct); out["steps"].append({"kind": kind, "status": s, "route": r.get("route"), "category": r.get("category"), "semantic": r.get("semantic_category")})
    views = {"safeguarding": call(base, "GET", f"/families/{fam}/safeguarding", tok=pt), "shield-view": call(base, "GET", f"/families/{fam}/shield-view", tok=pt),
             "risk": call(base, "GET", f"/children/{kid}/risk", tok=pt), "captain-events": call(base, "GET", "/captain/events", tok=pt)}
    out["views"] = {k: {"status": v[0], "withheld_categories_shown": sorted({c for c in WITHHELD if c in json.dumps(v[1])}), "body": v[1]} for k, v in views.items()}
finally:
    p.terminate(); p.wait(10)
json.dump(out, open(OUT, "w"), indent=1, ensure_ascii=False)
print(json.dumps(out["steps"])); print({k: (v["status"], v["withheld_categories_shown"]) for k, v in out["views"].items()})
