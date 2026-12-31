# BUILD-STRIP-START
from __future__ import annotations
import json
import re
import threading
import time
import urllib.parse
import uuid
# BUILD-STRIP-END

_GW_ORIGIN = "https://gemini.google.com"
_GW_APP_URL = _GW_ORIGIN + "/app"
_GW_STREAM_URL = (
    _GW_ORIGIN
    + "/_/BardChatUi/data/assistant.lamda.BardFrontendService/StreamGenerate"
)
_GW_DEFAULT_BL = "boq_gemini-web-uiserver_20261217.03_p0"
_GW_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36"
)

_GW_RE_BL = re.compile(
    r"boq_(?:gemini-web-uiserver|assistant-bard-web-server)_\d+\.\d+_p\d+"
)
_GW_RE_XSRF = re.compile(r'"SNlM0e":"([^"]+)"')
_GW_RE_CODE_EXEC = re.compile(
    r"(?s)```(?:python|javascript|text)\?code_(?:reference|stdout)"
    r"&code_event_index=\d+\n.*?```\n?"
)
_GW_RE_CARD = re.compile(r"http://googleusercontent\.com/card_content/\d+\n?")
_GW_RE_BARD_ERR = re.compile(r"BardErrorInfo\s*\[(\d+)\]")


_GW_MODELS = {
    "gemini-3.6-flash": {
        "mode": 1, "think": 4, "header": "",
        "desc": "مدل متعادل و سریع رایگان (Gemini 3.6 Flash)",
    },
    "gemini-helium": {
        "mode": 1, "think": 4, "header": "",
        "desc": "Gemini Helium",
    },
    "gemini-4-hydrogen": {
        "mode": 1, "think": 4, "header": "56fdd199312815e2",
        "desc": "نسل جدید و قوی برای دیالوگ و ساختار (Gemini 4 Hydrogen)",
    },
    "gemini-3.8-flash": {
        "mode": 1, "think": 4, "header": "",
        "desc": "مدل همه‌کاره سریع (Gemini 3.8 Flash)",
    },
    "gemini-3.7-flash": {
        "mode": 1, "think": 4, "header": "",
        "desc": "مدل همه‌کاره (Gemini 3.7 Flash)",
    },
    "gemini-3.5-flash": {
        "mode": 1, "think": 4, "header": "",
        "desc": "جایگزین خودکار Gemini 3.6 Flash",
    },
    "gemini-3.5-flash-thinking": {
        "mode": 2, "think": 0, "header": "",
        "desc": "حالت تفکر عمیق با خروجی طولانی (~20k کاراکتر)",
    },
    "gemini-3.5-flash-thinking-lite": {
        "mode": 5, "think": 0, "header": "",
        "desc": "تفکر تطبیقی سریع (~15k کاراکتر)",
    },
    "gemini-flash-lite": {
        "mode": 6, "think": 4, "header": "",
        "desc": "سبک و بسیار سریع (Gemini Flash Lite)",
    },
    "gemini-auto": {
        "mode": 4, "think": 4, "header": "",
        "desc": "انتخاب خودکار بهترین مدل وب",
    },
}

_GW_ALIASES = {
    "hydrogen": "gemini-4-hydrogen",
    "helium": "gemini-helium",
    "gemini-3.5-flash-lite": "gemini-flash-lite",
    "gemini-3.1-flash-lite": "gemini-flash-lite",
    "gemini-flash-lite-latest": "gemini-flash-lite",
    "gemini-flash-latest": "gemini-3.6-flash",
    "gemini-3-flash-preview": "gemini-3.6-flash",
}

GEMINI_FREE_MODELS = [
    "gemini-helium",
    "gemini-3.6-flash",
    "gemini-4-hydrogen",
    "gemini-3.8-flash",
    "gemini-3.5-flash-thinking",
    "gemini-3.5-flash-thinking-lite",
    "gemini-flash-lite",
    "gemini-auto",
]


def gemini_free_models() -> list:
    return list(GEMINI_FREE_MODELS)


def _gw_clean_text(text: str, strip: bool = False) -> str:
    t = _GW_RE_CODE_EXEC.sub("", str(text or ""))
    t = _GW_RE_CARD.sub("", t)
    return t.strip() if strip else t


def _gw_resolve_model(name: str, think_override=None) -> dict:
    raw = str(name or "").strip().replace("models/", "")
    th_ov = think_override
    if "@think=" in raw:
        base, _, th_s = raw.rpartition("@think=")
        raw = base.strip()
        try:
            th_ov = int(th_s.strip())
        except Exception:
            pass
    low = raw.lower()
    key = _GW_ALIASES.get(low, low)
    if key not in _GW_MODELS:
        if "thinking" in low and "lite" in low:
            key = "gemini-3.5-flash-thinking-lite"
        elif "thinking" in low:
            key = "gemini-3.5-flash-thinking"
        elif "lite" in low:
            key = "gemini-flash-lite"
        elif "hydrogen" in low:
            key = "gemini-4-hydrogen"
        elif "3.8" in low:
            key = "gemini-3.8-flash"
        elif "3.7" in low:
            key = "gemini-3.7-flash"
        else:
            key = "gemini-3.6-flash"
    cfg = dict(_GW_MODELS[key])
    cfg["name"] = key
    if th_ov is not None:
        try:
            cfg["think"] = max(0, min(4, int(th_ov)))
        except Exception:
            pass
    return cfg


def _gw_extract_line(line: str):
    meta = {"cid": "", "rid": "", "rcid": ""}
    if '"wrb.fr"' not in line or len(line) < 120:
        return None, meta
    try:
        arr = json.loads(line)
    except Exception:
        return None, meta
    if not isinstance(arr, list) or not arr:
        return None, meta
    first = arr[0]
    if not isinstance(first, list) or len(first) < 3 or not isinstance(first[2], str):
        return None, meta
    inner_str = first[2]
    if len(inner_str) < 30:
        return None, meta
    try:
        inner = json.loads(inner_str)
    except Exception:
        return None, meta
    if not isinstance(inner, list):
        return None, meta
    if len(inner) > 1 and isinstance(inner[1], list) and len(inner[1]) >= 2:
        if isinstance(inner[1][0], str):
            meta["cid"] = inner[1][0]
        if isinstance(inner[1][1], str):
            meta["rid"] = inner[1][1]
    if len(inner) <= 4 or not isinstance(inner[4], list):
        return None, meta
    texts = []
    for part in inner[4]:
        if not isinstance(part, list):
            continue
        if not meta["rcid"] and part and isinstance(part[0], str):
            meta["rcid"] = part[0]
        if len(part) > 1 and isinstance(part[1], list):
            for t in part[1]:
                if isinstance(t, str) and t:
                    texts.append(t)
    return texts, meta


class GeminiWebClient:
    """کلاینت مستقیم Gemini Web (مبتنی بر پروتکل ikhsan3adi/gemini-web2api بدون کلید و اکانت)."""

    def __init__(self):
        self._lock = threading.Lock()
        self._sess = None
        self._use_cffi = False
        self._bl = ""
        self._xsrf = ""
        self._boot_at = 0.0

    def _new_session(self):
        try:
            from curl_cffi import requests as _creq
            self._sess = _creq.Session(impersonate="chrome")
            self._use_cffi = True
            return
        except Exception:
            pass
        import requests as _req
        self._sess = _req.Session()
        self._use_cffi = False

    def _ensure_boot(self, force: bool = False, timeout: float = 20.0):
        now = time.time()
        with self._lock:
            if (not force and self._sess is not None and self._bl
                    and (now - self._boot_at) < 1800.0):
                return self._sess, self._bl, self._xsrf
            if force or self._sess is None:
                self._new_session()
            r = self._sess.get(
                _GW_APP_URL,
                headers={
                    "User-Agent": _GW_UA,
                    "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
                    "Accept-Language": "en-US,en;q=0.9",
                },
                timeout=min(25.0, float(timeout or 20.0)),
            )
            sc = int(getattr(r, "status_code", 0) or 0)
            if sc != 200:
                raise RuntimeError(f"gemini-free: دریافت صفحهٔ Gemini ناموفق (HTTP {sc})")
            html = getattr(r, "text", "") or ""
            m_bl = _GW_RE_BL.search(html)
            self._bl = m_bl.group(0) if m_bl else _GW_DEFAULT_BL
            m_xsrf = _GW_RE_XSRF.search(html)
            self._xsrf = m_xsrf.group(1) if m_xsrf else ""
            self._boot_at = time.time()
            return self._sess, self._bl, self._xsrf

    @staticmethod
    def _build_body(prompt: str, resolved: dict, xsrf: str = "", meta: dict = None) -> tuple:
        inner = [None] * 102
        inner[0] = [str(prompt or ""), 0, None, None, None, None, 0]
        inner[1] = ["en"]
        m = meta or {}
        inner[2] = [m.get("cid", ""), m.get("rid", ""), m.get("rcid", ""),
                    None, None, None, None, None, None, ""]
        inner[6] = [0]
        inner[7] = 1
        inner[10] = 1
        inner[11] = 0
        inner[17] = [[int(resolved.get("think", 4))]]
        inner[18] = 0
        inner[27] = 1
        inner[30] = [4]
        inner[41] = [1]
        inner[45] = 1
        inner[53] = 0
        req_uuid = str(uuid.uuid4()).upper()
        inner[59] = req_uuid
        inner[61] = []
        inner[68] = 1
        inner[79] = int(resolved.get("mode", 1))
        outer = [None, json.dumps(inner, ensure_ascii=False, separators=(",", ":"))]
        form = {"f.req": json.dumps(outer, ensure_ascii=False, separators=(",", ":"))}
        if xsrf:
            form["at"] = xsrf
        return urllib.parse.urlencode(form), req_uuid

    def chat_stream(self, prompt: str, model: str = "gemini-3.6-flash",
                    timeout: float = 120.0, think_override=None, single_request=False):
        resolved = _gw_resolve_model(model, think_override=think_override)
        to = max(30.0, float(timeout or 120.0))
        last_err = None
        for attempt in range(1 if single_request else 3):
            force_boot = (attempt > 0)
            try:
                sess, bl, xsrf = self._ensure_boot(force=force_boot, timeout=20.0)
                body_str, req_uuid = self._build_body(prompt, resolved, xsrf=xsrf)
                reqid = int(time.time()) % 1000000
                url = f"{_GW_STREAM_URL}?bl={urllib.parse.quote(bl)}&hl=en&_reqid={reqid}&rt=c"
                hdrs = {
                    "Content-Type": "application/x-www-form-urlencoded",
                    "Origin": _GW_ORIGIN,
                    "Referer": _GW_APP_URL,
                    "X-Same-Domain": "1",
                    "User-Agent": _GW_UA,
                    "x-goog-ext-525005358-jspb": json.dumps([req_uuid, 1]),
                }
                if resolved.get("header"):
                    hdr = [
                        1, None, None, None, resolved["header"], None, None,
                        0, [4, 5, 6, 8], None, None, 1, None, None,
                        int(resolved["mode"]), 1, req_uuid,
                    ]
                    hdrs["x-goog-ext-525001261-jspb"] = json.dumps(hdr, separators=(",", ":"))
                    hdrs["x-goog-ext-73010989-jspb"] = "[0]"
                    hdrs["x-goog-ext-73010990-jspb"] = "[0,0,0]"
                post_kw = dict(data=body_str, headers=hdrs, stream=True, timeout=to)
                if self._use_cffi:
                    post_kw["allow_redirects"] = False
                else:
                    post_kw["allow_redirects"] = False
                resp = sess.post(url, **post_kw)
                sc = int(getattr(resp, "status_code", 0) or 0)
                if sc in (301, 302, 400, 403, 405, 429):
                    try:
                        resp.close()
                    except Exception:
                        pass
                    if sc == 429:
                        last_err = RuntimeError("محدودیت موقت Gemini رایگان (HTTP 429) — سشن تازه می‌شود")
                        time.sleep(1.5 * (attempt + 1))
                    elif sc in (301, 302):
                        last_err = RuntimeError(f"Gemini وب درخواست را ریدایرکت کرد (HTTP {sc})")
                    else:
                        last_err = RuntimeError(f"خطای HTTP {sc} از Gemini رایگان")
                    continue
                if sc != 200:
                    try:
                        resp.close()
                    except Exception:
                        pass
                    last_err = RuntimeError(f"خطای HTTP {sc} از Gemini رایگان")
                    continue

                buf = b""
                prev_raw = ""
                emitted_any = False
                try:
                    for ch in resp.iter_content(chunk_size=2048):
                        if not ch:
                            continue
                        buf += ch if isinstance(ch, (bytes, bytearray)) else bytes(ch)
                        while b"\n" in buf:
                            lb, buf = buf.split(b"\n", 1)
                            line = lb.decode("utf-8", "replace")
                            if "BardErrorInfo" in line:
                                mb = _GW_RE_BARD_ERR.search(line)
                                code = mb.group(1) if mb else "?"
                                raise RuntimeError(f"خطای سرور Gemini رایگان (BardErrorInfo {code})")
                            texts, _meta = _gw_extract_line(line)
                            for t in (texts or []):
                                if t == prev_raw or prev_raw.startswith(t):
                                    continue
                                prev_raw = t
                                clean = _gw_clean_text(t, strip=False)
                                if clean:
                                    emitted_any = True
                                    yield {"text": clean}
                    if buf:
                        line = buf.decode("utf-8", "replace")
                        texts, _meta = _gw_extract_line(line)
                        for t in (texts or []):
                            if t != prev_raw and not prev_raw.startswith(t):
                                prev_raw = t
                                clean = _gw_clean_text(t, strip=False)
                                if clean:
                                    emitted_any = True
                                    yield {"text": clean}
                finally:
                    try:
                        resp.close()
                    except Exception:
                        pass

                if emitted_any:
                    return
                last_err = RuntimeError("پاسخ خالی از Gemini رایگان دریافت شد.")
                if attempt < 2:
                    time.sleep(0.6)
                    continue
            except Exception as e:
                last_err = e
                if attempt < 2:
                    time.sleep(0.8)
                    continue
        raise last_err if last_err is not None else RuntimeError("اتصال به Gemini رایگان ناموفق بود.")

    def chat_text(self, prompt: str, model: str = "gemini-3.6-flash",
                  timeout: float = 120.0, think_override=None) -> str:
        last = {}
        for last in self.chat_stream(prompt, model=model, timeout=timeout,
                                     think_override=think_override):
            pass
        txt = str((last or {}).get("text") or "").strip()
        if not txt:
            raise RuntimeError("پاسخ خالی از Gemini رایگان دریافت شد.")
        return txt


_GW_CLIENT_LOCK = threading.Lock()
_GW_CLIENT = None


def gemini_free_client() -> GeminiWebClient:
    global _GW_CLIENT
    with _GW_CLIENT_LOCK:
        if _GW_CLIENT is None:
            _GW_CLIENT = GeminiWebClient()
        return _GW_CLIENT


def gemini_free_test_connection(model: str = "") -> dict:
    m = str(model or "").strip()
    if not m or m == "auto":
        m = "gemini-3.6-flash"
    t0 = time.time()
    try:
        cl = GeminiWebClient()
        out = cl.chat_text("Reply with OK", model=m, timeout=25.0, think_override=4)
        ms = int((time.time() - t0) * 1000)
        return {
            "ok": bool(out.strip()),
            "model": _gw_resolve_model(m)["name"],
            "models": gemini_free_models(),
            "reply": out[:120],
            "ms": ms,
            "error": "",
        }
    except Exception as e:
        return {
            "ok": False,
            "model": m,
            "models": gemini_free_models(),
            "ms": int((time.time() - t0) * 1000),
            "error": str(e)[:180],
        }
