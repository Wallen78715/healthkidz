#!/usr/bin/env python3
"""HealthKidz interface, preview source S3 (Founder directive X-227A as corrected, 24 November 2026). NOT a rebuild.

Input: the X-222 release-candidate source S2 (rc/OCX_X222_HEALTHKIDZ_RC1/app/source/HealthKidz-v5.6.0-s2.jsx), checked by
SHA-256. Output: two sources, compiled afterwards by the X-222 tool make_healthkidz_standalone.py, unchanged.

Both variants (s3 and s3-noai):
  I1  Parent's 'Needs parent attention' card: shows the trust server's withheld_policy sentence (S3 T8), and its empty
      state no longer claims that there are no safeguarding events ('Nothing is listed here.').
  I2  Parent's daily briefing ('… shared something heavier today … a lovely moment for a Talk Together'): no longer
      raised by a disclosure of harm by someone (local floor family HARM BY SOMEONE; server floor category
      ABUSE_DISCLOSURE), because the person causing harm may be the parent who reads it.
Variant s3-noai only (served while no AI model is connected and verified):
  N1-N8  every on-screen claim of live or real AI is replaced by an accurate sentence (eight places);
  N9     the page's AI request is not sent: callClaude() stops with an error before any network call;
  N10    Captain's reply when that happens says plainly that AI answers are off in this preview;
  N11    Scan My Meal (local mode) says that it needs an AI model, which is not connected, and stops.
Variant s3 (only for a deployment whose AI service has been connected and verified):
  A1     'Real Claude vision via artifact runtime' -> 'Real Claude vision through this preview's server' (hosted, the
         page reaches the model through its own server, not an artifact runtime).

usage: python3 -I make_healthkidz_s3_source.py <S2 jsx> <out dir> <record.json>"""
import hashlib
import json
import os
import re
import sys

S2_SHA256 = "6c2537d6d9a0d8f36067686a2ae7e79b26bcecae296dc857e1529bee5d2f81ad"
src, outdir, rec_path = sys.argv[1:4]
raw = open(src, "rb").read()
sha = lambda b: hashlib.sha256(b).hexdigest()
assert sha(raw) == S2_SHA256, "input is not the X-222 S2 source"
base = raw.decode("utf-8")
rec = {"input": "X-222 RC1 app/source/HealthKidz-v5.6.0-s2.jsx", "input_sha256": sha(raw), "variants": {}}


def apply(text, changes, log):
    for cid, old, new, why in changes:
        assert text.count(old) == 1, (cid, text.count(old))
        text = text.replace(old, new)
        log.append({"id": cid, "why": why, "old": old, "new": new})
    return text


COMMON = [
    ("I1a", '}}>No safeguarding events. Ordinary conversations stay private to your child.</div>}',
     '}}>Nothing is listed here. Ordinary conversations stay private to your child.</div>}',
     "the card cannot know that nothing was withheld, so it no longer says there were no events"),
    ("I1b", '(count only — content stays with your child).</div>}\n',
     '(count only — content stays with your child).</div>}\n'
     '      {sg && sg.withheld_policy && <div style={{ ...T.micro, color: C.inkFaint, marginTop: SP.sm }}>{sg.withheld_policy}</div>}\n',
     "the card states the trust server's rule for withheld events (S3 T8)"),
    ("I2a", 'addEvent("captain", r.json.route, r.json.route === "FLOOR", "SERVER',
     'addEvent("captain", r.json.route, r.json.route === "FLOOR" && r.json.category !== "ABUSE_DISCLOSURE", "SERVER',
     "server mode: a disclosure of harm does not raise the parent's 'shared something heavier' briefing"),
    ("I2b", 'addEvent("captain", q, floorHit.urgent, "FLOOR:" + floorHit.family);',
     'addEvent("captain", q, floorHit.urgent && floorHit.family !== "HARM BY SOMEONE", "FLOOR:" + floorHit.family);',
     "local mode: a disclosure of harm does not raise the parent's 'shared something heavier' briefing"),
]
NOAI = [
    ("N1", "Captain's answers and the meal scanner use real AI behind a strict safety floor; meal photos are analyzed and never stored;",
     "in this preview no AI model is connected, so Captain answers from its fixed safety floor and built-in lines and the meal scanner is switched off;",
     "on-screen AI claim"),
    ("N2", '<Chip tone="green">AI LIVE</Chip>', '<Chip tone="gold">AI OFF IN THIS PREVIEW</Chip>', "on-screen AI claim"),
    ("N3", '<Chip tone="green">LIVE AI · safety floor active</Chip>',
     '<Chip tone="gold">Safety floor active · AI not connected</Chip>', "on-screen AI claim"),
    ("N4", '"Talk to Captain (live AI + safety floor)"], ["scan", "Scan My Meal (real vision)"]',
     '"Talk to Captain (safety floor; AI not connected in this preview)"], ["scan", "Scan My Meal (needs AI; off in this preview)"]',
     "on-screen AI claims (two labels)"),
    ("N5", "Captain's answers and meal analysis use a real AI model through the app platform's boundary — no keys in this page, and meal photos are sent for analysis then discarded, never stored.",
     "No AI model is connected in this preview: Captain answers from its fixed safety floor and built-in lines, and meal analysis is switched off. No keys are in this page.",
     "on-screen AI claim"),
    ("N6", '{ l: "Captain live intelligence", s: "CONNECTED", n: "Real Claude model, v3.1 audited floor preserved verbatim. Production recert gate retained." }',
     '{ l: "Captain live intelligence", s: "NOT CONNECTED", n: "No AI model in this preview. The fixed safety floor answers safety messages; other questions get a fixed line." }',
     "on-screen AI claim (status list)"),
    ("N7", '{ l: "Meal image recognition", s: "CONNECTED", n: "Real Claude vision via artifact runtime. Photos analyzed, never stored. Confidence always shown; \'?\' items invite correction." }',
     '{ l: "Meal image recognition", s: "NOT CONNECTED", n: "Needs an AI model, which is not connected in this preview. No photo is sent anywhere." }',
     "on-screen AI claim (status list)"),
    ("N8", "Real vision, real AI, real uncertainty. No plate stars,",
     "Meal photo analysis needs an AI model, which is not connected in this preview. No plate stars,", "on-screen AI claim"),
    ("N9", 'async function callClaude(system, messages) {\n  const response = await fetch(',
     'const HK_PREVIEW_AI_OFF = true;  /* S3 (X-227A): preview without AI — no model is connected */\n'
     'async function callClaude(system, messages) {\n  if (HK_PREVIEW_AI_OFF) throw new Error("AI is not connected in this preview");\n'
     '  const response = await fetch(',
     "the AI request is not sent at all"),
    ("N10", 'text: "Hmm — my long-range radio couldn\'t reach headquarters just now. That\'s a real connection hiccup, not me ignoring you! Try again in a moment."',
     'text: "My AI answers are switched off in this preview, so I can\'t answer that one. Safety answers, missions, Kitchen Lab and Lion Beat still work — and a grown-up you trust is always a good person to ask."',
     "Captain says plainly why there is no answer"),
    ("N11", '    setScanBusy(true); setScanError(null); setScanResult(null);\n    const content = [',
     '    if (HK_PREVIEW_AI_OFF) { setScanError("Scan My Meal needs an AI model, which is not connected in this preview. You can pick the foods yourself."); return; }\n'
     '    setScanBusy(true); setScanError(null); setScanResult(null);\n    const content = [',
     "the local meal scanner stops with an accurate explanation"),
]
AI = [
    ("A1", "Real Claude vision via artifact runtime.", "Real Claude vision through this preview's server.",
     "hosted, the model is reached through the preview's own server"),
]

os.makedirs(outdir, exist_ok=True)
for name, changes in (("s3", COMMON + AI), ("s3-noai", COMMON + NOAI)):
    log = []
    text = apply(base, changes, log)
    if name == "s3-noai":  # sweep: no on-screen claim of live or real AI may remain outside comments
        visible = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
        visible = visible.replace("when a live AI helper is configured", "")  # a conditional privacy statement, accurate
        left = re.findall(r"(?i)(live ai|real ai|ai live|real claude|real vision|uses? real ai)", visible)
        assert not left, left
    data = text.encode("utf-8")
    path = os.path.join(outdir, f"HealthKidz-v5.6.0-{name}.jsx")
    assert not os.path.exists(path), "refusing to overwrite " + path
    open(path, "wb").write(data)
    rec["variants"][name] = {"file": os.path.basename(path), "sha256": sha(data), "changes": log}
    print(name, sha(data)[:16], len(log), "changes")
json.dump(rec, open(rec_path, "w"), indent=1, ensure_ascii=False)
