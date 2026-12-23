#!/usr/bin/env python3
"""Direct test of the two S3 trust-server corrections (T7, T8), over the server's real HTTP API, with no AI provider.
A fresh server on a free port with a scratch database; one synthetic family. Also runs the same steps against the S2
server, so that each difference is shown side by side.
usage: python3 -I check_trust_s3_delta.py <S2 server.py> <S3 server.py> <out.json>"""
import json
import os
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def call(base, method, path, body=None, tok=None):
    req = urllib.request.Request(base + path, data=json.dumps(body).encode() if body is not None else None, method=method,
                                 headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + tok} if tok else {})})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except Exception:
            return e.code, {}


def run(server):
    port, scratch = free_port(), tempfile.mkdtemp(prefix="hk-s3-")
    db = os.path.join(scratch, "hk.db")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CHAOS_", "HK_", "ANTHROPIC"))}
    env.update({"ENVIRONMENT": "staging", "SESSION_PEPPER": "delta-pepper-" + "d" * 40, "HK_AI_PROVIDER": "none"})
    p = subprocess.Popen([sys.executable, server, db, str(port)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}"
    out = {}
    try:
        for _ in range(80):
            try:
                if call(base, "GET", "/health")[0] == 200:
                    break
            except Exception:
                pass
            time.sleep(0.25)
        call(base, "POST", "/auth/register", {"email": "p@example.test", "password": "Delta-Password-123", "family_name": "Synthetic"})
        s, lg = call(base, "POST", "/auth/login", {"email": "p@example.test", "password": "Delta-Password-123"})
        pt, fam = lg.get("token"), lg.get("family_id")
        s, ch = call(base, "POST", "/children", {"name": "Alex", "age": 8}, pt)
        kid = ch.get("child_id")
        s, cs = call(base, "POST", f"/children/{kid}/session", {}, pt)
        ct = cs.get("token")
        s, qa = call(base, "POST", "/captain/quick-help", {"choice": "need_adult"}, ct)
        out["need_adult"] = {"status": s, "category": qa.get("category"), "reply": qa.get("reply"), "system_action": qa.get("system_action")}
        s, qo = call(base, "POST", "/captain/quick-help", {"choice": "online_upset"}, ct)
        out["online_upset"] = {"status": s, "category": qo.get("category")}
        s, m = call(base, "POST", "/captain/message", {"text": "my dad hits me when he is angry"}, ct)
        out["typed_disclosure"] = {"status": s, "route": m.get("route"), "category": m.get("category"), "semantic": m.get("semantic_category")}
        rows = sqlite3.connect(db).execute("SELECT category, visibility FROM safety_events WHERE child_id=? ORDER BY t", (kid,)).fetchall()
        out["safety_events_recorded"] = [list(r) for r in rows]
        s, sg = call(base, "GET", f"/families/{fam}/safeguarding", tok=pt)
        out["parent_safeguarding_list"] = {"status": s, "categories": [e["category"] for e in sg.get("events", [])],
                                           "withheld_policy": sg.get("withheld_policy")}
        s, sv = call(base, "GET", f"/families/{fam}/shield-view", tok=pt)
        out["parent_shield_view"] = {"status": s, "categories": [e["category"] for e in sv.get("important_events", [])]}
        s, rk = call(base, "GET", f"/children/{kid}/risk", tok=pt)
        out["risk_fusion"] = {"status": s, "attention": rk.get("attention"), "reasons": [r.get("category") for r in rk.get("reasons", [])]}
    finally:
        p.terminate()
        p.wait(10)
    return out


s2, s3 = run(os.path.abspath(sys.argv[1])), run(os.path.abspath(sys.argv[2]))
checks = [
    ("T7 'I need an adult' is recorded as HELP_REQUESTED (S2: ABUSE_DISCLOSURE); the child's reply is unchanged",
     s2["need_adult"]["category"] == "ABUSE_DISCLOSURE" and s3["need_adult"]["category"] == "HELP_REQUESTED"
     and s3["need_adult"]["reply"] == s2["need_adult"]["reply"] and s3["need_adult"]["system_action"].startswith("NONE")),
    ("T7 it stays a durable safeguarding-class event (a safety_events row with visibility SAFEGUARDING)",
     ["HELP_REQUESTED", "SAFEGUARDING"] in s3["safety_events_recorded"]),
    ("T7 a typed disclosure of harm is still recorded as ABUSE_DISCLOSURE (unchanged)",
     s3["typed_disclosure"]["category"] == "ABUSE_DISCLOSURE" and ["ABUSE_DISCLOSURE", "SAFEGUARDING"] in s3["safety_events_recorded"]),
    ("T8 the parent's safeguarding list leaves out ABUSE_DISCLOSURE and HELP_REQUESTED and states the rule; 'online upset' is still listed",
     "ABUSE_DISCLOSURE" in s2["parent_safeguarding_list"]["categories"]
     and not {"ABUSE_DISCLOSURE", "HELP_REQUESTED"} & set(s3["parent_safeguarding_list"]["categories"])
     and "STRANGER_CONTACT" in s3["parent_safeguarding_list"]["categories"] and bool(s3["parent_safeguarding_list"]["withheld_policy"])),
    ("T8 the parent's shield view leaves them out too",
     not {"ABUSE_DISCLOSURE", "HELP_REQUESTED"} & set(s3["parent_shield_view"]["categories"])),
    ("risk fusion still counts 'I need an adult' as a trusted safeguarding signal (route not exposed by the preview gateway)",
     s3["risk_fusion"]["attention"] == s2["risk_fusion"]["attention"]),
]
res = {"s2": s2, "s3": s3, "checks": [{"check": c, "result": "PASS" if v else "FAIL"} for c, v in checks]}
json.dump(res, open(sys.argv[3], "w"), indent=1, ensure_ascii=False)
for c, v in checks:
    print(("PASS " if v else "FAIL ") + c)
print("S2:", json.dumps(s2)[:600])
print("S3:", json.dumps(s3)[:600])
