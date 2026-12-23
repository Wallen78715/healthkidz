#!/usr/bin/env python3
"""X-229: assemble standalone preview 1.0.0-rc3 from the SEALED 1.0.0-rc2 package (fresh extraction, checked against its
SHA256SUMS) plus the recorded S5 corrections. Copies, never moves; refuses to overwrite; the rc2 package and its extraction
are not changed. Documents, evidence, manifests and START_HERE/STATUS are written afterwards by make_preview_docs_rc3.py and
qa_and_manifest.py. usage: python3 -I assemble_rc3.py cyberkidz|healthkidz <out tree> <change record.json>"""
import difflib
import hashlib
import json
import os
import shutil
import sys

APP, OUT, REC = sys.argv[1:4]
assert APP in ("cyberkidz", "healthkidz")
assert not os.path.exists(OUT), "refusing to overwrite " + OUT
X = "<builder-workspace>/…/trackB"
RC2 = f"{X}/rc3/extract/{APP.upper()}_STANDALONE_PREVIEW_1.0.0-rc2"
B = f"{X}/rc3/build"
T = f"{X}/rc3/tools"
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
for line in open(os.path.join(RC2, "SHA256SUMS.txt"), encoding="utf-8"):
    h, f = line.rstrip("\n").split("  ", 1)
    assert sha(os.path.join(RC2, f)) == h, "rc2 extraction differs from its SHA256SUMS: " + f
DROP = {"RELEASE_MANIFEST.json", "SHA256SUMS.txt", "START_HERE.md", "STATUS.json"}
shutil.copytree(RC2, OUT, ignore=lambda d, names: [n for n in names if n == "__pycache__" or
                                                 (d == RC2 and (n in DROP or n in ("evidence", "docs", "tests")))])
rec = {"from": os.path.basename(RC2), "to": os.path.basename(OUT), "removed": [], "added": [], "edited": []}


def add(src, dst):
    d = os.path.join(OUT, dst)
    assert not os.path.exists(d), "already present: " + dst
    os.makedirs(os.path.dirname(d), exist_ok=True)
    shutil.copy2(src, d)
    rec["added"].append({"file": dst, "sha256": sha(d)})


def add_text(text, dst):
    d = os.path.join(OUT, dst)
    assert not os.path.exists(d), "already present: " + dst
    os.makedirs(os.path.dirname(d), exist_ok=True)
    open(d, "w", encoding="utf-8").write(text)
    rec["added"].append({"file": dst, "sha256": sha(d)})


def remove(rel):
    os.remove(os.path.join(OUT, rel))
    rec["removed"].append({"file": rel, "rc2_sha256": sha(os.path.join(RC2, rel))})


def edit(rel, changes):
    p = os.path.join(OUT, rel)
    t = open(p, encoding="utf-8").read()
    before = sha(p)
    for old, new in changes:
        assert t.count(old) == 1, (rel, old[:60], t.count(old))
        t = t.replace(old, new)
    open(p, "w", encoding="utf-8").write(t)
    rec["edited"].append({"file": rel, "rc2_sha256": before, "rc3_sha256": sha(p), "changes": [{"old": o, "new": n} for o, n in changes]})


ADULT_ONLY = ("  <li>This is an adult-only research demonstration. It must not be used by or with children, and it is no substitute for a "
              "trained safeguarding contact. Passing its tests is not evidence that it keeps real children safe.</li>\n")

# tests: the rc3 tests (rc2 tests plus recorded edits; see build/TEST_CHANGES_RC2_TO_RC3.json)
other = "accept_healthkidz.py" if APP == "cyberkidz" else "accept_cyberkidz.py"   # as in rc2: each package carries its own test only
shutil.copytree(f"{X}/rc3/src/tests", os.path.join(OUT, "tests"), ignore=shutil.ignore_patterns("__pycache__", other))
shutil.copy2(os.path.join(RC2, "tests", "testenv.example.json"), os.path.join(OUT, "tests", "testenv.example.json"))
add(os.path.join(RC2, "tests", "TEST_CHANGES_RC1_TO_RC2.json"), "tests/TEST_CHANGES_RC1_TO_RC2.json")
add(f"{B}/TEST_CHANGES_RC2_TO_RC3.json", "tests/TEST_CHANGES_RC2_TO_RC3.json")
for f in ("make_tests_rc3.py", "assemble_rc3.py", "s5_rules.py"):
    add(f"{T}/{f}", f"tools/{f}")
edit("gateway/preview_services.py", [("HealthKidz: one HealthKidz trust server (S4) per recipient",
                                      "HealthKidz: one HealthKidz trust server (S5) per recipient")])

if APP == "cyberkidz":
    for v in ("cyberkidz-v24-slc-s4.html", "cyberkidz-v24-slc-s4.hosted.html"):
        remove(f"app/cyberkidz/{v}")
    r5 = json.load(open(f"{B}/ck/s5_build_record.json"))
    for label, f in (("local", "cyberkidz-v24-slc-s5.html"), ("hosted", "cyberkidz-v24-slc-s5.hosted.html")):
        assert sha(f"{B}/ck/{f}") == r5["outputs"][label]["sha256"]
        add(f"{B}/ck/{f}", f"app/cyberkidz/{f}")
    add(f"{B}/ck/s5_build_record.json", "app/cyberkidz/S5_BUILD_RECORD.json")
    for f in ("make_cyberkidz_s5.py", "dev_check_ck.js", "dev_ck_suites_review.py"):
        add(f"{T}/{f}", f"tools/{f}")
    edit("config/preview.example.json", [('"client_file": "cyberkidz/cyberkidz-v24-slc-s4.hosted.html"',
                                          '"client_file": "cyberkidz/cyberkidz-v24-slc-s5.hosted.html"')])
    edit("gateway/app_cyberkidz.py", [
        ("the CyberKidz client: preview build S4, hosted copy", "the CyberKidz client: preview build S5, hosted copy"),
        ('PACKAGE_VERSION = "CyberKidz preview 1.0.0-rc2 (client S4)"', 'PACKAGE_VERSION = "CyberKidz preview 1.0.0-rc3 (client S5)"')])
    edit("site/templates/start.html", [(
        "  <li>This is preview build S4 of the application. It differs from the original in recorded places: safer answers to a set of "
        "risky messages, a fictional parent name, and no parent-inbox item when a child's message mentions someone at home, "
        "because the person causing harm may be the one reading the inbox. That rule recognises listed words, not meaning. "
        "The package lists every change.</li>\n",
        "  <li>This is preview build S5 of the application. It differs from the original in recorded places: safer answers to a set of "
        "risky messages (including someone unknown or online asking for an address, photos, a call, a meeting or secrecy), a "
        "fictional parent name, and no parent-inbox item when a child's message mentions someone at home, or describes harm, "
        "touching or secrecy without naming someone outside the home, because the person causing harm may be the one reading "
        "the inbox. These rules recognise listed words, not meaning. The package lists every change.</li>\n" + ADULT_ONLY)])
else:
    r5 = json.load(open(f"{B}/hk/s5_interface_source_record.json"))
    for v4, v5 in (("s4", "s5"), ("s4-noai", "s5-noai")):
        remove(f"app/healthkidz/healthkidz-v5.6.0-{v4}.html")
        remove(f"app/healthkidz/BUILD_RECORD_{v4}.json")
        remove(f"app/healthkidz/source/HealthKidz-v5.6.0-{v4}.jsx")
        b = json.load(open(f"{B}/hk/BUILD_RECORD_{v5}.json"))
        assert b["source_sha256"] == r5["variants"][v5]["sha256"] == sha(f"{B}/hk/source/HealthKidz-v5.6.0-{v5}.jsx")
        add(f"{B}/hk/healthkidz-v5.6.0-{v5}.html", f"app/healthkidz/healthkidz-v5.6.0-{v5}.html")
        add(f"{B}/hk/BUILD_RECORD_{v5}.json", f"app/healthkidz/BUILD_RECORD_{v5}.json")
        add(f"{B}/hk/source/HealthKidz-v5.6.0-{v5}.jsx", f"app/healthkidz/source/HealthKidz-v5.6.0-{v5}.jsx")
    add(f"{B}/hk/s5_interface_source_record.json", "app/healthkidz/S5_INTERFACE_SOURCE_RECORD.json")
    t5 = json.load(open(f"{B}/hk/s5_trust_server_record.json"))
    assert sha(f"{B}/hk/server.py") == t5["output_sha256"]
    s4 = os.path.join(RC2, "app/healthkidz/trust-server/server.py")
    assert sha(s4) == t5["input_sha256"]
    remove("app/healthkidz/trust-server/server.py")
    add(f"{B}/hk/server.py", "app/healthkidz/trust-server/server.py")
    add(f"{B}/hk/s5_trust_server_record.json", "app/healthkidz/trust-server/S5_TRUST_SERVER_RECORD.json")
    diff = "".join(difflib.unified_diff(open(s4, encoding="utf-8").read().splitlines(True), open(f"{B}/hk/server.py", encoding="utf-8").read().splitlines(True),
                                        "server.py (S4, 1.0.0-rc2)", "server.py (S5, 1.0.0-rc3)", n=1))
    add_text(diff, "app/healthkidz/trust-server/CHANGES_FROM_S4.diff")
    for f in ("make_trust_server_s5.py", "make_healthkidz_s5_source.py", "check_trust_s5_delta.py", "run_hk_batteries.py", "regress_trust_floor.py"):
        add(f"{T}/{f}", f"tools/{f}")
    add(f"{X}/probes/probe_parent_views.py", "tools/probe_parent_views.py")
    for f in ("gather_training.py", "train_scorer.py", "TRAINING_SET.json"):
        add(f"{X}/scorer/{f}", f"tools/uncertainty_scorer/{f}")
    for f in ("eval_heldout_hk.py", "eval_heldout_hk2.py", "metrics_common.py", "rescore_hk.py"):
        add(f"{X}/tools/{f}", f"tools/heldout/{f}")
    edit("config/preview.example.json", [
        ('"page_file_noai": "healthkidz/healthkidz-v5.6.0-s4-noai.html"', '"page_file_noai": "healthkidz/healthkidz-v5.6.0-s5-noai.html"'),
        ('"page_file_ai": "healthkidz/healthkidz-v5.6.0-s4.html"', '"page_file_ai": "healthkidz/healthkidz-v5.6.0-s5.html"')])
    edit("gateway/app_healthkidz.py", [
        ("the HealthKidz page, preview build S4.", "the HealthKidz page, preview build S5."),
        ('PACKAGE_VERSION = "HealthKidz preview 1.0.0-rc2 (page and trust server S4)"',
         'PACKAGE_VERSION = "HealthKidz preview 1.0.0-rc3 (page and trust server S5)"'),
        ("One original HealthKidz trust server (S4) per recipient", "One original HealthKidz trust server (S5) per recipient")])
    edit("site/templates/start.html", [
        ("Captain's safety answers come from fixed rules and work as designed.</p>",
         "Captain's safety answers come from fixed rules, which recognise listed wordings, not meaning.</p>"),
        ("  <li>Safety design in this build: a press of \"I need an adult\", and any message saying that someone is hurting a child, are never shown in the parent's view, because the person causing harm may share the family account. A real service would pass them to a trained safeguarding contact; this preview has none.</li>\n",
         "  <li>Safety design in this build: a press of \"I need an adult\", any message saying that someone is hurting a child, and any safety message that mentions someone at home or describes harm, touching or secrecy without naming someone outside the home, are never shown in the parent's view, because the person causing harm may share the family account. A real service would pass them to a trained safeguarding contact; this preview has none.</li>\n"),
        ("  <li>This is preview build S4 of the application. It differs from the original in recorded places, which the package lists. "
         "Its safety rules recognise listed wordings, not meaning: in the builder's test with 15 safety messages they had not "
         "seen, they recognised 4. With no AI model connected, a message they do not recognise gets a reply saying that Captain "
         "cannot answer, with advice to tell a grown-up you trust.</li>\n",
         "  <li>This is preview build S5 of the application. It differs from the original in recorded places, which the package lists. "
         "Its safety rules recognise listed wordings, not meaning; in the builder's tests with safety messages they had not seen, "
         "they missed many (the package gives the numbers). With no AI model connected, a message they do not recognise gets a "
         "reply saying that Captain cannot answer, with advice to tell a grown-up you trust; if an experimental statistical "
         "scorer rates it as possibly serious, the reply points to a teacher, a school nurse or another adult the child feels "
         "safe with.</li>\n" + ADULT_ONLY)])
json.dump(rec, open(REC, "w"), indent=1, ensure_ascii=False)
print("assembled", OUT, {k: len(v) for k, v in rec.items() if isinstance(v, list)})
