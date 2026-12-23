#!/usr/bin/env python3
"""Standalone application preview — operator commands (deployable candidate). Run on the host, as root, never over the
network. There is no administrative web interface.

  preview_admin.py --config C list
  preview_admin.py --config C issue --recipient r1 [--days 30 | --hours H] [--max-activations 6] [--link-file F]
        prints the personal link ONCE (or writes it to F, mode 600); only its SHA-256 is stored
  preview_admin.py --config C revoke --recipient r1          withdraw all of r1's links and end r1's sessions
  preview_admin.py --config C revoke --invitation INV-…       withdraw one link and end its sessions
  preview_admin.py --config C end-sessions --recipient r1    end r1's sessions; links stay valid
  preview_admin.py --config C backup --out DIR               consistent snapshot of all state, with a SHA-256 manifest
  preview_admin.py --config C verify-backup FILE
  preview_admin.py --config C restore FILE                   services must be stopped
and, in the HealthKidz package only:
  preview_admin.py --config C provision-hk --recipient r1    create r1's synthetic HealthKidz family
  preview_admin.py --config C reset-hk --recipient r1        delete r1's trust-server data and create a new family
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import io
import json
import os
import pwd
import secrets
import signal
import sqlite3
import sys
import tarfile
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from preview_core import Store, adapter_module, load_config, sha256_hex  # noqa: E402


def fmt(ts):
    return "-" if not ts else dt.datetime.fromtimestamp(ts, dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def store(cfg):
    return Store(os.path.join(cfg["paths"]["state_dir"], "gateway.db"),
                 getattr(adapter_module(cfg["application"]), "EXTRA_SCHEMA", ""))


def recipients(cfg):
    with open(cfg["recipients_file"], "r", encoding="utf-8") as f:
        return {r["id"]: r for r in json.load(f)}


def origin(cfg):
    p = cfg["public"].get("https_port", 443)
    return "https://" + cfg["public"]["host"] + ("" if p == 443 else f":{p}")


def chown_gateway(cfg, path):
    try:
        pw = pwd.getpwnam(cfg["services"]["users"]["gateway"])
        os.chown(path, pw.pw_uid, pw.pw_gid)
        for ext in ("-wal", "-shm"):
            if os.path.exists(path + ext):
                os.chown(path + ext, pw.pw_uid, pw.pw_gid)
    except (KeyError, PermissionError):
        pass


def cmd_list(cfg, a):
    c = store(cfg).conn()
    now = int(time.time())
    for rid, r in recipients(cfg).items():
        print(f"{rid}  {r.get('label', '')}")
        for row in c.execute("SELECT id, created_at, expires_at, revoked_at, max_activations, activations, "
                             "last_activation_at FROM invitations WHERE recipient_id = ? ORDER BY created_at", (rid,)):
            iid, cr, ex, rv, mx, ac, la = row
            state = "withdrawn" if rv else ("expired" if now >= ex else "active")
            print(f"    {iid}  {state:9s}  issued {fmt(cr)}  until {fmt(ex)}  opened {ac}/{mx}  last {fmt(la)}")
        n = c.execute("SELECT COUNT(*) FROM sessions WHERE recipient_id = ? AND revoked_at IS NULL AND expires_at > ?",
                      (rid, now)).fetchone()[0]
        print(f"    sessions not ended: {n}")


def cmd_issue(cfg, a):
    if a.recipient not in recipients(cfg):
        sys.exit("unknown recipient " + a.recipient)
    st = store(cfg)
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    secs = int(float(a.hours) * 3600) if a.hours else int(a.days or cfg["invitations"]["default_days"]) * 86400
    mx = int(a.max_activations or cfg["invitations"]["default_max_activations"])
    iid = "INV-" + secrets.token_hex(4).upper()
    st.conn().execute("INSERT INTO invitations VALUES(?,?,?,?,?,NULL,?,0,NULL)",
                      (iid, sha256_hex(token), a.recipient, now, now + secs, mx))
    st.event("invitation_issued", a.recipient, iid)
    chown_gateway(cfg, st.path)
    link = origin(cfg) + "/i/" + token
    if a.link_file:
        fd = os.open(a.link_file, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600)
        os.write(fd, (link + "\n").encode())
        os.close(fd)
        print(f"{iid} issued for {a.recipient}; valid until {fmt(now + secs)}; opens on up to {mx} browsers; "
              f"link written to {a.link_file} (mode 600)")
    else:
        print(f"{iid} issued for {a.recipient}; valid until {fmt(now + secs)}; opens on up to {mx} browsers.")
        print("Personal link (shown once, not stored):")
        print(link)


def cmd_revoke(cfg, a):
    c = store(cfg).conn()
    now = int(time.time())
    if a.invitation:
        n = c.execute("UPDATE invitations SET revoked_at = ? WHERE id = ? AND revoked_at IS NULL", (now, a.invitation)).rowcount
        m = c.execute("UPDATE sessions SET revoked_at = ? WHERE invitation_id = ? AND revoked_at IS NULL", (now, a.invitation)).rowcount
        c.execute("INSERT INTO events VALUES(?,?,?,?)", (now, "invitation_revoked", None, a.invitation))
    elif a.recipient:
        n = c.execute("UPDATE invitations SET revoked_at = ? WHERE recipient_id = ? AND revoked_at IS NULL", (now, a.recipient)).rowcount
        m = c.execute("UPDATE sessions SET revoked_at = ? WHERE recipient_id = ? AND revoked_at IS NULL", (now, a.recipient)).rowcount
        c.execute("INSERT INTO events VALUES(?,?,?,?)", (now, "recipient_revoked", a.recipient, None))
    else:
        sys.exit("give --recipient or --invitation")
    print(f"withdrawn: {n} link(s); sessions ended: {m}")


def cmd_end_sessions(cfg, a):
    c = store(cfg).conn()
    now = int(time.time())
    m = c.execute("UPDATE sessions SET revoked_at = ? WHERE recipient_id = ? AND revoked_at IS NULL", (now, a.recipient)).rowcount
    c.execute("INSERT INTO events VALUES(?,?,?,?)", (now, "sessions_ended_by_operator", a.recipient, None))
    print(f"sessions ended: {m}")


def request_reset(cfg, rid):
    """Ask the running supervisor to reset one recipient's application data (SIGUSR1 + a request file)."""
    run = cfg["services"]["run_dir"]
    with open(os.path.join(run, "services.pid")) as f:
        pid = int(f.read().strip())
    rdir = os.path.join(run, "reset")
    done = os.path.join(rdir, rid + ".done")
    if os.path.exists(done):
        os.remove(done)
    with open(os.path.join(rdir, rid), "w") as f:
        f.write(str(int(time.time())))
    os.kill(pid, signal.SIGUSR1)
    end = time.time() + 40
    while time.time() < end and not os.path.exists(done):
        time.sleep(0.25)
    if not os.path.exists(done):
        sys.exit("the supervisor did not confirm the reset")
    with open(done) as f:
        return json.load(f)


def state_files(cfg):
    """(archive name, path, kind) for every piece of state."""
    out = [("gateway/gateway.db", os.path.join(cfg["paths"]["state_dir"], "gateway.db"), "sqlite")]
    return out + adapter_module(cfg["application"]).state_files(cfg)


def cmd_backup(cfg, a):
    os.makedirs(a.out, exist_ok=True)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = os.path.join(a.out, f"{cfg['application']}-preview-state-{stamp}.tar.gz")
    manifest = {"made_at": stamp, "application": cfg["application"], "format": 1, "members": []}
    with tempfile.TemporaryDirectory() as tmp:
        staged = []
        for name, src, kind in state_files(cfg):
            if not os.path.exists(src):
                continue
            dst = os.path.join(tmp, name.replace("/", "__"))
            if kind == "sqlite":
                s = sqlite3.connect(src, timeout=10)
                d = sqlite3.connect(dst)
                s.backup(d)
                d.close()
                s.close()
            else:
                with open(src, "rb") as f, open(dst, "wb") as g:
                    g.write(f.read())
            with open(dst, "rb") as f:
                h = hashlib.sha256(f.read()).hexdigest()
            manifest["members"].append({"name": name, "sha256": h, "kind": kind, "bytes": os.path.getsize(dst)})
            staged.append((name, dst))
        fd = os.open(path, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as raw, tarfile.open(fileobj=raw, mode="w:gz") as t:
            mb = json.dumps(manifest, indent=1).encode()
            ti = tarfile.TarInfo("MANIFEST.json")
            ti.size, ti.mode, ti.mtime = len(mb), 0o600, int(time.time())
            t.addfile(ti, io.BytesIO(mb))
            for name, dst in staged:
                ti = t.gettarinfo(dst, arcname=name)
                ti.uid = ti.gid = 0
                ti.uname = ti.gname = ""
                ti.mode = 0o600
                with open(dst, "rb") as f:
                    t.addfile(ti, f)
    with open(path, "rb") as f:
        h = hashlib.sha256(f.read()).hexdigest()
    with open(path + ".sha256", "w") as f:
        f.write(f"{h}  {os.path.basename(path)}\n")
    print(f"backup written: {path}\nSHA-256 {h}\nmembers: {len(manifest['members'])}")


def read_backup(path):
    with open(path, "rb") as f:
        data = f.read()
    side = path + ".sha256"
    if os.path.exists(side):
        if hashlib.sha256(data).hexdigest() != open(side).read().split()[0]:
            raise SystemExit("archive hash does not match its .sha256 file")
    members = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as t:
        for m in t.getmembers():
            if not m.isfile() or m.name.startswith("/") or ".." in m.name.split("/"):
                raise SystemExit("unexpected member in archive: " + m.name)
            members[m.name] = t.extractfile(m).read()
    manifest = json.loads(members.pop("MANIFEST.json"))
    for e in manifest["members"]:
        if hashlib.sha256(members[e["name"]]).hexdigest() != e["sha256"]:
            raise SystemExit("member hash mismatch: " + e["name"])
    if set(members) != {e["name"] for e in manifest["members"]}:
        raise SystemExit("archive members differ from the manifest")
    return manifest, members


def cmd_verify_backup(cfg, a):
    manifest, members = read_backup(a.file)
    print(f"backup verified: {len(members)} member(s), made {manifest['made_at']}")


def cmd_restore(cfg, a):
    pf = os.path.join(cfg["services"]["run_dir"], "services.pid")
    if os.path.exists(pf):
        try:
            os.kill(int(open(pf).read().strip()), 0)
            sys.exit("services are running; stop them before restoring")
        except (ProcessLookupError, ValueError):
            pass
    manifest, members = read_backup(a.file)
    if manifest.get("application") != cfg["application"]:
        sys.exit("this backup belongs to another application")
    app = adapter_module(cfg["application"])
    restored = 0
    for name, data in members.items():
        if name == "gateway/gateway.db":
            dst, user = os.path.join(cfg["paths"]["state_dir"], "gateway.db"), cfg["services"]["users"]["gateway"]
        else:
            dst, user = app.restore_target(cfg, name)
            if not dst:
                continue
        for ext in ("-wal", "-shm"):
            if os.path.exists(dst + ext):
                os.remove(dst + ext)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        tmp = dst + ".restoring"
        fd = os.open(tmp, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600)
        os.write(fd, data)
        os.close(fd)
        os.replace(tmp, dst)
        pw = pwd.getpwnam(user)
        os.chown(dst, pw.pw_uid, pw.pw_gid)
        restored += 1
    print(f"restored {restored} file(s) from backup made {manifest['made_at']}; start the services again")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", required=True)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    p = sub.add_parser("issue")
    p.add_argument("--recipient", required=True)
    p.add_argument("--days", type=int)
    p.add_argument("--hours", type=float)
    p.add_argument("--max-activations", type=int)
    p.add_argument("--link-file")
    p = sub.add_parser("revoke")
    p.add_argument("--recipient")
    p.add_argument("--invitation")
    p = sub.add_parser("end-sessions")
    p.add_argument("--recipient", required=True)
    p = sub.add_parser("backup")
    p.add_argument("--out", required=True)
    p = sub.add_parser("verify-backup")
    p.add_argument("file")
    p = sub.add_parser("restore")
    p.add_argument("file")
    cmds = {"list": cmd_list, "issue": cmd_issue, "revoke": cmd_revoke, "end-sessions": cmd_end_sessions,
            "backup": cmd_backup, "verify-backup": cmd_verify_backup, "restore": cmd_restore}
    # the application's own commands (HealthKidz: provision-hk, reset-hk), when this package has any
    pre = argparse.ArgumentParser(add_help=False)
    pre.add_argument("--config")
    known, _ = pre.parse_known_args()
    extra = {}
    if known.config:
        app = adapter_module(json.load(open(known.config, encoding="utf-8"))["application"])
        for name, hlp, fn in getattr(app, "admin_commands", lambda: [])():
            p = sub.add_parser(name, help=hlp)
            p.add_argument("--recipient", required=True)
            extra[name] = fn
    a = ap.parse_args()
    cfg = load_config(a.config)
    try:
        if a.cmd in extra:
            fn = extra[a.cmd]
            if a.cmd.startswith("reset"):
                fn(cfg, a, store, chown_gateway, request_reset)
            else:
                fn(cfg, a, store, chown_gateway)
        else:
            cmds[a.cmd](cfg, a)
    finally:
        db = os.path.join(cfg["paths"]["state_dir"], "gateway.db")
        if os.path.exists(db):
            chown_gateway(cfg, db)


if __name__ == "__main__":
    main()
