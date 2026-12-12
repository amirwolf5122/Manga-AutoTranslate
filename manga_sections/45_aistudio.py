import base64
import hashlib
import json
import os
import platform
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

_AIS_ORIGIN = "https://aistudio.google.com"
_AIS_RPC_BASE = ("https://alkalimakersuite-pa.clients6.google.com/$rpc/"
                 "google.internal.alkali.applications.makersuite.v1."
                 "MakerSuiteService/")
_AIS_GENERATE_URL = _AIS_RPC_BASE + "GenerateContent"
_AIS_LOGGING_URL = _AIS_RPC_BASE + "GetLoggingContext"
_AIS_MODELS_URL = _AIS_RPC_BASE + "ListModels"
_AIS_PUBLIC_KEY = "AIzaSyDdP816MREB3SkjZO04QXbjsigfcI0GWOs"
_AIS_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:159.0) "
            "Gecko/20100101 Firefox/159.0")
_AIS_SAFETY = [[None, None, 7, 5], [None, None, 8, 5],
               [None, None, 9, 5], [None, None, 10, 5]]
_AIS_COOKIE_REQUIRED = ("SAPISID", "__Secure-1PSID")
_AIS_COOKIE_HTTPONLY = ("__Secure-1PSID", "__Secure-3PSID")

_WAA_ASSET_MIRRORS = (
    "https://github.com/amirwolf5122/Manga-AutoTranslate/releases/download/models/",
    "https://github.com/amirwolf5122/Manga-AutoTranslate/releases/download/models/",
    "https://gh-proxy.com/https://github.com/amirwolf5122/Manga-AutoTranslate/releases/download/models/",
    "https://gh-proxy.com/https://github.com/amirwolf5122/Manga-AutoTranslate/releases/download/models/",
)
_WAA_MIN_BYTES = 2_000_000
_WAA_READY_TIMEOUT = 420.0
_WAA_BIN_RECHECK_SECONDS = 6 * 3600.0


def _ais_asset_size(url: str, timeout: float = 20.0) -> int:
    try:
        req = urllib.request.Request(
            url, method="HEAD", headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            cl = str(r.headers.get("Content-Length") or "").strip()
            return int(cl) if cl.isdigit() else 0
    except Exception:
        return 0

_AIS_DAEMONS = {}
_AIS_DAEMON_LOCK = threading.Lock()
_AIS_CLIENTS = {}
_AIS_CLIENT_LOCK = threading.Lock()


def _ais_is_android() -> bool:
    try:
        import java
        return True
    except Exception:
        return False


def _ais_bundled_binary() -> str:
    p = str(os.environ.get("MANGA_WAASOLVER_BIN", "") or "").strip()
    if p and os.path.isfile(p):
        return p
    return ""


def aistudio_supported() -> bool:
    v = str(os.environ.get("MANGA_AISTUDIO", "") or "").strip().lower()
    if v in ("0", "off", "no", "false", "disabled"):
        return False
    if v in ("1", "on", "yes", "true", "force"):
        return True
    if _ais_is_android():
        return bool(_ais_bundled_binary())
    if _ais_bundled_binary():
        return True
    try:
        if sys.maxsize <= 2 ** 32:
            return False
        system = (platform.system() or "").lower()
        machine = (platform.machine() or "").lower()
        if system == "windows":
            return machine in ("amd64", "x86_64", "x64")
        if system == "linux" or not system:
            return machine in ("x86_64", "amd64", "aarch64", "arm64")
        return False
    except Exception:
        return False


def _ais_parse_cookie_text(text: str) -> dict:
    s = str(text or "").strip()
    if not s:
        return {}
    if s.startswith("[") or s.startswith("{"):
        try:
            data = json.loads(s)
        except Exception:
            return {}
        if isinstance(data, dict):
            data = data.get("cookies") or []
        out = {}
        if isinstance(data, list):
            for item in data:
                if (isinstance(item, dict) and item.get("name")
                        and item.get("value") is not None):
                    out[str(item["name"])] = str(item["value"])
        return out
    rows = []
    for line in s.splitlines():
        t = line.strip()
        if not t or (t.startswith("#") and not t.startswith("#HttpOnly_")):
            continue
        if t.startswith("#HttpOnly_"):
            t = t[len("#HttpOnly_"):]
        fields = t.split("\t")
        if len(fields) >= 7:
            rows.append(fields)
    if rows:
        google = [f for f in rows if "google" in str(f[0]).lower()]
        out = {}
        for f in (google or rows):
            name, value = f[5].strip(), f[6].strip()
            if name:
                out[name] = value
        return out
    out = {}
    for part in s.replace("\n", ";").split(";"):
        part = part.strip()
        if not part or "=" not in part:
            continue
        name, _, value = part.partition("=")
        out[name.strip()] = value.strip()
    return out


def _ais_int(value, default=0) -> int:
    try:
        return int(value)
    except Exception:
        return default


def _ais_accounts_from_payload(value: str) -> list:
    s = str(value or "").strip()
    if not s:
        return []
    if s.startswith("base64:"):
        s = s[len("base64:"):].strip()
    texts = [s]
    if s[:1] not in ("{", "["):
        try:
            dec = base64.b64decode(s + "=" * (-len(s) % 4)).decode("utf-8", "replace")
            if dec and dec.lstrip()[:1] in ("{", "["):
                texts.append(dec)
        except Exception:
            pass
    for text in texts:
        try:
            obj = json.loads(text)
        except Exception:
            continue
        if isinstance(obj, dict) and "cookie" in obj:
            inner = str(obj.get("cookie") or "").strip()
            if inner:
                label = str(obj.get("label") or "").strip()
                return [{"label": label, "authuser": _ais_int(obj.get("authuser")),
                         "cookie": inner}]
            continue
        if not isinstance(obj, dict):
            continue
        rows = obj.get("accounts")
        if isinstance(rows, dict):
            rows = rows.get("accounts") or []
        if not isinstance(rows, list) or not rows:
            continue
        out = []
        for item in rows:
            if not isinstance(item, dict):
                continue
            cookie_text = ""
            cookies = item.get("cookies")
            if isinstance(cookies, list) and cookies:
                parts = []
                for c in cookies:
                    if (isinstance(c, dict) and c.get("name")
                            and c.get("value") is not None):
                        parts.append(f"{c['name']}={c['value']}")
                if parts:
                    cookie_text = "; ".join(parts)
            elif isinstance(cookies, str) and "=" in cookies:
                cookie_text = cookies.strip()
            elif isinstance(item.get("cookie"), str) and "=" in item.get("cookie"):
                cookie_text = str(item["cookie"]).strip()
            if not cookie_text:
                continue
            label = str(item.get("email") or item.get("label") or "").strip()
            out.append({"label": label,
                        "authuser": _ais_int(item.get("authuser")),
                        "cookie": cookie_text})
        if out:
            return out
    return []


def _ais_accounts_from_auto(raw: str) -> list:
    s = str(raw or "").strip()
    if not s:
        return []
    if s.startswith("base64:"):
        s = s[len("base64:"):].strip()
    texts = [s]
    if s[:1] not in ("{", "["):
        try:
            dec = base64.b64decode(s + "=" * (-len(s) % 4)).decode("utf-8", "replace")
            if dec and dec.lstrip()[:1] in ("{", "["):
                texts.append(dec)
        except Exception:
            pass
    for text in texts:
        try:
            obj = json.loads(text)
        except Exception:
            continue
        if not isinstance(obj, dict) or not obj.get("auto"):
            continue
        rows = obj.get("accounts")
        if isinstance(rows, dict):
            rows = rows.get("accounts") or []
        if not isinstance(rows, list):
            continue
        out = []
        for item in rows:
            if not isinstance(item, dict):
                continue
            cookie_text = ""
            cookies = item.get("cookies")
            if isinstance(cookies, list) and cookies:
                parts = []
                for c in cookies:
                    if (isinstance(c, dict) and c.get("name")
                            and c.get("value") is not None):
                        parts.append(f"{c['name']}={c['value']}")
                if parts:
                    cookie_text = "; ".join(parts)
            elif isinstance(cookies, str) and "=" in cookies:
                cookie_text = cookies.strip()
            elif isinstance(item.get("cookie"), str) and "=" in item.get("cookie"):
                cookie_text = str(item["cookie"]).strip()
            if not cookie_text:
                continue
            out.append({
                "label": str(item.get("email") or item.get("label") or "").strip(),
                "authuser": _ais_int(item.get("authuser")),
                "cookie": cookie_text,
            })
        if out:
            return out
    return []


def aistudio_normalize_cookie(value: str) -> str:
    s = str(value or "").strip()
    if not s:
        return ""
    if s.startswith("base64:"):
        s = s[len("base64:"):].strip()
    auto_accs = _ais_accounts_from_auto(s)
    if auto_accs:
        return json.dumps({"auto": True, "accounts": auto_accs},
                          ensure_ascii=False)
    accs = _ais_accounts_from_payload(s)
    if accs:
        a = accs[0]
        obj = {"authuser": a["authuser"], "cookie": a["cookie"]}
        if a.get("label"):
            obj["label"] = a["label"]
        return json.dumps(obj, ensure_ascii=False)
    direct = ("=" in s and (";" in s or s.startswith("{") or s.startswith("[")
                            or "\t" in s or "\n" in s))
    if direct:
        return s
    try:
        raw = base64.b64decode(s + "=" * (-len(s) % 4)).decode("utf-8", "replace")
    except Exception:
        raw = ""
    if raw and "=" in raw:
        return raw
    return s


def _ais_missing_help(missing) -> str:
    names = ", ".join(missing)
    if any(n in _AIS_COOKIE_HTTPONLY for n in missing):
        return ("کوکی ناقص است — این موارد پیدا نشد: " + names
                + ". کوکیهایِ لاگینِ اصلی (__Secure-1PSID و __Secure-3PSID) "
                "HttpOnly هستند و مرورگر هیچ‌وقت به نشانک/جاوااسکریپتِ "
                "صفحه نمیدهد؛ برای همین این خروجی همیشه ناقص میماند و "
                "waasolver آن را رد میکند. به‌جای نشانک: در گوشی دکمهٔ "
                "«جیمیلهایِ AI Studio» را بزن و داخلِ خودِ اپ وارد شو؛ "
                "در PC دکمهٔ «🖥 خودکار» یا «🌐 حالت مرورگر»؛ در وب "
                "افزونهٔ کوکی را نصب کن و خروجی‌اش را بچسبان.")
    return "کوکی ناقص است — این موارد پیدا نشد: " + names


def _ais_httponly_note(cookie_text: str) -> str:
    cookies = _ais_parse_cookie_text(str(cookie_text or ""))
    lacking = [n for n in _AIS_COOKIE_HTTPONLY if not cookies.get(n)]
    if not lacking:
        return ""
    return (" (هشدار: کوکیهایِ %s در متن نیست — این خروجی از نشانکِ مرورگر "
            "آمده و برایِ waasolver کافی نیست؛ با افزونهٔ کوکی یا ورودِ "
            "داخلِ خودِ اپ دوباره بگیر.)" % "، ".join(lacking))


def aistudio_cookie_status(value: str):
    auto_accs = _ais_accounts_from_auto(aistudio_normalize_cookie(value))
    if auto_accs:
        names = [a["label"] or ("حساب " + str(a["authuser"] + 1))
                 for a in auto_accs]
        bad = []
        for a in auto_accs:
            cookies = _ais_parse_cookie_text(a["cookie"])
            if [n for n in _AIS_COOKIE_REQUIRED if not cookies.get(n)]:
                bad.append(a["label"] or str(a["authuser"]))
        if bad:
            first = _ais_parse_cookie_text(auto_accs[0]["cookie"])
            miss0 = [n for n in _AIS_COOKIE_REQUIRED if not first.get(n)]
            return False, ("کوکی این حسابها ناقص است: " + "، ".join(bad)
                           + " — " + _ais_missing_help(miss0))
        if not aistudio_supported():
            return False, ("این سیستم waasolver را پشتیبانی نمی‌کند "
                           "(arm ۳۲بیتی / ۳۲بیتی / مک) — از گزینهٔ Gemini یا custom استفاده کنید.")
        return True, ("حالت auto فعال است — %d حساب: %s — در صورتِ خطا/سهمیه،"
                      " خودکار به جیمیلِ بعدی میرود.%s"
                      % (len(auto_accs), "، ".join(names[:6]),
                         _ais_httponly_note(auto_accs[0]["cookie"])))
    accs = _ais_accounts_from_payload(str(value or ""))
    if accs:
        names = []
        for a in accs:
            names.append(a["label"] or ("حساب " + str(a["authuser"] + 1)))
        cookies = _ais_parse_cookie_text(accs[0]["cookie"])
        missing = [n for n in _AIS_COOKIE_REQUIRED if not cookies.get(n)]
        if missing:
            return False, _ais_missing_help(missing)
        if not aistudio_supported():
            return False, ("این سیستم waasolver را پشتیبانی نمی‌کند "
                           "(arm ۳۲بیتی / ۳۲بیتی / مک) — از گزینهٔ Gemini یا custom استفاده کنید.")
        return True, ("کوکی معتبر است — %d حساب: %s — waasolver هنگام شروعِ ترجمه "
                      "خودکار دانلود و اجرا می‌شود.%s"
                      % (len(accs), "، ".join(names[:6]),
                         _ais_httponly_note(accs[0]["cookie"])))
    raw = aistudio_normalize_cookie(value)
    if not raw:
        return False, "کوکی AI Studio خالی است."
    cookies = _ais_parse_cookie_text(raw)
    missing = [n for n in _AIS_COOKIE_REQUIRED if not cookies.get(n)]
    if missing:
        return False, _ais_missing_help(missing)
    if not aistudio_supported():
        return False, ("این سیستم waasolver را پشتیبانی نمی‌کند "
                       "(arm ۳۲بیتی / ۳۲بیتی / مک) — از گزینهٔ Gemini یا custom استفاده کنید.")
    return True, ("کوکی معتبر است (%d مورد) — waasolver هنگام شروعِ ترجمه خودکار "
                  "دانلود و اجرا می‌شود." % len(cookies))


def _ais_cache_dir() -> str:
    base = (os.environ.get("MANGA_AISTUDIO_HOME")
            or os.path.join(os.path.expanduser("~"), ".cache", "manga_waasolver"))
    try:
        os.makedirs(base, exist_ok=True)
    except Exception:
        pass
    return base


def _ais_free_port() -> int:
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])
    finally:
        s.close()


def _ais_binary_name() -> str:
    system = (platform.system() or "").lower()
    machine = (platform.machine() or "").lower()
    if system == "windows":
        return "waasolver-windows-amd64.exe"
    if machine in ("aarch64", "arm64"):
        return "waasolver-linux-arm64"
    return "waasolver-linux-amd64"


def _ais_download_binary(log=print) -> str:
    bundled = _ais_bundled_binary()
    if bundled:
        return bundled
    name = _ais_binary_name()
    path = os.path.join(_ais_cache_dir(), name)
    if os.path.isfile(path) and os.path.getsize(path) >= _WAA_MIN_BYTES:
        try:
            age = time.time() - os.path.getmtime(path)
        except Exception:
            age = 0.0
        if age > _WAA_BIN_RECHECK_SECONDS:
            stale = False
            for base in _WAA_ASSET_MIRRORS:
                remote = _ais_asset_size(base + name)
                if remote:
                    stale = remote != os.path.getsize(path)
                    break
            if stale:
                try:
                    os.remove(path)
                except Exception:
                    pass
                log("[aistudio] نسخهٔ waasolver ریلیس عوض شده — "
                    "نسخهٔ تازه دانلود میشود …")
            else:
                try:
                    os.utime(path, None)
                except Exception:
                    pass
        if os.path.isfile(path):
            return path
    last = None
    for base in _WAA_ASSET_MIRRORS:
        url = base + name
        try:
            log(f"[aistudio] دانلودِ waasolver ({name}) …")
            req = urllib.request.Request(
                url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=300) as r:
                blob = r.read()
            if len(blob) < _WAA_MIN_BYTES:
                raise RuntimeError("فایل ناقص (%d بایت)" % len(blob))
            tmp = path + ".part"
            with open(tmp, "wb") as f:
                f.write(blob)
            os.replace(tmp, path)
            if os.name != "nt":
                os.chmod(path, 0o755)
            log(f"[aistudio] waasolver آماده شد "
                f"({len(blob) // 1024 // 1024} MB).")
            return path
        except Exception as e:
            last = e
    raise RuntimeError(
        f"دانلودِ waasolver ناموفق بود: {last}. "
        f"آدرس دستی: {_WAA_ASSET_MIRRORS[0] + name}")


class _AisHttpError(RuntimeError):
    def __init__(self, code: int, body: str):
        self.status = int(code)
        self.body = str(body or "")
        super().__init__(f"HTTP {self.status}: {self.body[:300]}")


class _AisDaemon:
    def __init__(self):
        self.proc = None
        self.port = 0
        self.cookie = ""
        self.log_path = os.path.join(_ais_cache_dir(), "waasolver.log")

    def _http(self, method, path, payload=None, timeout=60.0):
        url = f"http://127.0.0.1:{self.port}{path}"
        data = None
        headers = {}
        if payload is not None:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=headers,
                                     method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            body = ""
            try:
                body = e.read().decode("utf-8", "replace")
            except Exception:
                pass
            raise _AisHttpError(e.code, body)
        try:
            return json.loads(raw or "{}")
        except Exception:
            return {}

    def health(self):
        try:
            return self._http("GET", "/health", timeout=5.0)
        except Exception:
            return {}

    def _log_tail(self) -> str:
        try:
            with open(self.log_path, "rb") as f:
                return f.read()[-1500:].decode("utf-8", "replace")
        except Exception:
            return ""

    def alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def start(self, cookie: str, authuser: int = 0, log=print):
        binary = _ais_download_binary(log=log)
        self.port = _ais_free_port()
        self.authuser = _ais_int(authuser)
        suffix = "" if self.authuser == 0 else str(self.authuser)
        cookie_path = os.path.join(_ais_cache_dir(), "cookies%s.txt" % suffix)
        with open(cookie_path, "w", encoding="utf-8") as f:
            f.write(cookie)
        data_dir = os.path.join(_ais_cache_dir(), "data%s" % suffix)
        try:
            os.makedirs(data_dir, exist_ok=True)
        except Exception:
            pass
        cmd = [binary, "-cookie-file", cookie_path,
               "-listen", f"127.0.0.1:{self.port}",
               "-data", data_dir, "-authuser", str(self.authuser), "-lang", "en"]
        popen_kw = {}
        if os.name == "nt":
            try:
                popen_kw["creationflags"] = subprocess.CREATE_NO_WINDOW
            except Exception:
                popen_kw = {}
        else:
            env = os.environ.copy()
            if not env.get("SSL_CERT_FILE") or not os.path.isfile(env.get("SSL_CERT_FILE", "")):
                try:
                    import certifi
                    ca = certifi.where()
                    if ca and os.path.isfile(ca):
                        env["SSL_CERT_FILE"] = ca
                except Exception:
                    pass
            if not env.get("SSL_CERT_DIR"):
                ca_dirs = [d for d in (
                    "/apex/com.android.conscrypt/cacerts",
                    "/system/etc/security/cacerts",
                ) if os.path.isdir(d)]
                if ca_dirs:
                    env["SSL_CERT_DIR"] = ":".join(ca_dirs)
            popen_kw["env"] = env
        log("[aistudio] راه‌اندازیِ waasolver — ساختِ VM (تا ~۱ دقیقه) …")
        with open(self.log_path, "ab") as lf:
            self.proc = subprocess.Popen(
                cmd, stdout=lf, stderr=lf, **popen_kw)
        self.cookie = cookie
        deadline = time.time() + _WAA_READY_TIMEOUT
        while time.time() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError(
                    "waasolver بسته شد: " + self._log_tail())
            h = self.health()
            if h.get("ok") and h.get("ready"):
                log("[aistudio] VM آماده است — ترجمه شروع می‌شود.")
                return
            time.sleep(0.5)
        raise RuntimeError(
            "waasolver در زمانِ معقول آماده نشد: " + self._log_tail())

    def swap_cookie(self, cookie: str, log=print):
        if cookie == self.cookie:
            return
        log("[aistudio] کوکی جدید → تعویضِ زندهٔ VM (تا ~۱ دقیقه) …")
        self._http("POST", "/cookie", {"cookie": cookie}, timeout=420.0)
        self.cookie = cookie

    def proof(self, body, timeout=300.0):
        r = self._http("POST", "/proof", {"body": body}, timeout=timeout)
        if isinstance(r, dict) and r.get("error"):
            raise RuntimeError(f"خطای waasolver: {str(r['error'])[:300]}")
        proof = str((r or {}).get("proof") or "")
        if not proof.startswith("!"):
            raise RuntimeError("waasolver پاسخِ proof معتبر نداد.")
        return proof


def _ais_ensure_daemon(cookie: str, authuser: int = 0, log=print) -> _AisDaemon:
    authuser = _ais_int(authuser)
    with _AIS_DAEMON_LOCK:
        d = _AIS_DAEMONS.get(authuser)
        if d is None or not d.alive():
            d = _AisDaemon()
            d.start(cookie, authuser=authuser, log=log)
            _AIS_DAEMONS[authuser] = d
        else:
            d.swap_cookie(cookie, log=log)
        return d


def _ais_varint(value: int) -> bytes:
    out = b""
    while True:
        bits = value & 0x7F
        value >>= 7
        out += bytes([bits | (0x80 if value else 0)])
        if not value:
            return out


def _ais_encode_fields(fields) -> bytes:
    out = b""
    for index, field in enumerate(fields or []):
        number = index + 1
        if field is None:
            continue
        if isinstance(field, str):
            payload = field.encode("utf-8")
            out += _ais_varint(number << 3 | 2) + _ais_varint(len(payload)) + payload
        elif isinstance(field, bool):
            out += _ais_varint(number << 3) + _ais_varint(1 if field else 0)
        elif isinstance(field, int):
            out += _ais_varint(number << 3) + _ais_varint(field)
    return out


class _AisStreamFrames:

    def __init__(self):
        self._buf = ""
        self._pos = 0
        self._depth = 0
        self._in_str = False
        self._esc = False
        self._doc_child_seen = False
        self._frames_open = False
        self._frame_start = -1

    def feed(self, chunk: bytes) -> list:
        try:
            self._buf += chunk.decode("utf-8", "replace")
        except Exception:
            self._buf += str(chunk)
        out = []
        i = self._pos
        n = len(self._buf)
        while i < n:
            c = self._buf[i]
            if self._in_str:
                if self._esc:
                    self._esc = False
                elif c == "\\":
                    self._esc = True
                elif c == '"':
                    self._in_str = False
                i += 1
                continue
            if c == '"':
                self._in_str = True
            elif c == "[":
                if self._depth == 0:
                    self._doc_child_seen = False
                    self._frames_open = False
                elif self._depth == 1 and not self._doc_child_seen:
                    self._doc_child_seen = True
                    self._frames_open = True
                elif self._depth == 2 and self._frames_open:
                    self._frame_start = i
                self._depth += 1
            elif c == "]":
                self._depth -= 1
                if self._depth == 2 and self._frame_start >= 0 \
                        and self._frames_open:
                    frame_text = self._buf[self._frame_start:i + 1]
                    self._frame_start = -1
                    frame = None
                    try:
                        frame = json.loads(frame_text)
                    except Exception:
                        frame = None
                    if frame is not None:
                        out.append(frame)
                elif self._depth == 1:
                    self._frames_open = False
                elif self._depth == 0:
                    self._doc_child_seen = False
                    self._frames_open = False
            i += 1
        self._pos = i
        if self._pos > 262144 and self._frame_start < 0:
            self._buf = ""
            self._pos = 0
        return out


_AIS_MODEL_BAN = (
    "computer-use", "computer_use", "antigravity", "veo", "lyria",
    "image", "tts", "audio", "embedding", "robotics", "omni",
    "imagen", "nano-banana", "chirp", "aqa", "dream", "transcribe",
    "decision", "dialog", "gecko", "vision", "native-audio",
    "bidirectional", "workspace", "guard", "shield", "music",
    "live", "sora", "video", "screen", "3d",
)


def _ais_model_ok(name: str, methods) -> bool:
    low = str(name or "").lower()
    if not low:
        return False
    if any(b in low for b in _AIS_MODEL_BAN):
        return False
    if methods is not None:
        ok = any("generatecontent" in str(m or "").lower()
                 for m in methods)
        if not ok:
            return False
    return True


def _ais_model_sort_key(name):
    n = str(name or "").lower().replace("models/", "")
    m = re.search(r"gemini-(\d+(?:\.\d+)*)", n)
    ver = 0.0
    try:
        if m:
            ver = float(m.group(1))
    except Exception:
        ver = 0.0
    is_flash = "flash" in n
    is_lite = "lite" in n
    is_pro = "pro" in n and not is_flash
    if is_flash:
        rank = 0
    elif is_lite:
        rank = 1
    elif is_pro:
        rank = 2
    else:
        rank = 3
    return (-ver, rank, n)


def _ais_filter_models(rows):
    out = []
    for row in rows:
        if isinstance(row, list) and row and isinstance(row[0], str):
            name = row[0].replace("models/", "")
            methods = row[7] if (len(row) > 7 and isinstance(row[7], list)) else None
            if _ais_model_ok(name, methods):
                out.append(name)
    out = sorted(set(out), key=_ais_model_sort_key)
    if out:
        return out
    for row in rows:
        if isinstance(row, list) and row and isinstance(row[0], str):
            out.append(row[0].replace("models/", ""))
    return sorted(set(out), key=_ais_model_sort_key)


class AIStudioClient:
    def __init__(self, cookie_text: str, log=print):
        authuser = 0
        raw = aistudio_normalize_cookie(cookie_text)
        try:
            obj = json.loads(raw)
        except Exception:
            obj = None
        if isinstance(obj, dict) and "cookie" in obj:
            authuser = _ais_int(obj.get("authuser"))
            raw = str(obj.get("cookie") or "").strip()
        cookies = _ais_parse_cookie_text(raw)
        missing = [n for n in _AIS_COOKIE_REQUIRED if not cookies.get(n)]
        if missing:
            raise RuntimeError(
                "کوکی AI Studio ناقص است — این موارد پیدا نشد: "
                + ", ".join(missing))
        self._lock = threading.Lock()
        self._authuser = authuser
        self._cookies = dict(cookies)
        self._session_file = os.path.join(
            _ais_cache_dir(),
            "session%s.json" % ("" if authuser == 0 else str(authuser)))
        self._load_session()
        self._daemon = _ais_ensure_daemon(raw, authuser, log=log)
        self._ext = None

    def _load_session(self):
        try:
            if os.path.isfile(self._session_file):
                with open(self._session_file, encoding="utf-8") as f:
                    saved = json.load(f)
                if isinstance(saved, dict):
                    self._cookies.update(saved)
        except Exception:
            pass

    def _save_session(self):
        try:
            with open(self._session_file, "w", encoding="utf-8") as f:
                json.dump(self._cookies, f, ensure_ascii=False)
        except Exception:
            pass

    def cookie_header(self) -> str:
        with self._lock:
            return "; ".join(f"{k}={v}" for k, v in self._cookies.items())

    def _merge_set_cookies(self, headers):
        try:
            items = headers.get_all("Set-Cookie") or []
        except Exception:
            items = []
        if not items:
            return
        with self._lock:
            for header in items:
                first = header.split(";", 1)[0]
                name, sep, value = first.partition("=")
                if sep and name.strip():
                    self._cookies[name.strip()] = value.strip()
            self._save_session()

    def auth_header(self) -> str:
        ts = int(time.time())
        with self._lock:
            parts = []
            for label, name in (("SAPISIDHASH", "SAPISID"),
                                ("SAPISID1PHASH", "__Secure-1PAPISID"),
                                ("SAPISID3PHASH", "__Secure-3PAPISID")):
                value = (self._cookies.get(name)
                         or self._cookies.get("SAPISID") or "")
                digest = hashlib.sha1(
                    f"{ts} {value} {_AIS_ORIGIN}".encode()).hexdigest()
                parts.append(f"{label} {ts}_{digest}")
        return " ".join(parts)

    @staticmethod
    def visit_id() -> str:
        return "v1_" + base64.b64encode(str(uuid.uuid4()).encode()).decode()

    def _base_headers(self) -> dict:
        return {
            "accept": "*/*",
            "accept-language": "en-US,en;q=0.5",
            "authorization": self.auth_header(),
            "content-type": "application/json+protobuf",
            "cookie": self.cookie_header(),
            "origin": _AIS_ORIGIN,
            "referer": _AIS_ORIGIN + "/",
            "user-agent": _AIS_UA,
            "x-goog-api-key": _AIS_PUBLIC_KEY,
            "x-goog-authuser": str(self._authuser),
            "x-user-agent": "grpc-web-javascript/0.1",
            "x-aistudio-visit-id": self.visit_id(),
        }

    def _post(self, url, body_text, headers, timeout):
        req = urllib.request.Request(
            url, data=body_text.encode("utf-8"), headers=headers,
            method="POST")
        try:
            return urllib.request.urlopen(req, timeout=timeout)
        except urllib.error.HTTPError as e:
            body = ""
            try:
                body = e.read().decode("utf-8", "replace")[:600]
            except Exception:
                pass
            raise _AisHttpError(e.code, body)

    def ext_header(self, force=False) -> str:
        if self._ext is not None and not force:
            return self._ext
        try:
            resp = self._post(_AIS_LOGGING_URL, "[]",
                              self._base_headers(), 30.0)
            raw = resp.read()
            resp.close()
            self._merge_set_cookies(resp.headers)
            data = json.loads(raw.decode("utf-8", "replace"))
            encoded = _ais_encode_fields(
                data if isinstance(data, list) else [])
            self._ext = base64.b64encode(encoded).decode()
        except Exception:
            self._ext = ""
        return self._ext

    def build_body(self, messages, model, system=None, temperature=1.0,
                   max_output_tokens=32768, top_p=0.95, top_k=64):
        contents = []
        for message in messages:
            role = ("model" if message.get("role") in ("model", "assistant")
                    else "user")
            contents.append([[[None, str(message.get("content", ""))]], role])
        config = [None, None, None, max_output_tokens, temperature,
                  top_p, top_k, None, None, None, None, None, None, 1]
        body = [f"models/{model}", contents, _AIS_SAFETY, config, None]
        if system and str(system).strip():
            body.append([[[None, str(system)]], "user"])
        else:
            body.append(None)
        while len(body) < 11:
            body.append(None)
        body[10] = 1
        return body

    @staticmethod
    def _explain_http(err: _AisHttpError) -> str:
        s = str(err.body or "")
        low = s.lower()
        if (err.status == 401 or "CREDENTIALS_MISSING" in s
                or "accounts.google.com" in s
                or "Isolated sign-in" in s
                or "unauthenticated" in low):
            return ("کوکی AI Studio باطل شده — با افزونهٔ مرورگر کوکی تازه "
                    "بگیر و در اپ جایگزین کن.")
        if "Region not supported" in s or "region not supported" in low:
            return ("IP شما در منطقهٔ پشتیبانی‌نشدهٔ AI Studio است — "
                    "با VPN/پروکسیِ منطقهٔ مجاز اجرا کن.")
        if err.status == 403 and ('"code":7' in s or "code 7" in low):
            return ("proof از سمت گوگل رد شد — دوباره تلاش می‌کنم؛ اگر تکرار شد "
                    "کوکی تازه بده.")
        if err.status == 404 or "requested entity was not found" in low:
            return ("خطای HTTP 404 از AI Studio — مدل پیدا نشد؛ "
                    f"نامِ مدل را چک کن: {s[:160]}")
        return f"خطای HTTP {err.status} از AI Studio: {s[:220]}"

    def chat_stream(self, messages, model="gemini-2.5-flash", system=None,
                    temperature=1.0, max_output_tokens=32768,
                    top_p=0.95, top_k=64, timeout=420.0):
        headers = self._base_headers()
        ext = self.ext_header()
        if ext:
            headers["x-goog-ext-519733851-bin"] = ext
        body = self.build_body(
            messages, model, system=system, temperature=temperature,
            max_output_tokens=max_output_tokens, top_p=top_p, top_k=top_k)
        proof_err = None
        for _try in range(2):
            try:
                body[4] = self._daemon.proof(body)
                proof_err = None
                break
            except Exception as e:
                proof_err = e
                time.sleep(1.0)
        if proof_err is not None:
            raise RuntimeError(f"waasolver: {proof_err}")
        last_err = None
        for _try in range(2):
            try:
                yield from self._stream_generate(body, headers, timeout)
                return
            except _AisHttpError as e:
                last_err = e
                body[4] = self._daemon.proof(body)
        err = RuntimeError(self._explain_http(last_err))
        err.http = last_err
        raise err

    def _stream_generate(self, body, headers, timeout):
        payload = json.dumps(body, ensure_ascii=False)
        resp = self._post(_AIS_GENERATE_URL, payload, headers, timeout)
        texts = ""
        thoughts = ""
        dec = _AisStreamFrames()
        try:
            while True:
                chunk = resp.read(8192)
                if not chunk:
                    break
                try:
                    new_frames = dec.feed(chunk)
                except Exception:
                    new_frames = []
                for frame in new_frames:
                    text, thought = _ais_frame_text(frame)
                    if not (text or thought):
                        continue
                    texts += text
                    thoughts += thought
                    yield {"text": texts, "thoughts": thoughts}
        finally:
            try:
                resp.close()
            except Exception:
                pass

    def chat_text(self, messages, model="gemini-2.5-flash", system=None,
                  temperature=1.0, max_output_tokens=32768,
                  top_p=0.95, top_k=64, timeout=420.0):
        last = {}
        for last in self.chat_stream(
                messages, model=model, system=system,
                temperature=temperature,
                max_output_tokens=max_output_tokens, top_p=top_p,
                top_k=top_k, timeout=timeout):
            pass
        if not (last or {}).get("text", "").strip():
            raise RuntimeError("پاسخ خالی از AI Studio دریافت شد.")
        return last["text"]

    def models(self, timeout=60.0):
        headers = self._base_headers()
        resp = self._post(_AIS_MODELS_URL, "[]", headers, timeout)
        raw = resp.read()
        resp.close()
        self._merge_set_cookies(resp.headers)
        root = json.loads(raw.decode("utf-8", "replace"))
        rows = root[0] if root and isinstance(root[0], list) else []
        return _ais_filter_models(rows)


def _ais_frame_text(frame):
    text = ""
    thought = ""
    if isinstance(frame, list) and frame and isinstance(frame[0], list):
        for candidate in frame[0]:
            if not isinstance(candidate, list) or not candidate:
                continue
            content = candidate[0]
            if isinstance(content, list) and content and isinstance(content[0], list):
                for part in content[0]:
                    if (isinstance(part, list) and len(part) > 1
                            and isinstance(part[1], str)):
                        is_thought = len(part) > 11 and part[11] == 1
                        if is_thought:
                            thought += part[1]
                        else:
                            text += part[1]
    return text, thought


class AIStudioAutoClient:

    def __init__(self, cookie_text: str, log=print):
        raw = aistudio_normalize_cookie(cookie_text)
        accs = _ais_accounts_from_auto(raw)
        if not accs:
            raise RuntimeError("هیچ جیمیلِ ثبتشده‌ای برای حالتِ auto پیدا نشد.")
        self._accounts = accs
        self._clients = [None] * len(accs)
        self._index = 0
        self._log = log
        self._lock = threading.Lock()

    def _client(self, idx: int) -> AIStudioClient:
        c = self._clients[idx]
        if c is None:
            acc = self._accounts[idx]
            payload = json.dumps(
                {"authuser": acc.get("authuser", 0),
                 "cookie": acc.get("cookie", ""),
                 "label": acc.get("label") or ""},
                ensure_ascii=False)
            c = AIStudioClient(payload, log=self._log)
            self._clients[idx] = c
        return c

    @staticmethod
    def _switchable(err) -> bool:
        http = getattr(err, "http", None)
        if http is None and isinstance(err, _AisHttpError):
            http = err
        if http is not None:
            try:
                if int(http.status) in (401, 403, 429):
                    return True
            except Exception:
                pass
            body = str(getattr(http, "body", "") or "")
        else:
            body = str(err or "")
        low = body.lower()
        return ("credential" in low or "unauthenticated" in low
                or "accounts.google.com" in body
                or "quota" in low or "rate" in low
                or "resource_exhausted" in low
                or "کوکی ai studio باطل" in low
                or "باطل شده" in low)

    def chat_stream(self, messages, model="gemini-2.5-flash", system=None,
                    temperature=1.0, max_output_tokens=32768,
                    top_p=0.95, top_k=64, timeout=420.0):
        n = len(self._accounts)
        last_err = None
        for _attempt in range(n):
            with self._lock:
                idx = self._index
            try:
                for chunk in self._client(idx).chat_stream(
                        messages, model=model, system=system,
                        temperature=temperature,
                        max_output_tokens=max_output_tokens,
                        top_p=top_p, top_k=top_k, timeout=timeout):
                    yield chunk
                return
            except (_AisHttpError, RuntimeError) as e:
                last_err = e
                if not self._switchable(e):
                    raise
                with self._lock:
                    self._index = (idx + 1) % n
                if n > 1:
                    try:
                        self._log("[aistudio:auto] حسابِ «%s» خطا داد "
                                  "(%s) → جیمیلِ بعدی…"
                                  % (self._accounts[idx].get("label")
                                     or str(idx),
                                     str(getattr(e, "status", ""))
                                     or type(e).__name__))
                    except Exception:
                        pass
        raise RuntimeError(
            "همهٔ %d جیمیلِ حالتِ auto خطا دادند — آخرین خطا: %s"
            % (n, str(last_err or "نامشخص")[:300]))

    def chat_text(self, messages, model="gemini-2.5-flash", system=None,
                  temperature=1.0, max_output_tokens=32768,
                  top_p=0.95, top_k=64, timeout=420.0):
        last = {}
        for last in self.chat_stream(
                messages, model=model, system=system,
                temperature=temperature,
                max_output_tokens=max_output_tokens,
                top_p=top_p, top_k=top_k, timeout=timeout):
            pass
        if not (last or {}).get("text", "").strip():
            raise RuntimeError("پاسخ خالی از AI Studio دریافت شد.")
        return last["text"]

    def models(self, timeout=60.0):
        n = len(self._accounts)
        last_err = None
        for _attempt in range(n):
            with self._lock:
                idx = self._index
            try:
                return self._client(idx).models(timeout=timeout)
            except (_AisHttpError, RuntimeError) as e:
                last_err = e
                if not self._switchable(e):
                    raise
                with self._lock:
                    self._index = (idx + 1) % n
        raise RuntimeError(
            "گرفتنِ فهرستِ مدلها از هیچ‌کدام از %d جیمیل ممکن نشد — %s"
            % (n, str(last_err or "خطای نامشخص")[:300]))


def aistudio_client_for(cookie_value: str, log=print):
    raw = aistudio_normalize_cookie(cookie_value)
    if not raw:
        raise RuntimeError("کوکی AI Studio خالی است.")
    if not aistudio_supported():
        raise RuntimeError(
            "این سیستم waasolver/AI Studio را پشتیبانی نمی‌کند "
            "(فقط ۶۴بیتیِ ویندوز/لینوکس).")
    if _ais_accounts_from_auto(raw):
        key = hashlib.sha256(
            ("auto|" + raw).encode("utf-8", "ignore")).hexdigest()[:16]
        with _AIS_CLIENT_LOCK:
            c = _AIS_CLIENTS.get(key)
            if c is None:
                c = AIStudioAutoClient(raw, log=log)
                _AIS_CLIENTS[key] = c
            return c
    authuser = 0
    try:
        obj = json.loads(raw)
        if isinstance(obj, dict) and "cookie" in obj:
            authuser = _ais_int(obj.get("authuser"))
    except Exception:
        pass
    key = hashlib.sha256(
        (str(authuser) + "|" + raw).encode("utf-8", "ignore")).hexdigest()[:16]
    with _AIS_CLIENT_LOCK:
        c = _AIS_CLIENTS.get(key)
        if c is None:
            c = AIStudioClient(raw, log=log)
            _AIS_CLIENTS[key] = c
        return c


def aistudio_list_models(cookie_value: str, log=print):
    client = aistudio_client_for(cookie_value, log=log)
    return client.models()


_AIS_ABE_HELPER_SHA256 = (
    "7db2cae396465c3665f3d8e972e8b97270e05e17ae4f51f9d8fa615259bfc6fa"
)
_AIS_ABE_HELPER_ZLIB_B64 = (
    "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"
)


def _ais_win_dpapi(blob: bytes) -> bytes:
    import ctypes
    from ctypes import wintypes

    class _BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD),
                    ("pbData", ctypes.POINTER(ctypes.c_char))]

    def _mk(data):
        buf = ctypes.create_string_buffer(data, len(data))
        return _BLOB(len(data),
                     ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))

    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    crypt32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(_BLOB), ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD,
        ctypes.POINTER(_BLOB)]
    crypt32.CryptUnprotectData.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [wintypes.HLOCAL]
    kernel32.LocalFree.restype = wintypes.HLOCAL

    src = _mk(blob)
    dst = _BLOB()
    if not crypt32.CryptUnprotectData(
            ctypes.byref(src), None, None, None, None, 0,
            ctypes.byref(dst)):
        raise OSError("DPAPI/CryptUnprotectData ناموفق")
    try:
        return ctypes.string_at(dst.pbData, dst.cbData)
    finally:
        kernel32.LocalFree(dst.pbData)


def _ais_aes_gcm_decrypt(key: bytes, nonce: bytes, ct_tag: bytes) -> bytes:
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        return AESGCM(key).decrypt(nonce, ct_tag, None)
    except ImportError:
        pass
    for mod in ("Cryptodome.Cipher.AES", "Crypto.Cipher.AES"):
        try:
            AES = __import__(mod, fromlist=["AES"])
            return AES.new(key, AES.MODE_GCM, nonce=nonce).decrypt_and_verify(
                ct_tag[:-16], ct_tag[-16:])
        except ImportError:
            continue
    raise RuntimeError("کتابخانهٔ cryptography یا pycryptodome نصب نیست")


_AIS_ELEVATORS = {
    "Chrome": ("{708860E0-F641-4611-8895-7D867DD3675B}",
               ("{1BF5208B-295F-4992-B5F4-3A9BB6494838}", 5),
               ("{463ABECF-410D-407F-8AF5-0DF35A005CC8}", 5)),
    "Brave": ("{576B31AF-6369-4B6B-8560-E4B203A97A8B}",
              ("{1BF5208B-295F-4992-B5F4-3A9BB6494838}", 5),
              ("{F396861E-0C8E-4C71-8256-2FAE6D759CE9}", 5)),
    "Edge": ("{1FCBE96C-1697-43AF-9140-2897C7C69767}",
             ("{8F7B6792-784D-4047-845D-1782EFBEF205}", 8),
             ("{C9C2B807-7731-4F34-81B7-44FF7779522B}", 8)),
}


def _ais_find_chrome_exe_win() -> str:
    try:
        import winreg
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(
                        hive,
                        r"SOFTWARE\Microsoft\Windows\CurrentVersion"
                        r"\App Paths\chrome.exe") as k:
                    val, _ = winreg.QueryValueEx(k, "")
                    p = str(val or "").strip().strip('"')
                    if p and os.path.isfile(p):
                        return p
            except OSError:
                pass
    except Exception:
        pass
    for env in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        root = os.environ.get(env, "")
        if not root:
            continue
        p = os.path.join(root, "Google", "Chrome", "Application", "chrome.exe")
        if os.path.isfile(p):
            return p
    return ""


def _ais_win_abe_chrome_key(cipher: bytes) -> bytes:
    if sys.maxsize <= 2 ** 32:
        raise OSError("تزریقِ v20 فقط روی پایتون ۶۴بیتی پشتیبانی می‌شود")
    chrome_exe = _ais_find_chrome_exe_win()
    if not chrome_exe:
        raise OSError("فایلِ chrome.exe پیدا نشد")
    import ctypes
    from ctypes import wintypes
    import shutil as _sh
    import tempfile
    import zlib

    raw_dll = zlib.decompress(base64.b64decode(_AIS_ABE_HELPER_ZLIB_B64))
    if hashlib.sha256(raw_dll).hexdigest() != _AIS_ABE_HELPER_SHA256:
        raise OSError("هشِ helper مطابقت ندارد")

    td = tempfile.mkdtemp(prefix="ais_abe_")
    try:
        dll_path = os.path.join(td, "abe_helper_amd64.dll")
        out_path = os.path.join(td, "abe_key.bin")
        prof_path = os.path.join(td, "profile")
        with open(dll_path, "wb") as f:
            f.write(raw_dll)

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)

        class _STARTUPINFOW(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD), ("lpReserved", wintypes.LPWSTR),
                ("lpDesktop", wintypes.LPWSTR), ("lpTitle", wintypes.LPWSTR),
                ("dwX", wintypes.DWORD), ("dwY", wintypes.DWORD),
                ("dwXSize", wintypes.DWORD), ("dwYSize", wintypes.DWORD),
                ("dwXCountChars", wintypes.DWORD),
                ("dwYCountChars", wintypes.DWORD),
                ("dwFillAttribute", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD),
                ("wShowWindow", wintypes.WORD),
                ("cbReserved2", wintypes.WORD),
                ("lpReserved2", ctypes.POINTER(ctypes.c_byte)),
                ("hStdInput", wintypes.HANDLE),
                ("hStdOutput", wintypes.HANDLE),
                ("hStdError", wintypes.HANDLE),
            ]

        class _PROCESS_INFORMATION(ctypes.Structure):
            _fields_ = [
                ("hProcess", wintypes.HANDLE),
                ("hThread", wintypes.HANDLE),
                ("dwProcessId", wintypes.DWORD),
                ("dwThreadId", wintypes.DWORD),
            ]

        k32.CreateProcessW.argtypes = [
            wintypes.LPCWSTR, wintypes.LPWSTR, ctypes.c_void_p,
            ctypes.c_void_p, wintypes.BOOL, wintypes.DWORD,
            ctypes.c_void_p, wintypes.LPCWSTR,
            ctypes.POINTER(_STARTUPINFOW),
            ctypes.POINTER(_PROCESS_INFORMATION),
        ]
        k32.CreateProcessW.restype = wintypes.BOOL
        k32.ResumeThread.argtypes = [wintypes.HANDLE]
        k32.ResumeThread.restype = wintypes.DWORD
        k32.VirtualAllocEx.argtypes = [
            wintypes.HANDLE, ctypes.c_void_p, ctypes.c_size_t,
            wintypes.DWORD, wintypes.DWORD,
        ]
        k32.VirtualAllocEx.restype = ctypes.c_void_p
        k32.WriteProcessMemory.argtypes = [
            wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
            ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t),
        ]
        k32.WriteProcessMemory.restype = wintypes.BOOL
        k32.CreateRemoteThread.argtypes = [
            wintypes.HANDLE, ctypes.c_void_p, ctypes.c_size_t,
            ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD,
            ctypes.POINTER(wintypes.DWORD),
        ]
        k32.CreateRemoteThread.restype = wintypes.HANDLE
        k32.GetProcAddress.argtypes = [wintypes.HMODULE, ctypes.c_char_p]
        k32.GetProcAddress.restype = ctypes.c_void_p
        k32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        k32.GetModuleHandleW.restype = wintypes.HMODULE
        k32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        k32.WaitForSingleObject.restype = wintypes.DWORD
        k32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
        k32.TerminateProcess.restype = wintypes.BOOL
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        k32.CloseHandle.restype = wintypes.BOOL

        si = _STARTUPINFOW()
        si.cb = ctypes.sizeof(si)
        si.dwFlags = 0x00000001
        si.wShowWindow = 0
        pi = _PROCESS_INFORMATION()

        env = dict(os.environ)
        env["AISTUDIO2API_ABE_INPUT"] = base64.b64encode(cipher).decode("ascii")
        env["AISTUDIO2API_ABE_OUTPUT"] = out_path
        nul = chr(0)
        env_buf = ctypes.create_unicode_buffer(
            nul.join(f"{k}={v}" for k, v in env.items()) + nul + nul)
        cmd = (
            f'"{chrome_exe}" --user-data-dir="{prof_path}" '
            "--no-first-run --no-default-browser-check "
            "--disable-background-networking --disable-component-update "
            "--disable-default-apps --disable-extensions --disable-sync "
            "--disable-gpu --headless=new about:blank"
        )
        flags = 0x00000004 | 0x00000400 | 0x08000000
        if not k32.CreateProcessW(
                chrome_exe, cmd, None, None, False, flags,
                env_buf, None, ctypes.byref(si), ctypes.byref(pi)):
            raise OSError("اجرای chrome.exe ناموفق (%d)" % ctypes.get_last_error())
        try:
            k32.ResumeThread(pi.hThread)
            dll_u16 = (dll_path + nul).encode("utf-16-le")
            remote = k32.VirtualAllocEx(
                pi.hProcess, None, len(dll_u16), 0x3000, 0x04)
            if not remote:
                raise OSError("VirtualAllocEx ناموفق")
            written = ctypes.c_size_t(0)
            if not k32.WriteProcessMemory(
                    pi.hProcess, remote, dll_u16, len(dll_u16),
                    ctypes.byref(written)):
                raise OSError("WriteProcessMemory ناموفق")
            load_lib = k32.GetProcAddress(
                k32.GetModuleHandleW("kernel32.dll"), b"LoadLibraryW")
            rt = k32.CreateRemoteThread(
                pi.hProcess, None, 0, load_lib, remote, 0, None)
            if not rt:
                raise OSError("CreateRemoteThread ناموفق")
            k32.WaitForSingleObject(rt, 10000)
            k32.CloseHandle(rt)
            deadline = time.time() + 15.0
            while time.time() < deadline:
                if os.path.isfile(out_path):
                    with open(out_path, "rb") as f:
                        data = f.read()
                    if len(data) == 32 and not data.startswith(b"ERR "):
                        return data
                    if data:
                        raise OSError("helper: " + data.decode("utf-8", "replace")[:80])
                time.sleep(0.08)
            raise OSError("مهلتِ helper تمام شد")
        finally:
            try:
                k32.TerminateProcess(pi.hProcess, 0)
                k32.WaitForSingleObject(pi.hProcess, 3000)
            except Exception:
                pass
            try:
                k32.CloseHandle(pi.hThread)
                k32.CloseHandle(pi.hProcess)
            except Exception:
                pass
    finally:
        _sh.rmtree(td, ignore_errors=True)


def _ais_win_com_elevator(clsid_str, iid_str, slot, cipher):
    import ctypes
    from ctypes import wintypes
    import uuid as _uuid

    class _GUID(ctypes.Structure):
        _fields_ = [("Data1", ctypes.c_ulong),
                    ("Data2", ctypes.c_ushort),
                    ("Data3", ctypes.c_ushort),
                    ("Data4", ctypes.c_ubyte * 8)]

    def _guid(s):
        return _GUID.from_buffer_copy(_uuid.UUID(s).bytes_le)

    ole32 = ctypes.WinDLL("ole32")
    oleaut32 = ctypes.WinDLL("oleaut32")
    ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, wintypes.DWORD]
    ole32.CoInitializeEx.restype = ctypes.c_long
    com_init = False
    try:
        hr_ci = ole32.CoInitializeEx(None, 2)
        com_init = hr_ci in (0, 1)
    except Exception:
        pass
    clsid = _guid(clsid_str)
    iid = _guid(iid_str)
    ptr = ctypes.c_void_p()
    ole32.CoCreateInstance.argtypes = [
        ctypes.POINTER(_GUID), ctypes.c_void_p, ctypes.c_ulong,
        ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p)]
    ole32.CoCreateInstance.restype = ctypes.c_long
    hr = ole32.CoCreateInstance(
        ctypes.byref(clsid), None, 4, ctypes.byref(iid), ctypes.byref(ptr))
    if hr != 0 or not ptr.value:
        if com_init:
            try:
                ole32.CoUninitialize()
            except Exception:
                pass
        raise OSError("سرویسِ Elevation در دسترس نیست (0x%08X)"
                      % (hr & 0xFFFFFFFF))
    try:
        ole32.CoSetProxyBlanket.argtypes = [
            ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong,
            ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong,
            ctypes.c_void_p, ctypes.c_ulong]
        ole32.CoSetProxyBlanket(ptr, 0xFFFFFFFF, 0, None, 4, 3, None, 0x40)
        oleaut32.SysAllocStringByteLen.argtypes = [
            ctypes.c_char_p, ctypes.c_uint]
        oleaut32.SysAllocStringByteLen.restype = ctypes.c_void_p
        oleaut32.SysStringByteLen.argtypes = [ctypes.c_void_p]
        oleaut32.SysStringByteLen.restype = ctypes.c_uint
        oleaut32.SysFreeString.argtypes = [ctypes.c_void_p]
        in_bstr = oleaut32.SysAllocStringByteLen(cipher, len(cipher))
        out_bstr = ctypes.c_void_p()
        com_err = ctypes.c_ulong()
        vtbl_addr = ctypes.cast(
            ptr.value, ctypes.POINTER(ctypes.c_void_p)).contents.value
        vtable = (ctypes.c_void_p * 16).from_address(vtbl_addr)
        decrypt = ctypes.WINFUNCTYPE(
            ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(ctypes.c_ulong))(vtable[slot])
        hr = decrypt(ptr.value, in_bstr, ctypes.byref(out_bstr),
                     ctypes.byref(com_err))
        if hr != 0:
            oleaut32.SysFreeString(in_bstr)
            raise OSError("DecryptData ناموفق (0x%08X)"
                          % (hr & 0xFFFFFFFF))
        if not out_bstr.value:
            oleaut32.SysFreeString(in_bstr)
            raise OSError("DecryptData خروجیِ خالی")
        n = oleaut32.SysStringByteLen(out_bstr)
        out = ctypes.string_at(out_bstr.value, n)
        oleaut32.SysFreeString(in_bstr)
        oleaut32.SysFreeString(out_bstr)
        return out
    finally:
        try:
            vtbl_addr = ctypes.cast(
                ptr.value, ctypes.POINTER(ctypes.c_void_p)).contents.value
            vtable = (ctypes.c_void_p * 16).from_address(vtbl_addr)
            rel = ctypes.WINFUNCTYPE(
                ctypes.c_ulong, ctypes.c_void_p)(vtable[2])
            rel(ptr.value)
        except Exception:
            pass
        if com_init:
            try:
                ole32.CoUninitialize()
            except Exception:
                pass


def _ais_chromium_keys_win(user_data: str, label: str = "") -> list:
    import base64 as _b64
    p = os.path.join(user_data, "Local State")
    with open(p, "r", encoding="utf-8") as f:
        st = json.load(f)
    oc = st.get("os_crypt") or {}
    keys = []
    abe_err = None
    abe = oc.get("app_bound_encrypted_key", "")
    if abe:
        raw = _b64.b64decode(abe)
        if raw[:4] == b"APPB":
            if label == "Chrome":
                try:
                    k = _ais_win_abe_chrome_key(raw[4:])
                    if len(k) >= 32:
                        keys.append(k[:32])
                except OSError as e:
                    abe_err = e
            if not keys:
                conf = _AIS_ELEVATORS.get(label)
                if conf:
                    clsid = conf[0]
                    for iid_str, slot in conf[1:]:
                        try:
                            key = _ais_win_com_elevator(
                                clsid, iid_str, slot, raw[4:])
                            if len(key) >= 32:
                                keys.append(key[:32])
                                break
                        except OSError as e:
                            if abe_err is None:
                                abe_err = e
    enc = oc.get("encrypted_key", "")
    if enc:
        raw = _b64.b64decode(enc)
        if raw[:5] == b"DPAPI":
            try:
                keys.append(_ais_win_dpapi(raw[5:]))
            except OSError:
                pass
        elif raw and raw not in keys:
            keys.append(raw)
    if not keys:
        if abe_err is not None:
            raise OSError("v20: %s" % str(abe_err)[:80])
        raise OSError("هیچ کلیدی در Local State نیست")
    return keys


def _ais_dec_win(value: bytes, key: bytes, host_key: str = "",
                 strip_v20_hash: bool = True) -> str:
    if value[:3] in (b"v10", b"v11", b"v20"):
        plain = _ais_aes_gcm_decrypt(key, value[3:15], value[15:])
        if value[:3] == b"v20" and strip_v20_hash and len(plain) > 32:
            if host_key:
                h = hashlib.sha256(host_key.encode("utf-8")).digest()
                if plain[:32] == h:
                    plain = plain[32:]
            else:
                plain = plain[32:]
        return plain.decode("utf-8", "replace")
    return value.decode("utf-8", "replace")


def _ais_copy_sqlite(src: str, dst: str) -> bool:
    import shutil as _sh
    if not os.path.isfile(src):
        return False
    try:
        _sh.copyfile(src, dst)
        copied = True
    except Exception:
        copied = False
    if not copied and os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.CreateFileW.argtypes = [
                wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD,
                wintypes.HANDLE]
            k32.CreateFileW.restype = wintypes.HANDLE
            k32.ReadFile.argtypes = [
                wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
                ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
            k32.ReadFile.restype = wintypes.BOOL
            k32.CloseHandle.argtypes = [wintypes.HANDLE]
            k32.CloseHandle.restype = wintypes.BOOL
            h = k32.CreateFileW(
                src, 0x80000000, 0x07, None, 3, 0x08000000, None)
            invalid = ctypes.c_void_p(-1).value
            if h and h != invalid:
                try:
                    buf = ctypes.create_string_buffer(65536)
                    rd = wintypes.DWORD(0)
                    with open(dst, "wb") as out_f:
                        while k32.ReadFile(
                                h, buf, 65536, ctypes.byref(rd), None):
                            if rd.value == 0:
                                break
                            out_f.write(buf.raw[:rd.value])
                    copied = True
                finally:
                    k32.CloseHandle(h)
        except Exception:
            pass
    if not copied:
        return False
    for suffix in ("-wal", "-shm"):
        if os.path.isfile(src + suffix):
            try:
                _sh.copyfile(src + suffix, dst + suffix)
            except Exception:
                pass
    return True


def _ais_natural_key(name: str):
    parts = re.split(r"(\d+)", str(name or "").lower())
    return [(0, int(p)) if p.isdigit() else (1, p) for p in parts if p]


def _ais_chromium_dbs(user_data: str) -> list:
    import glob as _glob
    if not os.path.isdir(user_data):
        return []
    dbs = []
    for pat in (os.path.join(user_data, "*", "Network", "Cookies"),
                os.path.join(user_data, "*", "Cookies")):
        for p in sorted(_glob.glob(pat), key=_ais_natural_key):
            if os.path.isfile(p) and p not in dbs:
                dbs.append(p)
    return dbs


def _ais_chromium_profile_meta(pdir: str) -> tuple:
    prefs = os.path.join(pdir, "Preferences")
    accounts = []
    langs = ""
    if not os.path.isfile(prefs):
        return accounts, langs
    try:
        with open(prefs, "r", encoding="utf-8") as f:
            st = json.load(f)
        accs = st.get("account_info")
        if isinstance(accs, list):
            seen_g = set()
            for a in accs:
                if not isinstance(a, dict):
                    continue
                gaia = str(a.get("gaia") or "").strip()
                em = str(a.get("email") or "").strip()
                if gaia and gaia not in seen_g:
                    seen_g.add(gaia)
                    accounts.append((gaia, em))
                elif "@" in em and not gaia:
                    accounts.append(("", em))
        intl = st.get("intl") or {}
        if isinstance(intl, dict):
            langs = str(intl.get("accept_languages")
                        or intl.get("selected_languages") or "").strip()
    except Exception:
        pass
    return accounts, langs


def _ais_chromium_emails(user_data: str) -> dict:
    out = {}
    try:
        entries = os.listdir(user_data)
    except Exception:
        return out
    for prof in entries:
        accs, _langs = _ais_chromium_profile_meta(
            os.path.join(user_data, prof))
        for _gaia, em in accs:
            if "@" in em:
                out[prof] = em
                break
    return out


def _ais_accept_lang_header(langs: str) -> str:
    items = [x.strip() for x in str(langs or "").split(",") if x.strip()]
    if not items:
        return "en-US,en;q=0.9"
    expanded = []
    for idx, lang in enumerate(items):
        if lang not in expanded:
            expanded.append(lang)
        base = lang.split("-", 1)[0].strip()
        if base in ("x", "i", ""):
            continue
        nxt = items[idx + 1].split("-", 1)[0].strip() if idx + 1 < len(items) else ""
        if nxt != base and base not in expanded:
            expanded.append(base)
    parts = [expanded[0]]
    q = 9
    for lang in expanded[1:]:
        parts.append(f"{lang};q=0.{q}")
        if q > 1:
            q -= 1
    return ",".join(parts)


def _ais_hpke_open(sk_r, enc_ct_b64url: str) -> str:
    import hmac
    import struct
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import x25519
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    def _hkdf_ext(salt: bytes, ikm: bytes) -> bytes:
        return hmac.new(salt or (b"\x00" * 32), ikm, hashlib.sha256).digest()

    def _hkdf_exp(prk: bytes, info: bytes, length: int) -> bytes:
        t = b""
        okm = b""
        i = 1
        while len(okm) < length:
            t = hmac.new(prk, t + info + bytes([i]), hashlib.sha256).digest()
            okm += t
            i += 1
        return okm[:length]

    def _lbl_ext(salt: bytes, label: bytes, ikm: bytes, suite: bytes) -> bytes:
        return _hkdf_ext(salt, b"HPKE-v1" + suite + label + ikm)

    def _lbl_exp(prk: bytes, label: bytes, info: bytes, n: int, suite: bytes) -> bytes:
        return _hkdf_exp(
            prk, struct.pack(">H", n) + b"HPKE-v1" + suite + label + info, n)

    s = str(enc_ct_b64url or "").strip()
    blob = base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
    enc, ct = blob[:32], blob[32:]
    pk_r = sk_r.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    dh = sk_r.exchange(x25519.X25519PublicKey.from_public_bytes(enc))
    suite_kem = b"KEM" + struct.pack(">H", 0x0020)
    eae_prk = _lbl_ext(b"", b"eae_prk", dh, suite_kem)
    shared = _lbl_exp(eae_prk, b"shared_secret", enc + pk_r, 32, suite_kem)
    suite_hpke = b"HPKE" + struct.pack(">HHH", 0x0020, 0x0001, 0x0001)
    psk_h = _lbl_ext(b"", b"psk_id_hash", b"", suite_hpke)
    info_h = _lbl_ext(b"", b"info_hash", b"", suite_hpke)
    ks_ctx = b"\x00" + psk_h + info_h
    secret = _lbl_ext(shared, b"secret", b"", suite_hpke)
    key = _lbl_exp(secret, b"key", ks_ctx, 16, suite_hpke)
    nonce = _lbl_exp(secret, b"base_nonce", ks_ctx, 12, suite_hpke)
    return AESGCM(key).decrypt(nonce, ct, b"").decode("utf-8")


def _ais_pb_bytes(num: int, val: bytes) -> bytes:
    return _ais_varint((num << 3) | 2) + _ais_varint(len(val)) + val


def _ais_pb_varint(num: int, val: int) -> bytes:
    return _ais_varint(num << 3) + _ais_varint(val)


def _ais_tink_hpke_keyset(pub_bytes: bytes) -> bytes:
    params = (_ais_pb_varint(1, 1) + _ais_pb_varint(2, 1)
              + _ais_pb_varint(3, 1))
    hpke_pk = (_ais_pb_varint(1, 0) + _ais_pb_bytes(2, params)
               + _ais_pb_bytes(3, pub_bytes))
    kd = (_ais_pb_bytes(1, b"type.googleapis.com/google.crypto.tink.HpkePublicKey")
          + _ais_pb_bytes(2, hpke_pk) + _ais_pb_varint(3, 3))
    key = (_ais_pb_bytes(1, kd) + _ais_pb_varint(2, 1)
           + _ais_pb_varint(3, 1) + _ais_pb_varint(4, 3))
    return _ais_pb_varint(1, 1) + _ais_pb_bytes(2, key)


_AIS_NCRYPT_LOCK = threading.Lock()


def _ais_ncrypt_sign_assertion(binding_key: bytes, challenge: str,
                               ephem_pub: bytes) -> str:
    import ctypes
    import struct
    from ctypes import wintypes
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    ncrypt = ctypes.WinDLL("ncrypt.dll")
    ncrypt.NCryptOpenStorageProvider.argtypes = [
        ctypes.POINTER(ctypes.c_void_p), wintypes.LPCWSTR, wintypes.DWORD]
    ncrypt.NCryptImportKey.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, wintypes.LPCWSTR, ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p, wintypes.DWORD,
        wintypes.DWORD]
    ncrypt.NCryptExportKey.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, wintypes.LPCWSTR, ctypes.c_void_p,
        ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
        wintypes.DWORD]
    ncrypt.NCryptSignHash.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD,
        ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
        wintypes.DWORD]
    ncrypt.NCryptFreeObject.argtypes = [ctypes.c_void_p]

    b64u = lambda b: base64.urlsafe_b64encode(b).decode("ascii").rstrip("=")
    with _AIS_NCRYPT_LOCK:
        prov = ctypes.c_void_p()
        st = ncrypt.NCryptOpenStorageProvider(
            ctypes.byref(prov), "Microsoft Platform Crypto Provider", 0)
        if st != 0:
            raise OSError("NCryptOpenStorageProvider: %d" % st)
        kh = ctypes.c_void_p()
        try:
            buf = (ctypes.c_ubyte * len(binding_key))(*binding_key)
            st = ncrypt.NCryptImportKey(
                prov, None, "OpaqueKeyBlob", None, ctypes.byref(kh),
                buf, len(binding_key), 0x40)
            if st != 0:
                raise OSError("NCryptImportKey: %d" % st)
            sz = wintypes.DWORD(0)
            st = ncrypt.NCryptExportKey(
                kh, None, "ECCPUBLICBLOB", None, None, 0,
                ctypes.byref(sz), 0)
            if st != 0:
                raise OSError("NCryptExportKey(size): %d" % st)
            out = (ctypes.c_ubyte * sz.value)()
            st = ncrypt.NCryptExportKey(
                kh, None, "ECCPUBLICBLOB", None, out, sz.value,
                ctypes.byref(sz), 0)
            if st != 0:
                raise OSError("NCryptExportKey: %d" % st)
            blob = bytes(out[:sz.value])
            if len(blob) != 72 or struct.unpack("<I", blob[4:8])[0] != 32:
                raise OSError("ECCPUBLICBLOB نامعتبر")
            spki = ec.EllipticCurvePublicNumbers(
                int.from_bytes(blob[8:40], "big"),
                int.from_bytes(blob[40:72], "big"),
                ec.SECP256R1(),
            ).public_key().public_bytes(
                serialization.Encoding.DER,
                serialization.PublicFormat.SubjectPublicKeyInfo,
            )
            h_json = json.dumps(
                {"alg": "ES256", "typ": "jwt",
                 "schema": "DEVICE_BOUND_SESSION_CREDENTIALS_ASSERTION"},
                separators=(",", ":")).encode("utf-8")
            p_json = json.dumps({
                "sub": "77185425430.apps.googleusercontent.com",
                "aud": "https://accounts.google.com/accountmanager",
                "jti": challenge,
                "iss": b64u(hashlib.sha256(spki).digest()),
                "namespace": "TokenBinding",
                "ephemeral_key": {
                    "kty": "type.googleapis.com/google.crypto.tink.EciesAeadHkdfPublicKey",
                    "TinkKeysetPublicKeyInfo": b64u(_ais_tink_hpke_keyset(ephem_pub)),
                },
            }, separators=(",", ":")).encode("utf-8")
            signing_input = (b64u(h_json) + "." + b64u(p_json)).encode("ascii")
            digest = hashlib.sha256(signing_input).digest()
            dbuf = (ctypes.c_ubyte * 32)(*digest)
            ssz = wintypes.DWORD(0)
            st = ncrypt.NCryptSignHash(
                kh, None, dbuf, 32, None, 0, ctypes.byref(ssz), 0x40)
            if st != 0:
                raise OSError("NCryptSignHash(size): %d" % st)
            sout = (ctypes.c_ubyte * ssz.value)()
            st = ncrypt.NCryptSignHash(
                kh, None, dbuf, 32, sout, ssz.value, ctypes.byref(ssz), 0x40)
            if st != 0:
                raise OSError("NCryptSignHash: %d" % st)
            return signing_input.decode("ascii") + "." + b64u(bytes(sout[:ssz.value]))
        finally:
            if kh.value:
                ncrypt.NCryptFreeObject(kh)
            if prov.value:
                ncrypt.NCryptFreeObject(prov)


def _ais_multilogin_cookies(gaia_id: str, refresh_token: str,
                            binding_key: bytes, ua: str,
                            accept_lang: str) -> dict:
    url = ("https://accounts.google.com/oauth/multilogin"
           "?source=ChromiumAccountReconcilorDice&reuseCookies=0")

    def _post_ml(auth_val: str) -> dict:
        hdrs = {
            "Authorization": auth_val,
            "Content-Type": "application/x-www-form-urlencoded",
            "Sec-Fetch-Site": "none",
            "Sec-Fetch-Mode": "no-cors",
            "Sec-Fetch-Dest": "empty",
            "User-Agent": ua,
            "Accept-Language": accept_lang,
        }
        req = urllib.request.Request(url, data=b" ", headers=hdrs, method="POST")
        raw = ""
        for _try in range(2):
            try:
                with urllib.request.urlopen(req, timeout=25) as r:
                    raw = r.read().decode("utf-8", "replace")
                break
            except urllib.error.HTTPError as e:
                raw = e.read().decode("utf-8", "replace")
                break
            except Exception:
                if _try == 0:
                    time.sleep(0.3)
                    continue
                raise
        txt = raw.lstrip()
        if txt.startswith(")]}'"):
            txt = txt[4:].lstrip()
        return json.loads(txt or "{}")

    if not binding_key:
        res = _post_ml(f"MultiBearer {refresh_token}:{gaia_id}")
        if res.get("status") != "OK":
            return {}
        jar = {}
        for c in res.get("cookies") or []:
            if isinstance(c, dict) and c.get("name") and c.get("value"):
                jar[str(c["name"])] = str(c["value"])
        return jar

    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import x25519

    def _multi_oauth(assertion: str) -> str:
        acc = (_ais_pb_bytes(1, gaia_id.encode("utf-8"))
               + _ais_pb_bytes(2, refresh_token.encode("utf-8"))
               + _ais_pb_bytes(3, assertion.encode("utf-8")))
        return "MultiOAuth " + base64.urlsafe_b64encode(
            _ais_pb_bytes(1, acc)).decode("ascii").rstrip("=")

    res1 = _post_ml(_multi_oauth("DBSC_CHALLENGE_IF_REQUIRED"))
    challenge = ""
    for fa in (res1.get("failed_accounts") or []):
        if isinstance(fa, dict):
            ch = ((fa.get("token_binding_retry_response") or {}).get("challenge")
                  or "")
            if ch:
                challenge = str(ch)
                break
    if res1.get("status") != "RETRY" or not challenge:
        return {}

    sk_e = x25519.X25519PrivateKey.generate()
    ephem_pub = sk_e.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    assertion = _ais_ncrypt_sign_assertion(binding_key, challenge, ephem_pub)
    res2 = _post_ml(_multi_oauth(assertion))
    if res2.get("status") != "OK":
        return {}
    jar = {}
    for c in res2.get("cookies") or []:
        if isinstance(c, dict) and c.get("name") and c.get("value"):
            try:
                jar[str(c["name"])] = _ais_hpke_open(sk_e, str(c["value"]))
            except Exception:
                pass
    return jar


def _ais_win_webdata_accounts(label: str, user_data: str, keys: list) -> tuple:
    import sqlite3
    import tempfile
    from concurrent.futures import ThreadPoolExecutor

    if not keys or not os.path.isdir(user_data):
        return [], set()

    major = "135"
    try:
        lv_path = os.path.join(user_data, "Last Version")
        if os.path.isfile(lv_path):
            with open(lv_path, "r", encoding="utf-8") as f:
                m = re.match(r"(\d+)", f.read().strip())
                if m:
                    major = m.group(1)
    except Exception:
        pass
    ua = (f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          f"(KHTML, like Gecko) Chrome/{major}.0.0.0 Safari/537.36")

    try:
        entries = sorted(os.listdir(user_data), key=_ais_natural_key)
    except Exception:
        return [], set()

    tasks = []
    for prof in entries:
        pdir = os.path.join(user_data, prof)
        wd = os.path.join(pdir, "Web Data")
        if not os.path.isdir(pdir) or not os.path.isfile(wd):
            continue
        meta_accs, langs = _ais_chromium_profile_meta(pdir)
        email_by_gaia = {g: em for g, em in meta_accs if g and "@" in em}
        accept_lang = _ais_accept_lang_header(langs)
        tmp = os.path.join(
            tempfile.gettempdir(),
            "ais_wd_%d_%d.sqlite" % (os.getpid(), abs(hash(wd)) % 10 ** 8))
        if not _ais_copy_sqlite(wd, tmp):
            continue
        rows = []
        try:
            con = sqlite3.connect(tmp)
            try:
                rows = con.execute(
                    "SELECT service, encrypted_token, binding_key "
                    "FROM token_service WHERE service LIKE 'AccountId-%'"
                ).fetchall()
            finally:
                con.close()
        except Exception:
            rows = []
        finally:
            for sfx in ("", "-wal", "-shm"):
                try:
                    os.remove(tmp + sfx)
                except OSError:
                    pass
        for svc, et, bk in rows:
            gaia = str(svc or "").replace("AccountId-", "", 1).strip()
            if not gaia or not et:
                continue
            token = ""
            for k in keys:
                try:
                    t = _ais_dec_win(bytes(et), k, strip_v20_hash=False)
                    if t:
                        token = t
                        break
                except Exception:
                    continue
            if not token:
                continue
            email = email_by_gaia.get(gaia) or prof
            tasks.append((prof, email, gaia, token,
                          bytes(bk) if bk else b"", accept_lang))

    if not tasks:
        return [], set()

    def _fetch(item):
        prof, email, gaia, token, bk, al = item
        try:
            jar = _ais_multilogin_cookies(gaia, token, bk, ua, al)
        except Exception:
            return None
        if not all(k in jar for k in ("SAPISID", "__Secure-1PSID")):
            return None
        if "__Secure-3PSID" not in jar:
            return None
        header = "; ".join(f"{k}={v}" for k, v in jar.items())
        return prof, {
            "label": f"{label} — {email}",
            "authuser": 0,
            "cookie": header,
        }

    out = []
    covered_profs = set()
    with ThreadPoolExecutor(max_workers=min(4, len(tasks))) as pool:
        for res in pool.map(_fetch, tasks):
            if res is not None:
                prof, acc = res
                covered_profs.add(prof)
                out.append(acc)
    return out, covered_profs


def _ais_browser_accounts(label: str, user_data: str, keys: list,
                          emails: dict, dec, skip_profiles=None) -> list:
    import sqlite3
    import tempfile
    out = []
    skip = set(skip_profiles or ())
    if not keys:
        return []
    for db in _ais_chromium_dbs(user_data):
        try:
            prof = db
            for _ in range(3):
                prof = os.path.dirname(prof)
                if os.path.dirname(prof) == user_data:
                    prof = os.path.basename(prof)
                    break
            else:
                prof = os.path.basename(os.path.dirname(os.path.dirname(db)))
            if prof in skip:
                continue
            tmp = os.path.join(tempfile.gettempdir(),
                               "ais_ck_%d.sqlite" % (abs(hash(db)) % 10 ** 8))
            if not _ais_copy_sqlite(db, tmp):
                continue
            try:
                con = sqlite3.connect(tmp)
                try:
                    rows = con.execute(
                        "SELECT host_key, name, encrypted_value, value "
                        "FROM cookies WHERE host_key LIKE '%.google.com' "
                        "OR host_key = 'google.com'").fetchall()
                finally:
                    con.close()
            finally:
                for sfx in ("", "-wal", "-shm"):
                    try:
                        os.remove(tmp + sfx)
                    except OSError:
                        pass
            for key in keys:
                jar = {}
                for host, name, ev, val in rows:
                    v = ""
                    if val:
                        v = str(val)
                    elif ev:
                        try:
                            v = dec(bytes(ev), key, str(host or ""))
                        except Exception:
                            continue
                    if v:
                        jar[name] = v
                if not all(k in jar for k in ("SAPISID", "__Secure-1PSID")):
                    continue
                if "__Secure-3PSID" not in jar:
                    continue
                header = "; ".join(f"{k}={v}" for k, v in jar.items())
                if header not in [a["cookie"] for a in out]:
                    out.append({
                        "label": "%s — %s"
                                 % (label, emails.get(prof) or prof),
                        "authuser": 0, "cookie": header})
                break
        except Exception:
            continue
    return out


def _ais_ff_scan_profile(label: str, pdir: str) -> list:
    import sqlite3
    import tempfile
    db = os.path.join(pdir, "cookies.sqlite")
    if not os.path.isfile(db):
        return []
    try:
        tmp = os.path.join(tempfile.gettempdir(),
                           "ais_ff_%d.sqlite" % (abs(hash(db)) % 10 ** 8))
        if not _ais_copy_sqlite(db, tmp):
            return []
        try:
            con = sqlite3.connect(tmp)
            try:
                rows = con.execute(
                    "SELECT name, value FROM moz_cookies "
                    "WHERE host LIKE '%.google.com'").fetchall()
            finally:
                con.close()
        finally:
            for sfx in ("", "-wal", "-shm"):
                try:
                    os.remove(tmp + sfx)
                except OSError:
                    pass
        jar = {str(n): str(v) for n, v in rows if v}
        if not all(k in jar for k in ("SAPISID", "__Secure-1PSID",
                                      "__Secure-3PSID")):
            return []
        header = "; ".join(f"{k}={v}" for k, v in jar.items())
        return [{"label": "%s — %s" % (label, os.path.basename(
            pdir.rstrip("/\\"))), "authuser": 0, "cookie": header}]
    except Exception:
        return []


def _ais_own_ff_accounts() -> list:
    import glob as _glob
    base = os.environ.get("MANGA_AISTUDIO_HOME") or os.path.join(
        os.path.expanduser("~"), ".cache", "manga_waasolver")
    root = os.path.join(base, "browser_profile")
    if not os.path.isdir(root):
        return []
    out = []
    seen = set()
    for pat in (os.path.join(root, "cookies.sqlite"),
                os.path.join(root, "*", "cookies.sqlite"),
                os.path.join(root, "*", "*", "cookies.sqlite")):
        for db in _glob.glob(pat):
            pdir = os.path.dirname(db)
            if pdir in seen:
                continue
            seen.add(pdir)
            out += _ais_ff_scan_profile("مرورگرِ اپ", pdir)
    return out


def _ais_firefox_accounts() -> list:
    import configparser
    system = platform.system()
    if system == "Windows":
        root = os.path.join(os.environ.get("APPDATA", ""),
                            "Mozilla", "Firefox")
    elif system == "Darwin":
        root = os.path.expanduser(
            "~/Library/Application Support/Firefox")
    else:
        root = os.path.expanduser("~/.mozilla/firefox")
    ini = os.path.join(root, "profiles.ini")
    if not os.path.isfile(ini):
        return []
    cp = configparser.ConfigParser()
    try:
        cp.read(ini, encoding="utf-8")
    except Exception:
        return []
    out = []
    for sec in cp.sections():
        if not sec.lower().startswith("profile"):
            continue
        path = cp.get(sec, "Path", fallback="")
        if not path:
            continue
        pdir = os.path.join(root, path) \
            if cp.get(sec, "IsRelative", fallback="1") == "1" else path
        out += _ais_ff_scan_profile("Firefox", pdir)
    return out


def aistudio_system_accounts():
    if _ais_is_android():
        return []
    system = (platform.system() or "").lower()
    if system != "windows":
        return []
    out = []
    if system == "windows":
        local = os.environ.get("LOCALAPPDATA", "")
        cands = []
        if local:
            cands = [
                ("Chrome", os.path.join(local, "Google", "Chrome",
                                        "User Data")),
                ("Edge", os.path.join(local, "Microsoft", "Edge",
                                      "User Data")),
                ("Brave", os.path.join(local, "BraveSoftware",
                                       "Brave-Browser", "User Data")),
                ("Chromium", os.path.join(local, "Chromium", "User Data")),
            ]
        for label, ud in cands:
            if not os.path.isdir(ud):
                continue
            try:
                keys = _ais_chromium_keys_win(ud, label)
            except OSError as e:
                print("[aistudio] %s: %s — از مرورگرِ اپ یا افزونه استفاده کن."
                      % (label, str(e)[:80]))
                continue
            except Exception as e:
                print("[aistudio] %s: %s" % (label, str(e)[:80]))
                continue
            wd_accs, covered = _ais_win_webdata_accounts(label, ud, keys)
            out += wd_accs
            emails = _ais_chromium_emails(ud)
            out += _ais_browser_accounts(label, ud, keys, emails,
                                         _ais_dec_win, skip_profiles=covered)
    try:
        out += _ais_firefox_accounts()
    except Exception:
        pass
    try:
        out += _ais_own_ff_accounts()
    except Exception:
        pass
    uniq = []
    seen = set()
    for a in out:
        if a["cookie"] not in seen:
            seen.add(a["cookie"])
            uniq.append(a)
    return uniq


def _ais_browser_profile_dir() -> str:
    try:
        base = os.environ.get("MANGA_AISTUDIO_HOME") or os.path.join(
            os.path.expanduser("~"), ".cache", "manga_waasolver")
        p = os.path.join(base, "browser_profile")
        return p
    except Exception:
        return ""


def _ais_browser_binaries() -> list:
    system = (platform.system() or "").lower()
    out = []
    if system == "windows":
        seen = set()
        for env in ("PROGRAMFILES", "PROGRAMFILES(X86)",
                    "LOCALAPPDATA"):
            r = os.environ.get(env, "")
            if not r:
                continue
            for exe, sub in (("chrome.exe",
                              os.path.join("Google", "Chrome",
                                           "Application")),
                             ("msedge.exe",
                              os.path.join("Microsoft", "Edge",
                                           "Application")),
                             ("brave.exe",
                              os.path.join("BraveSoftware",
                                           "Brave-Browser", "Application")),
                             ("chrome.exe",
                              os.path.join("Chromium", "Application"))):
                p = os.path.join(r, sub, exe)
                if os.path.isfile(p) and p not in seen:
                    seen.add(p)
                    out.append(p)
    else:
        for n in ("google-chrome", "google-chrome-stable", "chromium",
                  "chromium-browser", "microsoft-edge",
                  "microsoft-edge-stable", "brave-browser", "vivaldi"):
            try:
                import shutil as _sh
                p = _sh.which(n)
            except Exception:
                p = None
            if p and os.path.isfile(p) and p not in out:
                out.append(p)
    return out


class _AisCdp:
    def __init__(self, ws_url: str):
        import base64 as _b64
        import struct as _st
        self._st = _st
        self._b64 = _b64
        self._id = 0
        parts = urllib.parse.urlsplit(ws_url)
        host = parts.hostname or "127.0.0.1"
        port = parts.port or 80
        self.sock = socket.create_connection((host, port), timeout=10)
        key = _b64.b64encode(os.urandom(16)).decode()
        path = parts.path + ("?" + parts.query if parts.query else "")
        req = ("GET %s HTTP/1.1\r\nHost: %s:%d\r\n"
               "Upgrade: websocket\r\nConnection: Upgrade\r\n"
               "Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n"
               "\r\n" % (path, host, port, key))
        self.sock.sendall(req.encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise RuntimeError("CDP handshake failed")
            buf += chunk
        if b"101" not in buf.split(b"\r\n", 1)[0]:
            raise RuntimeError("CDP websocket rejected")

    def send(self, obj: dict):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        head = bytearray([0x81])
        n = len(data)
        mask = os.urandom(4)
        if n < 126:
            head.append(0x80 | n)
        elif n < 65536:
            head.append(0x80 | 126)
            head += self._st.pack(">H", n)
        else:
            head.append(0x80 | 127)
            head += self._st.pack(">Q", n)
        head += mask
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        self.sock.sendall(bytes(head) + masked)

    def recv(self, timeout=10.0):
        self.sock.settimeout(timeout)
        buf = b""
        while True:
            head = self._recv_exact(2)
            opcode = head[0] & 0x0F
            n = head[1] & 0x7F
            if n == 126:
                n = self._st.unpack(
                    ">H", self._recv_exact(2))[0]
            elif n == 127:
                n = self._st.unpack(
                    ">Q", self._recv_exact(8))[0]
            if head[1] & 0x80:
                self._recv_exact(4)
            payload = self._recv_exact(n) if n else b""
            if opcode in (0x1, 0x2):
                buf += payload
                if opcode == 0x1:
                    return buf.decode("utf-8", "replace")
            elif opcode == 0x8:
                raise RuntimeError("CDP socket closed")
            elif opcode in (0x9, 0xA):
                continue

    def _recv_exact(self, n: int) -> bytes:
        out = b""
        while len(out) < n:
            chunk = self.sock.recv(n - len(out))
            if not chunk:
                raise RuntimeError("CDP socket closed")
            out += chunk
        return out

    def call(self, method: str, params=None, timeout=30.0):
        self._id += 1
        mid = self._id
        self.send({"id": mid, "method": method,
                   "params": params or {}})
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                msg = self.recv(timeout=max(1.0, deadline - time.time()))
            except Exception:
                raise RuntimeError("CDP timeout: %s" % method)
            try:
                obj = json.loads(msg)
            except Exception:
                continue
            if obj.get("id") == mid:
                if "error" in obj:
                    raise RuntimeError("CDP %s: %s"
                                       % (method, obj["error"]))
                return obj.get("result", {})
        raise RuntimeError("CDP timeout: %s" % method)

    def close(self):
        try:
            self.sock.close()
        except Exception:
            pass


def _ais_cdp_page_ws(port: int, timeout=25.0) -> str:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            req = urllib.request.Request(
                "http://127.0.0.1:%d/json" % port,
                headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=3) as r:
                pages = json.loads(r.read().decode("utf-8", "replace"))
            for p in pages:
                if p.get("type") == "page" and p.get("webSocketDebuggerUrl"):
                    return p["webSocketDebuggerUrl"]
        except Exception:
            pass
        time.sleep(0.5)
    raise RuntimeError("پنجرهٔ دیباگِ مرورگر پیدا نشد")


def _ais_cdp_cookies(cdp) -> dict:
    res = cdp.call("Network.getAllCookies", timeout=15)
    jar = {}
    for c in res.get("cookies", []):
        dom = str(c.get("domain") or "").lower().lstrip(".")
        if dom == "google.com" or dom.endswith(".google.com"):
            name = str(c.get("name") or "")
            val = str(c.get("value") or "")
            if name and val:
                jar[name] = val
    return jar


def _ais_cdp_eval(cdp, expr: str, timeout=20.0):
    res = cdp.call("Runtime.evaluate",
                   {"expression": expr,
                    "returnByValue": True,
                    "awaitPromise": False},
                   timeout=timeout)
    try:
        return res.get("result", {}).get("value")
    except Exception:
        return None


def _ais_cdp_wait_login(cdp, timeout=1800.0, log=print):
    deadline = time.time() + timeout
    while time.time() < deadline:
        jar = _ais_cdp_cookies(cdp)
        if "SAPISID" in jar and ("__Secure-1PSID" in jar
                                or "__Secure-3PSID" in jar):
            return jar
        time.sleep(3.0)
    return {}


def aistudio_browser_login(log=print, url: str = "") -> list:
    if _ais_is_android():
        raise RuntimeError("این قابلیت فقط رویِ PC است.")
    bins = _ais_browser_binaries()
    if not bins:
        raise RuntimeError(
            "کروم/اج/کرومیوم رویِ سیستم پیدا نشد — نصب کن یا از "
            "افزونهٔ کوکی استفاده کن.")
    binary = bins[0]
    profile = _ais_browser_profile_dir()
    os.makedirs(profile, exist_ok=True)
    port = _ais_free_port()
    start_url = url or ("https://accounts.google.com/AddSession?continue="
                        + urllib.parse.quote(_AIS_ORIGIN, safe="") + "&hl=en")
    cmd = [binary,
           "--user-data-dir=" + profile,
           "--remote-debugging-port=" + str(port),
           "--no-first-run", "--no-default-browser-check",
           "--restore-last-session=false",
           "--window-size=1100,860", start_url]
    popen_kw = {}
    if os.name == "nt":
        try:
            popen_kw["creationflags"] = subprocess.CREATE_NO_WINDOW
        except Exception:
            popen_kw = {}
    log("[aistudio] بازکردنِ مرورگر برایِ ورود با جیمیلِ دیگر…")
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, **popen_kw)
    cdp = None
    try:
        ws = _ais_cdp_page_ws(port)
        cdp = _AisCdp(ws)
        try:
            cdp.call("Network.enable", timeout=10)
        except Exception:
            pass
        try:
            cdp.call("Page.enable", timeout=10)
        except Exception:
            pass
        jar = _ais_cdp_wait_login(cdp, timeout=3600.0, log=log)
        if not jar:
            return []
        log("[aistudio] ورود شناسایی شد — اسکنِ همهٔ جیمیلها…")
        accounts = []
        seen = set()
        base_jar = dict(jar)
        for n in range(10):
            try:
                cdp.call("Page.navigate",
                         {"url": "%s/?authuser=%d" % (_AIS_ORIGIN, n)},
                         timeout=30)
            except Exception:
                break
            time.sleep(6.5)
            cur = _ais_cdp_cookies(cdp)
            if "SAPISID" not in cur:
                if n > 0:
                    break
                continue
            email = None
            for _ in range(6):
                email = _ais_cdp_eval(
                    cdp,
                    "(function(){try{var t=Array.from(document.scripts||[])"
                    ".map(function(s){return s.textContent||''}).join('\\n');"
                    "var m=t.match(/\"oPEP7c\":\"([^\"]+)\"/);"
                    "if(m&&m[1]&&m[1].indexOf('@')>=0)return m[1];"
                    "m=t.match(/[a-zA-Z0-9._%\\-]+@(gmail|googlemail|google)"
                    "\\.com/);return m?m[0]:''}catch(e){return ''}})()")
                if email and "@" in str(email):
                    email = str(email).strip().lower()
                    break
                time.sleep(2.0)
            email = (email or "").strip().lower()
            if email and email in seen:
                break
            if email:
                seen.add(email)
            header = "; ".join("%s=%s" % kv for kv in cur.items())
            accounts.append({
                "label": email or ("حسابِ مرورگر %d" % (n + 1)),
                "authuser": n,
                "cookie": header})
            log("[aistudio] ✔ جیمیلِ %s ثبت شد" % (email or "بی‌نام"))
            if not email and n > 0:
                break
        if not accounts:
            header = "; ".join("%s=%s" % kv for kv in base_jar.items())
            accounts.append({"label": "حسابِ مرورگر",
                              "authuser": 0, "cookie": header})
        return accounts
    finally:
        if cdp is not None:
            try:
                cdp.call("Browser.close", timeout=5)
            except Exception:
                pass
            cdp.close()
        try:
            proc.wait(timeout=5)
        except Exception:
            try:
                proc.terminate()
            except Exception:
                pass
