#!/usr/bin/env python3
"""X-228: assemble standalone preview 1.0.0-rc2 from the SEALED 1.0.0-rc1 package (fresh extraction) plus the recorded S4
corrections. Copies, never moves; refuses to overwrite; the rc1 package and its extraction are not changed. Documents,
evidence, manifests and START_HERE/STATUS are written afterwards by make_preview_docs_rc2.py and qa_and_manifest.py.
usage: python3 -I assemble_rc2.py cyberkidz|healthkidz <out tree> <change record.json>"""
import hashlib
import json
import os
import shutil
import sys

APP, OUT, REC = sys.argv[1:4]
assert APP in ("cyberkidz", "healthkidz")
assert not os.path.exists(OUT), "refusing to overwrite " + OUT
X = "<builder-workspace>/…/x228"
RC1 = f"{X}/extract/{APP.upper()}_STANDALONE_PREVIEW_1.0.0-rc1"
B = f"{X}/rc2/build"
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
DROP = {"RELEASE_MANIFEST.json", "SHA256SUMS.txt", "START_HERE.md", "STATUS.json"}
shutil.copytree(RC1, OUT, ignore=lambda d, names: [n for n in names if n == "__pycache__" or
                                                  (d == RC1 and (n in DROP or n in ("evidence", "docs", "tests")))])
rec = {"from": os.path.basename(RC1), "to": os.path.basename(OUT), "removed": [], "added": [], "edited": []}


def add(src, dst):
    d = os.path.join(OUT, dst)
    assert not os.path.exists(d), "already present: " + dst
    os.makedirs(os.path.dirname(d), exist_ok=True)
    shutil.copy2(src, d)
    rec["added"].append({"file": dst, "sha256": sha(d)})


def remove(rel):
    os.remove(os.path.join(OUT, rel))
    rec["removed"].append({"file": rel, "rc1_sha256": sha(os.path.join(RC1, rel))})


def edit(rel, changes):
    p = os.path.join(OUT, rel)
    t = open(p, encoding="utf-8").read()
    before = sha(p)
    for old, new in changes:
        assert t.count(old) == 1, (rel, old[:60], t.count(old))
        t = t.replace(old, new)
    open(p, "w", encoding="utf-8").write(t)
    rec["edited"].append({"file": rel, "rc1_sha256": before, "rc2_sha256": sha(p), "changes": [{"old": o, "new": n} for o, n in changes]})


# tests: the rc2 tests (rc1 tests plus recorded edits; see build/TEST_CHANGES_RC1_TO_RC2.json)
other = "accept_healthkidz.py" if APP == "cyberkidz" else "accept_cyberkidz.py"   # as in rc1: each package carries its own test only
shutil.copytree(f"{X}/rc2/src/tests", os.path.join(OUT, "tests"), ignore=shutil.ignore_patterns("__pycache__", other))
shutil.copy2(os.path.join(RC1, "tests", "testenv.example.json"), os.path.join(OUT, "tests", "testenv.example.json"))
add(f"{B}/TEST_CHANGES_RC1_TO_RC2.json", "tests/TEST_CHANGES_RC1_TO_RC2.json")
# pinned Python dependencies of the gateway (the exact versions tested; X-228 finding: they were not pinned)
req = os.path.join(X, "rc2", "build", "requirements.txt")
if not os.path.exists(req):
    open(req, "w").write("# Python packages of the access gateway, pinned to the versions tested (X-228). Python 3.11 or later.\n"
                         "starlette==1.7.0\nuvicorn==0.54.0\njinja2==3.1.6\nanyio==4.15.1\nh11==0.16.0\nidna==3.19\n"
                         "click==8.5.0\nmarkupsafe==3.0.4\ntyping-extensions==4.16.0\n")
add(req, "install/requirements.txt")
for f in ("make_tests_rc2.py", "assemble_rc2.py"):
    add(f"{X}/rc2/tools/{f}", f"tools/{f}")
edit("gateway/preview_services.py", [("HealthKidz: one HealthKidz trust server (S3) per recipient",
                                      "HealthKidz: one HealthKidz trust server (S4) per recipient")])

if APP == "cyberkidz":
    for v in ("cyberkidz-v24-slc-s3.html", "cyberkidz-v24-slc-s3.hosted.html"):
        remove(f"app/cyberkidz/{v}")
    r4 = json.load(open(f"{B}/ck/s4_build_record.json"))
    for label, f in (("local", "cyberkidz-v24-slc-s4.html"), ("hosted", "cyberkidz-v24-slc-s4.hosted.html")):
        assert sha(f"{B}/ck/{f}") == r4["outputs"][label]["sha256"]
        add(f"{B}/ck/{f}", f"app/cyberkidz/{f}")
    add(f"{B}/ck/s4_build_record.json", "app/cyberkidz/S4_BUILD_RECORD.json")
    add(f"{X}/rc2/tools/make_cyberkidz_s4.py", "tools/make_cyberkidz_s4.py")
    edit("config/preview.example.json", [('"client_file": "cyberkidz/cyberkidz-v24-slc-s3.hosted.html"',
                                          '"client_file": "cyberkidz/cyberkidz-v24-slc-s4.hosted.html"')])
    edit("gateway/app_cyberkidz.py", [
        ("the CyberKidz client: preview build S3, hosted copy", "the CyberKidz client: preview build S4, hosted copy"),
        ('PACKAGE_VERSION = "CyberKidz preview 1.0.0-rc1 (client S3)"', 'PACKAGE_VERSION = "CyberKidz preview 1.0.0-rc2 (client S4)"')])
    edit("site/templates/start.html", [(
        "This is preview build S3 of the application. It differs from the original in recorded places: safer answers to a set of "
        "risky messages, a fictional parent name, and no parent-inbox item when a child's message mentions someone at home, "
        "because the person causing harm may be the one reading the inbox. The package lists every change.",
        "This is preview build S4 of the application. It differs from the original in recorded places: safer answers to a set of "
        "risky messages, a fictional parent name, and no parent-inbox item when a child's message mentions someone at home, "
        "because the person causing harm may be the one reading the inbox. That rule recognises listed words, not meaning. "
        "The package lists every change.")])
else:
    r4 = json.load(open(f"{B}/hk/s4_interface_source_record.json"))
    for v3, v4 in (("s3", "s4"), ("s3-noai", "s4-noai")):
        remove(f"app/healthkidz/healthkidz-v5.6.0-{v3}.html")
        remove(f"app/healthkidz/BUILD_RECORD_{v3}.json")
        remove(f"app/healthkidz/source/HealthKidz-v5.6.0-{v3}.jsx")
        b = json.load(open(f"{B}/hk/BUILD_RECORD_{v4}.json"))
        assert b["source_sha256"] == r4["variants"][v4]["sha256"] == sha(f"{B}/hk/source/HealthKidz-v5.6.0-{v4}.jsx")
        add(f"{B}/hk/healthkidz-v5.6.0-{v4}.html", f"app/healthkidz/healthkidz-v5.6.0-{v4}.html")
        add(f"{B}/hk/BUILD_RECORD_{v4}.json", f"app/healthkidz/BUILD_RECORD_{v4}.json")
        add(f"{B}/hk/source/HealthKidz-v5.6.0-{v4}.jsx", f"app/healthkidz/source/HealthKidz-v5.6.0-{v4}.jsx")
    add(f"{B}/hk/s4_interface_source_record.json", "app/healthkidz/S4_INTERFACE_SOURCE_RECORD.json")
    t4 = json.load(open(f"{B}/hk/s4_trust_server_record.json"))
    assert sha(f"{B}/hk/server.py") == t4["output_sha256"]
    remove("app/healthkidz/trust-server/server.py")
    add(f"{B}/hk/server.py", "app/healthkidz/trust-server/server.py")
    add(f"{B}/hk/s4_trust_server_record.json", "app/healthkidz/trust-server/S4_TRUST_SERVER_RECORD.json")
    add(f"{B}/hk/TRUST_SERVER_CHANGES_FROM_S3.diff", "app/healthkidz/trust-server/CHANGES_FROM_S3.diff")
    for f in ("make_trust_server_s4.py", "make_healthkidz_s4_source.py", "check_trust_s4_delta.py"):
        add(f"{X}/rc2/tools/{f}", f"tools/{f}")
    add(f"{X}/tools/probe_trust_safeguarding.py", "tools/probe_trust_safeguarding.py")
    edit("config/preview.example.json", [
        ('"page_file_noai": "healthkidz/healthkidz-v5.6.0-s3-noai.html"', '"page_file_noai": "healthkidz/healthkidz-v5.6.0-s4-noai.html"'),
        ('"page_file_ai": "healthkidz/healthkidz-v5.6.0-s3.html"', '"page_file_ai": "healthkidz/healthkidz-v5.6.0-s4.html"')])
    edit("gateway/app_healthkidz.py", [
        ("the HealthKidz page, preview build S3.", "the HealthKidz page, preview build S4."),
        ('PACKAGE_VERSION = "HealthKidz preview 1.0.0-rc1 (page and trust server S3)"',
         'PACKAGE_VERSION = "HealthKidz preview 1.0.0-rc2 (page and trust server S4)"'),
        ("One original HealthKidz trust server (S3) per recipient", "One original HealthKidz trust server (S4) per recipient")])
    edit("site/templates/start.html", [(
        "This is preview build S3 of the application. It differs from the original in recorded places, which the package lists.",
        "This is preview build S4 of the application. It differs from the original in recorded places, which the package lists. "
        "Its safety rules recognise listed wordings, not meaning: in the builder's test with 15 safety messages they had not "
        "seen, they recognised 4. With no AI model connected, a message they do not recognise gets a reply saying that Captain "
        "cannot answer, with advice to tell a grown-up you trust.")])
json.dump(rec, open(REC, "w"), indent=1, ensure_ascii=False)
print("assembled", OUT, {k: len(v) for k, v in rec.items() if isinstance(v, list)})
