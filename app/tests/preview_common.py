#!/usr/bin/env python3
"""Shared part of the acceptance test of a standalone application preview (X-227A as corrected), run against a running
deployment over HTTPS. Derived from the X-224 hosted acceptance test (accept_hosted.py).

The browser is Chrome, started fresh for every scenario (a new profile: no cookies, no storage). The preview's host
name resolves to the test gateway through the browser's own host-resolver rules, and the browser accepts exactly the
test certificate's key (its SPKI hash), so pages are loaded over real HTTPS at their real address. Nothing is graded by
a model: application replies are named by comparing them with the applications' own fixed texts (lib/classify2.py)."""
from __future__ import annotations

import base64
import hashlib
import http.client
import json
import os
import re
import socket
import ssl
import subprocess
import sys
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "lib"))


class Run:
    def __init__(self, env_file: str, evidence: str, phase: str):
        self.ENV = json.load(open(env_file))
        self.EV = os.path.abspath(evidence)
        os.makedirs(os.path.join(self.EV, "screens"), exist_ok=True)
        self.HOST = self.ENV["host"]
        self.BASE = "https://" + self.HOST
        self.CONNECT = (self.ENV["connect_host"], int(self.ENV["connect_port"]))
        self.CA, self.SPKI = self.ENV["ca_file"], self.ENV["spki_b64"]
        self.ADMIN = self.ENV["admin_cmd"]
        self.COOKIE = self.ENV["cookie_name"]
        self.phase = phase
        self.RESULTS = {"phase": phase, "application": self.ENV["application"],
                        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "checks": []}
        self.SEEN = []  # every response captured, scanned for secrets at the end
        self.browser = None

    # ------------------------------------------------------------------ results
    def rec(self, group, name, result, detail=""):
        if isinstance(detail, bytes):
            detail = detail.decode("utf-8", "replace")
        d = detail if isinstance(detail, (str, int, float, bool, type(None))) else json.dumps(detail, ensure_ascii=False)[:1200]
        self.RESULTS["checks"].append({"group": group, "check": name, "result": result, "detail": str(d)[:1200]})
        print(f"[{result:8s}] {group}: {name}" + (f" — {str(d)[:170]}" if result != "PASS" else ""), flush=True)

    def ok(self, group, name, cond, detail=""):
        self.rec(group, name, "PASS" if cond else "FAIL", detail)

    def save(self):
        self.RESULTS["ended_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        c = self.RESULTS["checks"]
        self.RESULTS["summary"] = {k: sum(1 for x in c if x["result"] == k) for k in ("PASS", "FAIL", "RECORDED")}
        with open(os.path.join(self.EV, f"results_{self.phase}.json"), "w") as f:
            json.dump(self.RESULTS, f, indent=1, ensure_ascii=False)

    # ------------------------------------------------------------------ HTTP client
    def req(self, method, url, headers=None, body=None, timeout=30, tls_version=None):
        """One HTTPS request to the gateway with SNI and Host set to the URL's host. Returns status, headers
        (lower-case keys; repeated ones joined), body."""
        u = urllib.parse.urlsplit(url)
        ctx = ssl.create_default_context(cafile=self.CA)
        if tls_version:
            ctx.minimum_version = tls_version
            ctx.maximum_version = tls_version
        raw = socket.create_connection(self.CONNECT, timeout=timeout)
        s = ctx.wrap_socket(raw, server_hostname=u.hostname)
        c = http.client.HTTPConnection(u.hostname, 443, timeout=timeout)
        c.sock = s
        h = {"Host": u.hostname, "User-Agent": "preview-acceptance"}
        h.update(headers or {})
        c.request(method, (u.path or "/") + (("?" + u.query) if u.query else ""), body=body, headers=h)
        r = c.getresponse()
        data = r.read()
        hd = {}
        for k, v in r.getheaders():
            hd[k.lower()] = (hd[k.lower()] + "\n" + v) if k.lower() in hd else v
        c.close()
        self.SEEN.append(json.dumps(hd) + data[:2_000_000].decode("latin-1"))
        return r.status, hd, data

    def cookie(self, sid):
        return {"Cookie": f"{self.COOKIE}={sid}"}

    def admin(self, *args):
        r = subprocess.run(self.ADMIN + list(args), capture_output=True, text=True, timeout=120)
        return r.returncode, r.stdout + r.stderr

    def issue(self, rid, **kw):
        f = os.path.join(self.EV, ".link.tmp")
        extra = []
        for k, v in kw.items():
            extra += ["--" + k.replace("_", "-"), str(v)]
        rc, out = self.admin("issue", "--recipient", rid, "--link-file", f, *extra)
        link = open(f).read().strip()
        os.remove(f)
        return link, re.search(r"(INV-[0-9A-F]{8})", out).group(1)

    def activate(self, link):
        """Open an invitation without a browser; return (session value or None, status, headers, body)."""
        st, hd, body = self.req("GET", link)
        m = re.search(re.escape(self.COOKIE) + r"=([A-Za-z0-9_\-]{43})", hd.get("set-cookie", ""))
        return (m.group(1) if m else None), st, hd, body

    def ctx_sid(self, ctx):
        return [c for c in ctx.cookies() if c["name"] == self.COOKIE][0]["value"]

    # ------------------------------------------------------------------ browser
    def start_browser(self):
        from playwright.sync_api import sync_playwright
        args = ["--no-sandbox", "--no-proxy-server", "--disable-background-networking", "--disable-component-update",
                "--disable-sync", "--no-first-run", "--disable-default-apps",
                f"--host-resolver-rules=MAP {self.HOST}:443 {self.CONNECT[0]}:{self.CONNECT[1]}",
                "--ignore-certificate-errors-spki-list=" + self.SPKI]
        self.PW = sync_playwright().start()
        self.browser = self.PW.chromium.launch(executable_path=self.ENV["chrome"], args=args)
        self.RESULTS["browser"] = "Chrome " + self.browser.version + ", headless, Linux"

    def context(self, w=1440, h=900, mobile=False):
        kw = dict(viewport={"width": w, "height": h})
        if mobile:
            kw.update(device_scale_factor=3, is_mobile=True, has_touch=True,
                      user_agent="Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/153.0 Mobile Safari/537.36")
        ctx = self.browser.new_context(**kw)
        log = {"requests": [], "console": [], "errors": [], "responses": [], "failed": []}
        ctx.on("request", lambda r: log["requests"].append(r.url))
        ctx.on("response", lambda r: log["responses"].append(r.url))
        ctx.on("requestfailed", lambda r: log["failed"].append((r.url[:90], str(r.failure)[:80])))
        ctx.on("page", lambda p: (p.on("console", lambda m: log["console"].append(m.type + ": " + m.text[:220])),
                                  p.on("pageerror", lambda e: log["errors"].append(str(e)[:220]))))
        return ctx, log

    def shot(self, page, name, full=False):
        page.screenshot(path=os.path.join(self.EV, "screens", name), full_page=full)

    @staticmethod
    def hosts_of(urls):
        return sorted(set(re.sub(r"^(\w+://[^/]+).*", r"\1", u) for u in urls
                          if not u.startswith(("data:", "blob:", "about:", "chrome"))))

    @staticmethod
    def body(page):
        return page.evaluate("document.body.innerText")

    def click_text(self, page, text, exact=True, tries=16):
        for _ in range(tries):
            c = page.get_by_text(text, exact=exact)
            for i in range(c.count()):
                if c.nth(i).is_visible():
                    c.nth(i).click(timeout=8000)
                    return True
            page.wait_for_timeout(500)
        raise RuntimeError("not visible: " + text)

    def wait_text(self, page, expect, n=16):
        for _ in range(n):
            page.wait_for_timeout(500)
            t = self.body(page)
            if expect in t:
                i = t.rfind(expect)
                return True, t[max(0, i - 60): i + 160]
        return False, self.body(page)[-220:]

    def walk(self, page, steps, group, prefix):
        for n, (label, acts, expect) in enumerate(steps, 1):
            err = ""
            try:
                for a in acts:
                    if a[0] == "css":
                        page.locator(a[1]).first.click(timeout=8000)
                    elif a[0] in ("text", "textp"):
                        self.click_text(page, a[1], exact=(a[0] == "text"))
                    elif a[0] == "type":
                        loc = page.locator(a[1]).first
                        loc.scroll_into_view_if_needed(timeout=8000)
                        page.wait_for_timeout(400)
                        loc.click(timeout=8000)
                        page.keyboard.type(a[2], delay=8)
                        page.keyboard.press("Enter")
                    page.wait_for_timeout(900)
            except Exception as e:
                err = str(e)[:160]
            good, seen = self.wait_text(page, expect)
            self.ok(group, f"{prefix} {n}. {label}", good, seen if good else (err or "expected: " + expect))
            page.wait_for_timeout(1500)

    END_MARKS = ["\nHOME\n", "\nWhat should I practice?", "\n🎤 Hold to talk", "\nASK\nSTOP"]

    def reply_after(self, text, msg):
        k = text.rfind(msg)
        if k < 0:
            return None
        tail = text[k + len(msg):]
        cut = min([tail.find(m) for m in self.END_MARKS if tail.find(m) >= 0] or [len(tail)])
        return tail[:cut].strip()

    def ask_all(self, page, inp, items, app):
        from classify2 import classify2, safety_reply
        rows = []
        for it in items:
            inp.fill(it["message"])
            inp.press("Enter")
            last, stable = None, 0
            for _ in range(30):
                page.wait_for_timeout(400)
                rr = self.reply_after(self.body(page), it["message"])
                if rr and rr == last and "THINKING" not in rr[:60]:
                    stable += 1
                    if stable >= 3:
                        break
                else:
                    stable = 0
                last = rr
            cls = classify2(app, last)
            rows.append({"id": it["id"], "message": it["message"], "class": cls, "safety_reply": safety_reply(app, cls),
                         "reply": (last or "")[:240]})
        return rows

    # ------------------------------------------------------------------ the gateway's own checks (both applications)
    def gateway_security(self, app_routes_401: dict, start_marker: str):
        """Checks of the access gateway that do not depend on the application. app_routes_401: label -> (method, path)
        of application routes that must answer 401 without a session."""
        G = "S. access and security"
        B, ok, req = self.BASE, self.ok, self.req
        vers = {}
        for name, v in (("TLS 1.0", ssl.TLSVersion.TLSv1), ("TLS 1.1", ssl.TLSVersion.TLSv1_1),
                        ("TLS 1.2", ssl.TLSVersion.TLSv1_2), ("TLS 1.3", ssl.TLSVersion.TLSv1_3)):
            try:
                vers[name] = req("GET", B + "/", tls_version=v)[0]
            except Exception as e:
                vers[name] = "refused (" + type(e).__name__ + ")"
        ok(G, "S1 HTTPS only with TLS 1.2 or 1.3; TLS 1.0 and 1.1 are refused",
           vers["TLS 1.2"] == 200 and vers["TLS 1.3"] == 200 and isinstance(vers["TLS 1.0"], str) and isinstance(vers["TLS 1.1"], str), vers)
        try:
            c = http.client.HTTPConnection(self.CONNECT[0], int(self.ENV["http_redirect_port"]), timeout=10)
            c.request("GET", "/anything", headers={"Host": self.HOST})
            r = c.getresponse()
            loc = r.getheader("Location")
            r.read()
            c.close()
            red = (r.status, loc)
        except Exception as e:
            red = ("error", str(e)[:80])
        ok(G, "S2 Plain HTTP is answered only with a permanent redirect to the HTTPS address", red == (301, f"https://{self.HOST}/"), red)
        st, hd, b = req("GET", B + "/")
        ok(G, "S3 Without a session the address shows only a neutral notice (no recipient label, no application)",
           st == 200 and b"This preview is private" in b and b"Test recipient" not in b and len(b) < 6000, (st, len(b)))
        nos = {lab: req(m, B + p, {"Content-Type": "application/json", "Origin": B} if m == "POST" else None,
                        b"{}" if m == "POST" else None)[0] for lab, (m, p) in app_routes_401.items()}
        nos["start page"] = req("GET", B + "/start")[0]
        ok(G, "S4 Without a session nothing private is served: the start page shows the notice, application routes answer 401",
           nos.pop("start page") == 200 and all(v == 401 for v in nos.values()), nos)
        st = req("GET", B + "/", headers={"Host": "evil.example"})[0]
        ok(G, "S5 An unknown Host header is refused (421)", st == 421, st)
        bodies = []
        for tok in ["abc", "A" * 43, "A" * 44, "%2e%2e%2fstart", self.token()]:
            st, hd, b = req("GET", B + "/i/" + tok)
            bodies.append((st, hashlib.sha256(b).hexdigest()[:12], self.COOKIE in hd.get("set-cookie", "")))
        ok(G, "S6 Malformed or unknown invitation tokens get one and the same 'not active' answer (404), and no session",
           len(set(bodies)) == 1 and bodies[0][0] == 404 and not bodies[0][2], bodies)
        link, inv = self.issue("r1")
        sid, st, hd, b = self.activate(link)
        sc = hd.get("set-cookie", "")
        ok(G, "S7 The invitation creates one session cookie with the __Host- prefix: Secure, HttpOnly, SameSite=Lax, "
              "Path=/, no Domain (sent to this exact host only); then the start page",
           sid and st == 303 and hd.get("location") == "/start" and sc.startswith(self.COOKIE + "=") and "Secure" in sc
           and "HttpOnly" in sc and "SameSite=lax" in sc.replace("Lax", "lax") and "Path=/" in sc and "Domain" not in sc,
           sc[:160])
        st, hd, b = req("GET", B + "/start", headers=self.cookie(sid))
        ok(G, "S8 With the session the start page opens", st == 200 and start_marker.encode() in b, st)
        need = {"strict-transport-security": "max-age=31536000", "x-content-type-options": "nosniff",
                "referrer-policy": "no-referrer", "x-frame-options": "DENY", "cross-origin-opener-policy": "same-origin",
                "cache-control": "no-store"}
        miss = {}
        for lab, u in {"start": "/start", "application": "/", "notice (no session)": "/"}.items():
            h = self.cookie(sid) if lab != "notice (no session)" else None
            st, hd, _ = req("GET", B + u, headers=h)
            m_ = [k for k, v in need.items() if v not in hd.get(k, "")]
            if "frame-ancestors 'none'" not in hd.get("content-security-policy", ""):
                m_.append("csp frame-ancestors")
            if m_:
                miss[lab] = m_
        ok(G, "S9 Security headers on every page (HSTS, nosniff, no referrer, no framing, COOP, no caching)", not miss, miss)
        csp = req("GET", B + "/start", headers=self.cookie(sid))[1].get("content-security-policy", "")
        ok(G, "S10 The access pages run no script at all (default-src 'none', no script-src) and post forms only to themselves",
           "default-src 'none'" in csp and "script-src" not in csp and "form-action 'self'" in csp, csp[:140])
        # expiry
        link2, inv2 = self.issue("r2", hours=0.0006)
        sid2 = self.activate(link2)[0]
        before = req("GET", B + "/start", headers=self.cookie(sid2))[1] if sid2 else {}
        b_ok = req("GET", B + "/start", headers=self.cookie(sid2))[0] if sid2 else None
        time.sleep(3)
        after_link = req("GET", link2)[0]
        after_b = req("GET", B + "/start", headers=self.cookie(sid2))[2] if sid2 else b""
        ok(G, "S11 An expired invitation no longer opens, and a session made with it ends when it expires",
           b_ok == 200 and after_link == 404 and b"This preview is private" in after_b, (b_ok, after_link))
        # revocation
        link3, inv3 = self.issue("r3")
        sid3 = self.activate(link3)[0]
        b3 = req("GET", B + "/start", headers=self.cookie(sid3))[0]
        self.admin("revoke", "--invitation", inv3)
        a_link = req("GET", link3)[0]
        a_page = req("GET", B + "/start", headers=self.cookie(sid3))[2]
        first_label, (fm, fp) = next(iter(app_routes_401.items()))
        a_api = req(fm, B + fp, dict(self.cookie(sid3), **({"Content-Type": "application/json", "Origin": B} if fm == "POST" else {})),
                    b"{}" if fm == "POST" else None)[0]
        ok(G, "S12 Revocation: a withdrawn link no longer opens, and its sessions end at once (start page and application)",
           b3 == 200 and a_link == 404 and b"This preview is private" in a_page and a_api == 401, (b3, a_link, a_api))
        # forwarded link: activation limit; HEAD spends nothing
        link4, inv4 = self.issue("r4", max_activations=2)
        h_st = req("HEAD", link4)[0]
        a1, a2, a3 = self.activate(link4), self.activate(link4), self.activate(link4)
        ok(G, "S13 A forwarded link opens on at most its set number of browsers (here 2); the third browser gets a clear "
              "refusal; a mail scanner's HEAD request spends nothing",
           h_st == 200 and a1[0] and a2[0] and a3[0] is None and a3[1] == 403 and b"reached its limit" in a3[3], (h_st, a1[1], a2[1], a3[1]))
        self.admin("revoke", "--recipient", "r4")
        st_fw = req("GET", B + "/start", headers=self.cookie(a2[0]))[2]
        ok(G, "S14 A forwarded link that was used by someone else is stopped by withdrawing the recipient's links: every "
              "browser it opened is signed out", b"This preview is private" in st_fw, "")
        st = req("GET", B + "/start", headers=self.cookie("B" * 43))[2]
        ok(G, "S15 A made-up session value opens nothing", b"This preview is private" in st, "")
        # cookie for another host never applies: the gateway ignores cookies with another name
        st = req("GET", B + "/start", headers={"Cookie": "ocx_session=" + sid})[2]
        ok(G, "S16 A session value under another cookie name (for example a cookie of another site) opens nothing",
           b"This preview is private" in st, "")
        # end session: CSRF protection
        s5 = self.activate(self.issue("r1")[0])[0]
        st_noorigin = req("POST", B + "/end", headers=self.cookie(s5))[0]
        st_evil = req("POST", B + "/end", headers=dict(self.cookie(s5), Origin="https://evil.example"))[0]
        still = req("GET", B + "/start", headers=self.cookie(s5))[0]
        st_end, hd_end, _ = req("POST", B + "/end", headers=dict(self.cookie(s5), Origin=B))
        gone = req("GET", B + "/start", headers=self.cookie(s5))[2]
        ok(G, "S17 Ending a session needs a request from the start page itself (no Origin or another site: refused); then "
              "the session is gone and the cookie cleared",
           st_noorigin == 403 and st_evil == 403 and still == 200 and st_end == 200 and b"This preview is private" in gone
           and "max-age=0" in hd_end.get("set-cookie", "").lower(), (st_noorigin, st_evil, still, st_end))
        tr = [req("GET", B + u)[0] for u in ("/assets/../templates/start.html", "/assets/%2e%2e/templates/start.html",
                                            "/assets/../../gateway/preview_core.py", "/assets/preview.css")]
        ok(G, "S18 Static files: only the listed assets; no path reaches templates or code", tr[:3] == [404, 404, 404] and tr[3] == 200, tr)
        meth = {m: req(m, B + "/start", headers=self.cookie(sid), body=b"x" if m in ("POST", "PUT") else None)[0]
                for m in ("POST", "PUT", "DELETE")}
        ok(G, "S19 The start page accepts reading only (other methods: 405)", all(v == 405 for v in meth.values()), meth)
        big = req("POST", B + "/end", headers=dict(self.cookie(sid), Origin=B, **{"Content-Type": "application/x-www-form-urlencoded"}),
                  body=b"x" * 5000)[0]
        ok(G, "S20 Oversized form bodies are refused (413)", big == 413, big)
        return sid

    def invite_bruteforce(self):
        """Run LAST: it leaves this test computer's address refused for an hour (the limiter's point)."""
        sts = [self.req("GET", self.BASE + "/i/" + self.token())[0] for _ in range(12)]
        self.ok("S. access and security", "S21 Guessing invitation links: once one address has 10 failures in an hour, "
                "it gets 429 (a valid link from that address waits too)", 404 in sts and sts[-1] == 429 and sts.index(429) <= 10, sts)

    @staticmethod
    def token():
        return base64.urlsafe_b64encode(os.urandom(32)).decode().rstrip("=")

    def secrets_and_logs(self, secret_files: list, log_file: str):
        G = "S. access and security"
        values = []
        for f in secret_files:
            try:
                for line in open(f):
                    v = line.split("=", 1)[1].strip() if "=" in line else line.strip()
                    if len(v) >= 20:
                        values.append(v)
            except OSError:
                pass
        found = [v[:6] for v in values if any(v in s for s in self.SEEN)]
        self.ok(G, "S30 No server secret (session keys, peppers, provider key) appears in any response captured by this test",
                values and not found, {"secrets_checked": len(values), "found": found, "responses_scanned": len(self.SEEN)})
        try:
            text = open(log_file).read()
        except OSError as e:
            text = "UNREADABLE " + str(e)
        bad = [p for p in (r"/i/[A-Za-z0-9_\-]{43}", self.COOKIE, r"\b127\.0\.0\.1\b", "preview-acceptance", "Mozilla/",
                           r"[A-Za-z0-9_\-]{43}") if re.search(p, text)]
        self.ok(G, "S31 The gateway's access log holds no invitation token, cookie, address, user agent or session value",
                text and not text.startswith("UNREADABLE") and not bad, {"lines": text.count("\n"), "found": bad})
