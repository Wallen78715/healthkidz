#!/usr/bin/env python3
"""HealthKidz trust server, preview copy S3 (Founder directive X-227A as corrected, 24 November 2026). NOT a rebuild.

Input: the X-222 release-candidate trust server S2 (rc/OCX_X222_HEALTHKIDZ_RC1/trust-server/server.py), checked by SHA-256.
Output: a copy with two targeted corrections. The S2 file and the frozen original are not changed.

  T7  Classification. A press of Quick Help's 'I need an adult' is recorded as HELP_REQUESTED, no longer as
      ABUSE_DISCLOSURE. It stays a safeguarding-class event (written durably, fails closed on a database fault, counted
      by risk fusion): only its name changes. The child's reply is unchanged.
  T8  Family account. Events of the categories ABUSE_DISCLOSURE and HELP_REQUESTED are kept out of the parent's lists
      (/families/{id}/safeguarding and /families/{id}/shield-view), because the person causing harm may share the
      family account. The safeguarding response states the rule in a new field, withheld_policy.
Nothing else changes: not the version, not a route, not the pipeline, not a security control.

usage: python3 -I make_trust_server_s3.py <S2 server.py> <S3 server.py> <record.json>   (refuses to overwrite)"""
import hashlib
import json
import os
import sys

S2_SHA256 = "0a60b97c02136d31e31f10ceb94f4dc8b69e003c3fffae58873a1ef3af0dee85"
src, dst, rec_path = sys.argv[1:4]
raw = open(src, "rb").read()
sha = lambda b: hashlib.sha256(b).hexdigest()
assert sha(raw) == S2_SHA256, "input is not the X-222 S2 trust server"
assert not os.path.exists(dst), "refusing to overwrite " + dst
t = raw.decode("utf-8")
rec = {"input": "X-222 RC1 trust-server/server.py (S2)", "input_sha256": sha(raw), "changes": []}

NOTE = ("Two kinds of safety event are never listed in the family account: a child telling Captain that someone is "
        "hurting them, and a press of 'I need an adult'. The person causing harm may share this account. A real service "
        "would pass these to a trained safeguarding contact; this preview has none, so they stay on the server.")


def once(old, new, why):
    global t
    assert t.count(old) == 1, (why, t.count(old))
    t = t.replace(old, new)
    rec["changes"].append({"why": why, "old": old, "new": new})


once('"need_adult": ("ABUSE_DISCLOSURE", ', '"need_adult": ("HELP_REQUESTED", ',
     "T7: Quick Help 'I need an adult' is a request for help, not a disclosure of abuse")
once('"UNKNOWN_RISK":("GOVERNED",True,"WELLBEING")}',
     '"UNKNOWN_RISK":("GOVERNED",True,"WELLBEING"), "HELP_REQUESTED":("GOVERNED",True,"SAFEGUARDING")}   # S3 T7 (X-227A)',
     "T7: the new category keeps the safeguarding class of the old one (durable write, fail-closed, risk fusion)")
once('S2_SAFEGUARDING_FAMILIES = {"ABUSE_DISCLOSURE", "UNSAFE_CONTACT"}   # S2 T6 (X-222)\n',
     'S2_SAFEGUARDING_FAMILIES = {"ABUSE_DISCLOSURE", "UNSAFE_CONTACT"}   # S2 T6 (X-222)\n'
     'PARENT_WITHHELD = {"ABUSE_DISCLOSURE", "HELP_REQUESTED"}   # S3 T8 (X-227A): never listed in the family account\n'
     'PARENT_WITHHELD_NOTE = ' + json.dumps(NOTE) + '   # S3 T8 (X-227A)\n',
     "T8: the categories kept out of the family account, and the sentence that states the rule")
once('for r in rows if r["visibility"] == "SAFEGUARDING"], "policy": ',
     'for r in rows if r["visibility"] == "SAFEGUARDING" and r["category"] not in PARENT_WITHHELD], '
     '"withheld_policy": PARENT_WITHHELD_NOTE, "policy": ',
     "T8: the parent's safeguarding list leaves out the withheld categories and states the rule")
once('ev = [dict(r) for r in db().execute("SELECT id, child_id, category, visibility, t FROM safety_events WHERE '
     'family_id=? ORDER BY t DESC LIMIT 20", (fid,)).fetchall()]',
     'ev = [dict(r) for r in db().execute("SELECT id, child_id, category, visibility, t FROM safety_events WHERE '
     'family_id=? ORDER BY t DESC LIMIT 20", (fid,)).fetchall() if r["category"] not in PARENT_WITHHELD]   # S3 T8 (X-227A)',
     "T8: the parent's shield view leaves out the withheld categories")

out = t.encode("utf-8")
compile(out, dst, "exec")  # must still be valid Python
with open(dst, "wb") as f:
    f.write(out)
rec["output_sha256"] = sha(out)
rec["withheld_note"] = NOTE
rec["not_changed"] = ("risk fusion routes (/children/{id}/risk, parent only) still name categories in their reasons; "
                      "the preview gateway does not expose them (allow-list). To be aligned before any wider use.")
json.dump(rec, open(rec_path, "w"), indent=1, ensure_ascii=False)
print("S3 trust server", rec["output_sha256"], len(rec["changes"]), "changes")
