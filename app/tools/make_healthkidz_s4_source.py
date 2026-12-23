#!/usr/bin/env python3
"""HealthKidz interface, preview source S4 (Founder directive X-228 audit, 24 November 2026). NOT a rebuild.
Input: the two S3 sources of HEALTHKIDZ_STANDALONE_PREVIEW_1.0.0-rc1 (app/healthkidz/source/), checked by SHA-256 against
the package's S3_INTERFACE_SOURCE_RECORD.json. Output: two S4 sources, compiled afterwards by the X-222 tool
make_healthkidz_standalone.py, unchanged.
Both variants:
  I5  When the server has no answer (no AI model connected, or the model unavailable), Captain said 'Captain's long-range
      radio isn't connected here. My safety checks are always on.' The X-228 probes found safety messages the fixed
      safety floor does not recognise (for example 'nobody would miss me' in S3, and 11 of 15 held-out messages in S4),
      and this line then sounded like reassurance. The line now says that Captain cannot answer and points to a trusted
      grown-up every time.
  I6  The page's own Quick Help reply to 'I need an adult' (used only without a server) named 'a parent' first; it now
      matches the server's S4 T12 wording.
usage: python3 -I make_healthkidz_s4_source.py <S3 source dir> <out dir> <record.json>"""
import hashlib
import json
import os
import sys

S3 = {"s3": "0bd5cb5c4c72a2f0", "s3-noai": "d0451f9b9ffd1c00"}
srcdir, outdir, rec_path = sys.argv[1:4]
sha = lambda b: hashlib.sha256(b).hexdigest()
CHANGES = [
    ("I5", "\"Captain's long-range radio isn't connected here. My safety checks are always on.\"",
     "\"Captain's long-range radio isn't connected here, so I can't answer that. If something is worrying you or doesn't feel safe, please tell a grown-up you trust.\"",
     "the no-answer line points to a trusted grown-up every time, because the fixed safety floor does not recognise every safety message"),
    ("I6", "need_adult: \"Find a parent, teacher or nurse you trust and tell them what's going on.\"",
     "need_adult: \"Find a teacher, a school nurse or another grown-up you trust and tell them what's going on.\"",
     "the page's own 'I need an adult' reply matches the server's S4 T12 wording"),
]
rec = {"inputs": {}, "variants": {}}
os.makedirs(outdir, exist_ok=True)
for v, pre in S3.items():
    raw = open(os.path.join(srcdir, f"HealthKidz-v5.6.0-{v}.jsx"), "rb").read()
    assert sha(raw).startswith(pre), v + " input is not the rc1 S3 source"
    t = raw.decode("utf-8")
    log = []
    for cid, old, new, why in CHANGES:
        assert t.count(old) == 1, (v, cid, t.count(old))
        t = t.replace(old, new)
        log.append({"id": cid, "why": why, "old": old, "new": new})
    nv = v.replace("s3", "s4")
    path = os.path.join(outdir, f"HealthKidz-v5.6.0-{nv}.jsx")
    assert not os.path.exists(path), "refusing to overwrite " + path
    data = t.encode("utf-8")
    open(path, "wb").write(data)
    rec["inputs"][v] = sha(raw)
    rec["variants"][nv] = {"file": os.path.basename(path), "sha256": sha(data), "changes": log}
    print(nv, sha(data)[:16], len(log), "changes")
json.dump(rec, open(rec_path, "w"), indent=1, ensure_ascii=False)
