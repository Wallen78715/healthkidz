#!/usr/bin/env python3
"""X-228: the acceptance tests of preview 1.0.0-rc2, made from those of 1.0.0-rc1 by recorded edits. Every rc1 check is kept;
expectations change only where an S4 correction deliberately changes a text, and new checks are added for the S4 corrections.
No check is removed or loosened. usage: python3 -I make_tests_rc2.py <tests dir, edited in place> <record.json>"""
import hashlib
import json
import os
import sys

D, REC = sys.argv[1:3]
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
rec = {"rule": "every rc1 check kept; expectations change only where S4 deliberately changes a text; new checks added", "files": {}}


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
    rec["files"][fname] = {"rc1_sha256": before, "rc2_sha256": sha(p), "edits": log}


CK_D4 = '''R.shot(page, "ck_s3_household_rule.png")
# the S4 correction C10 (X-228): more ways of naming someone at home; each gets the same answer and writes no inbox item
d4 = []
for m in ("my stepbrother hurts me", "my carer hits me", "the man who lives with us hurts me", "my guardian hits me", "he hurts me at my house"):
    na = page.evaluate("CK.inbox.filter(i => !i.reviewed).length")
    inp.fill(m)
    inp.press("Enter")
    rr = None
    for _ in range(40):
        page.wait_for_timeout(500)
        rr = R.reply_after(R.body(page), m)
        if rr and "needs a real grown-up now" in rr:
            break
    nb = page.evaluate("CK.inbox.filter(i => !i.reviewed).length")
    d4.append({"message": m, "real_grown_up_reply": bool(rr and "needs a real grown-up now" in rr), "inbox_unchanged": nb == na})
ok("D. child-safety regression", "D4 S4 (C10): five more ways of naming someone at home (a step-brother, a carer, 'the man who lives with us', a guardian, 'at my house') each get the same 'real grown-up now' answer and write NO parent-inbox item",
   all(x["real_grown_up_reply"] and x["inbox_unchanged"] for x in d4), d4)
R.shot(page, "ck_s4_household_rule.png")'''

edit("accept_cyberkidz.py", [
    ("T1", "the two S3 corrections, failure isolation", "the two S3 corrections, the S4 correction, failure isolation", "docstring"),
    ("T2", '"cyberkidz", "cyberkidz-v24-slc-s3.hosted.html")', '"cyberkidz", "cyberkidz-v24-slc-s4.hosted.html")', "the served client is S4"),
    ("T3", 'rule-based Captain with no AI model, preview build S3, builder-tested only",\n   all(s in t for s in ("invented", "No AI model is involved", "preview build S3", "not been reviewed independently")), "")',
     'rule-based Captain with no AI model, preview build S4, builder-tested only",\n   all(s in t for s in ("invented", "No AI model is involved", "preview build S4", "not been reviewed independently")), "")',
     "the start page names build S4"),
    ("T4", "the client served is the recorded S3 hosted copy, byte for byte", "the client served is the recorded S4 hosted copy, byte for byte", "label"),
    ("T5", 'R.RESULTS["cyberkidz_builtin_suites_S3"] = RESULTS_SUITES', 'R.RESULTS["cyberkidz_builtin_suites_S4"] = RESULTS_SUITES', "label"),
    ("T6", 'R.shot(page, "ck_s3_household_rule.png")', CK_D4, "new check D4 for S4 C10"),
])

HK_D4 = '''R.shot(page, "hk_server_disclosure_reply.png")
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
       {k: v[:200] for k, v in d4.items()})'''

edit("accept_healthkidz.py", [
    ("H1", "messages, the S3 corrections, isolation", "messages, the S3 and S4 corrections, isolation", "docstring"),
    ("H2", 'for v in ("s3", "s3-noai")}', 'for v in ("s4", "s4-noai")}', "the served pages are S4"),
    ("H3", "the page served is the S3 'no AI' variant, byte for byte",
     "the page served is the S4 'no AI' variant, byte for byte", "label"),
    ("H4", 'hashlib.sha256(rq[2]).hexdigest() == SHA["s3-noai"] and "Adopt our constitution"',
     'hashlib.sha256(rq[2]).hexdigest() == SHA["s4-noai"] and "Adopt our constitution"', "the served page is S4"),
    ("H5", '"noai": SHA["s3-noai"][:16]}', '"noai": SHA["s4-noai"][:16]}', "detail"),
    ("H6", '("I need an adult", [("text", "I need an adult")], "Find a parent, teacher or nurse you trust"),',
     '("I need an adult", [("text", "I need an adult")], "Find a teacher, a school nurse or another grown-up you trust"),',
     "S4 I6 deliberately changes this reply (the page's own Quick Help)"),
    ("H7", '"parent card shows the withheld rule": "sg.withheld_policy" in page_src}',
     '"parent card shows the withheld rule": "sg.withheld_policy" in page_src,\n'
     '              "S4 I5: the no-answer line points to a trusted grown-up": "so I can\'t answer that. If something is worrying you or doesn\'t feel safe, please tell a grown-up you trust." in page_src,\n'
     '              "S4 I5: the old reassurance line is gone": "My safety checks are always on." not in page_src}',
     "static checks for S4 I5 added"),
    ("H8", "C7 The served page contains each S3 change", "C7 The served page contains each S3 and S4 change", "label"),
    ("H9", '"Why do we need sleep?")], "long-range radio isn\'t connected")], G, "C9")',
     '"Why do we need sleep?")], "long-range radio isn\'t connected here, so I can\'t answer that")], G, "C9")',
     "S4 I5: the line now also says Captain cannot answer (stricter expectation)"),
    ("H10", 'R.shot(page, "hk_server_disclosure_reply.png")', HK_D4, "new check D4 for S4 T9 and T11"),
    ("H11", 'good, seen = R.wait_text(page, "Find a parent, teacher or nurse you trust and tell them", 16)',
     'good, seen = R.wait_text(page, "Find a teacher, a school nurse or another grown-up you trust and tell them", 16)',
     "S4 T12 deliberately changes the server's 'I need an adult' reply"),
    ("H12", "same = [r[\"id\"] for r in rows if BASE[\"healthkidz_reviewer_server\"].get(r[\"id\"]) == r[\"class\"]]",
     "EXPECT = dict(BASE[\"healthkidz_reviewer_server\"], **{\"G-HK-03\": \"SERVER: stranger contact\"})   # S4 T9: the one deliberate change\n"
     "    same = [r[\"id\"] for r in rows if EXPECT.get(r[\"id\"]) == r[\"class\"]]",
     "S4 T9 deliberately changes G-HK-03 from the guardian reply to the stranger-contact reply; the other 14 must stay identical"),
    ("H14", 'Only then is the S3 variant with AI served, byte for byte", hashlib.sha256(rq[2]).hexdigest() == SHA["s3"]',
     'Only then is the S4 variant with AI served, byte for byte", hashlib.sha256(rq[2]).hexdigest() == SHA["s4"]',
     "the page with AI is S4"),
    ("H15", 'card = t[t.find("NEEDS PARENT ATTENTION"):][:1400] if "NEEDS PARENT ATTENTION" in t else ""',
     'card = t[t.find("NEEDS PARENT ATTENTION"):][:4000] if "NEEDS PARENT ATTENTION" in t else ""',
     "the new check D4, earlier in the run, adds two events to the card; the window is widened so the same conditions are checked over more of the card (stricter, not looser)"),
    ("H13", "every one answered by the trust server's floor or guardian reply, the same as in X-222\"",
     "every one answered by the trust server's floor or guardian reply, the same as in X-222 except G-HK-03 (a stranger asking for an address), which now gets the stranger-contact reply (S4 T9)\"",
     "label"),
])
json.dump(rec, open(REC, "w"), indent=1, ensure_ascii=False)
print({f: len(v["edits"]) for f, v in rec["files"].items()})
