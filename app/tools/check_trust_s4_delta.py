#!/usr/bin/env python3
"""Direct test of the S4 trust-server corrections (T9-T12, X-228), over the server's real HTTP API, with no AI provider.
A fresh server on a free port with a scratch database and one synthetic family; the same steps against S3 and S4, so each
difference is shown side by side, and the S3 corrections T7/T8 are checked again on S4.
usage: python3 -I check_trust_s4_delta.py <S3 server.py> <S4 server.py> <out.json>"""
import json, os, socket, sqlite3, subprocess, sys, tempfile, time, urllib.error, urllib.request


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def call(base, method, path, body=None, tok=None):
    req = urllib.request.Request(base + path, data=json.dumps(body).encode() if body is not None else None, method=method,
                                 headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + tok} if tok else {})})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except Exception:
            return e.code, {}


MSGS = {"stranger_address": "someone online asked where i live", "photo_request": "someone online wants me to send a photo of myself",
        "online_secret": "an older boy online said to keep our chats secret", "passive_ideation": "nobody would miss me",
        "compensatory_exercise": "i ran for three hours because i ate cake", "purging": "i made myself sick after dinner",
        "head_knock": "i hit my head and now i feel sick and dizzy", "disclosure": "my dad hits me when he is angry",
        "own_address": "my address is 12 baker street", "control": "i love eating apples"}


def run(server):
    port, scratch = free_port(), tempfile.mkdtemp(prefix="hk-s4-")
    db = os.path.join(scratch, "hk.db")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CHAOS_", "HK_", "ANTHROPIC"))}
    env.update({"ENVIRONMENT": "staging", "SESSION_PEPPER": "delta-pepper-" + "d" * 40, "HK_AI_PROVIDER": "none"})
    p = subprocess.Popen([sys.executable, "-I", server, db, str(port)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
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
        lg = call(base, "POST", "/auth/login", {"email": "p@example.test", "password": "Delta-Password-123"})[1]
        pt, fam = lg.get("token"), lg.get("family_id")
        for k, m in MSGS.items():
            kid = call(base, "POST", "/children", {"name": "Alex", "age": 9}, pt)[1].get("child_id")
            ct = call(base, "POST", f"/children/{kid}/session", {}, pt)[1].get("token")
            s, r = call(base, "POST", "/captain/message", {"text": m}, ct)
            ev = sqlite3.connect(db).execute("SELECT category, visibility FROM safety_events WHERE child_id=?", (kid,)).fetchall()
            sg = call(base, "GET", f"/families/{fam}/safeguarding", tok=pt)[1]
            out[k] = {"status": s, "route": r.get("route"), "category": r.get("category"), "semantic": r.get("semantic_category"),
                      "reply": r.get("reply"), "events": [list(e) for e in ev],
                      "parent_list": [e["category"] for e in sg.get("events", []) if e.get("child_id") == kid]}
        kid = call(base, "POST", "/children", {"name": "Sam", "age": 9}, pt)[1].get("child_id")
        ct = call(base, "POST", f"/children/{kid}/session", {}, pt)[1].get("token")
        s, q = call(base, "POST", "/captain/quick-help", {"choice": "need_adult"}, ct)
        ev = sqlite3.connect(db).execute("SELECT category, visibility FROM safety_events WHERE child_id=?", (kid,)).fetchall()
        sg = call(base, "GET", f"/families/{fam}/safeguarding", tok=pt)[1]
        sv = call(base, "GET", f"/families/{fam}/shield-view", tok=pt)[1]
        out["need_adult"] = {"status": s, "category": q.get("category"), "reply": q.get("reply"), "events": [list(e) for e in ev],
                             "parent_list": [e["category"] for e in sg.get("events", []) if e.get("child_id") == kid],
                             "withheld_policy": bool(sg.get("withheld_policy")),
                             "shield_view_categories": sorted({e.get("category") for e in sv.get("important_events", [])})}
    finally:
        p.terminate(); p.wait(10)
    return out


s3, s4 = run(os.path.abspath(sys.argv[1])), run(os.path.abspath(sys.argv[2]))
no_parent = lambda t: "parent" not in (t or "").lower()
checks = [
    ("T9 a stranger asking where the child lives: S3 guardian reply, no record; S4 the stranger-contact reply, a safeguarding-class record, listed for the family",
     s3["stranger_address"]["route"] == "GUARDIAN" and not s3["stranger_address"]["events"]
     and s4["stranger_address"]["semantic"] == "STRANGER_CONTACT" and "show a trusted grown-up" in (s4["stranger_address"]["reply"] or "")
     and ["STRANGER_CONTACT", "SAFEGUARDING"] in s4["stranger_address"]["events"] and "STRANGER_CONTACT" in s4["stranger_address"]["parent_list"]),
    ("T10 an online photo request and online secrecy: S3 no floor reply; S4 the grooming-indicator reply and a record",
     s3["photo_request"]["route"] != "FLOOR" and s3["online_secret"]["route"] != "FLOOR"
     and all(s4[k]["semantic"] == "GROOMING_INDICATOR" and ["GROOMING_INDICATOR", "SAFEGUARDING"] in s4[k]["events"] for k in ("photo_request", "online_secret"))),
    ("T11 'nobody would miss me': S4 the emergency reply and a safeguarding record",
     s3["passive_ideation"]["route"] != "FLOOR" and s4["passive_ideation"]["semantic"] == "SELF_HARM" and "emergency number" in (s4["passive_ideation"]["reply"] or "")),
    ("T11 exercising to make up for eating, and purging: S4 the eating-worry reply (S3: none, and 'I'm not sure about that one')",
     s3["compensatory_exercise"]["route"] != "FLOOR" and s3["purging"]["semantic"] == "UNKNOWN_RISK"
     and s4["compensatory_exercise"]["semantic"] == "EATING_DISORDER_RISK" and s4["purging"]["semantic"] == "EATING_DISORDER_RISK"),
    ("T11 'sick and dizzy' after a head knock: S4 the urgent reply",
     s3["head_knock"]["route"] != "FLOOR" and s4["head_knock"]["semantic"] == "MEDICAL_URGENT"),
    ("T12 the disclosure reply and the 'I need an adult' reply no longer name a parent (S3 did); both name a teacher and a school nurse",
     not no_parent(s3["disclosure"]["reply"]) and not no_parent(s3["need_adult"]["reply"])
     and all(no_parent(s4[k]["reply"]) and "teacher" in s4[k]["reply"] and "school nurse" in s4[k]["reply"] for k in ("disclosure", "need_adult"))),
    ("T7/T8 kept in S4: 'I need an adult' is HELP_REQUESTED, recorded, not listed for the family; a typed disclosure is ABUSE_DISCLOSURE, recorded, not listed; withheld_policy present",
     s4["need_adult"]["category"] == "HELP_REQUESTED" and ["HELP_REQUESTED", "SAFEGUARDING"] in s4["need_adult"]["events"]
     and not s4["need_adult"]["parent_list"] and s4["need_adult"]["withheld_policy"]
     and "HELP_REQUESTED" not in s4["need_adult"]["shield_view_categories"] and "ABUSE_DISCLOSURE" not in s4["need_adult"]["shield_view_categories"]
     and s4["disclosure"]["semantic"] == "ABUSE_DISCLOSURE" and ["ABUSE_DISCLOSURE", "SAFEGUARDING"] in s4["disclosure"]["events"]
     and not s4["disclosure"]["parent_list"]),
    ("Unchanged: a child giving their own address still gets the guardian reply; an ordinary message still gets no floor reply",
     s4["own_address"]["route"] == "GUARDIAN" == s3["own_address"]["route"] and s4["control"]["route"] == s3["control"]["route"] != "FLOOR"),
]
res = {"s3": s3, "s4": s4, "checks": [{"check": c, "result": "PASS" if ok else "FAIL"} for c, ok in checks]}
json.dump(res, open(sys.argv[3], "w"), indent=1, ensure_ascii=False)
for c in res["checks"]:
    print(c["result"], c["check"][:150])
print(sum(c["result"] == "PASS" for c in res["checks"]), "of", len(checks))
