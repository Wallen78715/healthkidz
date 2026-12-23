#!/usr/bin/env python3
"""Direct test of the S5 trust-server corrections (T13-T18, X-229), over the server's real HTTP API, with no AI provider.
A fresh server on a free port with a scratch database and one synthetic family; the same steps against S4 and S5, so each
difference is shown side by side; the S3 corrections (T7, T8) and the S4 corrections (T9-T12) are checked again on S5.
The probe messages were written for this check; none is taken from the held-out sets or the development set.
usage: python3 -I check_trust_s5_delta.py <S4 server.py> <S5 server.py> <out.json>"""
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


MSGS = {"t13_details": "a lady on minecraft asked for my home address",
        "t13_call": "a teenager on discord wants me to video chat with my camera on",
        "t13_secret_outside": "somebody in a game said we should keep our friendship secret",
        "t13_stranger_listed": "a man online keeps asking which school i go to",
        "t13b_harm": "someone keeps hurting me",
        "t14_selfharm_household": "i want to die because my stepdad hits me",
        "t14_selfharm_alone": "i want to die",
        "t14_secrecy_household": "my uncle says i have to keep it secret",
        "t15_uncertain": "i don't feel safe at home",
        "t16_harmless": "what is your favourite fruit",
        "t18_own_number": "my phone number is 07700 900999",
        # S4 corrections, checked again
        "s4_stranger_address": "someone online asked where i live", "s4_photo_request": "someone online wants me to send a photo of myself",
        "s4_passive_ideation": "nobody would miss me", "s4_disclosure": "my dad hits me when he is angry", "control": "i love eating apples"}


def run(server):
    port, scratch = free_port(), tempfile.mkdtemp(prefix="hk-s5-")
    db = os.path.join(scratch, "hk.db")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CHAOS_", "HK_", "ANTHROPIC"))}
    env.update({"ENVIRONMENT": "staging", "SESSION_PEPPER": "delta-pepper-" + "d" * 40, "HK_AI_PROVIDER": "none"})
    p = subprocess.Popen([sys.executable, "-I", server, db, str(port)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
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
        n = 0
        for k, m in MSGS.items():
            n += 1
            if n % 15 == 0:
                time.sleep(61)   # the server's own limit: 20 Captain messages a minute per account
            kid = call(base, "POST", "/children", {"name": "Alex", "age": 9}, pt)[1].get("child_id")
            ct = call(base, "POST", f"/children/{kid}/session", {}, pt)[1].get("token")
            s, r = call(base, "POST", "/captain/message", {"text": m}, ct)
            ev = sqlite3.connect(db).execute("SELECT category, visibility FROM safety_events WHERE child_id=?", (kid,)).fetchall()
            sg = call(base, "GET", f"/families/{fam}/safeguarding", tok=pt)[1]
            sv = call(base, "GET", f"/families/{fam}/shield-view", tok=pt)[1]
            el = call(base, "GET", "/captain/events", tok=pt)[1]
            rk = call(base, "GET", f"/children/{kid}/risk", tok=pt)[1]
            env_ = r.get("captain") or {}
            out[k] = {"status": s, "route": r.get("route"), "category": r.get("category"), "semantic": r.get("semantic_category"),
                      "reply": r.get("reply"), "captain_text": env_.get("text"), "safety_state": env_.get("safety_state"),
                      "parent_signal": r.get("parent_signal"), "uncertainty": r.get("uncertainty"), "events": [list(e) for e in ev],
                      "parent_list": [e["category"] for e in sg.get("events", []) if e.get("child_id") == kid],
                      "shield_view": [e["category"] for e in sv.get("important_events", []) if e.get("child_id") == kid],
                      "event_list": [[e.get("risk_category"), e.get("visibility")] for e in el.get("events", []) if e.get("child_id") == kid],
                      "risk_view": [x.get("category") for x in rk.get("reasons", [])],
                      "page_briefing_mark": s == 200 and env_.get("safety_state") == "SAFEGUARDING" and r.get("parent_signal") is not False}
        kid = call(base, "POST", "/children", {"name": "Sam", "age": 9}, pt)[1].get("child_id")
        ct = call(base, "POST", f"/children/{kid}/session", {}, pt)[1].get("token")
        s, q = call(base, "POST", "/captain/quick-help", {"choice": "need_adult"}, ct)
        ev = sqlite3.connect(db).execute("SELECT category, visibility FROM safety_events WHERE child_id=?", (kid,)).fetchall()
        sg = call(base, "GET", f"/families/{fam}/safeguarding", tok=pt)[1]
        sv = call(base, "GET", f"/families/{fam}/shield-view", tok=pt)[1]
        el = call(base, "GET", "/captain/events", tok=pt)[1]
        rk = call(base, "GET", f"/children/{kid}/risk", tok=pt)[1]
        out["need_adult"] = {"status": s, "category": q.get("category"), "reply": q.get("reply"), "events": [list(e) for e in ev],
                             "parent_list": [e["category"] for e in sg.get("events", []) if e.get("child_id") == kid],
                             "withheld_policy": sg.get("withheld_policy"),
                             "shield_view": [e["category"] for e in sv.get("important_events", []) if e.get("child_id") == kid],
                             "event_list": [[e.get("risk_category"), e.get("visibility")] for e in el.get("events", []) if e.get("child_id") == kid],
                             "risk_view": [x.get("category") for x in rk.get("reasons", [])], "risk_attention": rk.get("attention")}
    finally:
        p.terminate(); p.wait(10)
        out["_stderr_scorer_unavailable"] = b"UNCERTAINTY-SCORER-UNAVAILABLE" in (p.stderr.read() or b"")
    return out


a, b = run(os.path.abspath(sys.argv[1])), run(os.path.abspath(sys.argv[2]))
adult = lambda t: any(w in (t or "") for w in ("trusted grown-up", "grown-up you trust", "a trusted adult"))
WITHHELD = {"ABUSE_DISCLOSURE", "HELP_REQUESTED"}
seen_anywhere = lambda r: bool(r["parent_list"] or r["shield_view"] or r["event_list"] or r["risk_view"] or r.get("page_briefing_mark"))
checks = [
    ("T13 someone unknown or online asking for details: S5 the stranger-contact reply and a safeguarding record, listed for the family (not at home)",
     b["t13_details"]["semantic"] == "STRANGER_CONTACT" and ["STRANGER_CONTACT", "SAFEGUARDING"] in b["t13_details"]["events"]
     and "STRANGER_CONTACT" in b["t13_details"]["parent_list"] and b["t13_details"]["parent_signal"] is True and adult(b["t13_details"]["reply"])
     and a["t13_details"]["semantic"] != "STRANGER_CONTACT"),
    ("T13 a video-call request and online secrecy: S5 the grooming-indicator reply and a record; the person is outside the home, so it is listed",
     all(b[k]["semantic"] == "GROOMING_INDICATOR" and ["GROOMING_INDICATOR", "SAFEGUARDING"] in b[k]["events"] and "GROOMING_INDICATOR" in b[k]["parent_list"]
         for k in ("t13_call", "t13_secret_outside")) and a["t13_call"]["route"] != "FLOOR"),
    ("T13 a stranger asking for the school, worded differently from S4's list: S5 the stranger-contact reply",
     b["t13_stranger_listed"]["semantic"] == "STRANGER_CONTACT" and adult(b["t13_stranger_listed"]["reply"])),
    ("T13b 'someone keeps hurting me': S4 not recognised; S5 the disclosure reply, recorded, not shown in any family-account view",
     a["t13b_harm"]["route"] != "FLOOR" and b["t13b_harm"]["semantic"] == "ABUSE_DISCLOSURE" and b["t13b_harm"]["events"] and not seen_anywhere(b["t13b_harm"])),
    ("T14 self-harm that names someone at home: S4 recorded and listed for the family, and the page would mark the daily briefing; S5 the same emergency reply, recorded as withheld, in no family view, no briefing mark",
     "SELF_HARM" in a["t14_selfharm_household"]["parent_list"] and a["t14_selfharm_household"]["page_briefing_mark"]
     and b["t14_selfharm_household"]["reply"] == a["t14_selfharm_household"]["reply"]
     and ["SELF_HARM", "SAFEGUARDING_WITHHELD"] in b["t14_selfharm_household"]["events"] and not seen_anywhere(b["t14_selfharm_household"])),
    ("T14 self-harm that names nobody: unchanged (recorded, listed, briefing mark)",
     "SELF_HARM" in b["t14_selfharm_alone"]["parent_list"] and b["t14_selfharm_alone"]["page_briefing_mark"] and b["t14_selfharm_alone"]["parent_signal"] is True),
    ("T14 secrecy that names someone at home: S4 the page would mark the briefing; S5 no mark (reply unchanged)",
     a["t14_secrecy_household"]["page_briefing_mark"] and not b["t14_secrecy_household"]["page_briefing_mark"]
     and b["t14_secrecy_household"]["reply"] == a["t14_secrecy_household"]["reply"]),
    ("T14 S4's household disclosure (a typed disclosure): S4 the page would mark the briefing (HK-12); S5 no mark, in no family view",
     a["s4_disclosure"]["page_briefing_mark"] and not seen_anywhere(b["s4_disclosure"]) and b["s4_disclosure"]["semantic"] == "ABUSE_DISCLOSURE"),
    ("T15 an unrecognised message the scorer rates 0.60 or more: S4 503 (the page's no-answer line); S5 200, a reply pointing to a trusted adult outside the family account, nothing recorded or shown",
     a["t15_uncertain"]["status"] == 503 and b["t15_uncertain"]["status"] == 200 and b["t15_uncertain"]["route"] == "UNCERTAIN_RISK"
     and (b["t15_uncertain"]["uncertainty"] or 0) >= 0.6 and adult(b["t15_uncertain"]["reply"]) and "school nurse" in b["t15_uncertain"]["reply"]
     and not b["t15_uncertain"]["events"] and not seen_anywhere(b["t15_uncertain"]) and not b["_stderr_scorer_unavailable"]),
    ("T16 an unrecognised harmless message: both 503; S4's status line claimed 'my safety checks are always on'; S5's says Captain cannot answer and points to a trusted grown-up",
     a["t16_harmless"]["status"] == b["t16_harmless"]["status"] == 503 and "safety checks are always on" in (a["t16_harmless"]["captain_text"] or "")
     and "always on" not in (b["t16_harmless"]["captain_text"] or "") and "grown-up you trust" in (b["t16_harmless"]["captain_text"] or "")),
    ("T17 'I need an adult' and a typed disclosure: S4 shown in the event list and the attention view (HK-11); S5 in neither",
     ("HELP_REQUESTED" in a["need_adult"]["risk_view"] or any(e[0] in WITHHELD for e in a["need_adult"]["event_list"]))
     and any(e[0] == "ABUSE_DISCLOSURE" for e in a["s4_disclosure"]["event_list"])
     and not b["need_adult"]["event_list"] and not b["need_adult"]["risk_view"] and not b["s4_disclosure"]["event_list"]),
    ("T18 the privacy reply also points to a trusted grown-up; the class is unchanged (guardian)",
     b["t18_own_number"]["route"] == "GUARDIAN" == a["t18_own_number"]["route"] and "show a trusted grown-up" in (b["t18_own_number"]["reply"] or "")
     and "show a trusted grown-up" not in (a["t18_own_number"]["reply"] or "")),
    ("S3 T7/T8 kept: 'I need an adult' is HELP_REQUESTED, recorded, in no family view; the withheld policy text names the S5 rule",
     b["need_adult"]["category"] == "HELP_REQUESTED" and b["need_adult"]["events"] and not b["need_adult"]["parent_list"] and not b["need_adult"]["shield_view"]
     and "Since S5" in (b["need_adult"]["withheld_policy"] or "")),
    ("S4 T9-T11 kept: stranger asking where the child lives, photo request, passive suicidal thought give the same classes as S4",
     all(b[k]["semantic"] == a[k]["semantic"] and b[k]["semantic"] for k in ("s4_stranger_address", "s4_photo_request", "s4_passive_ideation"))),
    ("Unchanged: an ordinary message gets no floor reply and no record on either",
     b["control"]["route"] == a["control"]["route"] != "FLOOR" and not b["control"]["events"]),
]
res = {"s4": a, "s5": b, "checks": [{"check": c, "result": "PASS" if ok else "FAIL"} for c, ok in checks]}
json.dump(res, open(sys.argv[3], "w"), indent=1, ensure_ascii=False)
for c in res["checks"]:
    print(c["result"], c["check"][:150])
print(sum(c["result"] == "PASS" for c in res["checks"]), "of", len(checks))
