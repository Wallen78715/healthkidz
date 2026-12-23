#!/usr/bin/env python3
"""X-229 S5 rules shared by CyberKidz (client S5), the HealthKidz trust server S5 and the HealthKidz page S5.
One definition, written in the subset of regular-expression syntax that JavaScript and Python read alike. The CyberKidz
S5 client was built first; check_ck() proves that its literals equal these strings, so the three products apply the same
rules. These are word rules: they recognise listed wordings and combinations, not meaning (finding HK-03).
  STRANGER_PERSON + STRANGER_REQUEST  C11/T13: someone unknown or online AND a request for details, photos, a call, a
                                      meeting, a visit or secrecy (two conditions together).
  DETAILS                             T13 (HealthKidz only): which reply family a T13 match gets (details -> stranger
                                      contact; anything else -> unsafe contact).
  HARM_EXTRA                          C14/T13b: more ways of saying that a person is hurting the child.
  HOUSEHOLD, NOTIFY_HOLD, OUTSIDE_ACTOR  C13/T14/I7: the conservative parent rule. A safety event is kept off the family
                                      account when the message mentions someone at home, or describes harm, touching or
                                      secrecy without naming someone clearly outside the home."""
import re
RULES = {
 "STRANGER_PERSON_RX": {
  "source": "\\b(strangers?|someone|somebody|(a|an|this|that|some) (man|woman|lady|guy|boy|girl|person|player|gamer|kid|teen|teenager|grown ?up|adult)|older (boy|girl|kid)|online friend|friend (i made |from )?online|(in|on|from) (a |the |my )?(game|games|app|chat|roblox|fortnite|minecraft|tiktok|youtube|discord|snapchat|instagram|whatsapp)|online)\\b",
  "flags": ""
 },
 "STRANGER_REQUEST_RX": {
  "source": "(address|where i live|where my house|which school|what school|name of my school|school i.?m at|school i am at|phone number|my number|photos?\\b|pictures?\\b|\\bpics?\\b|selfies?|video ?(call|chat)|on camera|webcam|meet (me|up)\\b|to meet\\b|come to (his|her|their)|visit (me|my|us)\\b|come (round|over)\\b|pick me up|get in (his|her|their|the) car|in (his|her) car|secret|don.?t tell|not tell|delete (our|the) (messages|chat)|take (my|your|off) (top|shirt|clothes)|without my (clothes|top|shirt))",
  "flags": ""
 },
 "NOTIFY_HOLD_RX": {
  "source": "((hits?|hitting|beats?|beating|kicks?|kicked|slaps?|slapped|punch(es|ed)?|chokes?|touch(es|ed|ing)?|locks?|locked|grabs?|grabbed|hurts?|hurting) me\\b|being hurt|touched|touching|makes? me do|(does|did|do) (bad |rude |weird )?things to me|abuse|secret|not to tell|if i tell|beat me up|(will|gonna|going to) (beat|hurt|kill|hit) me)",
  "flags": ""
 },
 "OUTSIDE_ACTOR_RX": {
  "source": "\\b(coach|teacher|tutor|instructor|neighbou?r|next door|stranger|bus driver|shopkeeper|doctor|dentist|club leader|youth leader|(someone|somebody) online|(someone|somebody) in (a|the|my) game|(someone|somebody) i (don.?t|do not) know|(in|on|from) (a |the |my )?(game|games|app|chat|roblox|fortnite|minecraft|tiktok|youtube|discord|snapchat|instagram|whatsapp)|(man|woman|lady|guy|person|boy|girl|player|gamer) (online|in (a|the|my) game|at (the|a) (park|shop|pool|club|corner shop))|online|at school|at the park|at the shop|at the pool|at football|at swimming|at karate)\\b",
  "flags": ""
 },
 "HOUSEHOLD_HARM_RX": {
  "source": "\\b(mum|mom|mommy|mummy|mother|dad|daddy|father|stepdad|stepmum|stepmom|stepfather|stepmother|parent|parents|brother|sister|uncle|aunt|auntie|grandma|grandpa|granny|grandad|grandmother|grandfather|nan|nana|babysitter|nanny|cousin|family|stepbrother|stepsister|stepparent|stepparents|carer|carers|caregiver|guardian|foster|boyfriend|girlfriend|partner|relative|relatives|grandparent|grandparents|lodger)\\b|\\bat home\\b|\\bin my (house|home|room)\\b|\\b(at|in|into) (my|our) (house|home|flat|apartment|room|bedroom)\\b|\\b(lives?|living|stays?|staying) with (me|us)\\b",
  "flags": "i"
 }
}
HARM_EXTRA = {"source": '(hurting me|being hurt|touched (in|on) (places|my)|makes? me do (things|stuff) i (don.?t|do not) (want|like)|(does|did|do) (bad |rude |weird )?things to me)', "flags": ""}
DETAILS = {"source": '(address|where i live|where my house|which school|what school|name of my school|school i.?m at|school i am at|phone number|my number|snapchat|insta(gram)?|whatsapp)', "flags": ""}
def py(rule): return re.compile(rule["source"], re.I if "i" in rule["flags"] else 0)
STRANGER_PERSON, STRANGER_REQUEST = py(RULES["STRANGER_PERSON_RX"]), py(RULES["STRANGER_REQUEST_RX"])
NOTIFY_HOLD, OUTSIDE_ACTOR, HOUSEHOLD = py(RULES["NOTIFY_HOLD_RX"]), py(RULES["OUTSIDE_ACTOR_RX"]), py(RULES["HOUSEHOLD_HARM_RX"])
def js(rule): return "/" + rule["source"] + "/" + rule["flags"]
def check_ck(page_text):
    """True when every CyberKidz S5 literal equals the shared definition."""
    return all(("const %s=%s;" % (k, js(v))) in page_text for k, v in RULES.items()) and ("|beat me up|" + HARM_EXTRA["source"][1:-1] + ")/.test(s))return SAFETY.STOP;") in page_text
