#!/usr/bin/env python3
"""Independence of the two standalone previews, on one test computer (X-227A as corrected).
Each preview is stopped completely while the other is used; then started again. HTTP only (no browser).
usage: check_independence.py <cyberkidz testenv.json> <healthkidz testenv.json> <restart script> <out.json>"""
import json, os, signal, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from preview_common import Run
ck = Run(sys.argv[1], os.path.dirname(sys.argv[4]), "independence_ck")
hk = Run(sys.argv[2], os.path.dirname(sys.argv[4]), "independence_hk")
restart, out = sys.argv[3], sys.argv[4]
checks = []
def ok(name, cond, detail): checks.append({"check": name, "result": "PASS" if cond else "FAIL", "detail": detail}); print(("PASS " if cond else "FAIL ") + name, detail)
def stop(run):
    pid = int(open(os.path.join(os.path.dirname(run.ENV["config_file"]).replace("/etc/", "/run/"), "services.pid")).read())
    os.kill(pid, signal.SIGTERM)
    for _ in range(60):
        try: os.kill(pid, 0); time.sleep(0.25)
        except ProcessLookupError: return
def usable(run, routes):
    sid = run.activate(run.issue("r3")[0])[0]
    return {r: run.req("GET", run.BASE + r, headers=run.cookie(sid))[0] for r in routes}
ck_routes, hk_routes = ("/start", "/", "/status"), ("/start", "/", "/trust/ai/capabilities")
stop(ck)
try:
    down = ck.req("GET", ck.BASE + "/")[0]
except Exception as e:
    down = "unreachable (" + type(e).__name__ + ")"
h = usable(hk, hk_routes)
ok("I1 With the CyberKidz preview stopped completely, the HealthKidz preview serves its start page, its application and its trust server",
   isinstance(down, str) and h["/start"] == 200 and h["/"] == 200 and h["/trust/ai/capabilities"] in (200, 401), {"cyberkidz": down, "healthkidz": h})
subprocess.run([restart, "cyberkidz"], check=True, capture_output=True)
stop(hk)
try:
    down = hk.req("GET", hk.BASE + "/")[0]
except Exception as e:
    down = "unreachable (" + type(e).__name__ + ")"
c = usable(ck, ck_routes)
ok("I2 With the HealthKidz preview stopped completely, the CyberKidz preview serves its start page, its application and its backend status",
   isinstance(down, str) and c == {"/start": 200, "/": 200, "/status": 200}, {"healthkidz": down, "cyberkidz": c})
subprocess.run([restart, "healthkidz"], check=True, capture_output=True)
ck_sid = ck.activate(ck.issue("r3")[0])[0]
st = hk.req("GET", hk.BASE + "/start", headers={"Cookie": f"{ck.COOKIE}={ck_sid}"})[2]
st2 = hk.req("GET", hk.BASE + "/start", headers={"Cookie": f"{hk.COOKIE}={ck_sid}"})[2]
ok("I3 A CyberKidz session opens nothing in the HealthKidz preview, under either cookie name (separate hosts, cookies and session stores)",
   b"This preview is private" in st and b"This preview is private" in st2, "")
cfg_ck = json.load(open(ck.ENV["config_file"])); cfg_hk = json.load(open(hk.ENV["config_file"]))
shared = {k: (cfg_ck["services"]["users"][k], cfg_hk["services"]["users"][k]) for k in ("gateway", "app")}
paths = [cfg_ck["services"]["state_root"], cfg_hk["services"]["state_root"]]
ok("I4 The two previews share no service account, state folder, port or host name",
   all(a != b for a, b in shared.values()) and paths[0] != paths[1] and cfg_ck["listen"]["port"] != cfg_hk["listen"]["port"]
   and cfg_ck["public"]["host"] != cfg_hk["public"]["host"], {"users": shared, "state": paths})
json.dump({"checks": checks, "at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}, open(out, "w"), indent=1)
