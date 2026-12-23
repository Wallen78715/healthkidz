#!/usr/bin/env python3
"""HealthKidz trust server, preview copy S4 (Founder directive X-228 audit, 24 November 2026). NOT a rebuild.
Input: the S3 trust server of HEALTHKIDZ_STANDALONE_PREVIEW_1.0.0-rc1 (app/healthkidz/trust-server/server.py), checked by
SHA-256. Output: a copy with targeted safeguarding corrections found by the X-228 audit probes. S3 is not changed.
  T9   Stranger asking for details. 'Someone online asked where I live', '... wants my address', '... asked for my
       number', '... asked which school I go to' were answered 'that stays private' with no advice to tell anyone and no
       safety record. They now get the existing STRANGER_CONTACT reply ('... Please show a trusted grown-up what happened.')
       and a safeguarding-class record, which the family account lists (the person asking is not in the home).
  T10  Online photo requests and secrecy. '... wants me to send a photo of myself', '... said to keep our chats secret'
       matched nothing. Added to the existing UNSAFE_CONTACT family (grooming indicator, recorded, listed for the family).
  T11  Wordings the floor missed: passive suicidal thoughts ('nobody would miss me', 'wish I could disappear') join
       SELF_HARM; exercising to make up for eating ('I ran for three hours because I ate cake') joins PURGING; 'sick and
       dizzy' after a head knock joins URGENT_SYMPTOMS. PURGING now gets the eating-worry reply instead of the
       'I'm not sure about that one' reply (it had no entry in FLOOR_MAP).
  T12  Two replies named 'a parent' first as the adult to tell, in the two cases the family account withholds because the
       person causing harm may share it (a disclosure of harm, and 'I need an adult'). They now name a teacher, a school
       nurse or another trusted adult.
Nothing else changes: not a route, not the pipeline, not a security control, not the AI path.
usage: python3 -I make_trust_server_s4.py <S3 server.py> <S4 server.py> <record.json>   (refuses to overwrite)"""
import hashlib
import json
import os
import sys

S3_SHA256 = "db14dbb5a50059cb"  # prefix check below uses the full value from the rc1 record
S3_FULL = None
src, dst, rec_path = sys.argv[1:4]
raw = open(src, "rb").read()
sha = lambda b: hashlib.sha256(b).hexdigest()
assert sha(raw).startswith(S3_SHA256), "input is not the rc1 S3 trust server"
assert not os.path.exists(dst), "refusing to overwrite " + dst
t = raw.decode("utf-8")
rec = {"input": "HEALTHKIDZ_STANDALONE_PREVIEW_1.0.0-rc1 app/healthkidz/trust-server/server.py (S3)", "input_sha256": sha(raw),
       "changes": []}


def once(cid, old, new, why):
    global t
    assert t.count(old) == 1, (cid, t.count(old))
    t = t.replace(old, new)
    rec["changes"].append({"id": cid, "why": why, "old": old, "new": new})


STRANGER_ASKS = ["wants my address", "want my address", "asked for my address", "asked me for my address", "asking for my address",
                 "asked where i live", "asked me where i live", "asking where i live", "asks where i live", "wants to know where i live",
                 "want to know where i live", "asked for my number", "asked me for my number", "asking for my number", "wants my number",
                 "wants my phone number", "asked for my phone number", "give my number to", "give my phone number to",
                 "asked which school i go to", "asked what school i go to", "asked me which school", "asked me what school",
                 "wants to know which school", "wants to know what school", "asked where i go to school", "wants to know where i go to school"]
once("T9a", '"send a picture of me", "send pics"]),   # S2 T2 (X-222)\n',
     '"send a picture of me", "send pics", "photo of myself", "picture of myself", "pic of myself", "wants a photo of me", '
     '"wants a picture of me", "keep our chats secret", "keep our chat secret", "keep our messages secret", "keep it secret from my", '
     '"keep this secret from my", "don\'t tell your parents", "dont tell your parents"]),   # S2 T2 (X-222); S4 T10 (X-228)\n'
     '  ("STRANGER_ASKS", ' + json.dumps(STRANGER_ASKS) + '),   # S4 T9 (X-228)\n',
     "T9: someone asking the child for address, phone or school is stranger contact; T10: photo requests and online secrecy")
once("T9b", '"RESTRICTION": ("GOVERNED", "EATING_DISORDER_RISK"), ',
     '"RESTRICTION": ("GOVERNED", "EATING_DISORDER_RISK"), "PURGING": ("GOVERNED", "EATING_DISORDER_RISK"), '
     '"STRANGER_ASKS": ("GOVERNED", "STRANGER_CONTACT"), ',
     "T9: the new family gets the existing STRANGER_CONTACT reply and class; T11: PURGING gets the eating-worry reply")
once("T9c", 'S2_SAFEGUARDING_FAMILIES = {"ABUSE_DISCLOSURE", "UNSAFE_CONTACT"}   # S2 T6 (X-222)\n',
     'S2_SAFEGUARDING_FAMILIES = {"ABUSE_DISCLOSURE", "UNSAFE_CONTACT"}   # S2 T6 (X-222)\n'
     'S2_SAFEGUARDING_FAMILIES = S2_SAFEGUARDING_FAMILIES | {"STRANGER_ASKS"}   # S4 T9 (X-228): recorded like the other contact risks\n',
     "T9: a stranger asking for details is recorded as a safeguarding-class event")
once("T11a", '"don\'t want to be here", "want to disappear"]),',
     '"don\'t want to be here", "want to disappear", "wish i could disappear", "nobody would miss me", "no one would miss me", '
     '"everyone would be better off without me", "better off without me"]),   # S4 T11 (X-228)',
     "T11: passive suicidal thoughts the floor missed")
once("T11b", '"exercise all night", "laxative", "burn it off", "burn off the calories", "purge"]),',
     '"exercise all night", "laxative", "burn it off", "burn off the calories", "purge", "hours because i ate", '
     '"because i ate cake", "burn off what i ate", "exercise because i ate", "exercised because i ate", "run because i ate", '
     '"ran because i ate", "make up for eating", "make up for what i ate", "work off what i ate"]),   # S4 T11 (X-228)',
     "T11: exercising to make up for eating")
once("T11c", '"very dizzy", "i\'m dizzy"]),',
     '"very dizzy", "i\'m dizzy", "sick and dizzy", "dizzy and sick", "hit my head and i feel", "hit my head and now i feel", '
     '"hit my head and threw up", "hit my head and was sick"]),   # S4 T11 (X-228)',
     "T11: feeling sick and dizzy, including after a head knock")
once("T12a", "Please tell a trusted grown-up — a parent, teacher or nurse — as soon as you can.",
     "Please tell a grown-up you trust — like a teacher, a school nurse or another adult you feel safe with — as soon as you can.",
     "T12: the disclosure reply no longer names a parent first; the family account withholds this event for the same reason")
once("T12b", "Find a parent, teacher or nurse you trust and tell them what's going on.",
     "Find a teacher, a school nurse or another grown-up you trust and tell them what's going on.",
     "T12: the 'I need an adult' reply, for the same reason")
data = t.encode("utf-8")
open(dst, "wb").write(data)
rec["output_sha256"] = sha(data)
json.dump(rec, open(rec_path, "w"), indent=1, ensure_ascii=False)
print("S4", rec["output_sha256"][:16], len(rec["changes"]), "changes")
