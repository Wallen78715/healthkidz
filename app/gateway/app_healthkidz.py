"""HealthKidz standalone preview: the application adapter of the preview gateway (preview_core.py).

Serves:
  /reset                       a page that deletes what HealthKidz keeps in this browser (no session needed)
and, to a signed-in recipient only:
  /                            the HealthKidz page, preview build S5N (neutral assets). While no AI service is connected AND verified
                               (ai.live_verified), the 'no AI' variant is served: it claims no AI, sends no AI request,
                               and says plainly that AI answers and meal analysis are off. Only after verification is
                               the variant with AI served.
  /trust/<route>               the recipient's OWN HealthKidz trust server (one per recipient, 127.0.0.1), and only
                               the routes the page calls
  /anthropic/v1/messages       the page's one AI request, forwarded with a key held only by this process, and only
                               when the AI service is verified; otherwise 503 not_configured
This file also holds the package's service definitions (preview_services.py) and operator commands (preview_admin.py)."""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import http.client
import json
import os
import re
import secrets
import ssl
import sys
import time
import urllib.parse

import anyio
from starlette.responses import JSONResponse, Response

NAME = "HealthKidz"
PACKAGE_VERSION = "HealthKidz preview 1.0.0-rc3-neutral (page S5N, trust server S5)"
COOKIE = "__Host-hkpreview_session"
EXTRA_SCHEMA = """
CREATE TABLE IF NOT EXISTS hk_demo(recipient_id TEXT PRIMARY KEY, email TEXT NOT NULL, password TEXT NOT NULL,
  created_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS ai_usage(recipient_id TEXT NOT NULL, day TEXT NOT NULL, requests INTEGER NOT NULL,
  PRIMARY KEY(recipient_id, day));
"""
DEMO_EMAIL = "parent@healthkidz.local"

TRUST_ROUTES = [  # (method, pattern): exactly the routes the HealthKidz page calls (HealthKidzClient, X-222 RC)
    ("GET", r"/ai/capabilities"),
    ("GET", r"/children/{id}/kitchen/suggestions"), ("GET", r"/children/{id}/memory"),
    ("GET", r"/children/{id}/today"), ("GET", r"/children/{id}/wellbeing"),
    ("GET", r"/families/{id}/export"), ("GET", r"/families/{id}/safeguarding"),
    ("GET", r"/families/{id}/shield-authorizations"), ("GET", r"/outbox"),
    ("POST", r"/auth/login"), ("POST", r"/auth/logout"), ("POST", r"/auth/register"),
    ("POST", r"/captain/message"), ("POST", r"/captain/quick-help"),
    ("POST", r"/captain/sensor/{id}/start"), ("POST", r"/captain/sensor/{id}/stop"),
    ("POST", r"/children"), ("POST", r"/children/{id}/checkins"), ("POST", r"/children/{id}/lionbeat"),
    ("POST", r"/children/{id}/session"), ("POST", r"/families/{id}/shield-authorizations"),
    ("POST", r"/meals"), ("POST", r"/meals/{id}/correct"), ("POST", r"/meals/scan"),
    ("DELETE", r"/children/{id}/memory/{id}"),
]
_ID = r"[A-Za-z0-9_.:\-]{1,80}"
TRUST_RX = [(m, re.compile("^" + p.replace("{id}", _ID) + "$"), p) for m, p in TRUST_ROUTES]

RESET_SCRIPT = ('var P="healthkidz-standalone:",n=0;try{for(var i=localStorage.length-1;i>=0;i--){var k=localStorage.key(i);'
                'if(k&&k.indexOf(P)===0){localStorage.removeItem(k);n++;}}document.getElementById("m").textContent='
                '"Done: "+n+" stored item(s) deleted. HealthKidz starts fresh.";}catch(e){document.getElementById("m")'
                '.textContent="Could not delete: "+e;}')
RESET_PAGE = ('<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
              'content="width=device-width,initial-scale=1"><title>HealthKidz — reset</title></head>'
              '<body style="font-family:sans-serif;margin:3em"><p id="m">Deleting what this browser keeps for '
              'HealthKidz…</p><p><a href="/start">Back to the start page</a></p><script>' + RESET_SCRIPT +
              '</script></body></html>')
RESET_HASH = base64.b64encode(hashlib.sha256(RESET_SCRIPT.encode()).digest()).decode()


def check_config(cfg: dict) -> None:
    hk = cfg.get("healthkidz")
    if not isinstance(hk, dict):
        raise ValueError("missing settings: healthkidz")
    for k in ("page_file_noai", "page_file_ai", "trust_ports"):
        if k not in hk:
            raise ValueError("missing setting: healthkidz." + k)
    hk.setdefault("font_mode", "block")
    if hk["font_mode"] not in ("block", "google"):
        raise ValueError("healthkidz.font_mode must be block or google")
    ai = cfg.setdefault("ai", {})
    ai.setdefault("key_file", None)
    ai.setdefault("live_verified", False)
    ai.setdefault("test_upstream", None)
    ai.setdefault("models", ["claude-sonnet-4-6"])
    ai.setdefault("max_tokens", 2000)
    ai.setdefault("max_body_bytes", 12 * 1024 * 1024)
    ai.setdefault("per_session_per_10min", 30)
    ai.setdefault("per_recipient_per_day", 150)
    ai.setdefault("global_per_day", 600)
    ai.setdefault("concurrency", 4)
    if ai["test_upstream"]:
        if cfg["mode"] != "test":
            raise ValueError("ai.test_upstream is allowed only in test mode")
        if not re.fullmatch(r"http://127\.0\.0\.1:\d{2,5}", ai["test_upstream"]):
            raise ValueError("ai.test_upstream must be http://127.0.0.1:<port>")
    if ai.get("live_verified") and not ai.get("key_file"):
        raise ValueError("ai.live_verified without ai.key_file")
    lim = cfg.setdefault("limits", {})
    lim.setdefault("trust_body_bytes", 64_000)
    lim.setdefault("trust_scan_body_bytes", 2_200_000)
    lim.setdefault("trust_register_per_session_per_hour", 10)


def read_key(path: str | None) -> str:
    if not path:
        return ""
    try:
        with open(path, "r", encoding="utf-8") as f:
            k = f.read().strip()
    except OSError:
        return ""
    if re.fullmatch(r"[\x21-\x7e]{20,}", k) and not re.match(r"(sk-)?(xxx|placeholder|changeme|test)", k, re.I):
        return k
    return ""


class Adapter:
    def __init__(self, gw):
        self.gw = gw
        cfg = gw.cfg
        self.page_noai = gw.read_app(cfg["healthkidz"]["page_file_noai"])
        self.page_ai = gw.read_app(cfg["healthkidz"]["page_file_ai"])
        for rid in gw.recipients:
            if rid not in cfg["healthkidz"]["trust_ports"]:
                raise ValueError(f"no trust-server port for recipient {rid}")
        self.trust_ports = {k: int(v) for k, v in cfg["healthkidz"]["trust_ports"].items()}
        self.ai_key = read_key(cfg["ai"].get("key_file"))  # read once, kept in memory only
        if cfg["ai"].get("key_file") and not self.ai_key:
            gw.log_event("ai_key_rejected_or_unreadable", None)
        self.ai_sem = None

    def ai_live(self) -> bool:
        return bool(self.ai_key) and bool(self.gw.cfg["ai"].get("live_verified"))

    def describe(self) -> str:
        return (f"page={'ai ' + self.page_ai['sha256'][:12] if self.ai_live() else 'no-ai ' + self.page_noai['sha256'][:12]} "
                f"ai={'verified' if self.ai_live() else ('key present, not verified' if self.ai_key else 'no key')} "
                f"trust_servers={len(self.trust_ports)}")

    async def public_route(self, request):
        gw = self.gw
        if request.url.path == "/reset" and request.method in ("GET", "HEAD"):
            h = gw.headers({"Content-Type": "text/html; charset=utf-8"},
                           csp=f"default-src 'none'; script-src 'sha256-{RESET_HASH}'; base-uri 'none'; "
                               "form-action 'none'; frame-ancestors 'none'")
            return Response(RESET_PAGE.encode() if request.method == "GET" else b"", headers=h), "/reset", None, ""
        return None

    def start_context(self, s: dict) -> dict:
        row = self.gw.store.conn().execute("SELECT email, password FROM hk_demo WHERE recipient_id = ?",
                                           (s["rid"],)).fetchone()
        return {"app_url": "/", "trust_url": self.gw.origin + "/trust", "reset_url": "/reset",
                "hk_demo": {"email": row[0], "password": row[1]} if row else None,
                "ai_live": self.ai_live(), "ai_model": self.gw.cfg["ai"]["models"][0]}

    def ended_context(self) -> dict:
        return {"reset_url": "/reset"}

    async def route(self, request, s: dict):
        gw, path, method, rid = self.gw, request.url.path, request.method, s["rid"]
        if path in ("/", "/index.html"):
            if method not in ("GET", "HEAD"):
                return gw.json({"error": "method"}, 405), "/", rid, ""
            csp = "frame-ancestors 'none'"
            if gw.cfg["healthkidz"]["font_mode"] == "block":
                csp = "style-src 'unsafe-inline'; font-src data:; frame-ancestors 'none'"
            page = self.page_ai if self.ai_live() else self.page_noai
            h = gw.headers({"Content-Type": "text/html; charset=utf-8"}, csp=csp)
            return Response(page["bytes"] if method == "GET" else b"", headers=h), "/", rid, "ai" if self.ai_live() else "no-ai"
        if path == "/anthropic/v1/messages":
            return await self.ai_forward(request, s)
        if path == "/trust" or path.startswith("/trust/"):
            return await self.trust_forward(request, s)
        return gw.json({"error": "not_found"}, 404), "unmatched", rid, "denied"

    def ai_error(self, status: int, etype: str, msg: str) -> JSONResponse:
        return JSONResponse({"type": "error", "error": {"type": etype, "message": msg}}, status_code=status,
                            headers=self.gw.headers())

    async def ai_forward(self, request, s: dict):
        gw, rid, route = self.gw, s["rid"], "/anthropic/v1/messages"
        ai = gw.cfg["ai"]
        if request.method != "POST":
            return self.ai_error(405, "method", "POST only."), route, rid, ""
        if not gw.same_origin(request):
            return self.ai_error(403, "origin", "Requests are accepted only from the HealthKidz page."), route, rid, "origin"
        if not re.match(r"application/json", request.headers.get("content-type", ""), re.I):
            return self.ai_error(415, "content_type", "JSON only."), route, rid, ""
        body = await gw.read_body(request, int(ai["max_body_bytes"]))
        if body is None:
            return self.ai_error(413, "too_large", "The request is too large."), route, rid, ""
        try:
            j = json.loads(body.decode("utf-8"))
        except Exception:
            return self.ai_error(400, "invalid_json", "Not JSON."), route, rid, ""
        if not isinstance(j, dict) or j.get("model") not in ai["models"]:
            return self.ai_error(400, "model", "Only the model HealthKidz asks for is forwarded."), route, rid, ""
        mt = j.get("max_tokens")
        if not (isinstance(mt, int) and 0 < mt <= int(ai["max_tokens"])):
            return self.ai_error(400, "max_tokens", "max_tokens is out of range."), route, rid, ""
        if j.get("stream"):
            return self.ai_error(400, "stream", "Streaming is not forwarded."), route, rid, ""
        if not self.ai_live():
            return self.ai_error(503, "not_configured", "No verified AI service is connected to this preview."), route, rid, "no-ai"
        if gw.limiter.hit("ai-sess", s["id_hash"], int(ai["per_session_per_10min"]), 600):
            return self.ai_error(429, "rate_limited", "Too many requests; please wait a few minutes."), route, rid, "rate"
        day = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
        c = gw.store.conn()
        c.execute("INSERT INTO ai_usage VALUES(?,?,0) ON CONFLICT(recipient_id, day) DO NOTHING", (rid, day))
        total = c.execute("SELECT COALESCE(SUM(requests), 0) FROM ai_usage WHERE day = ?", (day,)).fetchone()[0]
        if total >= int(ai["global_per_day"]):
            return self.ai_error(429, "daily_limit", "Today's allowance for this preview is used up."), route, rid, "global-daily"
        cur = c.execute("UPDATE ai_usage SET requests = requests + 1 WHERE recipient_id = ? AND day = ? AND requests < ?",
                        (rid, day, int(ai["per_recipient_per_day"])))
        if cur.rowcount != 1:
            return self.ai_error(429, "daily_limit", "Today's allowance for this preview is used up."), route, rid, "daily"
        base = ai["test_upstream"] or "https://api.anthropic.com"
        if self.ai_sem is None:
            self.ai_sem = anyio.Semaphore(int(ai["concurrency"]))
        async with self.ai_sem:
            st, out = await anyio.to_thread.run_sync(lambda: provider_call(base, self.ai_key, body))
        if st == 0:
            return self.ai_error(502, "upstream_unreachable", "The AI service could not be reached."), route, rid, "upstream"
        return Response(out, status_code=st, media_type="application/json", headers=gw.headers()), route, rid, ""

    async def trust_forward(self, request, s: dict):
        from preview_core import upstream
        gw, rid, method = self.gw, s["rid"], request.method
        sub = request.url.path[len("/trust"):] or "/"
        tmpl = None
        for m, rx, p in TRUST_RX:
            if m == method and rx.match(sub):
                tmpl = p
                break
        if tmpl is None:
            return gw.json({"error": "not found"}, 404), "/trust/(denied)", rid, "denied"
        route = "/trust" + tmpl
        if request.url.query:
            return gw.json({"error": "query not accepted"}, 400), route, rid, ""
        if method != "GET" and not gw.same_origin(request):
            return gw.json({"error": "origin not allowed"}, 403), route, rid, "origin"
        lim = gw.cfg["limits"]
        if tmpl == "/auth/register" and gw.limiter.hit("register", s["id_hash"], int(lim["trust_register_per_session_per_hour"]), 3600):
            return gw.json({"error": "too many accounts"}, 429, {"Retry-After": "3600"}), route, rid, "rate"
        limit = int(lim["trust_scan_body_bytes"] if tmpl == "/meals/scan" else lim["trust_body_bytes"])
        body = await gw.read_body(request, limit)
        if body is None:
            return gw.json({"error": "request too large"}, 413), route, rid, ""
        hdrs = {}
        ct = request.headers.get("content-type")
        if ct:
            if not re.match(r"application/json", ct, re.I):
                return gw.json({"error": "JSON only"}, 415), route, rid, ""
            hdrs["Content-Type"] = "application/json"
        auth = request.headers.get("authorization")
        if auth:
            if not re.fullmatch(r"Bearer [A-Za-z0-9_\-.]{10,200}", auth):
                return gw.json({"error": "bad authorization header"}, 400), route, rid, ""
            hdrs["Authorization"] = auth
        port = self.trust_ports[rid]  # the recipient's own trust server: never another recipient's
        st, out, ctype, extra = await anyio.to_thread.run_sync(
            lambda: upstream(f"127.0.0.1:{port}", method, sub, body, hdrs, 30))
        if st == 0:
            return gw.json({"error": "service unavailable"}, 503), route, rid, "upstream"
        h = gw.headers(csp="default-src 'none'; frame-ancestors 'none'")
        if "retry-after" in extra:
            h["Retry-After"] = extra["retry-after"]
        return Response(out, status_code=st, media_type=ctype or "application/json", headers=h), route, rid, ""


def provider_call(base: str, key: str, body: bytes):
    """Forward one Messages API request. The key is added here and nowhere else."""
    u = urllib.parse.urlsplit(base)
    try:
        if u.scheme == "https":
            conn = http.client.HTTPSConnection(u.hostname, u.port or 443, timeout=90, context=ssl.create_default_context())
        else:
            conn = http.client.HTTPConnection(u.hostname, u.port or 80, timeout=90)
        conn.request("POST", "/v1/messages", body=body, headers={"Content-Type": "application/json",
                     "Content-Length": str(len(body)), "x-api-key": key, "anthropic-version": "2023-06-01"})
        r = conn.getresponse()
        data = r.read(4 * 1024 * 1024)
        st = r.status
        conn.close()
        return st, data
    except (OSError, http.client.HTTPException):
        return 0, b""


# ----------------------------------------------------------------------------------------------- services (supervisor)

def prepare(cfg: dict, own, ids, say) -> None:
    """One private folder per recipient trust server, each with its own session pepper."""
    sv = cfg["services"]
    hroot = sv["healthkidz_runtime"]
    os.makedirs(hroot, exist_ok=True)
    own(hroot, sv["users"]["app"], 0o700)
    for rid in cfg["healthkidz"]["trust_ports"]:
        d = os.path.join(hroot, rid)
        os.makedirs(d, exist_ok=True)
        own(d, sv["users"]["app"], 0o700)
        f = os.path.join(d, "trust-server.env")
        if not os.path.exists(f):
            fd = os.open(f, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600)
            os.write(fd, ("SESSION_PEPPER=" + secrets.token_hex(32) + "\n").encode())
            os.close(fd)
        own(f, sv["users"]["app"], 0o600)


def _kv(path: str) -> dict:
    out = {}
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            if "=" in line and not line.startswith("#"):
                k, v = line.rstrip("\n").split("=", 1)
                out[k.strip()] = v.strip()
    return out


def children(cfg: dict, Child, base_env: dict) -> dict:
    """One original HealthKidz trust server (S5) per recipient, bound to 127.0.0.1. The provider key is passed to
    them only when the AI service is verified (ai.live_verified); otherwise they run with no AI provider."""
    sv = cfg["services"]
    ai_env = {}
    key = read_key(cfg["ai"].get("key_file"))
    if key and cfg["ai"].get("live_verified"):
        ai_env = {"HK_AI_PROVIDER": "anthropic", "ANTHROPIC_API_KEY": key}
    port = cfg["public"].get("https_port", 443)
    origin = "https://" + cfg["public"]["host"] + ("" if port == 443 else f":{port}")
    kids = {}
    for rid, tport in cfg["healthkidz"]["trust_ports"].items():
        d = os.path.join(sv["healthkidz_runtime"], rid)
        env = dict(base_env, ENVIRONMENT="production", BIND_HOST="127.0.0.1", ALLOWED_ORIGINS=origin,
                   SESSION_PEPPER=_kv(os.path.join(d, "trust-server.env"))["SESSION_PEPPER"], HK_AI_PROVIDER="none",
                   HK_INSTANCE_ID=rid, HOME=d)
        env.update(ai_env)
        kids["hk-" + rid] = Child("healthkidz-trust-" + rid, [sv["python"], "-I", sv["healthkidz_trust_server"],
                                  os.path.join(d, "healthkidz.db"), str(tport)], sv["users"]["app"], d, env,
                                  ("127.0.0.1", int(tport), "/health"))
    return kids


def reset_child(cfg: dict, rid: str):
    """(child key, folder, file prefix) for a reset request; used by the supervisor."""
    return "hk-" + rid, os.path.join(cfg["services"]["healthkidz_runtime"], rid), "healthkidz.db"


def state_files(cfg: dict) -> list:
    out = []
    for rid in cfg["healthkidz"]["trust_ports"]:
        d = os.path.join(cfg["services"]["healthkidz_runtime"], rid)
        out.append((f"healthkidz/{rid}/healthkidz.db", os.path.join(d, "healthkidz.db"), "sqlite"))
        out.append((f"healthkidz/{rid}/trust-server.env", os.path.join(d, "trust-server.env"), "file"))
        out.append((f"healthkidz/{rid}/healthkidz.db.audit.log", os.path.join(d, "healthkidz.db.audit.log"), "file"))
    return out


def restore_target(cfg: dict, name: str):
    if name.startswith("healthkidz/"):
        return (os.path.join(cfg["services"]["healthkidz_runtime"], name[len("healthkidz/"):]),
                cfg["services"]["users"]["app"])
    return None, None


# ----------------------------------------------------------------------------------------------- operator commands

def _trust_call(port, method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    c.request(method, path, body=data, headers={"Content-Type": "application/json"} if data else {})
    r = c.getresponse()
    out = r.read()
    c.close()
    try:
        return r.status, json.loads(out or b"{}")
    except ValueError:
        return r.status, {}


def cmd_provision(cfg, a, store, chown_gateway):
    rid = a.recipient
    port = int(cfg["healthkidz"]["trust_ports"][rid])
    pw = "Captain-" + "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789") for _ in range(10))
    st, _ = _trust_call(port, "POST", "/auth/register", {"email": DEMO_EMAIL, "password": pw,
                                                         "family_name": "Demonstration family"})
    if st not in (200, 201):
        sys.exit(f"the trust server for {rid} refused the demonstration family (status {st}); reset it first")
    s = store(cfg)
    s.conn().execute("INSERT INTO hk_demo VALUES(?,?,?,?) ON CONFLICT(recipient_id) DO UPDATE SET email = excluded.email, "
                     "password = excluded.password, created_at = excluded.created_at", (rid, DEMO_EMAIL, pw, int(time.time())))
    s.event("hk_family_created", rid)
    chown_gateway(cfg, s.path)
    print(f"HealthKidz demonstration family created for {rid} (synthetic; its sign-in is shown on {rid}'s start page)")


def cmd_reset(cfg, a, store, chown_gateway, request_reset):
    info = request_reset(cfg, a.recipient)
    print(f"trust server for {a.recipient} reset: {info['files_removed']} database file(s) removed; healthy={info['healthy']}")
    store(cfg).conn().execute("DELETE FROM hk_demo WHERE recipient_id = ?", (a.recipient,))
    cmd_provision(cfg, a, store, chown_gateway)


def admin_commands():
    """(name, help, function) of this application's extra operator commands; each takes --recipient."""
    return [("provision-hk", "create the recipient's synthetic HealthKidz family (trust server running)", cmd_provision),
            ("reset-hk", "delete the recipient's trust-server data and create a new synthetic family", cmd_reset)]
