#!/usr/bin/env python3
"""Run the HealthKidz trust server's own test batteries (the product's harness, tooling commit 983dca2) against a given
server file. usage: run_hk_batteries.py <tooling checkout> <server.py to test> <results.json>
The harness is used unchanged; only the server file it starts is chosen here (its own server_override, as in its
mutation testing). Each battery starts fresh servers on free ports with scratch databases."""
import sys, os, json, time, importlib.util
root, server, out = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]), os.path.abspath(sys.argv[3])
os.chdir(root)
spec = importlib.util.spec_from_file_location("hk_harness", os.path.join(root, "healthkidz/harness.py"))
H = importlib.util.module_from_spec(spec); spec.loader.exec_module(H)
_init = H.Topology.__init__
def _init_with_server(self, server_override=None): _init(self, server_override=server)
H.Topology.__init__ = _init_with_server
NAMES = ["attack51", "teflon", "teflon_battery_portable", "attack_teflon", "pack2_battery", "pack3_battery", "pack4_battery",
         "pack4_dblock_battery", "pack4_f3_battery", "pack4_f4_battery", "pack5_authority_battery", "pack5_hardening_battery",
         "pack5_wave4_battery", "master_journey_battery", "master_seam_battery", "master_wave2_battery"]
res = {"server": server, "server_sha256": __import__("hashlib").sha256(open(server, "rb").read()).hexdigest(), "batteries": {}}
for n in (sys.argv[4].split(",") if len(sys.argv) > 4 else NAMES):
    t0 = time.time(); code = None
    try: H.battery(n)
    except SystemExit as e: code = e.code
    except Exception as e: code = "ERROR " + repr(e)[:200]
    try: ev = json.load(open(os.path.join(root, "healthkidz/pack1b/evidence-batteries.json"))).get(n, {})
    except Exception: ev = {}
    res["batteries"][n] = {"exit": ev.get("exit", code), "summary": ev.get("summary"), "fail_lines": ev.get("fail_lines"), "seconds": round(time.time() - t0, 1)}
    json.dump(res, open(out, "w"), indent=1)
    print(f"{n}: exit {res['batteries'][n]['exit']} ({res['batteries'][n]['seconds']} s)", flush=True)
