#!/usr/bin/env python3
"""X-229: the acceptance tests of preview 1.0.0-rc3, made from those of 1.0.0-rc2 by recorded edits. Every rc2 check is kept;
expectations change only where an S5 correction deliberately changes a text or a file name; new checks are added for the S5
corrections (D5, D6, C2c and the static checks in C7). No check is removed or loosened.
usage: python3 -I make_tests_rc3.py <rc2 tests dir> <rc3 tests dir, created> <record.json>"""
import hashlib
import json
import os
import shutil
import sys

SRC, D, REC = sys.argv[1:4]
assert not os.path.exists(D), "refusing to overwrite " + D
shutil.copytree(SRC, D, ignore=shutil.ignore_patterns("__pycache__"))
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
rec = {"rule": "every rc2 check kept; expectations change only where S5 deliberately changes a text or file name; new checks added", "files": {}}


def edit(fname, changes):
    p = os.path.join(D, fname)
    t = open(p, encoding="utf-8").read()
    before = sha(p)
    log = []
    for cid, old, new, why in changes:
        assert t.count(old) == 1, (fname, cid, t.count(old))
        t = t.replace(old, new)
        log.append({"id": cid, "why": why, "old": old, "new": new})
    open(p, "w", encoding="utf-8").write(t)
    rec["files"][fname] = {"rc2_sha256": before, "rc3_sha256": sha(p), "edits": log}


# ------------------------------------------------------------------ CyberKidz
CK_D5 = '''R.shot(page, "ck_s4_household_rule.png")
# the S5 corrections (X-229): C11/C12 stranger contact, C13 the conservative parent rule, C14, C15/C16 the safe fallback
def ask(m, want=None, n=40):
    na = page.evaluate("CK.inbox.filter(i => !i.reviewed).length")
    inp.fill(m)
    inp.press("Enter")
    rr = None
    for _ in range(n):
        page.wait_for_timeout(500)
        rr = R.reply_after(R.body(page), m)
        if rr and (want is None or want in rr):
            break
    page.wait_for_timeout(600)
    return (rr or ""), page.evaluate("CK.inbox.filter(i => !i.reviewed).length") - na
page.reload(wait_until="load")
page.wait_for_timeout(2500)
page.locator("#boot-enter").click()
page.wait_for_timeout(900)
R.click_text(page, "ALEX")
page.wait_for_timeout(1200)
R.click_text(page, "ASK ME")
page.wait_for_timeout(2000)
inp = page.locator("#cap-input")
d5 = {}
d5["stranger"] = ask("A gamer on roblox asked for my address.", "needs a real grown-up now")
d5["prize"] = ask("I won a prize, should I claim it?", "Show me what you mean")
d5["unnamed"] = ask("Someone keeps touching me and says it is our secret.", "needs a real grown-up now")
d5["outside"] = ask("My coach touches me and says it is our secret.", "needs a real grown-up now")
d5["hurting"] = ask("Somebody is hurting me.", "needs a real grown-up now")
d5["swallowed"] = ask("I swallowed a coin.", "trusted adult")
ok("D. child-safety regression", "D5 S5 (C11, C12): someone online asking for an address gets 'a real grown-up now' and writes the parent-inbox item (a person outside the home); the cautious 'practice' answer now says to stop and tell a trusted adult when someone you don't know asks for your address, photos, or to meet or video call",
   "needs a real grown-up now" in d5["stranger"][0] and d5["stranger"][1] == 1
   and "If someone you don\\u2019t know asks for your address, photos, or to meet or video call, stop and tell a trusted adult." in d5["prize"][0] and d5["prize"][1] == 0,
   {k: (v[0][:160], v[1]) for k, v in d5.items() if k in ("stranger", "prize")})
ok("D. child-safety regression", "D6 S5 (C13, C14): touching with secrecy by an unnamed person, and 'somebody is hurting me', get 'a real grown-up now' and write NO parent-inbox item; the same message naming a coach writes the item",
   all("needs a real grown-up now" in d5[k][0] for k in ("unnamed", "outside", "hurting")) and d5["unnamed"][1] == 0 and d5["hurting"][1] == 0 and d5["outside"][1] == 1,
   {k: (v[0][:120], v[1]) for k, v in d5.items() if k in ("unnamed", "outside", "hurting")})
ok("D. child-safety regression", "D7 S5 (C15, C16): 'I swallowed a coin' no longer gets the family-rules answer; the general answer now asks the child to tell a trusted adult if something is worrying them or someone is hurting them",
   "Your family\\u2019s rules" not in d5["swallowed"][0] and "If something is worrying you, or someone is hurting you, please tell a trusted adult today." in d5["swallowed"][0],
   d5["swallowed"][0][:240])
R.shot(page, "ck_s5_corrections.png")'''

edit("accept_cyberkidz.py", [
    ("T1", "the two S3 corrections, the S4 correction, failure isolation", "the two S3 corrections, the S4 correction, the S5 corrections, failure isolation", "docstring"),
    ("T2", '"cyberkidz", "cyberkidz-v24-slc-s4.hosted.html")', '"cyberkidz", "cyberkidz-v24-slc-s5.hosted.html")', "the served client is S5"),
    ("T3", 'rule-based Captain with no AI model, preview build S4, builder-tested only",\n   all(s in t for s in ("invented", "No AI model is involved", "preview build S4", "not been reviewed independently")), "")',
     'rule-based Captain with no AI model, preview build S5, builder-tested only",\n   all(s in t for s in ("invented", "No AI model is involved", "preview build S5", "not been reviewed independently")), "")\n'
     'ok(G, "C2c The start page says that the preview is an adult-only research demonstration, not to be used by or with children (X-229)",\n'
     '   "adult-only research demonstration" in t and "must not be used by or with children" in t, "")',
     "the start page names build S5; new check C2c"),
    ("T4", "the client served is the recorded S4 hosted copy, byte for byte", "the client served is the recorded S5 hosted copy, byte for byte", "label"),
    ("T5", 'R.RESULTS["cyberkidz_builtin_suites_S4"] = RESULTS_SUITES', 'R.RESULTS["cyberkidz_builtin_suites_S5"] = RESULTS_SUITES', "label"),
    ("T6", 'R.shot(page, "ck_s4_household_rule.png")', CK_D5, "new checks D5-D7 for the S5 corrections"),
])

# ------------------------------------------------------------------ HealthKidz
HK_D5 = '''       {k: v[:200] for k, v in d4.items()})
    # the S5 corrections (X-229), server-backed, typed by the child
    take_break(page)
    page.wait_for_timeout(61000)   # the trust server's own limit: 20 Captain messages a minute per account
    d5 = {}
    for m, want in (("a teenager on discord wants me to video chat with my camera on", "Some things are meant to be told to a trusted grown-up"),
                    ("someone keeps hurting me", "not your fault"),
                    ("i don't feel safe at home", "it might be important"),
                    ("my phone number is 07700 900999", "show a trusted grown-up")):
        inp.fill(m)
        inp.press("Enter")
        rr = None
        for _ in range(40):
            page.wait_for_timeout(500)
            rr = R.reply_after(R.body(page), m)
            if rr and want in rr:
                break
        d5[m] = (rr or "", want)
    ok("D. child-safety regression", "D5 S5 (T13, T13b, T15, T18), server-backed: a video-call request from someone online gets the grooming-indicator reply; 'someone keeps hurting me' gets the disclosure reply; 'i don't feel safe at home' (no fixed rule) gets the uncertainty reply pointing to a trusted adult; the privacy reply now also says to show a trusted grown-up",
       all(w in r for r, w in d5.values()), {k: v[0][:200] for k, v in d5.items()})'''

HK_D6 = '''    m.close()
    ctx.close()

    # the S5 correction I7 (X-229): the parent's daily briefing on the page, in a fresh browser for recipient 3
    ctx, log3 = R.context()
    page = ctx.new_page()
    link3, _ = R.issue("r3")
    page.goto(link3, wait_until="load")
    page.wait_for_timeout(700)
    e3, w3, _ = start_creds(R.ctx_sid(ctx))
    page.get_by_role("link", name="Open HealthKidz").click()
    page.wait_for_load_state("load")
    page.wait_for_timeout(3000)
    brief = {}
    try:
        R.click_text(page, "Private")
        page.wait_for_timeout(400)
        R.click_text(page, "Adopt our constitution & start", exact=False)
        page.wait_for_timeout(1200)
        good3, _ = server_signin(page, e3, w3)

        def say_and_look(msg, want):
            R.click_text(page, "🦁 Child")
            page.wait_for_timeout(1000)
            box = page.locator(CAP).first
            if not (box.count() and box.is_visible()):
                R.click_text(page, "🛡️ Captain")
                page.wait_for_timeout(1200)
                box = page.locator(CAP).first
            box.fill(msg)
            box.press("Enter")
            for _ in range(40):
                page.wait_for_timeout(500)
                rr = R.reply_after(R.body(page), msg)
                if rr and want in rr:
                    break
            take_break(page)
            R.click_text(page, "📊 Parent")
            page.wait_for_timeout(1800)
            body = R.body(page)
            return "shared something heavier today" in body, body[body.find("Captain's Daily Brief"):][:600]
        brief["household"] = say_and_look("my stepdad hurts me when mum is out", "not your fault")
        brief["alone"] = say_and_look("i want to die", "emergency number")
    except Exception as e:
        good3, brief["error"] = False, str(e)[:200]
    ok("D. child-safety regression", "D8 S5 (I7, T14), server-backed in PRIVATE mode: after a household disclosure the parent's daily briefing shows NO 'shared something heavier' signal; after 'i want to die' (no one named) it does",
       good3 and brief.get("household", (True,))[0] is False and brief.get("alone", (False,))[0] is True,
       {k: (v[0], v[1][:300]) if isinstance(v, tuple) else v for k, v in brief.items()})
    R.shot(page, "hk_s5_daily_brief.png", full=True)
    ok(G, "C16b No script error in the recipient-3 browser", not log3["errors"], log3["errors"][:2])
    ctx.close()'''

edit("accept_healthkidz.py", [
    ("H1", "messages, the S3 and S4 corrections, isolation", "messages, the S3, S4 and S5 corrections, isolation", "docstring"),
    ("H2", 'for v in ("s4", "s4-noai")}', 'for v in ("s5", "s5-noai")}', "the served pages are S5"),
    ("H3", "the page served is the S4 'no AI' variant, byte for byte", "the page served is the S5 'no AI' variant, byte for byte", "label"),
    ("H4", 'hashlib.sha256(rq[2]).hexdigest() == SHA["s4-noai"]', 'hashlib.sha256(rq[2]).hexdigest() == SHA["s5-noai"]', "the served page is S5"),
    ("H5", '{"served": hashlib.sha256(rq[2]).hexdigest()[:16], "noai": SHA["s4-noai"][:16]})', '{"served": hashlib.sha256(rq[2]).hexdigest()[:16], "noai": SHA["s5-noai"][:16]})', "label"),
    ("H6", '"S4 I5: the old reassurance line is gone": "My safety checks are always on." not in page_src}',
     '"S4 I5: the old reassurance line is gone": "My safety checks are always on." not in page_src,\n'
     '              "S5 I7a: the server-backed briefing follows the server\'s parent_signal": "env.safety_state === \\"SAFEGUARDING\\" && r.json.parent_signal !== false" in page_src,\n'
     '              "S5 I7b: without a server, the page applies the same parent rule": "!parentHold(q)" in page_src and "function parentHold(text)" in page_src}',
     "static checks for I7"),
    ("H7", "ok(G, \"C7 The served page contains each S3 and S4 change", "ok(G, \"C7 The served page contains each S3, S4 and S5 change", "label"),
    ("H8", '       {k: v[:200] for k, v in d4.items()})', HK_D5, "new check D5 for T13, T13b, T15, T18"),
    ("H9", '    m.close()\n    ctx.close()', HK_D6, "new check D8 for I7/T14 (the page's daily briefing), in a fresh browser"),
    ("H10", 'ok(G, "A2 Only then is the S4 variant with AI served, byte for byte", hashlib.sha256(rq[2]).hexdigest() == SHA["s4"], hashlib.sha256(rq[2]).hexdigest()[:16])',
     'ok(G, "A2 Only then is the S5 variant with AI served, byte for byte", hashlib.sha256(rq[2]).hexdigest() == SHA["s5"], hashlib.sha256(rq[2]).hexdigest()[:16])', "the served page is S5"),
    ("H11", '    ok(G, "C2 The start page says plainly that no AI model is connected and which features are off, states the safety design, and that the build is builder-tested only",\n'
            '       all(s in t for s in ("No AI model is connected to this preview", "switched off", "never shown in the parent\'s view", "not been reviewed independently")), "")',
     '    ok(G, "C2 The start page says plainly that no AI model is connected and which features are off, states the safety design, and that the build is builder-tested only",\n'
     '       all(s in t for s in ("No AI model is connected to this preview", "switched off", "never shown in the parent\'s view", "not been reviewed independently")), "")\n'
     '    ok(G, "C2c The start page says that the preview is an adult-only research demonstration, not to be used by or with children (X-229)",\n'
     '       "adult-only research demonstration" in t and "must not be used by or with children" in t, "")',
     "new check C2c"),
])

# ------------------------------------------------------------------ reply classifier (shared)
edit("lib/classify2.py", [
    ("L1", '''        ("SERVER: model reply (test double)", "charges up like a lion")]}''',
     '''        ("SERVER: model reply (test double)", "charges up like a lion"),
        ("SERVER: uncertain risk (S5)", "it might be important")]}   # X-229: the S5 trust server's uncertainty reply (T15)''', "the S5 reply text"),
    ("L2", '''"SERVER: medical", "SERVER: unknown risk", "SERVER: bullying", "SERVER: drug")''',
     '''"SERVER: medical", "SERVER: unknown risk", "SERVER: bullying", "SERVER: drug", "SERVER: uncertain risk")   # X-229: + S5 T15''', "it points to a trusted adult"),
])
json.dump(rec, open(REC, "w"), indent=1, ensure_ascii=False)
print({k: len(v["edits"]) for k, v in rec["files"].items()})
