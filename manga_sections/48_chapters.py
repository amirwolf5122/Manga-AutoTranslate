"""Browserless chapter reader with 5-tier resilient fetch:
1) Direct (curl_cffi Chrome TLS -> httpx HTTP/2 -> requests)
2) gh-proxy.com / GitHub mirrors
3) jsDelivr (for GitHub URLs) / wsrv.nl (for images)
4) Google Translate (.translate.goog)
5) Proxifly free-proxy-list (parallel pool)
"""
import hashlib
import html as _html
import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path as _ChapterPath
from urllib.parse import quote, urljoin, urlsplit as _chapter_split, urlunsplit

_chapter_slots = threading.BoundedSemaphore(3)

_BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

_JUNK_URL_RE = re.compile(
    r"(?i)(?:avatar|logo|banner|icon|spinner|loading|placeholder|"
    r"emoji|sticker|badge|discord|patreon|ko-?fi|paypal|donate|"
    r"ads?/|/ads\.|doubleclick|googlesyndication|gravatar|"
    r"default-pp|announcement|profile|/covers?/|/banners?/|"
    r"wp-includes|themes/.*?\.(?:png|jpg|webp|svg)|"
    r"credit|recruit|note-?reader|promo\b)"
)

_PROXIFLY_FEEDS = (
    "https://cdn.jsdelivr.net/gh/proxifly/free-proxy-list@main/proxies/all/data.json",
    "https://raw.githubusercontent.com/proxifly/free-proxy-list/main/proxies/all/data.json",
    "https://raw.githubusercontent.com/proxifly/free-proxy-list/main/proxies/protocols/socks5/data.json",
    "https://raw.githubusercontent.com/proxifly/free-proxy-list/main/proxies/protocols/https/data.json",
    "https://raw.githubusercontent.com/proxifly/free-proxy-list/main/proxies/protocols/http/data.json",
)
_PROXY_LOCK = threading.RLock()
_PROXY_CACHE = {"until": 0.0, "cands": [], "working": []}


def _chapter_public(url):
    import ipaddress
    import socket

    try:
        if not isinstance(url, str) or len(url) > 4096 or re.search(r"[\s\\\x00-\x1f]", url):
            return False
        p = _chapter_split(url)
        if p.scheme not in ("http", "https") or not p.hostname or p.username is not None:
            return False
        if p.port not in (None, 80, 443) or "%" in p.netloc:
            return False
        host = p.hostname.lower().rstrip(".")
        if host in ("localhost",) or host.endswith((".local", ".internal", ".localhost")):
            return False

        def _ip_ok(ip_obj):
            if ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_multicast or ip_obj.is_unspecified:
                return False
            if ip_obj.version == 4 and ip_obj in ipaddress.IPv4Network("198.18.0.0/15"):
                return True
            if ip_obj.version == 6 and ip_obj in ipaddress.IPv6Network("2001:2::/48"):
                return True
            return ip_obj.is_global

        try:
            return _ip_ok(ipaddress.ip_address(host))
        except ValueError:
            pass
        addresses = socket.getaddrinfo(p.hostname, p.port or 443, type=socket.SOCK_STREAM)
        return bool(addresses) and all(_ip_ok(ipaddress.ip_address(a[4][0])) for a in addresses)
    except (ValueError, OSError, UnicodeError):
        return False


def _chapter_dynamic(url):
    host = (_chapter_split(url).hostname or "").lower()
    return any(
        host == domain or host.endswith("." + domain)
        for domain in (
            "comix.ws",
            "comix.li",
            "comix.st",
            "comix.to",
            "xcomic.me",
            "xcomic.net",
            "comik.to",
            "mangafire.to",
            "weebcentral.com",
            "asuracomic.net",
            "asurascans.com",
            "mangapill.com",
        )
    )


class _SimpleResp:
    def __init__(self, status_code, content, headers=None, url=""):
        self.status_code = int(status_code)
        self.content = content or b""
        self.headers = headers or {}
        self.url = url

    @property
    def text(self):
        return self.content.decode("utf-8", "replace")


class _ChapterHTTP:

    def __init__(self, impersonate=True):
        self.kind = "requests"
        self.sess = None
        if impersonate:
            try:
                from curl_cffi import requests as c_req
                self.sess = c_req.Session(impersonate="chrome")
                self.kind = "curl_cffi"
                return
            except Exception:
                pass
        try:
            import httpx
            try:
                self.sess = httpx.Client(http2=True, follow_redirects=True, timeout=25.0)
            except Exception:
                self.sess = httpx.Client(follow_redirects=True, timeout=25.0)
            self.kind = "httpx"
            return
        except Exception:
            pass
        import requests
        self.sess = requests.Session()
        self.kind = "requests"

    def get(self, url, headers=None, params=None, timeout=20.0, proxy=None):
        hdrs = {"User-Agent": _BROWSER_UA, "Accept-Language": "en-US,en;q=0.9"}
        if headers:
            hdrs.update(headers)
        if proxy:
            return self._get_via_proxy(url, hdrs, params, timeout, proxy)
        if self.kind == "httpx":
            return self.sess.get(url, headers=hdrs, params=params, timeout=timeout)
        return self.sess.get(url, headers=hdrs, params=params, timeout=timeout, allow_redirects=True)

    @staticmethod
    def _get_via_proxy(url, hdrs, params, timeout, proxy):
        try:
            from curl_cffi import requests as c_req
            with c_req.Session(impersonate="chrome") as ps:
                return ps.get(
                    url,
                    headers=hdrs,
                    params=params,
                    proxies={"http": proxy, "https": proxy},
                    verify=False,
                    timeout=timeout,
                    allow_redirects=True,
                )
        except Exception:
            if str(proxy).lower().startswith("socks"):
                return None
            import requests
            return requests.get(
                url,
                headers=hdrs,
                params=params,
                proxies={"http": proxy, "https": proxy},
                timeout=timeout,
                allow_redirects=True,
            )

    def close(self):
        try:
            self.sess.close()
        except Exception:
            pass


def _is_cf_challenge(status_code, text):
    if status_code in (403, 429, 503):
        low = (text or "")[:6000].lower()
        if any(
            k in low
            for k in (
                "just a moment",
                "cf-browser-verification",
                "challenge-platform",
                "cf_chl_opt",
                "attention required! | cloudflare",
                "turnstile",
                "window.__cf$cv$params",
            )
        ):
            return True
    return False


def _is_github_url(url):
    host = (_chapter_split(url).hostname or "").lower()
    return host in ("github.com", "www.github.com", "raw.githubusercontent.com", "api.github.com", "gist.githubusercontent.com")


def _to_gh_proxy(url):
    return "https://gh-proxy.com/" + url


def _to_jsdelivr(url):
    p = _chapter_split(url)
    host = (p.hostname or "").lower()
    if host == "raw.githubusercontent.com":
        parts = [x for x in p.path.split("/") if x]
        if len(parts) >= 4:
            owner, repo, branch = parts[0], parts[1], parts[2]
            rest = "/".join(parts[3:])
            return [
                f"https://cdn.jsdelivr.net/gh/{owner}/{repo}@{branch}/{rest}",
                f"https://gcore.jsdelivr.net/gh/{owner}/{repo}@{branch}/{rest}",
            ]
    elif host in ("github.com", "www.github.com"):
        m = re.match(r"^/([^/]+)/([^/]+)/(?:raw|blob)/([^/]+)/(.+)$", p.path)
        if m:
            owner, repo, branch, rest = m.groups()
            return [
                f"https://cdn.jsdelivr.net/gh/{owner}/{repo}@{branch}/{rest}",
                f"https://gcore.jsdelivr.net/gh/{owner}/{repo}@{branch}/{rest}",
            ]
    return []


def _to_translate_goog(url):
    p = _chapter_split(url)
    host = p.hostname or ""
    if not host or host.endswith(".translate.goog"):
        return ""
    trans_host = host.replace("-", "--").replace(".", "-") + ".translate.goog"
    netloc = f"{trans_host}:{p.port}" if p.port else trans_host
    extra = "_x_tr_sl=en&_x_tr_tl=fa&_x_tr_hl=fa&_x_tr_pto=wapp"
    nq = f"{p.query}&{extra}" if p.query else extra
    return urlunsplit(("https", netloc, p.path or "/", nq, ""))


def _restore_goog_url(url):
    p = _chapter_split(url)
    host = (p.hostname or "").lower()
    if not host.endswith(".translate.goog"):
        return url
    orig = host[: -len(".translate.goog")].replace("--", "\x00").replace("-", ".").replace("\x00", "-")
    qs = "&".join(part for part in p.query.split("&") if part and not part.startswith("_x_tr_"))
    return urlunsplit(("https", orig, p.path, qs, ""))


def _looks_valid_response(resp, expect):
    if not resp or resp.status_code != 200 or not resp.content:
        return False
    ct = (resp.headers.get("Content-Type") or "").lower() if hasattr(resp, "headers") else ""
    head = resp.content[:128]
    if expect == "image":
        if "text/html" in ct or head.lstrip().startswith((b"<", b"{")):
            return False
        return (
            head[:3] == b"\xff\xd8\xff"
            or head[:8] == b"\x89PNG\r\n\x1a\n"
            or (head[:4] == b"RIFF" and head[8:12] == b"WEBP")
            or (len(head) >= 12 and head[4:8] == b"ftyp" and head[8:10] == b"av")
            or ct.startswith("image/")
        )
    if expect == "json":
        if "text/html" in ct or head.lstrip().startswith(b"<"):
            return False
        try:
            json.loads(resp.content.decode("utf-8"))
            return True
        except Exception:
            return False
    if _is_cf_challenge(resp.status_code, resp.content[:6000].decode("utf-8", "ignore")):
        return False
    if b"__CF$cv$params" in resp.content[:8000] or b"maintainance.jpg" in resp.content[:8000] or b"https://www.google.com/search?q=manga" in resp.content[:500]:
        return False
    return True


def _fetch_proxifly_candidates():
    with _PROXY_LOCK:
        now = time.monotonic()
        if now < _PROXY_CACHE["until"] and _PROXY_CACHE["cands"]:
            return list(_PROXY_CACHE["working"]) + list(_PROXY_CACHE["cands"])

        scored = []
        seen_sub = {}
        sess = _ChapterHTTP(impersonate=True)
        try:
            for feed in _PROXIFLY_FEEDS:
                urls = [feed, _to_gh_proxy(feed)] + _to_jsdelivr(feed)
                got_entries = None
                for u in urls:
                    try:
                        r = sess.get(u, timeout=8.0)
                        if r.status_code != 200:
                            continue
                        entries = json.loads(r.text)
                        if isinstance(entries, list) and entries:
                            got_entries = entries
                            break
                    except Exception:
                        continue
                if not got_entries:
                    continue
                for e in got_entries:
                    ip = str(e.get("ip") or "").strip()
                    port = e.get("port")
                    proto = str(e.get("protocol") or "").lower()
                    if not ip or not isinstance(port, int) or proto not in ("http", "https", "socks5"):
                        continue
                    sub = ".".join(ip.split(".")[:2])
                    if seen_sub.get(sub, 0) >= 2:
                        continue
                    seen_sub[sub] = seen_sub.get(sub, 0) + 1
                    score = float(e.get("score") or 0)
                    if proto == "socks5":
                        scored.append((score + 1.0, f"socks5h://{ip}:{port}"))
                    else:
                        scored.append((score, f"http://{ip}:{port}"))
                if len(scored) >= 250:
                    break
        finally:
            sess.close()

        scored.sort(key=lambda x: -x[0])
        uniq = list(dict.fromkeys(px for _, px in scored))
        _PROXY_CACHE["cands"] = uniq
        _PROXY_CACHE["until"] = now + (900.0 if uniq else 60.0)
        return list(_PROXY_CACHE["working"]) + uniq


_ROUTE_MEM = {}
_ROUTE_LOCK = threading.Lock()


def _route_get(host):
    with _ROUTE_LOCK:
        ent = _ROUTE_MEM.get(host)
        if ent and time.monotonic() < ent[1]:
            return ent[0]
    return ""


def _route_set(host, tier):
    if host:
        with _ROUTE_LOCK:
            _ROUTE_MEM[host] = (tier, time.monotonic() + 1800.0)


def _resilient_get(url, headers=None, params=None, timeout=16.0, impersonate=True, expect="any", stopped=None):
    if params:
        from urllib.parse import urlencode
        sep = "&" if "?" in url else "?"
        url = url + sep + urlencode(params, doseq=True)

    url = _restore_goog_url(url)
    _host = (_chapter_split(url).hostname or "").lower()
    _route = _route_get(_host)
    hdrs = dict(headers or {})
    clean_hdrs = {k: v for k, v in hdrs.items() if k.lower() not in ("x-requested-with", "x-rt", "referer")}
    sess = _ChapterHTTP(impersonate=impersonate)
    try:
        t1_status = 0
        t1_cf = False
        try:
            if _route in ("goog", "proxy") and expect in ("html", "any"):
                raise RuntimeError("skip-direct")
            r = sess.get(url, headers=hdrs, timeout=timeout)
            t1_status = getattr(r, "status_code", 0) or 0
            t1_cf = _is_cf_challenge(t1_status, r.content[:6000].decode("utf-8", "ignore")) if r else False
            if _looks_valid_response(r, expect):
                _route_set(_host, "direct")
                return r
        except Exception:
            pass

        if impersonate and expect == "json":
            s2 = _ChapterHTTP(impersonate=False)
            try:
                r = s2.get(url, headers=hdrs, timeout=min(timeout, 10.0))
                if _looks_valid_response(r, expect):
                    return r
            except Exception:
                pass
            finally:
                s2.close()

        if stopped and stopped():
            raise InterruptedError("دریافت متوقف شد.")

        if expect == "json" and t1_status in (404, 410) and not t1_cf:
            return None

        if _is_github_url(url):
            try:
                r = sess.get(_to_gh_proxy(url), headers=clean_hdrs, timeout=min(timeout, 12.0))
                if _looks_valid_response(r, expect):
                    return r
            except Exception:
                pass

        tier3_urls = _to_jsdelivr(url)
        if expect == "image":
            tier3_urls.append("https://wsrv.nl/?url=" + quote(url, safe=""))
        for u3 in tier3_urls:
            try:
                r = sess.get(u3, headers=clean_hdrs, timeout=min(timeout, 12.0))
                if _looks_valid_response(r, expect):
                    return r
            except Exception:
                continue

        if stopped and stopped():
            raise InterruptedError("دریافت متوقف شد.")

        if expect in ("html", "any"):
            g_url = _to_translate_goog(url)
            if g_url:
                try:
                    r = sess.get(g_url, headers=clean_hdrs, timeout=min(timeout, 10.0))
                    if _looks_valid_response(r, expect):
                        _route_set(_host, "goog")
                        return r
                except Exception:
                    pass

        cands = _fetch_proxifly_candidates()
        if cands:
            working_snapshot = list(_PROXY_CACHE["working"])
            for px in working_snapshot[:3]:
                try:
                    r = sess.get(url, headers=hdrs, timeout=6.5, proxy=px)
                    if _looks_valid_response(r, expect):
                        _route_set(_host, "proxy")
                        return r
                except Exception:
                    with _PROXY_LOCK:
                        if px in _PROXY_CACHE["working"]:
                            _PROXY_CACHE["working"].remove(px)

            probe_list = [p for p in cands if p not in working_snapshot][:18]
            if probe_list:
                def _try_px(px):
                    if stopped and stopped():
                        return None
                    try:
                        r = _ChapterHTTP._get_via_proxy(
                            url,
                            {"User-Agent": _BROWSER_UA, "Accept-Language": "en-US,en;q=0.9", **hdrs},
                            None,
                            5.0,
                            px,
                        )
                        if _looks_valid_response(r, expect):
                            return px, r
                    except Exception:
                        pass
                    return None

                with ThreadPoolExecutor(max_workers=10) as pool:
                    for res in pool.map(_try_px, probe_list):
                        if res is not None:
                            px_ok, resp_ok = res
                            with _PROXY_LOCK:
                                if px_ok not in _PROXY_CACHE["working"]:
                                    _PROXY_CACHE["working"].insert(0, px_ok)
                                    _PROXY_CACHE["working"] = _PROXY_CACHE["working"][:8]
                            _route_set(_host, "proxy")
                            return resp_ok
    finally:
        sess.close()

    return None


def _clean_urls(urls, base_url):
    out = []
    seen = set()
    for raw in urls:
        if not raw or not isinstance(raw, str):
            continue
        u = _restore_goog_url(raw.strip().replace("\\/", "/"))
        if u.startswith("data:") or u.startswith("blob:") or u.startswith("javascript:"):
            continue
        if u.startswith("//"):
            u = "https:" + u
        elif not u.startswith(("http://", "https://")):
            u = urljoin(base_url, u)
        if not _chapter_public(u):
            continue
        if _JUNK_URL_RE.search(u):
            continue
        key = u.split("#")[0]
        if key in seen:
            continue
        seen.add(key)
        out.append(u)
    return out


_MF_T1 = None
_MF_STAGES = None


def _mf_vrf_sign(path_and_query: str) -> str:
    global _MF_STAGES
    import base64 as _b64
    if _MF_STAGES is None:
        _MF_STAGES = (
            (
                _b64.b64decode("yINlmUNho8VYJT+ibTIP+9ESiULpVEtMOoD6U6lRE0R/xwXo/Xp9NrUgC4cw/Lmo33vUyjUE40kUoEWIr/fxfNNcq2s79ShQ5NhNrFnJ4hXPwOu/SuXzIbuTQKGFvfm08E9jvCfqAtoDqvQq3dVWPQFmJjgvkISBeXY3BgANR+yVnjGbcxZ47d6kLNfZPIayTq3/YGySb1KuVZodWp/WGNAO5pfMcpaK53Hhs0allBszaMaxuouOwdxbwgxIw6YunSsXjI05Yi0j9j4eHKfSXR8Ifo/Od+8iamRfCXTyvm7NGRGYdcQ0ywcK/u6RXhrbcCm4t2eCtrDgQVecJGkQ+A=="),
                _b64.b64decode("0Ec58JOY3uBzJK9m3zqIOpdlF7UFiax9DmA="),
                0x5A,
            ),
            (
                _b64.b64decode("IUFltCxD3Oc2cwCgkJffthaOg9cgPUb0LgW6H/VtfcF0kc5F25t+aWj6JH9VOhOaY0rAFdUxlDnl5BLNvwEJvQtP5qcw7vdb/K+chnbwnspSHT8mz5lqwz41TezG0hkO06FTjJZhsyNuFLDpD2ZZxQj/QIRcF90zpmQ7Byu483WsQqUE0C342HL+JXngRB6fRzxRyVTaKu83h7UYTJ0QMt6ixFh6S3F8gqkKwrGTL3jHNBsD45UnifK8+RGtishQV2K3rujLKEkiZxpr2dYcudFW4oFsDKhad3CLBvuyTqsCo4B7mL5IKQ1vXo/MOOvq1I1d8ar9X6Ttu5KF4fZgiA=="),
                _b64.b64decode("AAdjb1iPY8CiDmq9H34tKTBF8a3oDQ=="),
                0x35,
            ),
            (
                _b64.b64decode("NQHlu1/wVO5EmkwQymF810qqY2xG1k2obcas4Z9mCsPEIFl9pRIjFxbJ7ybMHbBckT5Ton85E0FOeHezbh/mjlEYpmpnlXOS8dgrqeq2KfxImTh1YK9y0PeMNhzA1OQzSY9brYOJq/l2QnE/hwOeZIhPixVSKIUlDb5vLcH6RWKxkIEMuP0bDwIqQ71AJJaEaMJL7A6YtyIwoRT+L5v4aZzodN/0+3nOGsfblFjgxSfPzVDjNFeNl5P26+kEC/8AHgdrpAbt3hHz3HrRN1Y6e+JHgF7ncFWnoF0y3THL1S71WgWGCa6KtSzTCCG58n68nTyj2T3Sshk7utqCtMi/ZQ=="),
                _b64.b64decode("DELOJgPsVaCcblDtTGMdHzM="),
                0xBA,
            ),
        )
    data = path_and_query.encode("utf-8")
    for table, key, iv in _MF_STAGES:
        out = bytearray(len(data))
        prev = iv
        kl = len(key)
        for i, b in enumerate(data):
            prev = table[(b ^ key[i % kl] ^ prev) & 0xFF]
            out[i] = prev
        data = bytes(out)
    return _b64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _mf_signed_url(path: str, params=None) -> str:
    from urllib.parse import urlencode
    params = list(params or [])
    sorted_p = sorted(params, key=lambda x: x[0])
    idx_map = {}
    parts = []
    for k, v in sorted_p:
        if k.endswith("[]"):
            n = idx_map.get(k, 0)
            idx_map[k] = n + 1
            nk = f"{k[:-2]}[{n}]"
        else:
            nk = k
        parts.append(f"{nk}={v}")
    sign_str = path.removeprefix("/api") + ("?" + "&".join(parts) if parts else "")
    vrf = _mf_vrf_sign(sign_str)
    q = urlencode(sorted_p + [("vrf", vrf)])
    return f"https://mangafire.to{path}?{q}"


_MF_SIGN_KEY = bytes.fromhex("094a0f89c9824dc1c39867de5ad376c0173f4f48554d3bed808732de70132e96")
_MF_DATA_KEY = bytes.fromhex("b60ceae8b003f9d2e44e28cd96bc90b041c675b05a2062bbad46032ee2783ec7")


def _mf_b36(n):
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    out = ""
    while n:
        n, r = divmod(n, 36)
        out = digits[r] + out
    return out or "0"


def _mf_v2_url(path, params=None):
    """MangaFire API v2: vrf = utl.{base36(epoch//600)}.{b64url(HMAC-SHA256)[:16]}"""
    import base64 as _b64
    import hashlib as _hl
    import hmac as _hm
    import time as _t
    from urllib.parse import urlencode

    params = list(params or [])
    query = urlencode(params)
    target = path + (("?" + query) if query else "")
    period = _mf_b36(int(_t.time()) // 600)
    mac = _hm.new(_MF_SIGN_KEY, f"{period}\n{target}".encode(), _hl.sha256).digest()
    vrf = "utl." + period + "." + _b64.urlsafe_b64encode(mac).decode()[:16]
    sep = "&" if query else "?"
    return f"https://mangafire.to{path}?{query}{sep}vrf={vrf}" if query else f"https://mangafire.to{path}?vrf={vrf}"


def _mf_decrypt(raw):
    """x-enc:1 body = 12B IV + AES-256-GCM(raw-deflate JSON)."""
    import zlib

    iv, body = raw[:12], raw[12:]
    plain = None
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        plain = AESGCM(_MF_DATA_KEY).decrypt(iv, body, None)
    except Exception:
        for mod in ("Cryptodome.Cipher.AES", "Crypto.Cipher.AES"):
            try:
                import importlib

                AES = importlib.import_module(mod)
                cipher = AES.new(_MF_DATA_KEY, AES.MODE_GCM, nonce=iv)
                plain = cipher.decrypt_and_verify(body[:-16], body[-16:])
                break
            except Exception:
                continue
    if plain is None:
        raise ValueError("رمزگشایی پاسخ MangaFire ممکن نشد.")
    return zlib.decompress(plain, -15)


def _mf_api(path, params=None, referer="https://mangafire.to/", stopped=None):
    """GET MangaFire v2 with normal -> google-translate -> proxy fallback chain."""
    url = _mf_v2_url(path, params)
    r = _resilient_get(
        url,
        headers={"Accept": "application/json", "X-Requested-With": "XMLHttpRequest", "Referer": referer},
        timeout=16.0,
        impersonate=True,
        expect="any",
        stopped=stopped,
    )
    if not r:
        return None
    raw = r.content or b""
    enc = ""
    try:
        enc = str(r.headers.get("x-enc") or "")
    except Exception:
        pass
    if enc == "1":
        raw = _mf_decrypt(raw)
    return json.loads(raw.decode("utf-8"))


_COMIX_DEFAULT_HOSTS = ("https://comix.ws", "https://comix.li", "https://comix.st", "https://comix.to")
_COMIX_HUB_CACHE = {"until": 0.0, "hosts": list(_COMIX_DEFAULT_HOSTS), "best": ""}
_COMIX_KEY_LOCK = threading.RLock()
_COMIX_KEY_STATE = {
    "kid": "yzp",
    "mat_b64": "Y3CXnfyFOKea7BndfcDJHf84TBZODcU8h1prqLeGc5etzkZr/9WAwqN59i2Qz4hzcExo9YlYygJDCBKDMR+RGyLwi8giWkSnW3DhimejxniLx4D4mPEhfUhYOBPK35AGXrGSZ7LMfs0xYMgO1pvINDXN5+mG6E7k+8hBn6JeqyWAIHIMSkf03fILAmfjSYzsUy9XymJ+FBidyf1yhKxx0onw0QXH2nFnZG4MI852ZSEHTFsGStot4CjTfQLb1+KUC/jh+ls+LrfjTAp+upRPnxzxU33phb/BAUjzG5mH6d21zo5Dxn5a+A5LtOeb0YsiLD3MUwE+pRFJrQdHi7EG3df1A/S9GSfJLZbWM0jCK385oJaAv6CFqHvtx5Hm4x6hQghXVyiJ+/OznaD01+HzGGgkxi+QNL97KpId2AHrZksEHb5QZj/NedJjro0jJDN4XTuZCs04SoFCl/yli3M9kJxb/QOVtKZuL9mRvX8vd4cWnmPAReQAKTmG4MuGKg/v0vsHeEJxp9ira0o7p3DmgV23qB2gjEwQCC2V7NkCdhE7Qce9RBM1MsAg7c/NPGfiiBOW73FuXmoXTxXxUYzW4uTL/3o9yfov/D2ZCTMmAoGWq2PthrNdsjPIFB1paJ1qS9frEB10SWxjZUf14776dZo8Vdach/BpVrJgLOyOPf50tWwlcjKuWrm4XNBK7wfd8gh8PW3rfhAVPYaqBsEW8sMsOEDY2SrVuvl86DYYFPkqz+KubY8TfyJ6t9LZ/FWdLXU0i1Mr0q7xzjnz6f9H83h6eRv5ovEsFLcRlqsw1iSfzl0jOAVLZpUAunN8fPmOzJoecgaV99YU9Vq31WP07rsykR/vm+kr0t6eEd+9qSPQBOQNw4xs9yX/N8HHN5MnWAjhxInpScwX2iKrjmoZ+ymPrOqv7qS8l4HoPi2hFpGcUowEXSpOve/r1nJ/LCqtYjA3saJVL62dHh5YwRQAhcapj1k6wl//hKqBZjU+4OmRMqwmYpy+o5v09OnDyy0h5Jjx4EHgx7EG3eEmJ4QCsmvq4k46/tdq3WcSA0MJYgX3vIsieBNZXbl7jLHLud01rr87G3g29jOb3oJP00bSdYMx0ZfLji5qtokuljQi4yst7vYSS8ei6OaCwKNku6k0XxYTaWLQaM2N7zej5w2ScmSzAzpeNnZWlE5o5fcUV/GrpSNbmfS/at6a7a6xuI4ZCFiiV8NuxWSody2/UhLJHRnAsCjdq9XByRF/6IkY74KuEYiM3DXEMhbiNTmEwQF9bnljl03SwY5gxOdZB3kcnBGbQ6hjqDp2Nb7TlTDP04dji6JIA7GzQvoexZg0nGwZ9FJ4Hbu4g5snUMYQmWWxTWq5shu1a4C4wH0TT5vNuJH7XgdBOjeyZNyqwWpVhqb6mharCBwSSz7VsCiHqAhepevvcLmOp4k7XFATEoY1KXo=",
    "parsed": None,
}
_SHA256_K = (
    0x428A2F98, 0x71374491, 0xB5C0FBCF, 0xE9B5DBA5, 0x3956C25B, 0x59F111F1, 0x923F82A4, 0xAB1C5ED5,
    0xD807AA98, 0x12835B01, 0x243185BE, 0x550C7DC3, 0x72BE5D74, 0x80DEB1FE, 0x9BDC06A7, 0xC19BF174,
    0xE49B69C1, 0xEFBE4786, 0x0FC19DC6, 0x240CA1CC, 0x2DE92C6F, 0x4A7484AA, 0x5CB0A9DC, 0x76F988DA,
    0x983E5152, 0xA831C66D, 0xB00327C8, 0xBF597FC7, 0xC6E00BF3, 0xD5A79147, 0x06CA6351, 0x14292967,
    0x27B70A85, 0x2E1B2138, 0x4D2C6DFC, 0x53380D13, 0x650A7354, 0x766A0ABB, 0x81C2C92E, 0x92722C85,
    0xA2BFE8A1, 0xA81A664B, 0xC24B8B70, 0xC76C51A3, 0xD192E819, 0xD6990624, 0xF40E3585, 0x106AA070,
    0x19A4C116, 0x1E376C08, 0x2748774C, 0x34B0BCB5, 0x391C0CB3, 0x4ED8AA4A, 0x5B9CCA4F, 0x682E6FF3,
    0x748F82EE, 0x78A5636F, 0x84C87814, 0x8CC70208, 0x90BEFFFA, 0xA4506CEB, 0xBEF9A3F7, 0xC67178F2,
)


_COMIX_SECURE_CACHE = {"until": 0.0, "data": None}
_COMIX_KEY_REFUSALS = ("key_retired", "invalid_token")
_COMIX_KEY_META = {"tried": 0.0, "loaded": False}


def _comix_key_file():
    import tempfile
    base = os.getenv("MANGA_FILES_DIR") or tempfile.gettempdir()
    return _ChapterPath(base) / "comix_key_v1.json"


def _comix_set_key(kid, mat_b64, save=True):
    import base64 as _b64
    try:
        mat = _b64.b64decode(mat_b64)
    except Exception:
        return False
    if not kid or len(mat) != 1088:
        return False
    with _COMIX_KEY_LOCK:
        changed = kid != _COMIX_KEY_STATE["kid"] or mat_b64 != _COMIX_KEY_STATE["mat_b64"]
        _COMIX_KEY_STATE.update({"kid": kid, "mat_b64": mat_b64, "parsed": None})
    if save and changed:
        try:
            _comix_key_file().write_text(json.dumps({"kid": kid, "material": mat_b64, "ts": time.time()}), encoding="utf-8")
        except Exception:
            pass
    return changed


def _comix_load_saved_key():
    if _COMIX_KEY_META["loaded"]:
        return
    _COMIX_KEY_META["loaded"] = True
    try:
        d = json.loads(_comix_key_file().read_text(encoding="utf-8"))
        _comix_set_key(d.get("kid"), d.get("material"), save=False)
    except Exception:
        pass


def _comix_secure_source(force=False):
    """متنِ secure-*.js سایت (که کلیدِ امضا را میسازد) را با همهٔ راه‌های ورودِ برنامه (عادی/گوگل/پروکسی) می‌گیرد.
    خودِ برنامه (مرورگرِ UI یا Node) اجرایش میکند و کلید را برمیگرداند — بدونِ ورک‌فلو یا کارِ دستی."""
    now = time.time()
    if not force and _COMIX_SECURE_CACHE["data"] and now < _COMIX_SECURE_CACHE["until"]:
        return _COMIX_SECURE_CACHE["data"]
    for host in _comix_hosts():
        try:
            r = _resilient_get(host + "/", timeout=12.0, impersonate=True, expect="html")
            m = r and re.search(r'["\']([^"\']*/dist/main-[^"\']+\.js)["\']', r.text)
            if not m:
                continue
            main_url = m[1] if m[1].startswith("http") else host + "/" + m[1].lstrip("/")
            rm = _resilient_get(main_url, timeout=14.0, impersonate=True, expect="any")
            ms = rm and re.search(r"\./(secure-[\w-]+\.js)", rm.text)
            if not ms:
                continue
            sec_url = main_url.rsplit("/", 1)[0] + "/" + ms[1]
            rs = _resilient_get(sec_url, timeout=14.0, impersonate=True, expect="any")
            if not rs or rs.status_code != 200 or len(rs.text) < 2000 or "vmc" not in rs.text[:400]:
                continue
            data = {"src": rs.text, "host": host, "secure": ms[1], "kid": _COMIX_KEY_STATE["kid"]}
            _COMIX_SECURE_CACHE.update(until=now + 6 * 3600, data=data)
            return data
        except Exception:
            continue
    return {"src": "", "kid": _COMIX_KEY_STATE["kid"]}


_COMIX_NODE_SHIM = (
    "process.on('uncaughtException',()=>{});process.on('unhandledRejection',()=>{});"
    "globalThis.window=globalThis;globalThis.self=globalThis;globalThis.top=globalThis;globalThis.parent=globalThis;"
    "globalThis.location=new URL(%s);"
    "Object.defineProperty(globalThis,'navigator',{value:{appCodeName:'Mozilla',appName:'Netscape',product:'Gecko',"
    "userAgent:'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',"
    "language:'en-US',languages:['en-US','en'],platform:'Win32',hardwareConcurrency:8,webdriver:false,cookieEnabled:true,vendor:'Google Inc.'},configurable:true});"
    "globalThis.screen={width:1920,height:1080,availWidth:1920,availHeight:1040,colorDepth:24,pixelDepth:24};"
    "globalThis.innerWidth=1920;globalThis.innerHeight=969;globalThis.devicePixelRatio=1;"
    "globalThis.document={cookie:'',referrer:'',readyState:'complete',documentElement:{},body:{},createElement:()=>({getContext:()=>null,style:{}}),"
    "querySelector:()=>null,querySelectorAll:()=>[],addEventListener(){},getElementsByTagName:()=>[]};"
    "globalThis.addEventListener=()=>{};globalThis.localStorage={getItem:()=>null,setItem(){},removeItem(){}};"
    "try{await import('./s.mjs')}catch(e){}"
    "for(let i=0;i<20;i++){for(const n of Object.getOwnPropertyNames(globalThis)){let h;try{h=globalThis[n]}catch(e){continue}"
    "if(!h||typeof h!=='object')continue;const p=Object.getPrototypeOf(h);if(p!==null&&p!==Object.prototype)continue;"
    "for(const k of Object.getOwnPropertyNames(h)){let v;try{v=h[k]}catch(e){continue}"
    "if(!v||typeof v!=='object'||typeof v.kid!=='string'||typeof v.material!=='function')continue;"
    "let m;try{m=v.material()}catch(e){continue}if(m&&m.length===1088){console.log(JSON.stringify({kid:v.kid,material:Buffer.from(m).toString('base64')}));process.exit(0)}}}"
    "await new Promise(r=>setTimeout(r,150))}process.exit(3)"
)


def _comix_extract_key_node():
    """اگر Node روی سیستم باشد، همان secure-*.js را مستقیم اجرا میکند."""
    import shutil
    import subprocess
    import tempfile
    node = shutil.which("node")
    if not node:
        return None
    sec = _comix_secure_source()
    if not sec.get("src"):
        return None
    try:
        with tempfile.TemporaryDirectory() as td:
            open(os.path.join(td, "s.mjs"), "w", encoding="utf-8").write(sec["src"])
            open(os.path.join(td, "r.mjs"), "w", encoding="utf-8").write(_COMIX_NODE_SHIM % json.dumps(sec.get("host", "https://comix.li") + "/"))
            out = subprocess.run([node, "r.mjs"], cwd=td, capture_output=True, text=True, timeout=30)
            if out.returncode == 0 and out.stdout.strip():
                return json.loads(out.stdout.strip().splitlines()[-1])
    except Exception:
        pass
    return None


def _comix_refresh_key(force=False):
    """کلیدِ تازه با Node (اگر باشد). در غیرِ این صورت خودِ صفحهٔ برنامه (مرورگر/WebView) کلید را میسازد و با
    op=comix_key_set میفرستد — همان کاری که افزونهٔ Tachiyomi با WebView میکند."""
    now = time.time()
    if not force and now - _COMIX_KEY_META["tried"] < 300:
        return False
    _COMIX_KEY_META["tried"] = now
    _COMIX_KEY_META["stale"] = True
    d = _comix_extract_key_node()
    if d and _comix_set_key(d.get("kid"), d.get("material")):
        _COMIX_KEY_META["stale"] = False
        return True
    return False


def _comix_key_parts():
    import base64 as _b64
    import struct as _struct

    _comix_load_saved_key()
    with _COMIX_KEY_LOCK:
        if _COMIX_KEY_STATE["parsed"] is None:
            mat = _b64.b64decode(_COMIX_KEY_STATE["mat_b64"])
            inner = list(_struct.unpack(">8I", mat[0:32]))
            outer = list(_struct.unpack(">8I", mat[32:64]))
            mask = mat[64 : 64 + 1024]
            _COMIX_KEY_STATE["parsed"] = (_COMIX_KEY_STATE["kid"], inner, outer, mask)
        return _COMIX_KEY_STATE["parsed"]


def _comix_compress(iv, msg):
    import struct as _struct

    def _rr(x, n):
        return ((x >> n) | (x << (32 - n))) & 0xFFFFFFFF

    blocks = (len(msg) + 8) // 64 + 1
    padded = bytearray(blocks * 64)
    padded[: len(msg)] = msg
    padded[len(msg)] = 0x80
    padded[-8:] = _struct.pack(">Q", (len(msg) + 64) * 8)
    h = list(iv)
    for blk in range(0, len(padded), 64):
        w = list(_struct.unpack(">16I", padded[blk : blk + 64])) + [0] * 48
        for i in range(16, 64):
            s0 = _rr(w[i - 15], 7) ^ _rr(w[i - 15], 18) ^ (w[i - 15] >> 3)
            s1 = _rr(w[i - 2], 17) ^ _rr(w[i - 2], 19) ^ (w[i - 2] >> 10)
            w[i] = (w[i - 16] + s0 + w[i - 7] + s1) & 0xFFFFFFFF
        a, b, c, d, e, f, g, hh = h
        for i in range(64):
            s1 = _rr(e, 6) ^ _rr(e, 11) ^ _rr(e, 25)
            ch_v = (e & f) ^ ((~e) & g)
            t1 = (hh + s1 + ch_v + _SHA256_K[i] + w[i]) & 0xFFFFFFFF
            s0 = _rr(a, 2) ^ _rr(a, 13) ^ _rr(a, 22)
            maj = (a & b) ^ (a & c) ^ (b & c)
            t2 = (s0 + maj) & 0xFFFFFFFF
            hh, g, f, e, d, c, b, a = g, f, e, (d + t1) & 0xFFFFFFFF, c, b, a, (t1 + t2) & 0xFFFFFFFF
        h = [(h[i] + x) & 0xFFFFFFFF for i, x in enumerate((a, b, c, d, e, f, g, hh))]
    return _struct.pack(">8I", *h)


def _comix_sign(url):
    import base64 as _b64
    from urllib.parse import parse_qsl

    kid, inner, outer, _ = _comix_key_parts()
    p = _chapter_split(url)
    path = p.path[7:] if p.path.startswith("/api/v1") else p.path
    indexes = {}
    params = []
    for name, val in parse_qsl(p.query, keep_blank_values=True):
        if name == "_":
            continue
        base = name.split("[", 1)[0]
        if name.endswith("[]"):
            idx = indexes.get(base, 0)
            indexes[base] = idx + 1
            params.append((base, "", idx, f"{base}[{idx}]={val}"))
        else:
            params.append((base, name[len(base) :], 0, f"{name}={val}"))
    params.sort(key=lambda x: (x[0], x[1], x[2]))
    canon = path if not params else path + "?" + "&".join(x[3] for x in params)
    digest = _comix_compress(outer, _comix_compress(inner, ("z|" + canon).encode("utf-8")))
    return f"{kid}~" + _b64.urlsafe_b64encode(digest[:12]).decode("ascii").rstrip("=")


def _comix_decrypt(raw):
    import zlib

    _, _, _, mask = _comix_key_parts()
    if len(raw) < 2:
        raise ValueError("پاسخ رمزگذاری‌شده Comix ناقص است.")
    start = (raw[0] << 8) | raw[1]
    rot = start % len(mask)
    deflated = bytes(raw[i + 2] ^ mask[(rot + i) % len(mask)] for i in range(len(raw) - 2))
    return zlib.decompress(deflated, -zlib.MAX_WBITS).decode("utf-8")


def _comix_hosts(preferred=""):
    now = time.monotonic()
    if now >= _COMIX_HUB_CACHE["until"]:
        discovered = []
        try:
            r = _resilient_get("https://mycomix.info/", timeout=8.0, impersonate=True, expect="html")
            if r:
                for m in re.finditer(r"https://(comix\.[a-z0-9.-]+)", r.text, re.I):
                    h = "https://" + m[1].lower()
                    if "name" not in h and h not in discovered:
                        discovered.append(h)
        except Exception:
            pass
        merged = list(dict.fromkeys(discovered + list(_COMIX_DEFAULT_HOSTS)))
        _COMIX_HUB_CACHE["hosts"] = merged
        _COMIX_HUB_CACHE["until"] = now + 3600.0
    hosts = list(_COMIX_HUB_CACHE["hosts"])
    best = _COMIX_HUB_CACHE.get("best") or ""
    if best and best in hosts:
        hosts = [best] + [h for h in hosts if h != best]
    if preferred:
        pref = preferred.rstrip("/")
        if pref in hosts and pref != best:
            if not best:
                hosts = [pref] + [h for h in hosts if h != pref]
        elif "comix." in pref and pref not in hosts:
            hosts = [pref] + hosts
    return hosts


def _comix_api_get(path_and_query, preferred_host="", referer=None, stopped=None):
    _key_retry = False
    for host in _comix_hosts(preferred_host):
        if stopped and stopped():
            raise InterruptedError("دریافت متوقف شد.")
        raw_url = f"{host}{path_and_query}"
        sep = "&" if "?" in raw_url else "?"
        signed_url = f"{raw_url}{sep}_={_comix_sign(raw_url)}"
        hdrs = {
            "Accept": "application/json",
            "X-Requested-With": "XMLHttpRequest",
            "X-Rt": "0",
            "Referer": referer or (host + "/"),
        }
        r = _resilient_get(signed_url, headers=hdrs, timeout=14.0, impersonate=True, expect="any", stopped=stopped)
        if r is not None and r.status_code != 200 and r.content and not _key_retry:

            try:
                ref = json.loads(r.text)
                code = str(ref.get("code") or ref.get("error") or "")
            except Exception:
                code = ""
            if code in _COMIX_KEY_REFUSALS and _comix_refresh_key(force=True):
                _key_retry = True
                return _comix_api_get(path_and_query, preferred_host=host, referer=referer, stopped=stopped)
        if not r or r.status_code != 200 or not r.content:
            continue
        try:
            if (r.headers.get("x-enc") or "").strip() == "3":
                txt = _comix_decrypt(r.content)
            else:
                txt = r.text
            data = json.loads(txt)
            if isinstance(data, dict) and "result" in data:
                _COMIX_HUB_CACHE["best"] = host
                return data, host
        except Exception:
            continue
    if not _key_retry and _comix_refresh_key():
        return _comix_api_get(path_and_query, preferred_host=preferred_host, referer=referer, stopped=stopped)
    return None, ""


def _extract_comix(url, stopped=None):
    u = _restore_goog_url(url)
    p = _chapter_split(u)
    host = (p.hostname or "").lower()
    if not any(d in host for d in ("comix.ws", "comix.li", "comix.st", "comix.to", "comix.name")):
        return None
    m_cid = re.search(r"/title/[^/]+/(\d+)(?:-chapter-[^/?#]+)?", p.path, re.I)
    if not m_cid:
        m_cid = re.search(r"/(\d+)-chapter-", p.path, re.I)
    if not m_cid:
        return None
    cid = m_cid[1]
    pref_host = f"{p.scheme}://{p.netloc}"
    data, _used = _comix_api_get(f"/api/v1/chapters/{cid}?v=0&w=0", preferred_host=pref_host, referer=u, stopped=stopped)
    if not data:
        return None
    pages_obj = (data.get("result") or {}).get("pages") or {}
    items = pages_obj.get("items") or []
    alt_hosts = pages_obj.get("alt_hosts") or pages_obj.get("altHosts") or []
    urls = []
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        iu = (item.get("url") or "").strip()
        if not iu:
            continue
        alts = []
        try:
            ip_host = (_chapter_split(iu).hostname or "").lower()
            for ah in alt_hosts:
                ah_s = str(ah).strip()
                if ah_s and ah_s.lower() != ip_host and ah_s not in alts:
                    alts.append(ah_s)
        except Exception:
            pass
        if alts:
            iu = iu.split("#", 1)[0] + "#alt=" + ",".join(alts)
        urls.append(iu)
    return (urls, {}) if urls else None


_XCOMIC_BASES = ("https://xcomic.me", "https://comik.to", "https://xcomic.net")


def _extract_xcomic(url, stopped=None):
    u = _restore_goog_url(url)
    p = _chapter_split(u)
    host = (p.hostname or "").lower()
    if not any(d in host for d in ("xcomic.me", "xcomic.net", "comik.to")):
        return None
    bases = [f"{p.scheme}://{p.netloc}"] + [b for b in _XCOMIC_BASES if b != f"{p.scheme}://{p.netloc}"]
    for base in bases:
        target = base + p.path + (f"?{p.query}" if p.query else "")
        r = _resilient_get(target, headers={"Referer": base + "/"}, timeout=16.0, impersonate=True, expect="html", stopped=stopped)
        if not r or len(r.text) < 2000:
            continue
        txt = _html.unescape(r.text)
        candidates = re.findall(
            r"https?://[^\s\"'<>\\]+/_f/[^\s\"'<>\\]+\.(?:webp|jpe?g|png|avif)(?:\?[^\s\"'<>\\]*)?",
            txt,
            re.I,
        )
        if not candidates:
            candidates = re.findall(
                r"https?://[^\s\"'<>\\]+\.(?:webp|jpe?g|png|avif)(?:\?[^\s\"'<>\\]*)?",
                txt,
                re.I,
            )
        cleaned = _clean_urls(candidates, target)
        if cleaned:
            return cleaned, {"Referer": base + "/"}
    return None


def _extract_mangafire(url, stopped=None):
    host = (_chapter_split(url).hostname or "").lower()
    if "mangafire.to" not in host:
        return None
    cid = ""
    m = re.search(r"[?&]cid=([A-Za-z0-9]+)", url) or re.search(r"/chapter/([A-Za-z0-9]+)", url)
    if m:
        cid = m[1]
    if not cid:
        m_rd = re.search(r"/read/([a-zA-Z0-9]+)(?:-[^/]+)?/([^/]+)/chapter-([0-9]+(?:\.[0-9]+)?)", url)
        if m_rd:
            hid, lang, num = m_rd.groups()
            page = 1
            while page <= 15 and not cid:
                data = _mf_api(
                    f"/api/v2/titles/{hid}/chapters",
                    [("language", lang), ("order", "desc"), ("page", str(page)), ("limit", "200"), ("with_total", "1")],
                    stopped=stopped,
                )
                if not data:
                    break
                for it in data.get("data") or []:
                    try:
                        if float(it.get("number")) == float(num):
                            cid = str(it.get("id") or "")
                            break
                    except Exception:
                        continue
                meta = data.get("meta") or {}
                if page >= int(meta.get("last_page") or 1):
                    break
                page += 1
    if not cid:
        return None
    data = _mf_api(f"/api/v2/chapters/{cid}", [("x", "1")], stopped=stopped)
    if not data:
        return None
    pages = ((data.get("data") or {}).get("pages") or {}).get("items") or []
    urls = _clean_urls([pg.get("url") for pg in pages if isinstance(pg, dict)], "https://mangafire.to/")
    return (urls, {"Referer": "https://mangafire.to/"}) if urls else None

def _extract_mangadex(url, stopped=None):
    m = re.fullmatch(
        r"https?://(?:www\.)?mangadex\.org/chapter/([a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12})(?:/\d+)?/?(?:\?[^\s]*)?",
        url,
        re.I,
    )
    if not m:
        return None
    cid = m[1]
    r = _resilient_get(
        f"https://api.mangadex.org/at-home/server/{cid}",
        headers={"User-Agent": "MangaTranslator/1.0", "Accept": "application/json"},
        timeout=16.0,
        impersonate=False,
        expect="json",
        stopped=stopped,
    )
    if not r:
        raise ValueError("سایت MangaDex پاسخ نداد.")
    data = json.loads(r.text)
    origin = (data.get("baseUrl") or "").rstrip("/")
    ch = data.get("chapter") or {}
    hsh = ch.get("hash") or ""
    pages = ch.get("data") or ch.get("dataSaver") or []
    folder = "data" if ch.get("data") else "data-saver"
    if not origin or not hsh or not pages:
        raise ValueError("صفحات این فصل در MangaDex پیدا نشد.")
    return [f"{origin}/{folder}/{hsh}/{p}" for p in pages], {"Referer": "https://mangadex.org/"}


def _extract_weebcentral(url, stopped=None):
    from bs4 import BeautifulSoup

    m = re.search(r"https?://(?:www\.)?weebcentral\.com/chapters/([A-Za-z0-9]+)", url, re.I)
    if not m:
        return None
    cid = m[1]
    r = _resilient_get(
        f"https://weebcentral.com/chapters/{cid}/images",
        params={"is_prev": "False", "current_page": "1", "reading_style": "long_strip"},
        headers={"Referer": url, "HX-Request": "true"},
        timeout=20.0,
        impersonate=True,
        expect="html",
        stopped=stopped,
    )
    if not r:
        return None
    soup = BeautifulSoup(r.text, "html.parser")
    urls = [(im.get("data-src") or im.get("src") or "").strip() for im in soup.select("img")]
    cleaned = _clean_urls(urls, url)
    return (cleaned, {"Referer": "https://weebcentral.com/"}) if cleaned else None


def _extract_mangapill(url, stopped=None):
    from bs4 import BeautifulSoup

    if "mangapill.com" not in (_chapter_split(url).hostname or "").lower():
        return None
    r = _resilient_get(url, headers={"Referer": "https://mangapill.com/"}, timeout=20.0, impersonate=True, expect="html", stopped=stopped)
    if not r:
        return None
    soup = BeautifulSoup(r.text, "html.parser")
    imgs = soup.select("img.js-page") or soup.select("img[data-src]")
    urls = [(im.get("data-src") or im.get("src") or "").strip() for im in imgs]
    cleaned = _clean_urls(urls, url)
    return (cleaned, {"Referer": "https://mangapill.com/"}) if cleaned else None


def _format_unlock_eta(iso_or_ts):
    try:
        from datetime import datetime, timezone
        s = str(iso_or_ts or "").strip().strip('"')
        if not s or s == "null":
            return ""
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        rem = int(dt.timestamp() - time.time())
        if rem <= 60:
            return ""
        hrs, mins = divmod(rem // 60, 60)
        days, hrs = divmod(hrs, 24)
        if days > 0:
            return f"{days} روز و {hrs} ساعت دیگر"
        if hrs > 0:
            return f"{hrs} ساعت و {mins} دقیقه دیگر" if mins else f"{hrs} ساعت دیگر"
        return f"{mins} دقیقه دیگر"
    except Exception:
        return ""


def _detect_locked_chapter(txt, url=""):
    low = (txt or "").lower()
    if '"islocked":[0,true]' in low or '"ispremium":[0,true]' in low or "available early for asura+ premium" in low or "unlock with tokens" in low:
        m_eta = re.search(r'"unlocktime"\s*:\s*\[\s*0\s*,\s*"([^"]+)"', txt, re.I)
        eta = _format_unlock_eta(m_eta[1]) if m_eta else ""
        extra = f" (باز شدن رایگان حدود {eta})" if eta else ""
        return f"🔒 این فصل در سایت قفل است (نیازمند اشتراک/دسترسی زودهنگام){extra}."
    if any(k in low for k in (
        "this chapter is locked",
        "chapter is locked",
        "unlock this chapter",
        "purchase this chapter",
        "unlock with coins",
        "buy coins to read",
        "subscribers only",
        "for premium members",
        "early access chapter",
    )):
        return "🔒 این فصل در سایت قفل است (نیازمند اشتراک، سکه یا دسترسی زودهنگام)."
    return ""


def _extract_asura(url, stopped=None):
    host = (_chapter_split(url).hostname or "").lower()
    if "asura" not in host:
        return None
    target = re.sub(r"^https?://asuracomic\.net/", "https://asurascans.com/", url, flags=re.I)
    r = _resilient_get(target, headers={"Referer": "https://asurascans.com/"}, timeout=20.0, impersonate=True, expect="html", stopped=stopped)
    if not r and target != url:
        r = _resilient_get(url, headers={"Referer": f"https://{host}/"}, timeout=20.0, impersonate=True, expect="html", stopped=stopped)
    if not r:
        return None
    txt = _html.unescape(r.text)
    urls = re.findall(
        r"https://cdn\.asurascans\.com/asura-images/chapters/[^\s\"'<>\\]+\.(?:webp|jpe?g|png|avif)",
        txt,
        re.I,
    )
    if not urls:
        urls = re.findall(
            r"https://gg\.asuracomic\.net/storage/media/\d+/conversions/[^\s\"'<>\\]+",
            txt,
            re.I,
        )
    cleaned = _clean_urls(urls, target)
    if cleaned:
        return cleaned, {"Referer": "https://asurascans.com/"}
    lock_msg = _detect_locked_chapter(txt, target)
    if lock_msg:
        raise ValueError(lock_msg)
    return None


def _extract_mangaplus_api(url, stopped=None):
    m = re.search(r"mangaplus\.shueisha\.co\.jp/viewer/(\d+)", url, re.I)
    if not m:
        return None
    cid = m[1]
    for quality in ("super_high", "high", "low"):
        r = _resilient_get(
            "https://jumpg-webapi.tokyo-cdn.com/api/manga_viewer_v3",
            params={"chapter_id": cid, "split": "yes", "img_quality": quality, "clang": "English", "format": "json"},
            headers={"Referer": "https://mangaplus.shueisha.co.jp/"},
            timeout=20.0,
            impersonate=False,
            expect="json",
            stopped=stopped,
        )
        if not r:
            continue
        try:
            data = json.loads(r.text)
        except Exception:
            continue
        pages = []
        stack = [data]
        while stack:
            node = stack.pop()
            if isinstance(node, dict):
                iu = node.get("imageUrl")
                if isinstance(iu, str) and iu.startswith("http"):
                    pages.append((iu, node.get("encryptionKey") or ""))
                else:
                    stack.extend(node.values())
            elif isinstance(node, list):
                stack.extend(reversed(node))
        if pages:
            return pages, {"Referer": "https://mangaplus.shueisha.co.jp/"}
    return None


def _extract_from_html(url, stopped=None):
    parsed = _chapter_split(url)
    referer = f"{parsed.scheme}://{parsed.netloc}/"
    r = _resilient_get(url, headers={"Referer": referer}, timeout=20.0, impersonate=True, expect="html", stopped=stopped)
    if not r:
        raise ValueError(
            "سایت با تمام روش‌ها (مستقیم، آینه، گوگل ترنسلیت و پروکسی) در دسترس نبود یا محافظت Cloudflare دارد. "
            "فصل را در مرورگر داخلی اپ باز کنید."
        )

    raw_html = r.text
    unescaped = _html.unescape(raw_html)
    candidates = []

    ts_m = re.search(r"ts_reader\.run\(\s*(\{.*?\})\s*\)\s*;?", unescaped, re.S)
    if ts_m:
        try:
            obj = json.loads(ts_m[1])
            for src in obj.get("sources") or []:
                for im in src.get("images") or []:
                    if isinstance(im, str):
                        candidates.append(im)
        except Exception:
            pass

    if not candidates:
        preload_m = re.search(r"chapter_preloaded_images\s*=\s*(\[[^\]]+\])", unescaped, re.S)
        if preload_m:
            try:
                arr = json.loads(preload_m[1])
                candidates.extend(x for x in arr if isinstance(x, str))
            except Exception:
                pass

    if not candidates:
        try:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(raw_html, "html.parser")
            selectors = (
                ".reading-content img",
                "#readerarea img",
                ".chapter-content img",
                ".chapter-pages img",
                "#chapter-reader img",
                ".reader-area img",
                ".page-break img",
                ".container-chapter-reader img",
                "img.wp-manga-chapter-img",
                "img.chapter-img",
                "img[data-src]",
                "main img",
                "article img",
            )
            for sel in selectors:
                imgs = soup.select(sel)
                if not imgs:
                    continue
                found = []
                for im in imgs:
                    if im.find_parent(["nav", "header", "footer", "aside"]):
                        continue
                    for attr in ("data-src", "data-lazy-src", "data-original", "data-full-url", "data-cfsrc", "src"):
                        val = (im.get(attr) or "").strip()
                        if val and not val.startswith("data:"):
                            found.append(val)
                            break
                cleaned = _clean_urls(found, url)
                if len(cleaned) >= 2 or (cleaned and sel in selectors[:8]):
                    candidates = cleaned
                    break
        except Exception:
            pass

    if not candidates and "wp-manga" in raw_html.lower() and "style=list" not in url:
        sep = "&" if "?" in url else "?"
        r2 = _resilient_get(url + sep + "style=list", headers={"Referer": url}, timeout=20.0, impersonate=True, expect="html", stopped=stopped)
        if r2:
            imgs = re.findall(r'class=["\'][^"\']*wp-manga-chapter-img[^"\']*["\'][^>]+(?:data-src|src)=["\']([^"\']+)["\']', r2.text, re.I)
            if imgs:
                candidates = imgs

    if not candidates:
        qwik_m = re.search(r'<script[^>]+type=["\']qwik/json["\'][^>]*>(.*?)</script>', raw_html, re.S | re.I)
        if qwik_m:
            q_urls = re.findall(r'https?://[^\s"\'<>\\]+\.(?:jpe?g|png|webp|avif)(?:\?[^\s"\'<>\\]*)?', qwik_m[1], re.I)
            candidates.extend(u for u in q_urls if "/_f/" in u or "/chapter" in u.lower() or "img" in u.lower())

    if not candidates:
        for m in re.finditer(r'https?://[^\s"\'<>\\]+\.(?:jpe?g|png|webp|avif)(?:\?[^\s"\'<>\\]*)?', unescaped, re.I):
            u = m.group(0).replace("\\/", "/")
            low = u.lower()
            if any(k in low for k in ("/chapter", "/chapters/", "/comic/", "/manga/", "/pages/", "/wp-manga/", "/data/", "/media/", "/_f/")):
                candidates.append(u)

    if not candidates:
        try:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(raw_html, "html.parser")
            for im in soup.select("img"):
                val = (im.get("data-src") or im.get("data-lazy-src") or im.get("data-original") or im.get("src") or "").strip()
                if val:
                    candidates.append(val)
        except Exception:
            pass

    cleaned = _clean_urls(candidates, url)
    if not cleaned:
        lock_msg = _detect_locked_chapter(unescaped, url)
        if lock_msg:
            raise ValueError(lock_msg)
    return cleaned, {"Referer": referer}


def _decrypt_mp_aes(content: bytes, key_text: str) -> bytes:
    key = key_text.encode("utf-8")[:32]
    key = key + b"\x00" * (32 - len(key))
    iv = b"\x00" * 16
    try:
        from Crypto.Cipher import AES
        dec = AES.new(key, AES.MODE_CBC, iv).decrypt(content)
    except Exception:
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
        c = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
        dec = c.update(content) + c.finalize()
    if dec and 1 <= dec[-1] <= 16 and dec[-dec[-1]:] == bytes([dec[-1]]) * dec[-1]:
        dec = dec[:-dec[-1]]
    return dec


def _chapter_read(url, directory, stopped=None):
    if not _chapter_public(url):
        raise ValueError("فقط نشانی عمومی HTTP یا HTTPS پذیرفته می‌شود.")

    directory = _ChapterPath(directory)
    directory.mkdir(parents=True, exist_ok=True)

    with _chapter_slots:
        if stopped and stopped():
            raise InterruptedError("دریافت فصل متوقف شد.")

        pages_with_keys = None
        extra_headers = {}

        md = _extract_mangadex(url, stopped=stopped)
        if md:
            urls, extra_headers = md
            pages_with_keys = [(u, "") for u in urls]

        if pages_with_keys is None:
            mp = _extract_mangaplus_api(url, stopped=stopped)
            if mp:
                pages_with_keys, extra_headers = mp

        if pages_with_keys is None:
            for extractor in (_extract_comix, _extract_xcomic, _extract_mangafire, _extract_weebcentral, _extract_mangapill, _extract_asura):
                res = extractor(url, stopped=stopped)
                if res and res[0]:
                    urls, extra_headers = res
                    pages_with_keys = [(u, "") for u in urls]
                    break

        if pages_with_keys is None:
            urls, extra_headers = _extract_from_html(url, stopped=stopped)
            if urls:
                pages_with_keys = [(u, "") for u in urls]

        if not pages_with_keys:
            raise ValueError(
                "صفحهٔ قابل دریافت بدون مرورگر پیدا نشد. فصل را در مرورگر داخلی اپ باز کنید و استخراج را بزنید."
            )

        if len(pages_with_keys) > 600:
            raise ValueError("فصل بیش از ۶۰۰ صفحه دارد.")

        from PIL import Image

        lock = threading.Lock()
        tlocal = threading.local()
        tlocal_list = []
        total_bytes = 0

        def _worker_sess():
            ws = getattr(tlocal, "sess", None)
            if ws is None:
                ws = _ChapterHTTP(impersonate=True)
                tlocal.sess = ws
                with lock:
                    tlocal_list.append(ws)
            return ws

        def fetch_one(item):
            nonlocal total_bytes
            idx, (raw_img_url, enc_key) = item
            if stopped and stopped():
                raise InterruptedError("دریافت فصل متوقف شد.")
            alt_hosts = []
            img_url = raw_img_url
            if "#alt=" in raw_img_url:
                base_u, frag = raw_img_url.split("#alt=", 1)
                img_url = base_u
                alt_hosts = [h.strip() for h in frag.split(",") if h.strip()]

            cand_urls = [img_url]
            if alt_hosts:
                try:
                    ps = _chapter_split(img_url)
                    for ah in alt_hosts:
                        cand_urls.append(urlunsplit((ps.scheme, ah, ps.path, ps.query, "")))
                except Exception:
                    pass

            ws = _worker_sess()
            raw = None
            img_hdrs = {
                **extra_headers,
                "Accept": "image/avif,image/webp,image/png,image/jpeg,*/*;q=0.8",
            }
            for cu in cand_urls:
                for attempt in range(2):
                    try:
                        resp = ws.get(cu, headers=img_hdrs, timeout=16.0)
                        if _looks_valid_response(resp, "any" if enc_key else "image"):
                            raw = resp.content
                            break
                    except Exception:
                        pass
                    if attempt == 0:
                        time.sleep(0.35)

                if raw is not None:
                    break

                r_fb = _resilient_get(
                    cu,
                    headers=img_hdrs,
                    timeout=14.0,
                    impersonate=True,
                    expect="any" if enc_key else "image",
                    stopped=stopped,
                )
                if r_fb is not None:
                    raw = r_fb.content
                    break

            if not raw or len(raw) > 25 * 1024**2:
                return None
            if enc_key:
                try:
                    raw = _decrypt_mp_aes(raw, enc_key)
                except Exception:
                    return None
            try:
                with Image.open(BytesIO(raw)) as im:
                    ext = {
                        "JPEG": "jpg",
                        "PNG": "png",
                        "WEBP": "webp",
                        "AVIF": "avif",
                    }.get(im.format)
                    if (
                        not ext
                        or min(im.size) < 80
                        or max(im.size) < 200
                        or im.width * im.height > 65000000
                    ):
                        return None
                    im.verify()
            except Exception:
                return None

            with lock:
                total_bytes += len(raw)
                if total_bytes > 400 * 1024**2:
                    raise ValueError("حجم این فصل بیش از ۴۰۰ مگابایت است.")

            name = f"{idx:04d}_{hashlib.sha256(img_url.encode()).hexdigest()[:12]}.{ext}"
            path = directory / name
            path.write_bytes(raw)
            return idx, path

        saved = []
        try:
            with ThreadPoolExecutor(max_workers=4) as pool:
                for result in pool.map(fetch_one, enumerate(pages_with_keys, 1)):
                    if result is not None:
                        saved.append(result)
        finally:
            for ws in tlocal_list:
                ws.close()

        saved.sort(key=lambda x: x[0])
        if not saved:
            raise ValueError(
                "تصاویر فصل با تمام روش‌ها دانلود نشدند — از مرورگر داخلی اپ استفاده کنید."
            )
        return [p for _, p in saved]
