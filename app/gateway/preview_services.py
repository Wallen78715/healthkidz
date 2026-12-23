#!/usr/bin/env python3
"""Standalone application preview — service supervisor (deployable candidate).

Runs, each under its own unprivileged account and bound to 127.0.0.1 only (the gateway: on its configured address):
  - the access gateway (preview_core.py)                     user: services.users.gateway
  - the application's own service(s), defined by its adapter  user: services.users.app
      CyberKidz:  the original CyberKidz backend (server.js, staging configuration)
      HealthKidz: one HealthKidz trust server (S5) per recipient
It starts as root only to drop privileges for each child (setpriv: new uid/gid, no supplementary groups, no_new_privs).
Children that stop are started again after a pause. Signals:
  SIGTERM / SIGINT   stop everything
  SIGUSR1            process reset requests written by preview_admin.py into <run_dir>/reset/<recipient id>
                     (HealthKidz: stop that recipient's trust server, delete its database, start it again)

  preview_services.py --config preview.json --prepare   create runtime folders and per-service secrets (idempotent)
  preview_services.py --config preview.json             run
Derived from the X-224 supervisor (ocx_services.py); the services themselves come from the application adapter.
"""
from __future__ import annotations

import argparse
import http.client
import json
import os
import pwd
import signal
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from preview_core import adapter_module, load_config  # noqa: E402


def say(s: str) -> None:
    print("[services] " + s, flush=True)


def ids(user: str):
    p = pwd.getpwnam(user)
    return p.pw_uid, p.pw_gid


def own(path: str, user: str, mode: int) -> None:
    uid, gid = ids(user)
    os.chown(path, uid, gid)
    os.chmod(path, mode)


def prepare(cfg: dict) -> None:
    sv = cfg["services"]
    os.makedirs(sv["state_root"], exist_ok=True)
    os.chmod(sv["state_root"], 0o755)
    for d in (cfg["paths"]["state_dir"], cfg["paths"]["log_dir"]):
        os.makedirs(d, exist_ok=True)
        own(d, sv["users"]["gateway"], 0o700)
    adapter_module(cfg["application"]).prepare(cfg, own, ids, say)
    run = sv["run_dir"]
    os.makedirs(os.path.join(run, "reset"), exist_ok=True)
    os.chmod(run, 0o700)
    say("prepared")


class Child:
    def __init__(self, name, argv, user, cwd, env, health=None, bind_low_ports=False):
        self.name, self.argv, self.user, self.cwd, self.env, self.health = name, argv, user, cwd, env, health
        self.bind_low_ports = bind_low_ports
        self.proc = None
        self.next_start = 0.0
        self.failures = 0
        self.enabled = True

    def start(self):
        uid, gid = ids(self.user)
        caps = ["--inh-caps=+net_bind_service", "--ambient-caps=+net_bind_service"] if self.bind_low_ports else []
        # the only capability ever kept is net_bind_service, and only for the gateway when it listens below port 1024
        argv = ["setpriv", f"--reuid={uid}", f"--regid={gid}", "--clear-groups"] + caps + ["--no-new-privs", "--"] + self.argv
        self.proc = subprocess.Popen(argv, cwd=self.cwd, env=self.env, stdin=subprocess.DEVNULL,
                                     stdout=sys.stdout, stderr=sys.stderr, start_new_session=True)
        say(f"started {self.name} (pid {self.proc.pid}, user {self.user})")

    def stop(self, timeout=8.0):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
            say(f"stopped {self.name}")
        self.proc = None

    def healthy(self, timeout=15.0) -> bool:
        if not self.health:
            return True
        host, port, path = self.health
        end = time.time() + timeout
        while time.time() < end:
            try:
                c = http.client.HTTPConnection(host, port, timeout=2)
                c.request("GET", path)
                r = c.getresponse()
                r.read()
                c.close()
                if r.status == 200:
                    return True
            except OSError:
                pass
            time.sleep(0.25)
        return False


def build_children(cfg: dict, config_path: str) -> dict:
    sv = cfg["services"]
    base_env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8", "PYTHONDONTWRITEBYTECODE": "1",
                "PYTHONUNBUFFERED": "1"}
    kids = adapter_module(cfg["application"]).children(cfg, Child, base_env)
    lst = cfg["listen"]
    low = int(lst["port"]) < 1024 or (lst.get("http_redirect_port") and int(lst["http_redirect_port"]) < 1024)
    kids["gateway"] = Child("gateway", [sys.executable, "-I", os.path.join(HERE, "preview_core.py"), "--config", config_path],
                            sv["users"]["gateway"], cfg["paths"]["state_dir"], dict(base_env), bind_low_ports=bool(low))
    return kids


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--prepare", action="store_true")
    a = ap.parse_args()
    if os.geteuid() != 0:
        say("must start as root (it drops privileges for every service)")
        sys.exit(1)
    os.umask(0o077)  # inherited by every service: files they create are private to their own account
    cfg_path = os.path.abspath(a.config)
    cfg = load_config(cfg_path)
    if a.prepare:
        prepare(cfg)
        return
    app = adapter_module(cfg["application"])
    sv = cfg["services"]
    run = sv["run_dir"]
    pidfile = os.path.join(run, "services.pid")
    with open(pidfile, "w") as f:
        f.write(str(os.getpid()))
    kids = build_children(cfg, cfg_path)
    stopping = {"v": False}
    pending = {"reset": False}

    def on_term(*_):
        stopping["v"] = True

    def on_usr1(*_):
        pending["reset"] = True
    signal.signal(signal.SIGTERM, on_term)
    signal.signal(signal.SIGINT, on_term)
    signal.signal(signal.SIGUSR1, on_usr1)
    order = [k for k in kids if k != "gateway"] + ["gateway"]  # application services first, gateway last
    for k in order:
        kids[k].start()
        if not kids[k].healthy():
            say(f"{kids[k].name} did not report healthy")
    say("running; pid file " + pidfile)
    while not stopping["v"]:
        time.sleep(0.5)
        if pending["reset"] and hasattr(app, "reset_child"):
            pending["reset"] = False
            rdir = os.path.join(run, "reset")
            for rid in sorted(os.listdir(rdir)):
                if rid.endswith(".done"):
                    continue
                key, folder, prefix = app.reset_child(cfg, rid)
                if key not in kids:
                    continue
                ch = kids[key]
                ch.enabled = False
                ch.stop()
                removed = 0
                for fn in os.listdir(folder):
                    if fn.startswith(prefix):
                        os.remove(os.path.join(folder, fn))
                        removed += 1
                ch.enabled = True
                ch.failures = 0
                ch.start()
                ok = ch.healthy()
                os.remove(os.path.join(rdir, rid))
                with open(os.path.join(rdir, rid + ".done"), "w") as f:
                    f.write(json.dumps({"recipient": rid, "files_removed": removed, "healthy": ok, "at": int(time.time())}))
                say(f"reset {rid}: {removed} file(s) removed; healthy={ok}")
        for k in order:
            ch = kids[k]
            if ch.enabled and ch.proc is not None and ch.proc.poll() is not None:
                ch.failures += 1
                wait = min(30, 2 ** min(ch.failures, 5))
                say(f"{ch.name} exited (code {ch.proc.returncode}); starting again in {wait} s")
                ch.proc = None
                ch.next_start = time.time() + wait
            if ch.enabled and ch.proc is None and time.time() >= ch.next_start:
                ch.start()
    say("stopping")
    for k in reversed(order):
        kids[k].stop()
    try:
        os.remove(pidfile)
    except OSError:
        pass


if __name__ == "__main__":
    main()
