#!/usr/bin/env python3
"""Standalone application preview: access gateway core (Founder directive X-227A as corrected, deployable candidate).

One process, one TLS listener, ONE host name, ONE application. The application adapter (app_cyberkidz.py or
app_healthkidz.py, whichever this package contains) supplies the application's own routes. Nothing here refers to,
links to or depends on the 360° OCEAN CORTEX research pages or on the other application.

Derived from the X-224 access gateway (ocx_gateway.py, x224-gateway 1.0.0-candidate). Changes: a single host; the
session cookie is host-only with the __Host- prefix (no Domain attribute, so it is never sent to any other name);
the invitation leads to the preview's own start page (/start) instead of a research page; no research documents.

Access is by personal invitation link. The link carries a 256-bit token; only its SHA-256 is stored. Opening it creates
a server-side session bound to one recipient. Every request to the application is authorised against that session on
the server. There is no administrative web interface: invitations, revocation and resets are done with
preview_admin.py on the host. Logging is minimal: time, method, route template, status, duration and a recipient
label. No IP address, user agent, query string, token, cookie or body is written. Needs Python 3.11+, starlette,
uvicorn, jinja2.
"""
from __future__ import annotations

import argparse
import asyncio
import collections
import datetime as dt
import hashlib
import http.client
import importlib
import json
import logging
import logging.handlers
import os
import re
import secrets
import sqlite3
import sys
import threading
import time

import jinja2
import uvicorn
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

VERSION = "ocx-preview-gateway 1.0.0-candidate"
NOW = lambda: int(time.time())
HERE = os.path.dirname(os.path.abspath(__file__))


class ConfigError(Exception):
    pass


def adapter_module(application: str):
    if application not in ("cyberkidz", "healthkidz"):
        raise ConfigError("application must be cyberkidz or healthkidz")
    sys.path.insert(0, HERE)
    try:
        return importlib.import_module("app_" + application)
    except ImportError:
        raise ConfigError(f"this package does not contain the {application} adapter (app_{application}.py)")


def load_config(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    need = [("mode",), ("application",), ("public", "host"), ("listen", "host"), ("listen", "port"), ("tls", "cert_file"),
            ("tls", "key_file"), ("paths", "state_dir"), ("paths", "log_dir"), ("paths", "site_dir"), ("paths", "apps_dir"),
            ("recipients_file",)]
    for keys in need:
        node = cfg
        for k in keys:
            if not isinstance(node, dict) or k not in node:
                raise ConfigError("missing setting: " + ".".join(keys))
            node = node[k]
    if cfg["mode"] not in ("production", "test"):
        raise ConfigError("mode must be production or test")
    if not re.fullmatch(r"[a-z0-9]([a-z0-9\-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9\-]{0,61}[a-z0-9])?)+", cfg["public"]["host"]):
        raise ConfigError("public.host must be a lower-case host name")
    cfg["public"].setdefault("https_port", 443)
    s = cfg.setdefault("sessions", {})
    s.setdefault("absolute_hours", 336)
    s.setdefault("idle_hours", 72)
    inv = cfg.setdefault("invitations", {})
    inv.setdefault("default_days", 30)
    inv.setdefault("default_max_activations", 6)
    lim = cfg.setdefault("limits", {})
    lim.setdefault("invite_per_ip_per_hour", 30)
    lim.setdefault("invite_failures_per_ip_per_hour", 10)
    lim.setdefault("invite_global_per_hour", 300)
    lim.setdefault("anon_per_ip_per_min", 120)
    lim.setdefault("session_per_min", 600)
    cfg.setdefault("contact", {}).setdefault("email", None)
    adapter_module(cfg["application"]).check_config(cfg)
    return cfg


# ----------------------------------------------------------------------------------------------- storage

SCHEMA = """
CREATE TABLE IF NOT EXISTS invitations(
  id TEXT PRIMARY KEY, token_hash TEXT UNIQUE NOT NULL, recipient_id TEXT NOT NULL,
  created_at INTEGER NOT NULL, expires_at INTEGER NOT NULL, revoked_at INTEGER,
  max_activations INTEGER NOT NULL, activations INTEGER NOT NULL DEFAULT 0, last_activation_at INTEGER);
CREATE TABLE IF NOT EXISTS sessions(
  id_hash TEXT PRIMARY KEY, recipient_id TEXT NOT NULL, invitation_id TEXT NOT NULL,
  created_at INTEGER NOT NULL, last_seen_at INTEGER NOT NULL, expires_at INTEGER NOT NULL, revoked_at INTEGER);
CREATE TABLE IF NOT EXISTS events(ts INTEGER NOT NULL, event TEXT NOT NULL, recipient_id TEXT, ref TEXT);
CREATE INDEX IF NOT EXISTS sessions_recipient ON sessions(recipient_id);
"""


def sha256_hex(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


class Store:
    """SQLite in WAL mode; one connection per thread."""

    def __init__(self, path: str, extra_schema: str = ""):
        self.path = path
        self.local = threading.local()
        c = sqlite3.connect(path, timeout=10, isolation_level=None)
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript(SCHEMA + extra_schema)
        c.close()
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass

    def conn(self) -> sqlite3.Connection:
        c = getattr(self.local, "c", None)
        if c is None:
            c = sqlite3.connect(self.path, timeout=10, isolation_level=None)
            c.execute("PRAGMA busy_timeout=10000")
            self.local.c = c
        return c

    def event(self, event: str, recipient_id: str | None = None, ref: str | None = None) -> None:
        self.conn().execute("INSERT INTO events VALUES(?,?,?,?)", (NOW(), event, recipient_id, ref))


class Limiter:
    """Sliding-window counters in memory (one process)."""

    def __init__(self):
        self.lock = threading.Lock()
        self.hits: dict[tuple, collections.deque] = {}

    def hit(self, bucket: str, key: str, limit: int, window: float) -> bool:
        """Record one hit; True when the limit is exceeded."""
        now = time.monotonic()
        with self.lock:
            q = self.hits.setdefault((bucket, key), collections.deque())
            while q and q[0] < now - window:
                q.popleft()
            q.append(now)
            if len(self.hits) > 50_000:
                for k in [k for k, v in self.hits.items() if not v or v[-1] < now - 3600][:10_000]:
                    self.hits.pop(k, None)
            return len(q) > limit

    def count(self, bucket: str, key: str, window: float) -> int:
        now = time.monotonic()
        with self.lock:
            q = self.hits.get((bucket, key))
            if not q:
                return 0
            while q and q[0] < now - window:
                q.popleft()
            return len(q)


# ----------------------------------------------------------------------------------------------- the gateway

BASE_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "X-Robots-Tag": "noindex, nofollow, noarchive",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=(), serial=(), hid=(), "
                          "display-capture=()",
    "Cache-Control": "no-store",
}
PAGE_CSP = ("default-src 'none'; style-src 'self'; img-src 'self' data:; form-action 'self'; base-uri 'none'; "
            "frame-ancestors 'none'; object-src 'none'")
ASSET_TYPES = {"css": "text/css; charset=utf-8", "svg": "image/svg+xml", "txt": "text/plain; charset=utf-8",
               "png": "image/png"}


class Gateway:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.app = adapter_module(cfg["application"])
        self.host = cfg["public"]["host"]
        port = cfg["public"].get("https_port", 443)
        self.origin = f"https://{self.host}" + ("" if port == 443 else f":{port}")
        p = cfg["paths"]
        os.makedirs(p["state_dir"], exist_ok=True)
        os.makedirs(p["log_dir"], exist_ok=True)
        self.store = Store(os.path.join(p["state_dir"], "gateway.db"), getattr(self.app, "EXTRA_SCHEMA", ""))
        self.limiter = Limiter()
        self.log = self._make_logger(p["log_dir"])
        with open(cfg["recipients_file"], "r", encoding="utf-8") as f:
            self.recipients = {r["id"]: r for r in json.load(f)}
        self.apps_dir = p["apps_dir"]
        self.assets = {}
        adir = os.path.join(p["site_dir"], "assets")
        for root, _, files in os.walk(adir):
            for fn in files:
                full = os.path.join(root, fn)
                rel = os.path.relpath(full, adir).replace(os.sep, "/")
                ctype = ASSET_TYPES.get(fn.rsplit(".", 1)[-1].lower())
                if ctype:
                    with open(full, "rb") as f:
                        data = f.read()
                    self.assets[rel] = (data, ctype, hashlib.sha256(data).hexdigest()[:16])
        self.jinja = jinja2.Environment(loader=jinja2.FileSystemLoader(os.path.join(p["site_dir"], "templates")),
                                        autoescape=True, undefined=jinja2.StrictUndefined)
        self.cookie = self.app.COOKIE
        assert self.cookie.startswith("__Host-")
        self.adapter = self.app.Adapter(self)

    # ------------------------------------------------------------------ helpers
    def _make_logger(self, log_dir: str) -> logging.Logger:
        lg = logging.getLogger("preview.access")
        lg.setLevel(logging.INFO)
        lg.propagate = False
        if not lg.handlers:
            h = logging.handlers.TimedRotatingFileHandler(os.path.join(log_dir, "gateway-access.log"), when="midnight",
                                                          backupCount=14, encoding="utf-8", utc=True)
            h.setFormatter(logging.Formatter("%(message)s"))
            lg.addHandler(h)
        try:
            os.chmod(os.path.join(log_dir, "gateway-access.log"), 0o600)
        except OSError:
            pass
        return lg

    def read_app(self, rel: str) -> dict:
        full = os.path.join(self.apps_dir, rel)
        with open(full, "rb") as f:
            data = f.read()
        return {"bytes": data, "sha256": hashlib.sha256(data).hexdigest(), "file": rel}

    def log_access(self, method: str, route: str, status: int, t0: float, rid: str | None, note: str = ""):
        rec = {"t": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "m": method, "r": route,
               "s": status, "ms": int((time.monotonic() - t0) * 1000), "rid": rid or "-"}
        if note:
            rec["n"] = note
        self.log.info(json.dumps(rec, separators=(",", ":")))

    def log_event(self, event: str, rid: str | None, ref: str | None = None):
        try:
            self.store.event(event, rid, ref)
        except sqlite3.Error:
            pass
        rec = {"t": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "ev": event, "rid": rid or "-"}
        self.log.info(json.dumps(rec, separators=(",", ":")))

    def headers(self, extra: dict | None = None, csp: str | None = None) -> dict:
        h = dict(BASE_HEADERS)
        h["Strict-Transport-Security"] = "max-age=31536000"
        h["X-Frame-Options"] = "DENY"
        if csp:
            h["Content-Security-Policy"] = csp
        if extra:
            h.update(extra)
        return h

    def page(self, name: str, status: int = 200, **ctx) -> HTMLResponse:
        ctx.setdefault("app_name", self.app.NAME)
        ctx.setdefault("version", self.app.PACKAGE_VERSION)
        html = self.jinja.get_template(name).render(**ctx)
        return HTMLResponse(html, status_code=status, headers=self.headers(csp=PAGE_CSP))

    def message(self, title: str, text: str, status: int, link: tuple | None = None) -> HTMLResponse:
        return self.page("message.html", status=status, title=title, text=text, link=link)

    def json(self, obj: dict, status: int, extra: dict | None = None) -> JSONResponse:
        return JSONResponse(obj, status_code=status, headers=self.headers(extra))

    @staticmethod
    def client_ip(request: Request) -> str:
        return request.client.host if request.client else "?"

    # ------------------------------------------------------------------ sessions
    def session(self, request: Request) -> dict | None:
        sid = request.cookies.get(self.cookie, "")
        if not re.fullmatch(r"[A-Za-z0-9_\-]{43}", sid):
            return None
        idh = sha256_hex(sid)
        c = self.store.conn()
        row = c.execute("SELECT s.recipient_id, s.invitation_id, s.created_at, s.last_seen_at, s.expires_at, "
                        "s.revoked_at, i.revoked_at, i.expires_at FROM sessions s JOIN invitations i ON "
                        "i.id = s.invitation_id WHERE s.id_hash = ?", (idh,)).fetchone()
        if not row:
            return None
        rid, inv_id, created, seen, exp, rev, inv_rev, inv_exp = row
        now = NOW()
        idle = int(self.cfg["sessions"]["idle_hours"]) * 3600
        if rev or inv_rev or now >= exp or now >= inv_exp or now - seen > idle or rid not in self.recipients:
            return None
        if now - seen > 60:
            c.execute("UPDATE sessions SET last_seen_at = ? WHERE id_hash = ?", (now, idh))
        return {"rid": rid, "id_hash": idh, "expires_at": min(exp, inv_exp), "invitation_id": inv_id}

    def new_session(self, rid: str, inv_id: str, inv_expires: int) -> tuple[str, int]:
        sid = secrets.token_urlsafe(32)  # 43 characters, 256 bits
        now = NOW()
        exp = min(now + int(self.cfg["sessions"]["absolute_hours"]) * 3600, inv_expires)
        self.store.conn().execute("INSERT INTO sessions VALUES(?,?,?,?,?,?,NULL)",
                                  (sha256_hex(sid), rid, inv_id, now, now, exp))
        return sid, exp

    def set_cookie(self, resp: Response, sid: str, exp: int):
        # __Host- prefix: Secure, Path=/, no Domain attribute -> sent to this exact host name only
        resp.set_cookie(self.cookie, sid, max_age=max(0, exp - NOW()), path="/", secure=True, httponly=True,
                        samesite="lax")

    def clear_cookie(self, resp: Response):
        resp.delete_cookie(self.cookie, path="/", secure=True, httponly=True, samesite="lax")

    # ------------------------------------------------------------------ dispatch
    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            while True:
                msg = await receive()
                if msg["type"] == "lifespan.startup":
                    await send({"type": "lifespan.startup.complete"})
                elif msg["type"] == "lifespan.shutdown":
                    await send({"type": "lifespan.shutdown.complete"})
                    return
        if scope["type"] != "http":
            return
        request = Request(scope, receive)
        t0 = time.monotonic()
        host = (request.headers.get("host") or "").lower()
        port = self.cfg["public"].get("https_port", 443)
        if host.endswith(f":{port}"):
            host = host[: -len(f":{port}")]
        route, rid, note = "-", None, ""
        try:
            if host != self.host:
                resp = Response("Misdirected request", status_code=421, media_type="text/plain", headers=self.headers())
                route = "unknown-host"
            else:
                resp, route, rid, note = await self.route(request)
        except Exception as e:  # never leak internals
            resp = self.message("Something went wrong", "The page could not be shown. Please try again in a moment.", 500)
            note = "exception:" + type(e).__name__
        self.log_access(request.method, route, resp.status_code, t0, rid, note)
        await resp(scope, receive, send)

    async def read_body(self, request: Request, limit: int) -> bytes | None:
        cl = request.headers.get("content-length")
        if cl is not None:
            if not cl.isdigit() or int(cl) > limit:
                return None
        chunks, size = [], 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > limit:
                return None
            chunks.append(chunk)
        return b"".join(chunks)

    def same_origin(self, request: Request) -> bool:
        if request.headers.get("origin") != self.origin:
            return False
        return request.headers.get("sec-fetch-site") in (None, "same-origin")

    def anon_limited(self, request: Request) -> bool:
        return self.limiter.hit("anon", self.client_ip(request), int(self.cfg["limits"]["anon_per_ip_per_min"]), 60)

    async def route(self, request: Request):
        path, method = request.url.path, request.method
        if path.startswith("/assets/"):
            a = self.assets.get(path[len("/assets/"):])
            if method not in ("GET", "HEAD") or a is None:
                return self.message("Not found", "There is nothing at this address.", 404), "/assets/*", None, ""
            data, ctype, etag = a
            h = self.headers({"Cache-Control": "public, max-age=3600", "ETag": f'"{etag}"'})
            return Response(data if method == "GET" else b"", media_type=ctype, headers=h), "/assets/*", None, ""
        if path == "/robots.txt":
            return Response("User-agent: *\nDisallow: /\n", media_type="text/plain", headers=self.headers()), path, None, ""
        if path.startswith("/i/"):
            return await self.activate(request, path[3:])
        public = await self.adapter.public_route(request)  # routes that need no session (none, or a reset page)
        if public is not None:
            return public
        s = self.session(request)
        if not s:
            if self.anon_limited(request):
                return self.message("Too many requests", "Please wait a minute and try again.", 429), "anon", None, "rate"
            if path in ("/", "/index.html", "/start") and method in ("GET", "HEAD"):
                return self.page("landing.html"), path, None, "no-session"
            if path == "/end":
                return self.message("Not signed in", "There is no session to end on this browser.", 401), path, None, "no-session"
            return self.json({"error": "session_required"}, 401), "other", None, "no-session"
        rid = s["rid"]
        if self.limiter.hit("sess", s["id_hash"], int(self.cfg["limits"]["session_per_min"]), 60):
            return self.json({"error": "rate_limited"}, 429, {"Retry-After": "60"}), path, rid, "rate"
        if path == "/start":
            if method not in ("GET", "HEAD"):
                return self.message("Not allowed", "This address accepts no data.", 405), path, rid, ""
            ctx = dict(r=self.recipients[rid], contact_email=self.cfg["contact"].get("email"),
                       access_until=dt.datetime.fromtimestamp(s["expires_at"], dt.timezone.utc).strftime("%-d %B %Y"))
            ctx.update(self.adapter.start_context(s))
            return self.page("start.html", **ctx), path, rid, ""
        if path == "/end":
            if method != "POST":
                return self.message("Not allowed", "Use the button on the start page to end the session.", 405), path, rid, ""
            if not self.same_origin(request):
                return self.message("Not allowed", "The request did not come from this preview's own page.", 403), path, rid, "origin"
            body = await self.read_body(request, 2048)
            if body is None:
                return self.message("Too large", "The request is too large.", 413), path, rid, ""
            self.store.conn().execute("UPDATE sessions SET revoked_at = ? WHERE id_hash = ?", (NOW(), s["id_hash"]))
            self.log_event("session_ended_by_recipient", rid)
            resp = self.page("ended.html", **self.adapter.ended_context())
            self.clear_cookie(resp)
            return resp, path, rid, ""
        return await self.adapter.route(request, s)

    async def activate(self, request: Request, token: str):
        ip = self.client_ip(request)
        lim = self.cfg["limits"]
        if request.method not in ("GET", "HEAD"):
            return self.message("Not allowed", "This address accepts no data.", 405), "/i/{token}", None, ""
        if (self.limiter.hit("inv-ip", ip, int(lim["invite_per_ip_per_hour"]), 3600)
                or self.limiter.hit("inv-all", "*", int(lim["invite_global_per_hour"]), 3600)
                or self.limiter.count("inv-fail", ip, 3600) >= int(lim["invite_failures_per_ip_per_hour"])):
            return (self.message("Too many attempts", "Please wait an hour and try the link again, or reply to the "
                                 "message it came with.", 429), "/i/{token}", None, "rate")
        invalid = self.message("This link is not active", "The invitation link is not valid, has expired or has been "
                               "withdrawn. Please reply to the message it came with.", 404)
        if not re.fullmatch(r"[A-Za-z0-9_\-]{43}", token):
            self.limiter.hit("inv-fail", ip, 10 ** 6, 3600)
            return invalid, "/i/{token}", None, "malformed"
        c = self.store.conn()
        row = c.execute("SELECT id, recipient_id, expires_at, revoked_at, max_activations, activations FROM "
                        "invitations WHERE token_hash = ?", (sha256_hex(token),)).fetchone()
        now = NOW()
        if not row:
            self.limiter.hit("inv-fail", ip, 10 ** 6, 3600)
            return invalid, "/i/{token}", None, "unknown"
        inv_id, rid, exp, rev, max_act, acts = row
        if rev or now >= exp or rid not in self.recipients:
            self.limiter.hit("inv-fail", ip, 10 ** 6, 3600)
            self.log_event("invitation_refused_" + ("revoked" if rev else "expired"), rid, inv_id)
            return invalid, "/i/{token}", rid, "inactive"
        s = self.session(request)
        if s and s["rid"] == rid and s["invitation_id"] == inv_id:
            return RedirectResponse("/start", status_code=303, headers=self.headers()), "/i/{token}", rid, "existing"
        if request.method == "HEAD":  # link scanners in mail systems send HEAD: do not spend an activation
            return Response(b"", status_code=200, headers=self.headers()), "/i/{token}", rid, "head"
        if acts >= max_act:
            self.log_event("invitation_refused_exhausted", rid, inv_id)
            return (self.message("This link has reached its limit",
                                 "This invitation has already been opened on the largest number of browsers it allows. "
                                 "Please reply to the message it came with and a new link will be sent.", 403),
                    "/i/{token}", rid, "exhausted")
        cur = c.execute("UPDATE invitations SET activations = activations + 1, last_activation_at = ? WHERE id = ? "
                        "AND activations < max_activations AND revoked_at IS NULL", (now, inv_id))
        if cur.rowcount != 1:
            return invalid, "/i/{token}", rid, "race"
        sid, sexp = self.new_session(rid, inv_id, exp)
        self.log_event("invitation_activated", rid, inv_id)
        resp = RedirectResponse("/start", status_code=303, headers=self.headers())
        self.set_cookie(resp, sid, sexp)
        return resp, "/i/{token}", rid, "activated"


# ----------------------------------------------------------------------------------------------- upstream calls

def upstream(hostport: str, method: str, path: str, body: bytes, headers: dict, timeout: float):
    """A plain HTTP/1.1 call to a service on this host (127.0.0.1 only). Returns (status, body, content-type,
    selected headers); status 0 when the service cannot be reached."""
    host, port = hostport.rsplit(":", 1)
    if host != "127.0.0.1":
        return 0, b"", None, {}
    try:
        conn = http.client.HTTPConnection(host, int(port), timeout=timeout)
        h = dict(headers)
        h["Host"] = hostport
        if body or method in ("POST", "PUT", "PATCH", "DELETE"):
            h["Content-Length"] = str(len(body))
        conn.request(method, path, body=body if body else None, headers=h)
        r = conn.getresponse()
        data = r.read(8 * 1024 * 1024 + 1)
        ctype = r.getheader("Content-Type")
        extra = {}
        ra = r.getheader("Retry-After")
        if ra and re.fullmatch(r"\d{1,6}", ra):
            extra["retry-after"] = ra
        conn.close()
        if len(data) > 8 * 1024 * 1024:
            return 502, b'{"error":"response too large"}', "application/json", {}
        return r.status, data, ctype, extra
    except (OSError, http.client.HTTPException):
        return 0, b"", None, {}


def make_redirect_app(cfg: dict):
    host = cfg["public"]["host"]

    async def app(scope, receive, send):
        if scope["type"] != "http":
            return
        h = ""
        for k, v in scope.get("headers", []):
            if k == b"host":
                h = v.decode("latin-1").split(":")[0].lower()
        if h == host:
            resp = RedirectResponse(f"https://{host}/", status_code=301)
        else:
            resp = Response("Misdirected request", status_code=421, media_type="text/plain")
        await resp(scope, receive, send)
    return app


def main():
    os.umask(0o077)  # every file this process creates (database, logs) is private to its account
    ap = argparse.ArgumentParser(description="Standalone application preview — access gateway")
    ap.add_argument("--config", required=True)
    a = ap.parse_args()
    cfg = load_config(a.config)
    gw = Gateway(cfg)
    lst = cfg["listen"]
    common = dict(server_header=False, date_header=True, access_log=False, log_level="warning", proxy_headers=False,
                  limit_concurrency=int(lst.get("limit_concurrency", 200)), timeout_keep_alive=5,
                  h11_max_incomplete_event_size=16 * 1024)
    servers = [uvicorn.Server(uvicorn.Config(gw, host=lst["host"], port=int(lst["port"]),
                                             ssl_certfile=cfg["tls"]["cert_file"], ssl_keyfile=cfg["tls"]["key_file"],
                                             **common))]
    if lst.get("http_redirect_port"):
        servers.append(uvicorn.Server(uvicorn.Config(make_redirect_app(cfg), host=lst["host"],
                                                     port=int(lst["http_redirect_port"]), **common)))
    print(f"[gateway] {VERSION} application={cfg['application']} ({gw.app.PACKAGE_VERSION}) mode={cfg['mode']} "
          f"host={gw.host} listen={lst['host']}:{lst['port']} recipients={len(gw.recipients)} "
          f"{gw.adapter.describe()}", flush=True)

    async def run():
        await asyncio.gather(*(s.serve() for s in servers))
    asyncio.run(run())


if __name__ == "__main__":
    main()
