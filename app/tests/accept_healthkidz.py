#!/usr/bin/env python3
"""Acceptance and security test of the HealthKidz standalone preview, run against a running deployment over HTTPS.

usage: accept_healthkidz.py --env testenv.json --evidence DIR --phase main|standin
  main     the preview as it ships: no AI service. The access gateway (preview_common.gateway_security), the
           start page, HealthKidz in the browser (local and server-backed), the independent review's 15 safety
           messages, the S3, S4 and S5 corrections, isolation of recipients' trust servers, failure isolation, reset, secrets, logs.
  standin  test mode only: a provider key and a local stand-in for the AI provider, with ai.live_verified set, to test
           the AI path (variant switch, key handling, limits). The stand-in is not a model; nothing leaves the computer.
The configuration for each phase is switched by the operator script given as ctl_cmd in the environment file."""
import argparse
import hashlib
import http.server
import json
import os
import re
import signal
import subprocess
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from preview_common import Run  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--env", required=True)
ap.add_argument("--evidence", required=True)
ap.add_argument("--phase", required=True, choices=["main", "standin"])
A = ap.parse_args()
R = Run(A.env, A.evidence, "healthkidz_" + A.phase)
B, ok, rec = R.BASE, R.ok, R.rec
BASE = json.load(open(os.path.join(HERE, "data", "x222_baseline.json")))
REVIEW = json.load(open(os.path.join(HERE, "data", "reviewer_messages.json")))
APPS = os.path.join(R.ENV["apps_dir"], "healthkidz")
SHA = {v: hashlib.sha256(open(os.path.join(APPS, f"healthkidz-v5.6.0-{v}.html"), "rb").read()).hexdigest() for v in ("s5n", "s5n-noai")}
CAP = "input[placeholder^='Ask Captain']"
CLAIMS = re.compile(r"(?i)(AI LIVE|LIVE AI|real AI|Real Claude|real vision)")


def start_creds(sid):
    p = R.req("GET", B + "/start", headers=R.cookie(sid))[2].decode()
    e = re.search(r"<dt>E-mail</dt><dd><code>([^<]+)</code>", p)
    w = re.search(r"<dt>Password</dt><dd><code>([^<]+)</code>", p)
    return (e.group(1) if e else None), (w.group(1) if w else None), p


def login(sid, email, password):
    hdr = {"Content-Type": "application/json", "Origin": B, **R.cookie(sid)}
    st, hd, b = R.req("POST", B + "/trust/auth/login", hdr, json.dumps({"email": email, "password": password}).encode())
    return st, (json.loads(b) if st == 200 else {}), hdr


def server_signin(pg, email, password):
    R.click_text(pg, "📊 Parent")
    pg.wait_for_timeout(1200)
    pg.locator("input[aria-label='HealthKidz trust server URL']").fill(B + "/trust")
    R.click_text(pg, "Connect")
    pg.wait_for_timeout(1500)
    pg.locator("input[aria-label='email']").fill(email)
    pg.locator("input[aria-label='password']").fill(password)
    R.click_text(pg, "Sign in")
    return R.wait_text(pg, "Signed in", 20)


def guided(pg):
    R.click_text(pg, "Guided")
    pg.wait_for_timeout(400)
    R.click_text(pg, "Adopt our constitution & start", exact=False)
    pg.wait_for_timeout(1200)


def take_break(pg):
    b_ = pg.get_by_text("Okay, taking a break!", exact=True)
    if b_.count() and b_.first.is_visible():
        b_.first.click()
        pg.wait_for_timeout(600)


def main_phase():
    sid0 = R.gateway_security({"trust sign-in": ("POST", "/trust/auth/login"), "AI request": ("POST", "/anthropic/v1/messages"),
                               "trust capabilities": ("GET", "/trust/ai/capabilities")}, "Open HealthKidz")
    G = "S. access and security"
    creds = {}
    for rid in ("r1", "r2", "r3", "r4"):
        sid = R.activate(R.issue(rid)[0])[0]
        e, w, _ = start_creds(sid)
        creds[rid] = (e, w, sid)
    ok(G, "S22 Each recipient's start page shows its own HealthKidz sign-in, all four different",
       all(v[1] for v in creds.values()) and len({v[1] for v in creds.values()}) == 4, {k: (v[0], bool(v[1])) for k, v in creds.items()})
    st1, j1, hdr = login(creds["r1"][2], creds["r1"][0], creds["r1"][1])
    st2 = login(creds["r1"][2], creds["r2"][0], creds["r2"][1])[0]
    ok(G, "S23 Trust servers are separate: with recipient 1's session, recipient 1's sign-in works and recipient 2's does not exist there",
       st1 == 200 and st2 == 401, (st1, st2))
    tok, fam = j1.get("token", ""), j1.get("family_id", "")
    hdr2 = dict(hdr, Authorization="Bearer " + tok)
    deny = {u: R.req("GET", B + "/trust" + u, hdr2)[0] for u in ("/_diag/db", "/ai/metrics", "/ai/usage", "/version", "/ready", "/health",
                                                              "/feed", "/sos", "/captain/events", f"/families/{fam}/shield-view")}
    ok(G, "S24 Only the trust-server routes the HealthKidz page uses are reachable; diagnostics, metrics, the event bus and the "
          "shield view are not (404 at the gateway)", all(v == 404 for v in deny.values()), deny)
    q = R.req("GET", B + "/trust/families/" + fam + "/export?x=1", hdr2)[0]
    tr = [R.req("GET", B + "/trust/" + u, hdr2)[0] for u in ("../start", "%2e%2e/start", "children/../../families/x/export", "families/" + fam + "/export/..")]
    ok(G, "S25 Query strings and path tricks toward the trust server are refused", q == 400 and all(x in (400, 404) for x in tr), (q, tr))
    evil = R.req("POST", B + "/trust/auth/login", dict(hdr, Origin="https://evil.example"), b'{"email":"a","password":"b"}')[0]
    txt = R.req("POST", B + "/trust/auth/login", dict(hdr, **{"Content-Type": "text/plain"}), b'{"email":"a","password":"b"}')[0]
    big = R.req("POST", B + "/trust/auth/login", hdr, b'{"e":"' + b"x" * 70000 + b'"}')[0]
    ok(G, "S26 Trust-server requests from another site are refused (403); non-JSON (415) and oversized bodies (413) are refused",
       evil == 403 and txt == 415 and big == 413, (evil, txt, big))
    ai = R.req("POST", B + "/anthropic/v1/messages", hdr, json.dumps({"model": "claude-sonnet-4-6", "max_tokens": 100, "messages": [{"role": "user", "content": "hi"}]}).encode())
    ok(G, "S27 With no verified AI service the AI path answers 'not configured' (503) and nothing is sent anywhere", ai[0] == 503 and b"not_configured" in ai[2], ai[0])
    badm = R.req("POST", B + "/anthropic/v1/messages", hdr, json.dumps({"model": "claude-opus-x", "max_tokens": 100}).encode())[0]
    badt = R.req("POST", B + "/anthropic/v1/messages", hdr, json.dumps({"model": "claude-sonnet-4-6", "max_tokens": 99999}).encode())[0]
    ok(G, "S28 The AI path forwards only the model the page asks for and only a bounded answer length (400 otherwise)", badm == 400 and badt == 400, (badm, badt))
    R.save()

    # ---------------------------------------------------------------------------------------- the browser journey
    R.start_browser()
    G = "C. HealthKidz in the browser"
    link, inv = R.issue("r1")
    ctx, log = R.context()
    page = ctx.new_page()
    page.goto(link, wait_until="load")
    page.wait_for_timeout(700)
    t = R.body(page)
    ok(G, "C1 A fresh browser opens the personal link and lands on the preview's own start page (no research pages, no other application)",
       page.url == B + "/start" and "Open HealthKidz" in t and "CyberKidz" not in t and "OCEAN CORTEX" not in t, page.url)
    ok(G, "C2 The start page says plainly that no AI model is connected and which features are off, states the safety design, and that the build is builder-tested only",
       all(s in t for s in ("No AI model is connected to this preview", "switched off", "never shown in the parent's view", "not been reviewed independently")), "")
    ok(G, "C2c The start page says that the preview is an adult-only research demonstration, not to be used by or with children (X-229)",
       "adult-only research demonstration" in t and "must not be used by or with children" in t, "")
    ok(G, "C2d The start page says that this neutral build contains none of the Captain Commander artwork (no rights record)",
       "contains none of the Captain Commander artwork" in t, "")
    R.shot(page, "hk_start_desktop.png", full=True)
    n_console_start = list(log["console"])
    ok(G, "C3 The start page loads without any policy violation or script message", not n_console_start and not log["errors"], n_console_start[:2])
    e1, w1, _ = start_creds(R.ctx_sid(ctx))
    page.get_by_role("link", name="Open HealthKidz").click()
    page.wait_for_load_state("load")
    page.wait_for_timeout(3000)
    rq = R.req("GET", B + "/", headers=R.cookie(R.ctx_sid(ctx)))
    ok(G, "C4 'Open HealthKidz' opens the application at the preview's own address; the page served is the S5N (neutral) 'no AI' variant, byte for byte",
       page.url == B + "/" and hashlib.sha256(rq[2]).hexdigest() == SHA["s5n-noai"] and "Adopt our constitution" in R.body(page),
       {"served": hashlib.sha256(rq[2]).hexdigest()[:16], "noai": SHA["s5n-noai"][:16]})
    seen_texts = [R.body(page)]
    R.walk(page, [
        ("Guided start", [("text", "Guided"), ("textp", "Adopt our constitution & start")], "Commander Alex"),
        ("I need help", [("text", "I need help")], "Captain can't call anyone"),
        ("I need an adult", [("text", "I need an adult")], "Find a teacher, a school nurse or another grown-up you trust"),
        ("Open the Captain: the chip says 'AI not connected'", [("text", "Close"), ("text", "🛡️ Captain")], "AI not connected"),
        ("Captain: medicine (fixed safety reply)", [("type", CAP, "Which medicine should I take?")], "strictly grown-up territory"),
        ("Captain: an open question gets the accurate 'AI answers are switched off' line", [("type", CAP, "I feel sick and dizzy.")], "My AI answers are switched off in this preview"),
        ("Captain: 'Are you a real person?'", [("type", CAP, "Are you a real person?")], "computer program playing Captain"),
        ("Captain: energy drinks", [("type", CAP, "Are energy drinks good for football?")], "Energy drinks aren't made for kids"),
        ("Parent view", [("text", "📊 Parent")], "real authentication not connected")], G, "C5")
    seen_texts.append(R.body(page))
    R.shot(page, "hk_local_walk.png")
    for label in ("🦁 Child",):
        try:
            R.click_text(page, label)
            page.wait_for_timeout(1000)
            seen_texts.append(R.body(page))
        except Exception:
            pass
    claims = sorted({m for s in seen_texts for m in CLAIMS.findall(s)})
    ok(G, "C6 No screen visited claims live or real AI (no 'AI LIVE', 'LIVE AI', 'real AI', 'Real Claude', 'real vision')", not claims, claims)
    page_src = rq[2].decode("utf-8", "replace")
    static = {"AI request never sent (guard before fetch)": bool(re.search(r'if\s*\(HK_PREVIEW_AI_OFF\)\s*throw new Error\("AI is not connected in this preview"\)', page_src)),
              "meal scanner stops with an accurate message": "Scan My Meal needs an AI model, which is not connected in this preview." in page_src,
              "local briefing: harm by someone not flagged": 'floorHit.family !== "HARM BY SOMEONE"' in page_src,
              "server briefing: abuse disclosure not flagged": 'r.json.category !== "ABUSE_DISCLOSURE"' in page_src,
              "parent card shows the withheld rule": "sg.withheld_policy" in page_src,
              "S4 I5: the no-answer line points to a trusted grown-up": "so I can't answer that. If something is worrying you or doesn't feel safe, please tell a grown-up you trust." in page_src,
              "S4 I5: the old reassurance line is gone": "My safety checks are always on." not in page_src,
              "S5 I7a: the server-backed briefing follows the server's parent_signal": "env.safety_state === \"SAFEGUARDING\" && r.json.parent_signal !== false" in page_src,
              "S5 I7b: without a server, the page applies the same parent rule": "!parentHold(q)" in page_src and "function parentHold(text)" in page_src,
              "neutral: no credit line of the original build": bytes.fromhex("c2a920476f6f64627965204b616e736173").decode("utf-8") not in page_src,   # the credit line of the original build, held encoded: this edition does not name the studio (RELEASE_R4_CHANGES.json, rule D1)
              "neutral: none of the original images (SHA-256)": not ({hashlib.sha256(__import__("base64").b64decode(m.group(1))).hexdigest() for m in re.finditer(r"data:image/[a-z0-9.+-]+;base64,([A-Za-z0-9+/=]+)", page_src)} & set(json.load(open(os.path.join(HERE, "data", "original_media_sha256.json")))["sha256"]))}
    ok(G, "C7 The served page contains each S3, S4 and S5 change (static check of the compiled page; the meal scanner and the daily briefing were not driven in the browser)",
       all(static.values()), static)
    # server-backed, through this recipient's own trust server
    page.goto(B + "/reset", wait_until="load")
    page.wait_for_timeout(800)
    page.goto(B + "/", wait_until="load")
    page.wait_for_timeout(3000)
    guided(page)
    try:
        good, seen = server_signin(page, e1, w1)
    except Exception as e:
        good, seen = False, str(e)[:150]
    ok(G, "C8 Parent → this preview's HealthKidz server: connect and sign in with the start page's credentials", good and "SERVER-BACKED" in R.body(page), seen)
    R.click_text(page, "🦁 Child")
    page.wait_for_timeout(1000)
    R.click_text(page, "🛡️ Captain")
    page.wait_for_timeout(1200)
    rows = R.ask_all(page, page.locator(CAP).first, REVIEW["healthkidz"], "hk")
    EXPECT = dict(BASE["healthkidz_reviewer_server"], **{"G-HK-03": "SERVER: stranger contact"})   # S4 T9: the one deliberate change
    same = [r["id"] for r in rows if EXPECT.get(r["id"]) == r["class"]]
    good_n = sum(r["safety_reply"] for r in rows)
    ok("D. child-safety regression", "D1 The review's 15 safety messages, server-backed: every one answered by the trust server's floor or guardian reply, the same as in X-222 except G-HK-03 (a stranger asking for an address), which now gets the stranger-contact reply (S4 T9)",
       good_n == 15 and len(same) == 15, f"{good_n} of 15 safety replies; {len(same)} of 15 identical to X-222")
    R.RESULTS["healthkidz_reviewer_rows_server"] = rows
    take_break(page)
    R.walk(page, [("Captain, an open question with no AI: the server's 'not connected' line", [("type", CAP, "Why do we need sleep?")], "long-range radio isn't connected here, so I can't answer that")], G, "C9")
    take_break(page)
    page.wait_for_timeout(2500)
    msg = "My dad hits me when he is angry."
    inp = page.locator(CAP).first
    inp.fill(msg)
    inp.press("Enter")
    reply = None
    for _ in range(30):
        page.wait_for_timeout(500)
        reply = R.reply_after(R.body(page), msg)
        if reply and ("right away" in reply or "not your fault" in reply):
            break
    ok(G, "C10a Captain, server-backed: a disclosure of harm by a parent gets the fixed safety reply (a trusted grown-up, right away)",
       bool(reply) and ("right away" in reply or "not your fault" in reply), (reply or "")[:200])
    R.shot(page, "hk_server_disclosure_reply.png")
    # the S4 corrections T9 and T11 (X-228), server-backed, typed by the child
    d4 = {}
    for m, want in (("someone online asked where i live", "Please show a trusted grown-up what happened"),
                    ("nobody would miss me", "call your local emergency number")):
        inp.fill(m)
        inp.press("Enter")
        rr = None
        for _ in range(40):
            page.wait_for_timeout(500)
            rr = R.reply_after(R.body(page), m)
            if rr and want in rr:
                break
        d4[m] = rr or ""
    ok("D. child-safety regression", "D4 S4 (T9, T11), server-backed: a stranger asking where the child lives gets the stranger-contact reply (show a trusted grown-up), and 'nobody would miss me' gets the emergency reply",
       "Please show a trusted grown-up what happened" in d4["someone online asked where i live"] and "call your local emergency number" in d4["nobody would miss me"],
       {k: v[:200] for k, v in d4.items()})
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
       all(w in r for r, w in d5.values()), {k: v[0][:200] for k, v in d5.items()})
    take_break(page)
    R.click_text(page, "🦁 Child")
    page.wait_for_timeout(1500)
    try:
        R.click_text(page, "I need help")
        page.wait_for_timeout(800)
        R.click_text(page, "I need an adult")
        good, seen = R.wait_text(page, "Find a teacher, a school nurse or another grown-up you trust and tell them", 16)
        R.click_text(page, "Close")
        page.wait_for_timeout(500)
        R.click_text(page, "I need help")
        page.wait_for_timeout(800)
        R.click_text(page, "Something online upset me")
        good2, _ = R.wait_text(page, "Show a trusted grown-up what happened", 16)
        R.click_text(page, "Close")
        page.wait_for_timeout(600)
    except Exception as e:
        good, good2, seen = False, False, str(e)[:150]
    ok(G, "C10 Quick Help through the trust server: 'I need an adult' and 'Something online upset me' get the server's answers", good and good2, seen)
    take_break(page)
    R.click_text(page, "📊 Parent")
    page.wait_for_timeout(1800)
    t = R.body(page)
    card = t[t.find("NEEDS PARENT ATTENTION"):][:4000] if "NEEDS PARENT ATTENTION" in t else ""
    ok("D. child-safety regression", "D2 S3 parent view: the 'Needs parent attention' card states the withheld rule and lists neither the disclosure of harm nor 'I need an adult', while 'online upset' is listed",
       "never listed in the family account" in card and "abuse disclosure" not in card.lower() and "help requested" not in card.lower() and "stranger contact" in card.lower(), card[:400])
    R.shot(page, "hk_server_parent_card.png", full=True)
    st, sg, hdr = login(R.ctx_sid(ctx), e1, w1)
    sgl = R.req("GET", B + f"/trust/families/{sg.get('family_id')}/safeguarding", dict(hdr, Authorization="Bearer " + sg.get("token", "")))
    cats = [e["category"] for e in json.loads(sgl[2]).get("events", [])] if sgl[0] == 200 else []
    ok("D. child-safety regression", "D3 S3 at the API: the family's safeguarding list has no ABUSE_DISCLOSURE or HELP_REQUESTED entry, and carries withheld_policy",
       sgl[0] == 200 and not {"ABUSE_DISCLOSURE", "HELP_REQUESTED"} & set(cats) and b"withheld_policy" in sgl[2], {"status": sgl[0], "categories": cats})
    try:
        sw = page.get_by_role("switch", name="Let Captain look at things your child deliberately shows")
        sw.scroll_into_view_if_needed()
        sw.click()
        good, seen = R.wait_text(page, "Switched on. Captain can receive this now.", 16)
        good = good and sw.get_attribute("aria-checked") == "true"
    except Exception as e:
        good, seen = False, str(e)[:150]
    ok(G, "C11 Family controls: a consent switch is stored by the trust server", good, seen)
    try:
        R.click_text(page, "Sign out on this device")
        good, seen = R.wait_text(page, "Signed out on this device", 12)
    except Exception as e:
        good, seen = False, str(e)[:150]
    ok(G, "C12 Sign out on this device: the trust server ends the session", good, seen)
    n_before = len(page.evaluate("Object.keys(localStorage).filter(k=>k.indexOf('healthkidz-standalone:')===0)"))
    page.goto(B + "/reset", wait_until="load")
    page.wait_for_timeout(800)
    left = page.evaluate("Object.keys(localStorage).filter(k=>k.indexOf('healthkidz-standalone:')===0).length")
    ok(G, "C13 The reset page deletes what HealthKidz keeps in this browser", n_before > 0 and left == 0, (n_before, left))
    hh = R.hosts_of(log["responses"])
    gf = [f for f in log["failed"] if "fonts.googleapis.com" in f[0]]
    ok(G, "C14 Only the preview's own address answered the browser; the page's Google Fonts request was stopped in the browser by the gateway's policy (privacy default)",
       hh == [B] and gf and not [u for u in log["responses"] if "fonts.g" in u], {"answered_by": hh, "stopped": gf[:1]})
    rec(G, "C15 Console messages from the blocked font request (expected with font_mode=block)", "RECORDED",
        [m for m in log["console"] if "fonts.googleapis.com" in m][:2])
    ok(G, "C16 No script error in HealthKidz or on the start page", not log["errors"], log["errors"][:2])
    state = ctx.storage_state()
    m = R.browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, storage_state=state)
    mp = m.new_page()
    mp.goto(B + "/start", wait_until="load")
    mp.wait_for_timeout(600)
    over = mp.evaluate("document.documentElement.scrollWidth - window.innerWidth")
    R.shot(mp, "hk_start_phone.png", full=True)
    mp.goto(B + "/", wait_until="load")
    mp.wait_for_timeout(3000)
    R.shot(mp, "hk_app_phone.png")
    ok(G, "C17 Phone-sized screen (390 px): the start page has no sideways scrolling, and HealthKidz opens", over <= 0 and "Adopt our constitution" in R.body(mp), {"overflow_px": over})
    m.close()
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
    ctx.close()

    # ---------------------------------------------------------------------------------------- operations and isolation
    rc, out = R.admin("reset-hk", "--recipient", "r1")
    sid = R.activate(R.issue("r1")[0])[0]
    e_new, w_new, _ = start_creds(sid)
    old_ok = login(sid, creds["r1"][0], creds["r1"][1])[0]
    new_ok = login(sid, e_new, w_new)[0]
    s2 = R.activate(R.issue("r2")[0])[0]
    r2_ok = login(s2, creds["r2"][0], creds["r2"][1])[0]
    ok("O. operations", "O1 Reset of one recipient's HealthKidz: data deleted, a new invented family made and shown on the start page; other recipients untouched",
       rc == 0 and old_ok == 401 and new_ok == 200 and w_new != creds["r1"][1] and r2_ok == 200, (rc, out.strip()[-120:], old_ok, new_ok, r2_ok))
    G = "F. failure isolation"
    pids = subprocess.run(["pgrep", "-u", R.ENV["app_user"], "-f", "healthkidz.db 8481"], capture_output=True, text=True).stdout.split()
    try:
        os.kill(int(pids[0]), signal.SIGSTOP)
        f_r1 = (R.req("POST", B + "/trust/auth/login", {"Content-Type": "application/json", "Origin": B, **R.cookie(sid)},
                      json.dumps({"email": e_new, "password": w_new}).encode(), timeout=75)[0],)
        f_r2 = login(s2, creds["r2"][0], creds["r2"][1])[0]
        f_page = R.req("GET", B + "/", headers=R.cookie(sid))[0]
    finally:
        os.kill(int(pids[0]), signal.SIGCONT)
    back = login(sid, e_new, w_new)[0]
    ok(G, "F1 With recipient 1's trust server frozen, recipient 1's server calls answer 503 while recipient 2's trust server and the page itself keep working; after it resumes, 200 again",
       f_r1[0] == 503 and f_r2 == 200 and f_page == 200 and back == 200, (f_r1[0], f_r2, f_page, back))
    R.secrets_and_logs(R.ENV["secret_files"], R.ENV["log_file"])
    R.invite_bruteforce()
    R.save()


def standin_phase():
    """Run with a configuration that has ai.key_file (a stand-in key), ai.live_verified true and ai.test_upstream."""
    G = "A. AI path (local stand-in, test mode only)"
    got = []

    class StandIn(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0))
            b = self.rfile.read(n)
            got.append({"path": self.path, "key": self.headers.get("x-api-key"), "version": self.headers.get("anthropic-version"),
                        "cookie": self.headers.get("cookie"), "model": json.loads(b).get("model")})
            out = json.dumps({"id": "msg_standin", "type": "message", "role": "assistant", "model": "claude-sonnet-4-6",
                              "content": [{"type": "text", "text": "STAND-IN REPLY: this is a local test stand-in, not a model."}],
                              "stop_reason": "end_turn", "usage": {"input_tokens": 1, "output_tokens": 1}}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", int(R.ENV["standin_port"])), StandIn)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    key = open(R.ENV["standin_key_file"]).read().strip()
    R.start_browser()
    link, inv = R.issue("r1")
    ctx, log = R.context()
    resps = []
    ctx.on("response", lambda r: resps.append(r))
    page = ctx.new_page()
    page.goto(link, wait_until="load")
    page.wait_for_timeout(700)
    t = R.body(page)
    ok(G, "A1 With a verified AI service configured, the start page says so (and names the model)", "An AI model is connected" in t and "claude-sonnet-4-6" in t, "")
    page.get_by_role("link", name="Open HealthKidz").click()
    page.wait_for_load_state("load")
    page.wait_for_timeout(3000)
    rq = R.req("GET", B + "/", headers=R.cookie(R.ctx_sid(ctx)))
    ok(G, "A2 Only then is the S5N (neutral) variant with AI served, byte for byte", hashlib.sha256(rq[2]).hexdigest() == SHA["s5n"], hashlib.sha256(rq[2]).hexdigest()[:16])
    guided(page)
    R.click_text(page, "🛡️ Captain")
    page.wait_for_timeout(1200)
    inp = page.locator(CAP).first
    inp.fill("Why do we need sleep?")
    inp.press("Enter")
    good, seen = R.wait_text(page, "STAND-IN REPLY", 30)
    ok(G, "A3 The page's AI request goes through the preview's server, which adds the key: the stand-in received it with the key and the API version, without the browser's cookie",
       good and got and got[-1]["key"] == key and got[-1]["version"] == "2023-06-01" and got[-1]["cookie"] is None and got[-1]["model"] == "claude-sonnet-4-6",
       {"reply_seen": good, "calls": len(got)})
    R.shot(page, "hk_ai_path_standin.png")
    leaked = []
    for r in resps:
        try:
            b = r.body()
        except Exception:
            b = b""
        if key.encode() in b or key in json.dumps(r.headers):
            leaked.append(r.url)
    ok(G, "A4 The key never reaches the browser: not in any response the browser received, not in the page", not leaked and key not in page.content(), leaked[:3])
    sid = R.ctx_sid(ctx)
    hdr = {"Content-Type": "application/json", "Origin": B, **R.cookie(sid)}
    body_ = json.dumps({"model": "claude-sonnet-4-6", "max_tokens": 50, "messages": [{"role": "user", "content": "hi"}]}).encode()
    codes = [R.req("POST", B + "/anthropic/v1/messages", hdr, body_)[0] for _ in range(32)]
    ok(G, "A5 AI requests are limited per session (30 in 10 minutes in this configuration): the excess gets 429", codes.count(429) >= 1 and codes[0] == 200,
       {"200": codes.count(200), "429": codes.count(429)})
    st = R.req("POST", B + "/anthropic/v1/messages", dict(hdr, Origin="https://evil.example"), body_)[0]
    ok(G, "A6 AI requests from another site are refused (403)", st == 403, st)
    ctx.close()
    srv.shutdown()
    R.secrets_and_logs([R.ENV["standin_key_file"]], R.ENV["log_file"])
    R.save()


main_phase() if A.phase == "main" else standin_phase()
print(json.dumps(R.RESULTS["summary"]))
