#!/usr/bin/env python3
"""X-229 Track C: assemble the neutral-asset demonstration candidate 1.0.0-rc3-neutral from the SEALED 1.0.0-rc3 package
(fresh extraction, checked against its SHA256SUMS) and the S5N builds. Copies, never moves; refuses to overwrite. The rc3
documents and evidence are kept, unchanged, under docs/rc3/ and evidence/rc3/: they describe the S5 build, whose rules and
safety behaviour S5N shares. The neutral candidate's own results and report are written afterwards.
usage: python3 -I assemble_rc3n.py cyberkidz|healthkidz <rc3 extraction> <out tree> <record.json>"""
import hashlib, json, os, shutil, sys

APP, RC3, OUT, REC = sys.argv[1:5]
assert APP in ("cyberkidz", "healthkidz") and not os.path.exists(OUT)
C = "<builder-workspace>/…/trackC"
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
for line in open(os.path.join(RC3, "SHA256SUMS.txt"), encoding="utf-8"):
    h, f = line.rstrip("\n").split("  ", 1)
    assert sha(os.path.join(RC3, f)) == h, "rc3 extraction differs from its SHA256SUMS: " + f
DROP = {"RELEASE_MANIFEST.json", "SHA256SUMS.txt", "START_HERE.md", "STATUS.json"}
shutil.copytree(RC3, OUT, ignore=lambda d, names: [n for n in names if n == "__pycache__" or (d == RC3 and (n in DROP or n in ("docs", "evidence", "tests")))])
shutil.copytree(os.path.join(RC3, "docs"), os.path.join(OUT, "docs", "rc3"))
shutil.copytree(os.path.join(RC3, "evidence"), os.path.join(OUT, "evidence", "rc3"))
for f in ("START_HERE.md", "STATUS.json"):
    shutil.copy2(os.path.join(RC3, f), os.path.join(OUT, "docs", "rc3", "rc3_" + f))
rec = {"from": os.path.basename(RC3), "to": os.path.basename(OUT), "removed": [], "added": [], "edited": [],
       "kept_unchanged": ["docs/rc3/ (the rc3 release report and its START_HERE and STATUS)", "evidence/rc3/ (the rc3 results)"]}


def add(src, dst):
    d = os.path.join(OUT, dst); assert not os.path.exists(d), dst
    os.makedirs(os.path.dirname(d), exist_ok=True); shutil.copy2(src, d); rec["added"].append({"file": dst, "sha256": sha(d)})


def remove(rel):
    rec["removed"].append({"file": rel, "rc3_sha256": sha(os.path.join(OUT, rel))}); os.remove(os.path.join(OUT, rel))


def edit(rel, changes):
    p = os.path.join(OUT, rel); t = open(p, encoding="utf-8").read(); before = sha(p)
    for old, new in changes:
        assert t.count(old) == 1, (rel, old[:60], t.count(old)); t = t.replace(old, new)
    open(p, "w", encoding="utf-8").write(t)
    rec["edited"].append({"file": rel, "rc3_sha256": before, "rc3n_sha256": sha(p), "changes": [{"old": o, "new": n} for o, n in changes]})


other = "accept_healthkidz.py" if APP == "cyberkidz" else "accept_cyberkidz.py"
shutil.copytree(f"{C}/src/tests", os.path.join(OUT, "tests"), ignore=shutil.ignore_patterns("__pycache__", other))
for f in ("TEST_CHANGES_RC1_TO_RC2.json", "TEST_CHANGES_RC2_TO_RC3.json", "testenv.example.json"):
    shutil.copy2(os.path.join(RC3, "tests", f), os.path.join(OUT, "tests", f))
add(f"{C}/build/TEST_CHANGES_RC3_TO_RC3N.json", "tests/TEST_CHANGES_RC3_TO_RC3N.json")
for f in ("neutral_media.py", "make_tests_rc3n.py", "assemble_rc3n.py"):
    add(f"{C}/tools/{f}", f"tools/neutral/{f}")
NOTE = ("  <li>This neutral demonstration build contains none of the Captain Commander artwork, clips or theme music: no rights record "
        "for them exists in the programme's files, so plain placeholders labelled 'character artwork not included' stand in their "
        "place. Everything else, including every safety rule, is the same as preview build S5.</li>\n")
if APP == "cyberkidz":
    for v in ("cyberkidz-v24-slc-s5.html", "cyberkidz-v24-slc-s5.hosted.html"):
        remove(f"app/cyberkidz/{v}")
    r = json.load(open(f"{C}/build/ck/s5n_build_record.json"))
    for label, f in (("local", "cyberkidz-v24-slc-s5n.html"), ("hosted", "cyberkidz-v24-slc-s5n.hosted.html")):
        assert sha(f"{C}/build/ck/{f}") == r["outputs"][label]["sha256"]; add(f"{C}/build/ck/{f}", f"app/cyberkidz/{f}")
    add(f"{C}/build/ck/s5n_build_record.json", "app/cyberkidz/S5N_BUILD_RECORD.json")
    add(f"{C}/tools/make_neutral_ck.py", "tools/neutral/make_neutral_ck.py")
    edit("config/preview.example.json", [('"client_file": "cyberkidz/cyberkidz-v24-slc-s5.hosted.html"', '"client_file": "cyberkidz/cyberkidz-v24-slc-s5n.hosted.html"')])
    edit("gateway/app_cyberkidz.py", [("the CyberKidz client: preview build S5, hosted copy", "the CyberKidz client: preview build S5N (neutral assets), hosted copy"),
                                      ('PACKAGE_VERSION = "CyberKidz preview 1.0.0-rc3 (client S5)"', 'PACKAGE_VERSION = "CyberKidz preview 1.0.0-rc3-neutral (client S5N)"')])
    edit("site/templates/start.html", [("  <li>This is preview build S5 of the application.", NOTE + "  <li>This is preview build S5N of the application (S5 with neutral placeholders).")])
else:
    r = json.load(open(f"{C}/build/hk/s5n_interface_source_record.json"))
    for v5, vn in (("s5", "s5n"), ("s5-noai", "s5n-noai")):
        remove(f"app/healthkidz/healthkidz-v5.6.0-{v5}.html"); remove(f"app/healthkidz/BUILD_RECORD_{v5}.json"); remove(f"app/healthkidz/source/HealthKidz-v5.6.0-{v5}.jsx")
        b = json.load(open(f"{C}/build/hk/BUILD_RECORD_{vn}.json"))
        assert b["source_sha256"] == r["variants"][vn]["sha256"] == sha(f"{C}/build/hk/source/HealthKidz-v5.6.0-{vn}.jsx")
        add(f"{C}/build/hk/healthkidz-v5.6.0-{vn}.html", f"app/healthkidz/healthkidz-v5.6.0-{vn}.html")
        add(f"{C}/build/hk/BUILD_RECORD_{vn}.json", f"app/healthkidz/BUILD_RECORD_{vn}.json")
        add(f"{C}/build/hk/source/HealthKidz-v5.6.0-{vn}.jsx", f"app/healthkidz/source/HealthKidz-v5.6.0-{vn}.jsx")
    add(f"{C}/build/hk/s5n_interface_source_record.json", "app/healthkidz/S5N_INTERFACE_SOURCE_RECORD.json")
    add(f"{C}/tools/make_neutral_hk_source.py", "tools/neutral/make_neutral_hk_source.py")
    edit("config/preview.example.json", [('"page_file_noai": "healthkidz/healthkidz-v5.6.0-s5-noai.html"', '"page_file_noai": "healthkidz/healthkidz-v5.6.0-s5n-noai.html"'),
                                          ('"page_file_ai": "healthkidz/healthkidz-v5.6.0-s5.html"', '"page_file_ai": "healthkidz/healthkidz-v5.6.0-s5n.html"')])
    edit("gateway/app_healthkidz.py", [("the HealthKidz page, preview build S5.", "the HealthKidz page, preview build S5N (neutral assets)."),
                                       ('PACKAGE_VERSION = "HealthKidz preview 1.0.0-rc3 (page and trust server S5)"', 'PACKAGE_VERSION = "HealthKidz preview 1.0.0-rc3-neutral (page S5N, trust server S5)"')])
    edit("site/templates/start.html", [("  <li>This is preview build S5 of the application.", NOTE + "  <li>This is preview build S5N of the application (S5 with neutral placeholders).")])
json.dump(rec, open(REC, "w"), indent=1, ensure_ascii=False)
print("assembled", OUT, {k: len(v) for k, v in rec.items() if isinstance(v, list)})
