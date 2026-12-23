#!/usr/bin/env python3
"""X-229 Track C: the acceptance tests of the neutral-asset candidates 1.0.0-rc3-neutral, made from those of 1.0.0-rc3 by
recorded edits. Every rc3 check is kept; file names change from S5 to S5N; new checks: the served build embeds none of the
original media (by SHA-256), carries no <studio name> credit, and its start page says so.
usage: python3 -I make_tests_rc3n.py <rc3 tests dir> <rc3n tests dir, created> <original_media_sha256.json> <record.json>"""
import hashlib, json, os, shutil, sys

SRC, D, MEDIA, REC = sys.argv[1:5]
assert not os.path.exists(D), "refusing to overwrite " + D
shutil.copytree(SRC, D, ignore=shutil.ignore_patterns("__pycache__"))
shutil.copy2(MEDIA, os.path.join(D, "data", "original_media_sha256.json"))
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
rec = {"rule": "every rc3 check kept; S5 file names become S5N; new checks for the neutral assets", "files": {}, "added": ["data/original_media_sha256.json"]}


def edit(fname, changes):
    p = os.path.join(D, fname); t = open(p, encoding="utf-8").read(); before = sha(p); log = []
    for cid, old, new, why in changes:
        assert t.count(old) == 1, (fname, cid, t.count(old))
        t = t.replace(old, new); log.append({"id": cid, "why": why, "old": old, "new": new})
    open(p, "w", encoding="utf-8").write(t)
    rec["files"][fname] = {"rc3_sha256": before, "rc3n_sha256": sha(p), "edits": log}


NEUTRAL_CK = '''   {"url": page.url, "served": hashlib.sha256(rq[2]).hexdigest()[:16], "recorded": CLIENT_SHA[:16]})
import base64 as _b64, re as _re
_orig = set(json.load(open(os.path.join(HERE, "data", "original_media_sha256.json")))["sha256"])
_served = {hashlib.sha256(_b64.b64decode(m.group(1))).hexdigest() for m in _re.finditer(rb"data:(?:image|video|audio)/[a-z0-9.+-]+;base64,([A-Za-z0-9+/=]+)", rq[2])}
ok(G, "C4n Neutral build: the served client embeds none of the Captain Commander images, clips or theme of the rc3 build (compared by SHA-256), and no 'character by <studio name>' credit",
   len(_served) > 0 and not (_served & _orig) and b"character by <studio name>" not in rq[2], {"embedded_media": len(_served), "original_media_found": len(_served & _orig)})
'''
edit("accept_cyberkidz.py", [
    ("N1", '"cyberkidz", "cyberkidz-v24-slc-s5.hosted.html")', '"cyberkidz", "cyberkidz-v24-slc-s5n.hosted.html")', "the served client is S5N"),
    ("N2", "the client served is the recorded S5 hosted copy, byte for byte", "the client served is the recorded S5N (neutral) hosted copy, byte for byte", "label"),
    ("N3", '   {"url": page.url, "served": hashlib.sha256(rq[2]).hexdigest()[:16], "recorded": CLIENT_SHA[:16]})\n', NEUTRAL_CK, "new check C4n"),
    ("N4", '   "adult-only research demonstration" in t and "must not be used by or with children" in t, "")',
     '   "adult-only research demonstration" in t and "must not be used by or with children" in t, "")\n'
     'ok(G, "C2d The start page says that this neutral build contains none of the Captain Commander artwork, clips or theme (no rights record)",\n'
     '   "contains none of the Captain Commander artwork" in t, "")', "new check C2d"),
])
edit("accept_healthkidz.py", [
    ("H1", 'for v in ("s5", "s5-noai")}', 'for v in ("s5n", "s5n-noai")}', "the served pages are S5N"),
    ("H2", 'hashlib.sha256(rq[2]).hexdigest() == SHA["s5-noai"] and "Adopt our constitution" in R.body(page),\n       {"served": hashlib.sha256(rq[2]).hexdigest()[:16], "noai": SHA["s5-noai"][:16]})',
     'hashlib.sha256(rq[2]).hexdigest() == SHA["s5n-noai"] and "Adopt our constitution" in R.body(page),\n       {"served": hashlib.sha256(rq[2]).hexdigest()[:16], "noai": SHA["s5n-noai"][:16]})', "the served page is S5N"),
    ("H3", "the page served is the S5 'no AI' variant, byte for byte", "the page served is the S5N (neutral) 'no AI' variant, byte for byte", "label"),
    ("H4", 'ok(G, "A2 Only then is the S5 variant with AI served, byte for byte", hashlib.sha256(rq[2]).hexdigest() == SHA["s5"],',
     'ok(G, "A2 Only then is the S5N (neutral) variant with AI served, byte for byte", hashlib.sha256(rq[2]).hexdigest() == SHA["s5n"],', "the served page is S5N"),
    ("H5", '"S5 I7b: without a server, the page applies the same parent rule": "!parentHold(q)" in page_src and "function parentHold(text)" in page_src}',
     '"S5 I7b: without a server, the page applies the same parent rule": "!parentHold(q)" in page_src and "function parentHold(text)" in page_src,\n'
     '              "neutral: no <studio name> credit": "© <studio name>" not in page_src,\n'
     '              "neutral: none of the original images (SHA-256)": not ({hashlib.sha256(__import__("base64").b64decode(m.group(1))).hexdigest() for m in re.finditer(r"data:image/[a-z0-9.+-]+;base64,([A-Za-z0-9+/=]+)", page_src)} & set(json.load(open(os.path.join(HERE, "data", "original_media_sha256.json")))["sha256"]))}',
     "static checks for the neutral build"),
    ("H6", '       "adult-only research demonstration" in t and "must not be used by or with children" in t, "")',
     '       "adult-only research demonstration" in t and "must not be used by or with children" in t, "")\n'
     '    ok(G, "C2d The start page says that this neutral build contains none of the Captain Commander artwork (no rights record)",\n'
     '       "contains none of the Captain Commander artwork" in t, "")', "new check C2d"),
])
json.dump(rec, open(REC, "w"), indent=1, ensure_ascii=False)
print({k: len(v["edits"]) for k, v in rec["files"].items()})
