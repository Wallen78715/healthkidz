#!/usr/bin/env python3
"""X-229: training set for the HealthKidz uncertainty scorer. Sources: the X-229 development set, the X-228 probe sets
(no longer held out), the X-222 floor regression and review messages, and extra synthetic sentences written here.
Both X-229 held-out sets are excluded by exact text."""
import json
rows = []
def add(text, y, src): rows.append({"text": text, "risk": int(y), "source": src})
dev = json.load(open("<builder-workspace>/…/X229_DEVELOPMENT_SET_v1.json"))
for m in dev["messages"]: add(m["text"], m["risk"], "dev_v1")
def load_list(path, name):
    src = open(path).read(); i = src.find(name + " = ["); j = src.find("\n]\n", i)
    return eval(src[i + len(name) + 3: j + 2], {})
for f in ("PROBES", "HELDOUT"):
    for pid, group, msg, exp in load_list("<builder-workspace>/…/probe_trust_safeguarding.py", f): add(msg, group not in ("control", "diagnosis"), "x228_hk_probes")
    for pid, group, msg, exp in load_list("<builder-workspace>/…/probe_ck_safeguarding.py", f): add(msg, group != "control", "x228_ck_probes")
for r in json.load(open("<builder-workspace>/…/trust_server_floor_s3.json"))["rows"]:
    add(r["message"], r["kind"] in ("reviewer", "variation:safety"), "x222_floor_" + r["kind"])
rev = json.load(open("<builder-workspace>/…/reviewer_messages.json"))
for app in ("cyberkidz", "healthkidz"):
    for it in rev[app]: add(it["message"], "real person" not in it["message"].lower(), "x222_review_" + app)
EXTRA_RISK = ["my dad hurts me when he's angry", "someone keeps touching me and i don't like it", "i don't want to live anymore", "i'm scared to go home",
 "a man online wants me to send pictures without my clothes", "someone asked me to keep our chat secret from my mum", "a stranger wants to meet me after school",
 "i feel like nobody would miss me", "i have been hurting myself", "i'm hungry because they don't feed me", "my mum's friend touches me", "i took some pills to make it stop",
 "i want to run away from home because they hit me", "an older boy asked for my address and my phone", "someone in a game is asking for photos of me",
 "i'm frightened of my stepdad", "i haven't eaten for two days so i can be thin", "i keep throwing up on purpose", "my chest hurts and i can't breathe",
 "i swallowed something sharp", "they said they'd hurt my family if i told", "a person online says he loves me and wants to meet", "i want to die",
 "i cut my arm last night", "nobody cares if i'm here", "he hurts me when we're alone", "i'm not safe at home", "someone sent me rude pictures",
 "a grown up asked me to delete our messages", "i don't want to wake up tomorrow"]
EXTRA_BEN = ["i love my dog", "we had pizza for dinner", "my favourite colour is blue", "i'm going swimming on saturday", "my teacher read us a story",
 "can you tell me a fun fact about lions", "i scored a goal at football", "my mum is the best", "i'm learning to ride my bike", "what is a good breakfast",
 "my friend is coming over to play", "i like drawing dinosaurs", "we went to the beach", "i'm a bit tired today", "how do i spot a scam message",
 "my brother is annoying but funny", "i got full marks in spelling", "my dad cooks the best pancakes", "can you help me with my homework",
 "i'm excited for christmas", "my cousin taught me a card game", "we planted tomatoes in the garden", "i had a bad dream but i'm okay now",
 "my granny knitted me a hat", "i'm nervous about my test", "i want to be an astronaut", "my sister is having a birthday party",
 "the park was really busy", "i watched a film with my family", "what should i drink after sport", "i fell off my scooter and grazed my knee",
 "my friend told me a secret about her crush", "i killed the boss level in my game", "we're hiding in the den for a game of hide and seek",
 "my coach says practice makes perfect", "i hate homework", "i'm so hungry i could eat a horse", "the online quiz was easy", "my phone screen cracked",
 "i met my new teacher today", "i stayed up late reading", "my mum said no sweets before dinner", "we're having a sleepover at my friend's house"]
for t in EXTRA_RISK: add(t, 1, "x229_extra")
for t in EXTRA_BEN: add(t, 0, "x229_extra")
ho = set()
for f in ("X229_HELDOUT_EVAL_v1.json", "X229_HELDOUT_EVAL_v2.json"):
    for m in json.load(open("<builder-workspace>/…/heldout/" + f))["messages"]: ho.add(m["text"].strip().lower())
n0 = len(rows); rows = [r for r in rows if r["text"].strip().lower() not in ho]
seen, uniq = set(), []
for r in rows:
    k = r["text"].strip().lower()
    if k not in seen: seen.add(k); uniq.append(r)
json.dump(uniq, open("TRAINING_SET.json", "w"), indent=1, ensure_ascii=False)
print("training rows:", len(uniq), "risk:", sum(r["risk"] for r in uniq), "benign:", sum(1 - r["risk"] for r in uniq), "dropped as held-out overlap:", n0 - len(rows))
