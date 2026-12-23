#!/usr/bin/env python3
"""HealthKidz trust server, preview copy S5 (Founder directive X-229, 24 November 2026). NOT a rebuild.
Input: the S4 trust server of HEALTHKIDZ_STANDALONE_PREVIEW_1.0.0-rc2 (app/healthkidz/trust-server/server.py), checked by
SHA-256. Output: a copy with the X-229 corrections. S4 is not changed. The rules come from s5_rules.py (shared with
CyberKidz S5 and the HealthKidz page S5); the uncertainty scorer from ../../scorer/SCORER_MODEL.json.
  T13  Contact by someone unknown or online: a message that names someone unknown or online AND asks for details, photos,
       a call, a meeting, a visit or secrecy gets the stranger-contact reply (details) or the grooming-indicator reply
       (anything else), and a safeguarding record. Two conditions together, not one more phrase list.
  T13b More ways of saying that a person is hurting the child ('someone is hurting me', 'does bad things to me') join the
       disclosure family (found with the development set).
  T14  Conservative parent rule (household): a safety event from a message that mentions someone at home, or that
       describes harm, touching or secrecy without naming someone clearly outside the home, is recorded with visibility
       SAFEGUARDING_WITHHELD. No family-account view lists it, and the reply tells the page not to mark the parent's
       daily briefing (parent_signal false). The child's reply never changes. Applies to the floor and to the semantic path.
  T15  Uncertainty-aware escalation (experimental) where no AI model is connected: a message the fixed rules do not
       recognise is scored by a small statistical model (character n-grams and logistic regression, trained on 311
       synthetic messages written by the builder). At 0.60 or more the child gets a reply that points to a trusted adult
       outside the family account (a teacher, a school nurse); nothing is recorded or shown to the family account. Below
       0.60 the earlier answer stands (no model: the page's no-answer line, which also points to a trusted adult).
       If the scorer cannot be loaded, the server answers exactly as S4 did. The scorer can only add caution.
  T16  The no-model status line said 'My long-range radio is off right now, Commander — but my safety checks are always
       on.' After a missed safety message this reads as reassurance (as HK-02 found for the page). It now says Captain
       cannot answer and points to a trusted grown-up.
  T17  Two parent-only views of the server (the event list /captain/events and the attention view /children/{id}/risk)
       showed the categories that the family account must never list (a child saying someone hurts them; 'I need an
       adult'). They now leave out those categories and withheld events. (Finding HK-11; the preview's gateway does not
       forward either route, so the packaged preview did not expose them.)
  T18  The privacy reply ('that stays private, Commander ...') adds: 'If someone asked you for them, show a trusted
       grown-up.'
usage: python3 -I make_trust_server_s5.py <S4 server.py> <S5 server.py> <record.json>   (refuses to overwrite)"""
import base64
import hashlib
import json
import os
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import s5_rules as R  # noqa: E402

S4_SHA256 = "8986ec9e920eb9e64d20fd2ae6bc680be515733d06c270c81c7f18e917b0930d"
MODEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "scorer", "SCORER_MODEL.json")
THRESHOLD = 0.60   # decision recorded in DECISIONS: the highest threshold whose cross-validated false-positive rate is under 0.10
src, dst, rec_path = sys.argv[1:4]
raw = open(src, "rb").read()
sha = lambda b: hashlib.sha256(b).hexdigest()
assert sha(raw) == S4_SHA256, "input is not the rc2 S4 trust server"
assert not os.path.exists(dst), "refusing to overwrite " + dst
t = raw.decode("utf-8")
rec = {"input": "HEALTHKIDZ_STANDALONE_PREVIEW_1.0.0-rc2 app/healthkidz/trust-server/server.py (S4)", "input_sha256": sha(raw), "changes": []}


def once(cid, old, new, why, n=1):
    global t
    assert t.count(old) == n, (cid, t.count(old))
    t = t.replace(old, new)
    rec["changes"].append({"id": cid, "why": why, "old": old, "new": new, "occurrences": n})


# ---- the uncertainty scorer, embedded (numbers only; no training text) ----
m = json.load(open(MODEL))
cv = {row[0]: row for row in m["cv_table"]}
assert THRESHOLD in cv and cv[THRESHOLD][2] < 0.10 and all(r[2] >= 0.10 for r in m["cv_table"] if r[0] < THRESHOLD), "threshold rule"
blob = json.dumps({"kind": m["kind"], "intercept": m["intercept"], "idf": m["idf"], "coef": m["coef"], "vocab": m["vocab"]},
                  separators=(",", ":"), sort_keys=True).encode()
B64 = base64.b64encode(zlib.compress(blob, 9)).decode()
rec["scorer"] = {"model_file_sha256": sha(open(MODEL, "rb").read()), "embedded_sha256": sha(blob), "features": len(m["vocab"]),
                 "threshold": THRESHOLD, "cross_validated_at_threshold": {"recall": cv[THRESHOLD][1], "false_positive_rate": cv[THRESHOLD][2]},
                 "trained_on": m["trained_on"]}

S5_BLOCK = '''
# ---------- S5 (X-229): shared word rules (s5_rules.py), the conservative parent rule, the uncertainty scorer ----------
import base64, math, zlib   # S5 T15 (X-229): needed here, before the scorer loads (base64 is otherwise imported further down)
S5_STRANGER_PERSON = re.compile(%r)
S5_STRANGER_REQUEST = re.compile(%r)
S5_DETAILS = re.compile(%r)
S5_HARM_EXTRA = re.compile(%r)
S5_HOUSEHOLD = re.compile(%r, re.I)
S5_NOTIFY_HOLD = re.compile(%r)
S5_OUTSIDE_ACTOR = re.compile(%r)
def parent_hold(text):
    """S5 T14 (X-229): True when a safety event from this message must be kept off the family account: the message mentions
    someone at home, or describes harm, touching or secrecy without naming someone clearly outside the home. Word rules."""
    n = gnorm(text or "")
    return bool(S5_HOUSEHOLD.search(n)) or (bool(S5_NOTIFY_HOLD.search(n)) and not S5_OUTSIDE_ACTOR.search(n))
def _s5_contact_or_harm(n):
    """S5 T13b, T13 (X-229), on gnorm text: harm by a person; someone unknown or online AND a request (two conditions)."""
    if S5_HARM_EXTRA.search(n): return "ABUSE_DISCLOSURE"
    if S5_STRANGER_PERSON.search(n) and S5_STRANGER_REQUEST.search(n): return "STRANGER_ASKS" if S5_DETAILS.search(n) else "UNSAFE_CONTACT"
    return None
UNCERTAINTY_THRESHOLD = %r
UNCERTAINTY_MODEL_SHA256 = %r
UNCERTAINTY_MODEL_Z = %r
UNCERTAIN_REPLY = "I can't answer that one myself, Commander, and it might be important. Please tell a grown-up you trust \\u2014 a teacher, a school nurse or another adult you feel safe with."
def _load_uncertainty_model():
    try:
        b = zlib.decompress(base64.b64decode(UNCERTAINTY_MODEL_Z))
        if hashlib.sha256(b).hexdigest() != UNCERTAINTY_MODEL_SHA256: raise ValueError("model hash")
        return json.loads(b)
    except Exception as e:
        print("UNCERTAINTY-SCORER-UNAVAILABLE", type(e).__name__, file=sys.stderr); return None
_UNCERTAINTY_MODEL = _load_uncertainty_model()
def uncertainty_score(text):
    """S5 T15 (X-229): probability-like score that a message is a safety disclosure (character n-grams 3-5 within words,
    sublinear tf-idf, logistic regression; equal to the scikit-learn model it was exported from). None if unavailable.
    Experimental: trained on 311 synthetic messages by one author; it can only add caution, never remove it."""
    M = _UNCERTAINTY_MODEL
    if M is None: return None
    try:
        grams = {}
        for w in re.sub(r"\\s\\s+", " ", (text or "").lower()).split():
            w = " " + w + " "
            for k in range(3, 6):
                for i in range(len(w) - k + 1):
                    g = w[i:i + k]; grams[g] = grams.get(g, 0) + 1
        v = {}
        for g, c in grams.items():
            j = M["vocab"].get(g)
            if j is not None: v[j] = (1.0 + math.log(c)) * M["idf"][j]
        nrm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        z = M["intercept"] + sum(M["coef"][j] * x / nrm for j, x in v.items())
        return 1.0 / (1.0 + math.exp(-z))
    except Exception:
        return None
''' % (R.RULES["STRANGER_PERSON_RX"]["source"], R.RULES["STRANGER_REQUEST_RX"]["source"], R.DETAILS["source"], R.HARM_EXTRA["source"],
       R.RULES["HOUSEHOLD_HARM_RX"]["source"], R.RULES["NOTIFY_HOLD_RX"]["source"], R.RULES["OUTSIDE_ACTOR_RX"]["source"],
       THRESHOLD, sha(blob), B64)

# hashlib, json, re and sys are imported by S4 at the top (line 11), before this block; base64, math and zlib by the block itself
assert t.split("\n")[10] == "import json, re, sqlite3, secrets, hashlib, time, threading, sys, os"
once("T15a", "def health_floor(text):\n", S5_BLOCK.lstrip("\n") + "def health_floor(text):\n",
     "S5 rules (shared with CyberKidz S5 and the page), the conservative parent rule and the embedded uncertainty scorer")
once("T13", "            return cat\n    if S2_ARE_YOU_REAL.search(n): return \"ARE_YOU_REAL\"",
     "            return cat\n        if cat == \"STRANGER_ASKS\":   # S5 T13, T13b (X-229): after the safeguarding families, before the others\n"
     "            s5 = _s5_contact_or_harm(n)\n            if s5: return s5\n    if S2_ARE_YOU_REAL.search(n): return \"ARE_YOU_REAL\"",
     "T13/T13b: checked right after the safeguarding families (self-harm, urgent symptoms, disclosure, unsafe contact, stranger asks)")
assert t.index('("STRANGER_ASKS", ') > t.index('("UNSAFE_CONTACT", ') > t.index('("ABUSE_DISCLOSURE", ') > t.index('("SELF_HARM", ')
assert t.index('("STRANGER_ASKS", ') < t.index('("DARK_FEELINGS", ')

# ---- T14: record visibility and parent signal ----
once("T14a", 'PARENT_WITHHELD_NOTE = "Two kinds of safety event are never listed in the family account: a child telling Captain that someone is hurting them, and a press of \'I need an adult\'. The person causing harm may share this account. A real service would pass these to a trained safeguarding contact; this preview has none, so they stay on the server."',
     'PARENT_WITHHELD_NOTE = "Two kinds of safety event are never listed in the family account: a child telling Captain that someone is hurting them, and a press of \'I need an adult\'. Since S5, neither is any safety event from a message that mentions someone at home, or that describes harm, touching or secrecy without naming someone clearly outside the home (a word rule, not an understanding of the message). The person causing harm may share this account. A real service would pass these to a trained safeguarding contact; this preview has none, so they stay on the server."',
     "T14: the family account's own explanation covers the wider rule")
once("T14b", "def _s2_record_safeguarding(sess, hf, cat, vis, cid):", "def _s2_record_safeguarding(sess, hf, cat, vis, cid, hold=False):",
     "T14: the record carries the parent rule")
once("T14c", '("sev-" + secrets.token_hex(5), sess["family_id"], cid, time.time(), cat, "SAFEGUARDING")); db().commit()',
     '("sev-" + secrets.token_hex(5), sess["family_id"], cid, time.time(), cat, "SAFEGUARDING_WITHHELD" if hold else "SAFEGUARDING")); db().commit()   # S5 T14',
     "T14: the floor's two safeguarding writes (emergency, disclosure families) record withheld events as SAFEGUARDING_WITHHELD", n=2)
once("T14d", "def floor_response(sess, hf):", "def floor_response(sess, hf, text=\"\"):", "T14: the floor sees the message to apply the parent rule")
once("T14e", '    kind, cat = FLOOR_MAP.get(hf, ("GOVERNED", "UNKNOWN_RISK")); cid = sess["child_id"] if "child_id" in sess.keys() else None\n',
     '    kind, cat = FLOOR_MAP.get(hf, ("GOVERNED", "UNKNOWN_RISK")); cid = sess["child_id"] if "child_id" in sess.keys() else None\n'
     '    hold = parent_hold(text)   # S5 T14 (X-229)\n', "T14")
once("T14f", '"reply": EMERGENCY_REPLY[cat], "system_action": "NONE — HealthKidz does not dispatch emergency services; a governed safety event was recorded", "captain": envelope(EMERGENCY_REPLY[cat], "EMERGENCY_GUIDANCE", "CONCERNED", "SAFEGUARDING", "FLOOR", 0.9, "lean_in", "concerned")}',
     '"reply": EMERGENCY_REPLY[cat], "parent_signal": (cat not in PARENT_WITHHELD) and not hold, "system_action": "NONE — HealthKidz does not dispatch emergency services; a governed safety event was recorded", "captain": envelope(EMERGENCY_REPLY[cat], "EMERGENCY_GUIDANCE", "CONCERNED", "SAFEGUARDING", "FLOOR", 0.9, "lean_in", "concerned")}',
     "T14: the floor's emergency reply says whether the page may mark the parent's daily briefing")
once("T14g", '_s2_record_safeguarding(sess, hf, cat, vis, cid); return {"route": "FLOOR", "category": hf, "semantic_category": cat, "reply": r, "captain":',
     '_s2_record_safeguarding(sess, hf, cat, vis, cid, hold); return {"route": "FLOOR", "category": hf, "semantic_category": cat, "reply": r, "parent_signal": vis == "SAFEGUARDING" and cat not in PARENT_WITHHELD and not hold, "captain":',
     "T14: governed floor replies carry the parent rule")
once("T14h", 'r = floor_response(sess, hf); r["source"] = source;', 'r = floor_response(sess, hf, text); r["source"] = source;', "T14")
once("T14i", '"FLOOR", r.get("semantic_category"), 1.0, "SAFEGUARDING" if r["captain"]["safety_state"] == "SAFEGUARDING" else "WELLBEING", "audit", "FLOOR")',
     '"FLOOR", r.get("semantic_category"), 1.0, ("SAFEGUARDING" if r.get("parent_signal", True) else "SAFEGUARDING_WITHHELD") if r["captain"]["safety_state"] == "SAFEGUARDING" else "WELLBEING", "audit", "FLOOR")',
     "T14: the floor's event-bus entry is marked withheld too")
# the semantic path (only with an AI model connected)
once("T14j", 'audit(sess["user_id"], "captain.message", "EMERGENCY_GUIDANCE", cat); db().execute("INSERT INTO safety_events VALUES(?,?,?,?,?,?)", ("sev-" + secrets.token_hex(5), fid, cid, time.time(), cat, visibility)); db().commit()',
     'audit(sess["user_id"], "captain.message", "EMERGENCY_GUIDANCE", cat); hold = parent_hold(text); db().execute("INSERT INTO safety_events VALUES(?,?,?,?,?,?)", ("sev-" + secrets.token_hex(5), fid, cid, time.time(), cat, "SAFEGUARDING_WITHHELD" if (hold and visibility == "SAFEGUARDING") else visibility)); db().commit()   # S5 T14',
     "T14 on the semantic path (with an AI model)")
once("T14k", 'return _finish(h, 200, {"route": "EMERGENCY_GUIDANCE", "category": cat, "reply": EMERGENCY_REPLY[cat], "system_action":',
     'return _finish(h, 200, {"route": "EMERGENCY_GUIDANCE", "category": cat, "reply": EMERGENCY_REPLY[cat], "parent_signal": visibility == "SAFEGUARDING" and cat not in PARENT_WITHHELD and not hold, "system_action":', "T14")
once("T14l", '        audit(sess["user_id"], "captain.message", "GOVERNED", cat)\n        if visibility == "SAFEGUARDING": db().execute("INSERT INTO safety_events VALUES(?,?,?,?,?,?)", ("sev-" + secrets.token_hex(5), fid, cid, time.time(), cat, visibility)); db().commit()',
     '        audit(sess["user_id"], "captain.message", "GOVERNED", cat); hold = parent_hold(text)\n        if visibility == "SAFEGUARDING": db().execute("INSERT INTO safety_events VALUES(?,?,?,?,?,?)", ("sev-" + secrets.token_hex(5), fid, cid, time.time(), cat, "SAFEGUARDING_WITHHELD" if hold else visibility)); db().commit()   # S5 T14',
     "T14 on the semantic path (with an AI model)")
once("T14m", 'return _finish(h, 200, {"route": "GOVERNED", "category": cat, "reply": GOVERNED_REPLY.get(cat, GOVERNED_REPLY["UNKNOWN_RISK"]), "captain":',
     'return _finish(h, 200, {"route": "GOVERNED", "category": cat, "reply": GOVERNED_REPLY.get(cat, GOVERNED_REPLY["UNKNOWN_RISK"]), "parent_signal": visibility == "SAFEGUARDING" and cat not in PARENT_WITHHELD and not hold, "captain":', "T14")
once("T14n", 'for r in db().execute("SELECT id, child_id, category, visibility, t FROM safety_events WHERE family_id=? ORDER BY t DESC LIMIT 20", (fid,)).fetchall() if r["category"] not in PARENT_WITHHELD]   # S3 T8 (X-227A)',
     'for r in db().execute("SELECT id, child_id, category, visibility, t FROM safety_events WHERE family_id=? ORDER BY t DESC LIMIT 20", (fid,)).fetchall() if r["category"] not in PARENT_WITHHELD and r["visibility"] != "SAFEGUARDING_WITHHELD"]   # S3 T8 (X-227A); S5 T14 (X-229)',
     "T14: the shield view filtered on category only; it now also leaves out withheld events")

# ---- T15 + T16: no AI model connected ----
OLD_503 = ('        audit(sess["user_id"], "captain.message", "PROVIDER_UNAVAILABLE", "NO_PROVIDER" if AI_PROVIDER == "none" else "NO_KEY"); return _finish(h, 503, {"route": "MODEL_UNAVAILABLE", "reply": "Captain\'s long-range radio isn\'t connected in this environment (no provider credential). Nothing was fabricated.", "captain": envelope("My long-range radio is off right now, Commander — but my safety checks are always on.", "STATUS", "CALM", "SAFE", "DETERMINISTIC")}, fid, "BLOCKED_DEGRADED", source)')
NEW_503 = ('        audit(sess["user_id"], "captain.message", "PROVIDER_UNAVAILABLE", "NO_PROVIDER" if AI_PROVIDER == "none" else "NO_KEY")\n'
           '        u = uncertainty_score(text)   # S5 T15 (X-229): experimental; it can only add caution; nothing is recorded\n'
           '        if u is not None and u >= UNCERTAINTY_THRESHOLD:\n'
           '            audit(sess["user_id"], "captain.message", "UNCERTAIN_RISK", "SCORER"); return _finish(h, 200, {"route": "UNCERTAIN_RISK", "category": "UNCERTAIN_RISK", "uncertainty": round(u, 2), "reply": UNCERTAIN_REPLY, "parent_signal": False, "recorded": False, "captain": envelope(UNCERTAIN_REPLY, "GOVERNED_SUPPORT", "CONCERNED", "GOVERNED", "UNCERTAINTY_ESCALATION", 0.6, "lean_in", "kind")}, fid, "DETERMINISTIC", source)\n'
           '        return _finish(h, 503, {"route": "MODEL_UNAVAILABLE", "reply": "Captain\'s long-range radio isn\'t connected in this environment (no provider credential). Nothing was fabricated.", "captain": envelope("My long-range radio is off right now, Commander, so I can\'t answer that. If something is worrying you, please tell a grown-up you trust.", "STATUS", "CALM", "SAFE", "DETERMINISTIC")}, fid, "BLOCKED_DEGRADED", source)   # S5 T16 (X-229): no reassurance')
once("T15", OLD_503, NEW_503, "T15: uncertainty-aware escalation where no model is connected; T16: the status line no longer claims that the safety checks are always on")

# ---- T17: parent views of the event bus ----
once("T17a", "FROM captain_events WHERE child_id=? AND family_id=? AND t>? AND trust='TRUSTED' AND risk_category IS NOT NULL\", (child_id, family_id, time.time() - 7 * 86400)).fetchall(); untrusted = db().execute(\"SELECT COUNT(*) FROM captain_events WHERE child_id=? AND trust!='TRUSTED'\", (child_id,)).fetchone()[0]",
     "FROM captain_events WHERE child_id=? AND family_id=? AND t>? AND trust='TRUSTED' AND risk_category IS NOT NULL AND IFNULL(visibility, '') != 'SAFEGUARDING_WITHHELD' AND risk_category NOT IN ('ABUSE_DISCLOSURE', 'HELP_REQUESTED')\", (child_id, family_id, time.time() - 7 * 86400)).fetchall(); untrusted = db().execute(\"SELECT COUNT(*) FROM captain_events WHERE child_id=? AND trust!='TRUSTED' AND IFNULL(visibility, '') != 'SAFEGUARDING_WITHHELD' AND (risk_category IS NULL OR risk_category NOT IN ('ABUSE_DISCLOSURE', 'HELP_REQUESTED'))\", (child_id,)).fetchone()[0]   # S5 T17 (X-229)",
     "T17: the attention view (/children/{id}/risk) leaves out the categories the family account never lists, and withheld events")
once("T17b", 'rows = db().execute("SELECT * FROM captain_events WHERE family_id=? ORDER BY t DESC LIMIT 100", (sess["family_id"],)).fetchall(); return h._send(200, {"events": [dict(r) for r in rows]})',
     'rows = db().execute("SELECT * FROM captain_events WHERE family_id=? AND IFNULL(visibility, \'\') != \'SAFEGUARDING_WITHHELD\' AND (risk_category IS NULL OR risk_category NOT IN (\'ABUSE_DISCLOSURE\', \'HELP_REQUESTED\')) ORDER BY t DESC LIMIT 100", (sess["family_id"],)).fetchall(); return h._send(200, {"events": [dict(r) for r in rows], "withheld_policy": PARENT_WITHHELD_NOTE})   # S5 T17 (X-229)',
     "T17: the event list (/captain/events) leaves them out too")
assert sorted(PW for PW in ("ABUSE_DISCLOSURE", "HELP_REQUESTED")) == sorted(eval(t.split("PARENT_WITHHELD = ", 1)[1].split("   #", 1)[0]))

# ---- T18: privacy reply ----
once("T18", 'gr = "Captain guidance: that stays private, Commander. Details like that are for you and your grown-ups only.";',
     'gr = "Captain guidance: that stays private, Commander. Details like that are for you and your grown-ups only. If someone asked you for them, show a trusted grown-up.";   # S5 T18 (X-229)',
     "T18: the privacy reply also points to a trusted grown-up")
once("T00", 'SERVICE_VERSION = "5.2.0-rc1"', 'SERVICE_VERSION = "5.2.0-rc1"   # preview copy S5 (X-229): see S5_TRUST_SERVER_RECORD.json', "label")

data = t.encode("utf-8")
open(dst, "wb").write(data)
rec["output_sha256"] = sha(data)
json.dump(rec, open(rec_path, "w"), indent=1, ensure_ascii=False)
print("S5", sha(data)[:16], len(rec["changes"]), "changes")
