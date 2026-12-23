#!/usr/bin/env python3
"""X-229 Track C: HealthKidz neutral-asset demonstration source S5N, from the frozen rc3 page sources S5 (both variants).
The originals are not changed. No rights record for the Captain Commander reference image exists in the files.
  N1  The one embedded image (the Captain Commander reference frame, 560x447 JPEG) is replaced by a neutral placeholder
      of the same size: a plain panel labelled 'CHARACTER ARTWORK NOT INCLUDED'. No character or lion is drawn.
  N3  The three on-screen credits 'Captain Commander © <studio name>' and the capability note that the reference frame is
      in every Captain slot are replaced by accurate statements; the asset status names the placeholder.
Compiled afterwards by the X-222 tool make_healthkidz_standalone.py, unchanged.
usage: python3 -I make_neutral_hk_source.py <S5 source dir> <out dir> <record.json>"""
import base64, hashlib, io, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import neutral_media as NM  # noqa: E402
from PIL import Image  # noqa: E402

srcdir, outdir, rec_path = sys.argv[1:4]
sha = lambda b: hashlib.sha256(b).hexdigest()
S5 = {"s5": "23535649f664cdcd", "s5-noai": "12e4120d5a7834e4"}
TEXT = [
    ("N3a", 'const CAPTAIN_ASSET_STATUS = "Canonical reference · WIP rig · awaiting approved production asset";',
     'const CAPTAIN_ASSET_STATUS = "neutral placeholder · character artwork not included (rights not on file)";'),
    ("N3b", ">Captain Commander © <studio name> · {CAPTAIN_ASSET_STATUS}</div>", ">Captain Commander · {CAPTAIN_ASSET_STATUS}</div>"),
    ("N3c", ">Captain Commander © <studio name> · full-body runtime: awaiting approved asset</div>",
     ">Captain Commander · artwork not included in this neutral build (rights not on file)</div>"),
    ("N3d", ">Captain © <studio name> · reference</div>", ">Captain · artwork not included in this neutral build</div>"),
    ("N3e", 'n: "<studio name> reference frame in every Captain slot (WIP rig, cropped clean, never redrawn). Production runtime asset',
     'n: "Neutral placeholder in every Captain slot: the <studio name> reference frame is not included in this build (rights not on file); it is not redrawn or replaced by another lion. Production runtime asset'),
]
rec = {"inputs": {}, "variants": {}, "text": [{"id": c, "old": o, "new": n} for c, o, n in TEXT]}
os.makedirs(outdir, exist_ok=True)
for v, pre in S5.items():
    raw = open(os.path.join(srcdir, f"HealthKidz-v5.6.0-{v}.jsx"), "rb").read()
    assert sha(raw).startswith(pre), v + " input is not the rc3 S5 source"
    t = raw.decode("utf-8")
    uris = re.findall(r"data:image/jpeg;base64,[A-Za-z0-9+/=]+", t)
    assert len(uris) == 1, len(uris)
    orig = base64.b64decode(uris[0].split(",", 1)[1]); w, h = Image.open(io.BytesIO(orig)).size
    ph = NM.jpeg(w, h)
    t = t.replace(uris[0], "data:image/jpeg;base64," + base64.b64encode(ph).decode())
    log = []
    for cid, old, new in TEXT:
        assert t.count(old) == 1, (v, cid, t.count(old))
        t = t.replace(old, new); log.append(cid)
    assert "© <studio name>" not in t
    nv = v.replace("s5", "s5n")
    path = os.path.join(outdir, f"HealthKidz-v5.6.0-{nv}.jsx")
    assert not os.path.exists(path), "refusing to overwrite " + path
    data = t.encode("utf-8"); open(path, "wb").write(data)
    rec["inputs"][v] = sha(raw)
    rec["variants"][nv] = {"file": os.path.basename(path), "sha256": sha(data), "changes": ["N1"] + log,
                           "image": {"original_sha256": sha(orig), "size": [w, h], "placeholder_sha256": sha(ph), "placeholder_bytes": len(ph)}}
    print(nv, sha(data)[:16])
json.dump(rec, open(rec_path, "w"), indent=1, ensure_ascii=False)
