import base64 as _ky_b64
from concurrent.futures import ThreadPoolExecutor as _KYPool
from datetime import datetime as _ky_dt
import functools as _ky_fn
import gzip as _ky_gzip
import hashlib as _ky_hash
from io import BytesIO as _KYBytes
import json as _ky_json
import os as _ky_os
from pathlib import Path as _KYPath
import platform as _ky_platform
import re as _ky_re
import secrets as _ky_secrets
import shutil as _ky_shutil
import subprocess as _ky_sub
import tempfile as _ky_temp
import threading as _ky_thread
import time as _ky_time
import unicodedata as _ky_ud
import urllib.request as _ky_http_std
from urllib.parse import urlencode as _ky_urlencode,  parse_qsl as _ky_qsl, quote as _ky_quote, urljoin as _ky_join, urlsplit as _ky_split

_KY_STORE = "https://github.com/keiyoushi/extensions/raw/repo/index.pb"
_KY_SERVER = "https://github.com/Suwayomi/Suwayomi-Server/releases/download/v2.4.2373/Suwayomi-Server-v2.4.2373.jar"
_KY_SERVER_SHA = "dd05d523cc785b7acf90c9feac0bc84c53d5fb3af5ab2a33653646e2076e5217"

_KY_JRE_X64 = "https://github.com/adoptium/temurin21-binaries/releases/download/jdk-21.0.13.1%2B2/OpenJDK21U-jre_x64_linux_hotspot_21.0.13.1_2.tar.gz"
_KY_JRE_X64_SHA = "18f44fab9065217f3ba61d0eef8a7b5f3c3713aa7293001b0d4ac10ede3850f0"
_KY_JRE_WIN = "https://api.adoptium.net/v3/binary/latest/21/ga/windows/x64/jre/hotspot/normal/eclipse"
_KY_JRE_ARM = "https://api.adoptium.net/v3/binary/latest/21/ga/linux/aarch64/jre/hotspot/normal/eclipse"


class _KYMessage(Exception):
    pass


class _KYTransport(_KYMessage):
    pass


def _ky_is_android():
    if _ky_os.getenv("ANDROID_DATA") or _ky_os.getenv("ANDROID_ROOT"):
        return True
    try:
        import builtins
        if getattr(builtins, "_IS_ANDROID", False):
            return True
    except Exception:
        pass
    return _ky_os.path.exists("/system/bin/linker64") or _ky_os.path.exists("/system/bin/linker")


def _ky_public_home(url):
    import ipaddress

    try:
        p = _ky_split(url)
        if (
            p.scheme not in ("http", "https")
            or p.username
            or not p.hostname
            or "." not in p.hostname
            or p.port not in (None, 80, 443)
        ):
            return False
        try:
            return ipaddress.ip_address(p.hostname).is_global
        except ValueError:
            return not p.hostname.endswith((".internal", ".local", ".localhost"))
    except ValueError:
        return False


@_ky_fn.lru_cache(maxsize=1)
def _ky_catalog():
    import zlib

    rows = _ky_json.loads(zlib.decompress(_ky_b64.b64decode(_KY_INDEX)))
    return {r[3]: r for r in rows if _ky_public_home(r[1])}


def _ky_stable_id(text):
    return (int(_ky_hash.sha256(text.encode("utf-8")).hexdigest()[:12], 16) % 2_000_000_000) + 1


def _ky_parse_ts(val):
    from datetime import timezone as _ky_tz
    if not val:
        return 0
    if isinstance(val, (int, float)):
        n = int(val)
        if 946_684_800 <= n <= 4_102_444_800:
            return n * 1000
        if 946_684_800_000 <= n <= 4_102_444_800_000:
            return n
        return 0
    s = str(val).strip()
    if not s:
        return 0
    if s.isdigit():
        n = int(s)
        if 946_684_800 <= n <= 4_102_444_800:
            return n * 1000
        if 946_684_800_000 <= n <= 4_102_444_800_000:
            return n
        return 0
    low = s.lower()
    if low in ("just now", "now", "today", "moments ago", "a few seconds ago", "less than a minute ago", "همین حالا", "امروز"):
        return int(_ky_time.time() * 1000)
    if low in ("yesterday", "دیروز"):
        return int((_ky_time.time() - 86400) * 1000)
    if low in ("a minute ago", "1 minute ago", "an min ago"):
        return int((_ky_time.time() - 60) * 1000)
    if low in ("an hour ago", "a hour ago", "1 hour ago"):
        return int((_ky_time.time() - 3600) * 1000)
    if low in ("a day ago", "1 day ago"):
        return int((_ky_time.time() - 86400) * 1000)
    if low in ("a week ago", "last week", "1 week ago"):
        return int((_ky_time.time() - 604800) * 1000)
    if low in ("a month ago", "last month", "1 month ago"):
        return int((_ky_time.time() - 2592000) * 1000)
    if low in ("a year ago", "last year", "1 year ago"):
        return int((_ky_time.time() - 31536000) * 1000)
    try:
        dt = _ky_dt.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=_ky_tz.utc)
        return int(dt.timestamp() * 1000)
    except Exception:
        pass
    m = _ky_re.search(
        r"([0-9][0-9,]*)\s*(?:(seconds?|secs?|minutes?|mins?|hours?|hrs?|days?|weeks?|wks?|months?|mos?|years?|yrs?)\s+ago|([smhdwy]|mo|yr|hr|min|sec)\s+ago)\b",
        s,
        _ky_re.I,
    )
    if m:
        qty = int(m[1].replace(",", ""))
        u = (m[2] or m[3] or "").lower()
        if u.startswith(("s",)):
            unit_sec = 1
        elif u.startswith(("mo",)):
            unit_sec = 2592000
        elif u.startswith(("mi", "m")):
            unit_sec = 60
        elif u.startswith(("h",)):
            unit_sec = 3600
        elif u.startswith(("d",)):
            unit_sec = 86400
        elif u.startswith(("w",)):
            unit_sec = 604800
        elif u.startswith(("y",)):
            unit_sec = 31536000
        else:
            unit_sec = 0
        if unit_sec:
            return int((_ky_time.time() - qty * unit_sec) * 1000)
    m_sh = _ky_re.match(r"^\s*([0-9][0-9,]*)\s*(s|m|h|d|w|mo|y)\s*$", s, _ky_re.I)
    if m_sh:
        qty = int(m_sh[1].replace(",", ""))
        u_map = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800, "mo": 2592000, "y": 31536000}
        return int((_ky_time.time() - qty * u_map[m_sh[2].lower()]) * 1000)
    for fmt in (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d",
        "%b %d, %Y",
        "%B %d, %Y",
        "%d %b %Y",
        "%d %B %Y",
        "%m/%d/%Y",
        "%d/%m/%Y",
    ):
        try:
            return int(_ky_dt.strptime(s, fmt).replace(tzinfo=_ky_tz.utc).timestamp() * 1000)
        except Exception:
            pass
    m_cal = _ky_re.search(r"\b([A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4})\b", s)
    if m_cal:
        cand = _ky_re.sub(r"\s+", " ", m_cal[1].replace(",", ", ")).strip()
        for fmt in ("%b %d, %Y", "%B %d, %Y", "%b %d %Y", "%B %d %Y"):
            try:
                return int(_ky_dt.strptime(cand, fmt).replace(tzinfo=_ky_tz.utc).timestamp() * 1000)
            except Exception:
                pass
    return 0


def _ky_extract_ch_num(name, href=""):
    norm = _ky_ud.normalize("NFKC", str(name or ""))
    m = _ky_re.search(
        r"(?:ch(?:apter)?\.?|ep(?:isode)?\.?|فصل|قسمت|چپتر|розділ|cap(?:ítulo|itulo)?\.?)\s*#?\s*([0-9]+(?:\.[0-9]+)?)",
        norm,
        _ky_re.I,
    )
    if m:
        try:
            return float(m[1])
        except ValueError:
            pass
    stripped = _ky_re.sub(r"\bvol(?:ume)?\.?\s*[0-9]+(?:\.[0-9]+)?", " ", norm, flags=_ky_re.I)
    m2 = _ky_re.search(r"([0-9]+(?:\.[0-9]+)?)", stripped)
    if m2:
        try:
            return float(m2[1])
        except ValueError:
            pass
    if href:
        m3 = _ky_re.search(r"(?:chapter|ch|ep|episode)[-_/]([0-9]+(?:[.-][0-9]+)?)", str(href), _ky_re.I)
        if m3:
            try:
                return float(m3[1].replace("-", "."))
            except ValueError:
                pass
    return None


def _ky_mature(tags):
    return bool(
        _ky_re.search(
            r"(?i)\b(?:adult|mature|erotica|hentai|pornographic|nsfw|smut|explicit)\b|18\+",
            " ".join(str(t) for t in (tags or [])),
        )
    )


_KY_SESSIONS = {}
_KY_LOCK = _ky_thread.RLock()


def _ky_http(impersonate=True, key=None):
    import importlib
    ch = importlib.import_module("manga_sections.48_chapters")
    if key:
        with _KY_LOCK:
            s = _KY_SESSIONS.get(key)
            if s is None:
                s = ch._ChapterHTTP(impersonate=impersonate)
                _KY_SESSIONS[key] = s
            return s
    return ch._ChapterHTTP(impersonate=impersonate)


def _ky_chapter_reader():
    import importlib
    return importlib.import_module("manga_sections.48_chapters")


def _ky_resilient(url, headers=None, params=None, timeout=16.0, impersonate=True, expect="any"):
    return _ky_chapter_reader()._resilient_get(
        url,
        headers=headers,
        params=params,
        timeout=timeout,
        impersonate=impersonate,
        expect=expect,
    )


def _ky_cache_root():
    base = _ky_os.getenv("MANGA_CHAPTER_CACHE")
    if not base:
        fdir = _ky_os.getenv("MANGA_FILES_DIR")
        if fdir:
            base = _ky_os.path.join(fdir, "manga-chapters-v1")
        else:
            base = _ky_os.path.join(_ky_temp.gettempdir(), "manga-chapters-v1")
    p = _KYPath(base)
    p.mkdir(mode=0o700, parents=True, exist_ok=True)
    return p


def _ky_prune(root, pattern):
    now = _ky_time.time()
    for entry in root.iterdir():
        try:
            if (
                _ky_re.fullmatch(pattern, entry.name)
                and not entry.is_symlink()
                and entry.is_dir()
                and now - entry.stat().st_mtime > 86400
            ):
                _ky_shutil.rmtree(entry)
        except OSError:
            pass


def _ky_cached(url):
    root = _ky_cache_root() / _ky_hash.sha256(url.strip().encode()).hexdigest()
    try:
        if _ky_time.time() - root.stat().st_mtime < 86400:
            files = sorted(root.glob("p*.*"))
            if not files:
                files = sorted(
                    p for p in root.iterdir()
                    if p.is_file() and p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp", ".avif")
                )
            return files
    except OSError:
        pass
    return []


def _ky_image(raw):
    from PIL import Image

    with Image.open(_KYBytes(raw)) as im:
        ext = {
            "JPEG": "jpg",
            "PNG": "png",
            "WEBP": "webp",
            "AVIF": "avif",
            "GIF": "gif",
        }.get(im.format)
        if not ext or im.width * im.height > 65000000:
            raise _KYMessage("تصویر معتبر نیست.")
        im.verify()
    return ext


def _ky_publish(paths, output):
    root = _KYPath(output).resolve() / "mt-library"
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    _ky_prune(root, r"chapter-[a-zA-Z0-9_-]{20,}")
    folder = root / ("chapter-" + _ky_secrets.token_urlsafe(24))
    folder.mkdir(mode=0o700)
    try:
        urls = []
        for path in paths:
            dest = folder / path.name
            try:
                _ky_os.link(path, dest)
            except OSError:
                _ky_shutil.copyfile(path, dest)
            urls.append("/gradio_api/file=" + _ky_quote(dest.as_posix(), safe="/:"))
        return urls
    except Exception:
        _ky_shutil.rmtree(folder, ignore_errors=True)
        raise


def _ky_dex_id(url):
    match = _ky_re.fullmatch(
        r"https?://(?:www\.)?mangadex\.org/chapter/([a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12})(?:/\d+)?/?(?:\?[^\s]*)?",
        url,
        _ky_re.I,
    )
    return match[1] if match else ""


def _ky_dex_download(url):
    cid = _ky_dex_id(url)
    if not cid:
        raise _KYMessage("لینک فصل MangaDex معتبر نیست.")
    hit = _ky_cached(url)
    if hit:
        return hit

    def read(link, limit, expect="any"):
        r = _ky_resilient(
            link,
            headers={"User-Agent": "MangaTranslator/1.0", "Accept": "application/json,image/*,*/*", "Referer": "https://mangadex.org/"},
            timeout=16.0,
            impersonate=False,
            expect=expect,
        )
        if not r:
            raise _KYMessage("دریافت صفحهٔ MangaDex با تمام روش‌ها ناموفق بود.")
        if len(r.content) > limit:
            raise _KYMessage("حجم صفحه بیش از حد مجاز است.")
        return r.content

    result = _ky_json.loads(read("https://api.mangadex.org/at-home/server/" + cid, 1_000_000, expect="json"))
    origin = result.get("baseUrl", "").rstrip("/")
    if not _ky_re.fullmatch(
        r"https://(?:[a-z0-9-]+\.)+(?:mangadex\.network|mangadex\.org)(?::443)?",
        origin,
        _ky_re.I,
    ):
        raise _KYMessage("نشانی سرور تصویر MangaDex معتبر نیست.")
    ch = result.get("chapter") or {}
    pages = ch.get("data") or ch.get("dataSaver") or []
    folder = "data" if ch.get("data") else "data-saver"
    if not 1 <= len(pages) <= 600 or not _ky_re.fullmatch("[a-f0-9]+", ch.get("hash", "")):
        raise _KYMessage("این فصل تصویر قابل دریافت ندارد.")
    root = _ky_cache_root()
    _ky_prune(root, r"[0-9a-f]{64}")
    final = root / _ky_hash.sha256(url.encode()).hexdigest()
    with _ky_temp.TemporaryDirectory(dir=root) as wd:
        dest = _KYPath(wd) / "pages"
        dest.mkdir()

        def page(args):
            i, name = args
            if not _ky_re.fullmatch(r"[A-Za-z0-9_-]+\.[a-zA-Z0-9]+", name):
                raise _KYMessage("نام صفحه معتبر نیست.")
            raw = read(f"{origin}/{folder}/{ch['hash']}/{name}", 25_000_000, expect="image")
            (dest / f"p{i:04d}.{_ky_image(raw)}").write_bytes(raw)
            return len(raw)

        total = 0
        with _KYPool(max_workers=3) as pool:
            for length in pool.map(page, enumerate(pages, 1)):
                total += length
                if total > 400 * 1024**2:
                    raise _KYMessage("حجم فصل بیش از حد مجاز است.")
        with _KY_LOCK:
            if not _ky_cached(url):
                if final.exists():
                    _ky_shutil.rmtree(final)
                dest.rename(final)
    return _ky_cached(url)


_KY_KNOWN = {}
_KY_COVERS = {}
_KY_WORK_REF = {}
_KY_CHAPTERS = {}
_KY_INFO = {}
_KY_BROWSE = {}
_KY_COVER_CACHE = {}
_KY_ENGINE_MODE = {}
_KY_META_SLOTS = _ky_thread.BoundedSemaphore(6)
_KY_DOWNLOAD_SLOTS = _ky_thread.BoundedSemaphore(4)
_KY_STATE_LOADED = False
_KY_CACHE_TTL_S = 3600.0
_KY_LAST_STATE_SAVE = 0.0
_KY_COVER_TTL_S = 7 * 86400.0
_KY_PARTIAL_TTL_S = 120.0
_KY_INFLIGHT = {}
_KY_INFLIGHT_LOCK = _ky_thread.Lock()
_KY_LAST_CACHE_PRUNE = 0.0


def _ky_meta_cache_dir():
    d = _ky_cache_root() / "meta_cache_v7"
    d.mkdir(mode=0o700, parents=True, exist_ok=True)
    return d


def _ky_disk_cache_prune():
    global _KY_LAST_CACHE_PRUNE
    now = _ky_time.time()
    if now - _KY_LAST_CACHE_PRUNE < 600.0:
        return
    _KY_LAST_CACHE_PRUNE = now
    try:
        for old_name in ("meta_cache_v1", "meta_cache_v2", "meta_cache_v3", "meta_cache_v4", "meta_cache_v5", "meta_cache_v6"):
            old_dir = _ky_cache_root() / old_name
            if old_dir.is_dir() and not old_dir.is_symlink():
                _ky_shutil.rmtree(old_dir, ignore_errors=True)
        d = _ky_meta_cache_dir()
        for p in d.iterdir():
            try:
                lim = _KY_COVER_TTL_S if p.name.startswith("cover_") else _KY_CACHE_TTL_S * 2
                if p.is_file() and now - p.stat().st_mtime > lim:
                    p.unlink(missing_ok=True)
            except OSError:
                pass
    except Exception:
        pass


def _ky_disk_cache_get(bucket, key_obj, ttl=None):
    ttl = ttl or (_KY_COVER_TTL_S if bucket == "cover" else _KY_CACHE_TTL_S)
    try:
        h = _ky_hash.sha256(_ky_json.dumps(key_obj, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:32]
        p = _ky_meta_cache_dir() / f"{bucket}_{h}.json"
        if not p.is_file():
            return None
        age = _ky_time.time() - p.stat().st_mtime
        if age > ttl:
            return None
        raw = _ky_json.loads(p.read_text(encoding="utf-8"))
        ts = float(raw.get("ts") or 0)
        if _ky_time.time() - ts > ttl:
            return None
        return ts, raw.get("data")
    except Exception:
        return None


def _ky_disk_cache_set(bucket, key_obj, data):
    try:
        _ky_disk_cache_prune()
        d = _ky_meta_cache_dir()
        h = _ky_hash.sha256(_ky_json.dumps(key_obj, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:32]
        p = d / f"{bucket}_{h}.json"
        tmp = d / f"{bucket}_{h}.tmp"
        tmp.write_text(_ky_json.dumps({"ts": _ky_time.time(), "data": data}, ensure_ascii=False), encoding="utf-8")
        tmp.replace(p)
    except Exception:
        pass


def _ky_singleflight(sf_key, fn):
    with _KY_INFLIGHT_LOCK:
        slot = _KY_INFLIGHT.get(sf_key)
        is_owner = slot is None
        if is_owner:
            slot = {"ev": _ky_thread.Event(), "val": None, "err": None}
            _KY_INFLIGHT[sf_key] = slot
    if not is_owner:
        slot["ev"].wait(timeout=90.0)
        if slot["err"] is not None:
            raise slot["err"]
        if slot["val"] is not None:
            return slot["val"]
        return fn()
    try:
        res = fn()
        slot["val"] = res
        return res
    except Exception as exc:
        slot["err"] = exc
        raise
    finally:
        with _KY_INFLIGHT_LOCK:
            _KY_INFLIGHT.pop(sf_key, None)
        slot["ev"].set()


def _ky_hydrate_browse(sid, data):
    if not isinstance(data, dict):
        return
    for c in data.get("cards") or []:
        if not isinstance(c, dict):
            continue
        mid = c.get("id")
        url = c.get("url")
        if mid is not None and url:
            _KY_KNOWN.setdefault((sid, mid), url)
            _KY_ENGINE_MODE.setdefault((sid, mid), "py")
            lt = c.get("last")
            if isinstance(lt, dict) and lt.get("id") and lt.get("url"):
                _KY_CHAPTERS.setdefault((sid, mid, lt["id"]), lt["url"])


def _ky_hydrate_details(sid, mid, data):
    if not isinstance(data, dict):
        return
    for ch_item in data.get("chapters") or []:
        if not isinstance(ch_item, dict):
            continue
        cid = ch_item.get("id")
        cu = ch_item.get("url")
        if cid is not None and cu:
            _KY_CHAPTERS.setdefault((sid, mid, cid), cu)
        for v in ch_item.get("versions") or []:
            if isinstance(v, dict) and v.get("id") is not None and v.get("url"):
                _KY_CHAPTERS.setdefault((sid, mid, v["id"]), v["url"])


def _ky_state_file():
    return _ky_cache_root() / "known_state.json"


def _ky_load_state():
    global _KY_STATE_LOADED
    if _KY_STATE_LOADED:
        return
    with _KY_LOCK:
        if _KY_STATE_LOADED:
            return
        _KY_STATE_LOADED = True
        try:
            p = _ky_state_file()
            if p.is_file():
                data = _ky_json.loads(p.read_text(encoding="utf-8"))
                for k, v in (data.get("known") or {}).items():
                    sid, mid = k.split("|", 1)
                    _KY_KNOWN[(sid, int(mid))] = v
                for k, v in (data.get("covers") or {}).items():
                    sid, mid = k.split("|", 1)
                    _KY_COVERS[(sid, int(mid))] = v
                for k, v in (data.get("refs") or {}).items():
                    sid, mid = k.split("|", 1)
                    _KY_WORK_REF[(sid, int(mid))] = v
                for k, v in (data.get("modes") or {}).items():
                    sid, mid = k.split("|", 1)
                    _KY_ENGINE_MODE[(sid, int(mid))] = v
        except Exception:
            pass


def _ky_save_state():
    with _KY_LOCK:
        try:
            items = list(_KY_KNOWN.items())[-6000:]
            keys = {k for k, _ in items}
            payload = {
                "known": {f"{s}|{m}": u for (s, m), u in items},
                "covers": {f"{s}|{m}": v for (s, m), v in _KY_COVERS.items() if (s, m) in keys},
                "refs": {f"{s}|{m}": v for (s, m), v in _KY_WORK_REF.items() if (s, m) in keys},
                "modes": {f"{s}|{m}": v for (s, m), v in _KY_ENGINE_MODE.items() if (s, m) in keys},
            }
            tmp = _ky_state_file().with_suffix(".tmp")
            tmp.write_text(_ky_json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            tmp.replace(_ky_state_file())
        except Exception:
            pass


def _ky_register_card(sid, title, url, cover="", ref="", adult=False, mode="py", mid_override=None, last=None):
    _ky_load_state()
    mid = mid_override if mid_override is not None else _ky_stable_id(f"{sid}|{url}")
    _KY_KNOWN[(sid, mid)] = url
    _KY_ENGINE_MODE[(sid, mid)] = mode
    if cover:
        _KY_COVERS[(sid, mid)] = cover
    if ref:
        _KY_WORK_REF[(sid, mid)] = ref
    card = {
        "id": mid,
        "title": (title or "Untitled")[:220],
        "url": url,
        "adult": bool(adult),
    }
    if cover and cover.startswith(("http://", "https://")):
        card["cover"] = cover
    if last:
        card["last"] = last
    global _KY_LAST_STATE_SAVE
    _now = _ky_time.time()
    if _now - _KY_LAST_STATE_SAVE > 20.0:

        _KY_LAST_STATE_SAVE = _now
        _ky_thread.Thread(target=_ky_save_state, daemon=True).start()
    return card


def _ky_chapter_sort_key(item):
    num = item.get("number")
    name = _ky_ud.normalize("NFKC", str(item.get("name") or ""))
    vol_m = _ky_re.search(r"\bvol(?:ume)?\.?\s*([0-9]+(?:\.[0-9]+)?)", name, _ky_re.I)
    vol = float(vol_m[1]) if vol_m else -1.0
    if num is not None and num >= 0:
        return (1, float(num), vol, int(item.get("uploaded") or 0))
    ch_n = _ky_extract_ch_num(name, item.get("url") or "")
    if ch_n is not None and ch_n >= 0:
        return (1, float(ch_n), vol, int(item.get("uploaded") or 0))
    return (0, -1.0, vol, int(item.get("uploaded") or 0))


def _ky_group_chapters(rows):
    seen = set()
    groups = {}
    for item in rows:
        address = _ky_split(item["url"])
        params = tuple(
            (k, v)
            for k, v in _ky_qsl(address.query, keep_blank_values=True)
            if not k.lower().startswith("utm_") and k.lower() not in ("gclid", "fbclid")
        )
        url_key = (
            address.hostname,
            address.path.rstrip("/"),
            params,
            address.fragment if address.fragment.startswith(("/", "!")) else "",
        )
        if url_key in seen:
            continue
        seen.add(url_key)
        name = _ky_ud.normalize("NFKC", item["name"]).casefold()
        name = " ".join(name.split())
        name = _ky_re.sub(r"\b(?:ch(?:apter)?|episode|ep)\.?\s*(?=\d)", "ch ", name)
        name = _ky_re.sub(r"\bvol(?:ume)?\.?\s*(?=\d)", "vol ", name)
        name = _ky_re.sub(r"(?<![.\d])0+(?=\d)", "", name)
        number = item.get("number")
        if number is not None and number >= 0:
            name = _ky_re.sub(r"^(vol \d+\s*)?ch (\d+)(?:\.0+)?$", r"\1ch \2", name)
            if _ky_re.fullmatch(r"\d+(?:\.\d+)?", name):
                name = "ch " + name
        key = (
            (number, name)
            if name and number is not None and number >= 0
            else ("url", url_key)
        )
        groups.setdefault(key, []).append(item)
    result = []
    for versions in groups.values():
        if len(versions) == 1:
            result.append(versions[0])
        else:
            versions.sort(key=lambda v: (bool(v.get("locked")), v["uploaded"]), reverse=True)
            result.append(dict(versions[0], versions=versions))
    return result


def _ky_sort_chapters(rows):
    if rows and any(_ky_chapter_sort_key(r)[0] == 1 for r in rows):
        return sorted(rows, key=_ky_chapter_sort_key, reverse=True)
    return rows


def _py_kind_for(row):
    pkg = (row[4] or "").lower()
    host = (_ky_split(row[1]).hostname or "").lower()
    if "mangadex" in pkg or host.endswith("mangadex.org"):
        return "mangadex"
    if "weebcentral" in pkg or "weebcentral.com" in host:
        return "weebcentral"
    if "mangapill" in pkg or "mangapill.com" in host:
        return "mangapill"
    if "asurascans" in pkg or "asurascans.com" in host or "asuracomic.net" in host:
        return "asura"
    if pkg.endswith(".xcomic") or any(d in host for d in ("xcomic.me", "xcomic.net", "comik.to")):
        return "xcomic"
    if "mangafire" in pkg or "mangafire.to" in host:
        return "mangafire"
    if pkg.endswith(".comix") or any(d in host for d in ("comix.ws", "comix.li", "comix.st", "comix.to", "comix.name")):
        return "comix"
    if "mangarawclub" in pkg or "mgeko.cc" in host:
        return "mangageko"
    return "auto"


def _md_title(attrs):
    titles = attrs.get("title") or {}
    for k in ("en", "fa", "ja-ro", "ko-ro", "ja", "ko"):
        if titles.get(k):
            return titles[k]
    for v in titles.values():
        if v:
            return v
    for alt in attrs.get("altTitles") or []:
        if isinstance(alt, dict):
            for k in ("en", "fa", "ja-ro"):
                if alt.get(k):
                    return alt[k]
    return "Manga"


_KY_GENRES = {
    "action": ("Action", 6, "Action"),
    "romance": ("Romance", 23, "Romance"),
    "comedy": ("Comedy", 9, "Comedy"),
    "drama": ("Drama", 11, "Drama"),
    "fantasy": ("Fantasy", 12, "Fantasy"),
    "adventure": ("Adventure", 7, "Adventure"),
    "isekai": ("Isekai", 16, "Isekai"),
    "slice-of-life": ("Slice of Life", 25, "Slice of Life"),
    "mystery": ("Mystery", 20, "Mystery"),
    "horror": ("Horror", 15, "Horror"),
    "psychological": ("Psychological", 22, "Psychological"),
    "sci-fi": ("Sci-Fi", 24, "Sci-Fi"),
    "historical": ("Historical", 14, "Historical"),
    "sports": ("Sports", 26, "Sports"),
    "thriller": ("Thriller", 28, "Thriller"),
    "tragedy": ("Tragedy", 29, "Tragedy"),
    "martial-arts": ("Martial Arts", 30, "Martial Arts"),
    "school": ("School Life", None, "School Life"),
    "supernatural": ("Supernatural", None, "Supernatural"),
}
_KY_GENRE_KINDS = ("mangadex", "comix", "mangapill", "weebcentral")
_KY_MD_TAGS = {}


def _md_tag_id(name):
    if not _KY_MD_TAGS:
        r = _ky_resilient("https://api.mangadex.org/manga/tag", headers={"User-Agent": "MangaTranslator/1.0", "Accept": "application/json"},
                          timeout=14.0, impersonate=False, expect="json")
        if r:
            for t in _ky_json.loads(r.text).get("data") or []:
                n = ((t.get("attributes") or {}).get("name") or {}).get("en")
                if n and t.get("id"):
                    _KY_MD_TAGS[n.lower()] = t["id"]
    return _KY_MD_TAGS.get(name.lower())


def _md_browse(row, payload):
    sid, lang = row[3], row[2]
    page = payload["page"]
    limit = 24
    offset = (page - 1) * limit
    q = (payload.get("query") or "").strip()

    genre = _KY_GENRES.get(payload.get("genre") or "")
    if not q and payload.get("type") == "LATEST" and not genre:
        c_params = [
            ("limit", "100"),
            ("offset", str((page - 1) * 80)),
            ("order[publishAt]", "desc"),
            ("includeFuturePublishAt", "0"),
            ("includeExternalUrl", "0"),
            ("includes[]", "manga"),
            ("includes[]", "scanlation_group"),
            ("contentRating[]", "safe"),
            ("contentRating[]", "suggestive"),
        ]
        if lang and lang != "all":
            c_params.append(("translatedLanguage[]", lang))
        if payload.get("adult"):
            c_params.extend([("contentRating[]", "erotica"), ("contentRating[]", "pornographic")])
        rc = _ky_resilient(
            "https://api.mangadex.org/chapter",
            params=c_params,
            headers={"User-Agent": "MangaTranslator/1.0", "Accept": "application/json"},
            timeout=16.0,
            impersonate=False,
            expect="json",
        )
        if rc:
            cdata = _ky_json.loads(rc.text)
            picked_m = []
            seen_m = set()
            for ch_item in cdata.get("data") or []:
                attrs = ch_item.get("attributes") or {}
                cid_str = ch_item.get("id")
                if not cid_str or attrs.get("externalUrl") or int(attrs.get("pages") or 0) <= 0:
                    continue
                manga_rel = next((rel for rel in ch_item.get("relationships") or [] if rel.get("type") == "manga"), None)
                if not manga_rel or not manga_rel.get("id") or manga_rel["id"] in seen_m:
                    continue
                seen_m.add(manga_rel["id"])
                mattrs = manga_rel.get("attributes") or {}
                ch_num = attrs.get("chapter")
                ch_title = (attrs.get("title") or "").strip()
                label = f"Ch. {ch_num}" if ch_num else (ch_title or "Oneshot")
                if ch_num and ch_title:
                    label = f"Ch. {ch_num} - {ch_title}"
                try:
                    num = float(ch_num) if ch_num is not None else -1.0
                except ValueError:
                    num = -1.0
                scan = ""
                for rel in ch_item.get("relationships") or []:
                    if rel.get("type") == "scanlation_group":
                        scan = (rel.get("attributes") or {}).get("name") or ""
                        break
                ch_url = f"https://mangadex.org/chapter/{cid_str}"
                picked_m.append((
                    manga_rel["id"],
                    _md_title(mattrs),
                    mattrs.get("contentRating") in ("erotica", "pornographic"),
                    {
                        "id": _ky_stable_id(ch_url),
                        "name": label[:240],
                        "url": ch_url,
                        "number": num if num >= 0 else None,
                        "uploaded": _ky_parse_ts(attrs.get("publishAt") or attrs.get("createdAt")),
                        "scanlator": scan[:90],
                    },
                ))
                if len(picked_m) >= limit:
                    break
            if picked_m:
                covers = {}
                m_params = [("limit", str(len(picked_m))), ("includes[]", "cover_art"),
                            ("contentRating[]", "safe"), ("contentRating[]", "suggestive"),
                            ("contentRating[]", "erotica"), ("contentRating[]", "pornographic")]
                for uuid, _, _, _ in picked_m:
                    m_params.append(("ids[]", uuid))
                rm = _ky_resilient(
                    "https://api.mangadex.org/manga",
                    params=m_params,
                    headers={"User-Agent": "MangaTranslator/1.0", "Accept": "application/json"},
                    timeout=14.0,
                    impersonate=False,
                    expect="json",
                )
                if rm:
                    try:
                        for mi in _ky_json.loads(rm.text).get("data") or []:
                            muid = mi.get("id")
                            for rel in mi.get("relationships") or []:
                                if rel.get("type") == "cover_art":
                                    fn = (rel.get("attributes") or {}).get("fileName")
                                    if fn and muid:
                                        covers[muid] = f"https://uploads.mangadex.org/covers/{muid}/{fn}.256.jpg"
                                        break
                    except Exception:
                        pass
                cards = []
                for uuid, title, adult, last in picked_m:
                    url = f"https://mangadex.org/title/{uuid}"
                    card = _ky_register_card(sid, title, url, cover=covers.get(uuid, ""), ref=uuid, adult=adult, mode="py", last=last)
                    _KY_CHAPTERS[(sid, card["id"], last["id"])] = last["url"]
                    cards.append(card)
                total = int(cdata.get("total") or 0)
                return {"cards": cards, "more": (page * 80) < total, "proxy": False}

    params = [
        ("limit", str(limit)),
        ("offset", str(offset)),
        ("includes[]", "cover_art"),
        ("contentRating[]", "safe"),
        ("contentRating[]", "suggestive"),
    ]
    if payload.get("adult"):
        params.extend([("contentRating[]", "erotica"), ("contentRating[]", "pornographic")])
    params.append(("hasAvailableChapters", "true"))
    if lang and lang != "all":
        params.append(("availableTranslatedLanguage[]", lang))
    if genre:
        tag_id = _md_tag_id(genre[0])
        if not tag_id:
            raise _KYMessage("فهرست ژانرهای MangaDex دریافت نشد؛ دوباره امتحان کنید.")
        params.append(("includedTags[]", tag_id))
    if q:
        params.append(("title", q))
        params.append(("order[relevance]", "desc"))
    elif payload.get("type") == "LATEST":
        params.append(("order[latestUploadedChapter]", "desc"))
    else:
        params.append(("order[followedCount]", "desc"))

    r = _ky_resilient(
        "https://api.mangadex.org/manga",
        params=params,
        headers={"User-Agent": "MangaTranslator/1.0", "Accept": "application/json"},
        timeout=16.0,
        impersonate=False,
        expect="json",
    )
    if not r:
        raise _KYMessage("سرور MangaDex با تمام مسیرها پاسخ نداد.")
    data = _ky_json.loads(r.text)

    cards = []
    for item in data.get("data") or []:
        uuid = item.get("id")
        if not uuid:
            continue
        attrs = item.get("attributes") or {}
        title = _md_title(attrs)
        cover = ""
        for rel in item.get("relationships") or []:
            if rel.get("type") == "cover_art":
                fn = (rel.get("attributes") or {}).get("fileName")
                if fn:
                    cover = f"https://uploads.mangadex.org/covers/{uuid}/{fn}.256.jpg"
                    break
        adult = attrs.get("contentRating") in ("erotica", "pornographic")
        url = f"https://mangadex.org/title/{uuid}"
        cards.append(_ky_register_card(sid, title, url, cover=cover, ref=uuid, adult=adult, mode="py"))
    total = int(data.get("total") or 0)
    return {"cards": cards, "more": offset + len(cards) < total, "proxy": False}


def _md_chapters(row, mid):
    _part = False
    sid, lang = row[3], row[2]
    uuid = _KY_WORK_REF.get((sid, mid))
    if not uuid:
        m = _ky_re.search(r"/title/([a-f0-9-]+)", _KY_KNOWN.get((sid, mid), ""))
        uuid = m[1] if m else ""
    if not uuid:
        raise _KYMessage("شناسهٔ اثر MangaDex پیدا نشد.")

    rows = []
    offset = 0
    is_adult = False
    while offset < 9900:
        params = [
            ("manga", uuid),
            ("limit", "100"),
            ("offset", str(offset)),
            ("order[chapter]", "desc"),
            ("includes[]", "scanlation_group"),
            ("contentRating[]", "safe"),
            ("contentRating[]", "suggestive"),
            ("contentRating[]", "erotica"),
            ("contentRating[]", "pornographic"),
        ]
        if offset == 0:
            params.append(("includes[]", "manga"))
        if lang and lang != "all":
            params.append(("translatedLanguage[]", lang))
        r = None
        for _try in range(4):
            r = _ky_resilient(
                "https://api.mangadex.org/chapter",
                params=params,
                headers={"User-Agent": "MangaTranslator/1.0", "Accept": "application/json"},
                timeout=16.0,
                impersonate=False,
                expect="json",
            )
            if r:
                break
        if not r:
            _part = bool(rows)
            break
        data = _ky_json.loads(r.text)
        batch = data.get("data") or []
        for ch in batch:
            cid_str = ch.get("id")
            attrs = ch.get("attributes") or {}
            if offset == 0:
                for rel in ch.get("relationships") or []:
                    if rel.get("type") == "manga":
                        cr = (rel.get("attributes") or {}).get("contentRating")
                        if cr in ("erotica", "pornographic"):
                            is_adult = True
                        break
            if not cid_str or attrs.get("externalUrl") or int(attrs.get("pages") or 0) <= 0:
                continue
            ch_num = attrs.get("chapter")
            ch_title = (attrs.get("title") or "").strip()
            label = f"Ch. {ch_num}" if ch_num else (ch_title or "Oneshot")
            if ch_num and ch_title:
                label = f"Ch. {ch_num} - {ch_title}"
            try:
                num = float(ch_num) if ch_num is not None else -1.0
            except ValueError:
                num = -1.0
            scan = ""
            for rel in ch.get("relationships") or []:
                if rel.get("type") == "scanlation_group":
                    scan = (rel.get("attributes") or {}).get("name") or ""
                    break
            url = f"https://mangadex.org/chapter/{cid_str}"
            cid = _ky_stable_id(url)
            _KY_CHAPTERS[(sid, mid, cid)] = url
            rows.append(
                {
                    "id": cid,
                    "name": label[:240],
                    "url": url,
                    "number": num if num >= 0 else None,
                    "uploaded": _ky_parse_ts(attrs.get("publishAt") or attrs.get("createdAt")),
                    "scanlator": scan[:90],
                }
            )
        total = int(data.get("total") or 0)
        offset += len(batch)
        if not batch or offset >= total:
            break

    if not rows:
        raise _KYMessage("فصلی برای این زبان در MangaDex پیدا نشد.")
    grouped = _ky_group_chapters(rows)
    latest = max(grouped, key=lambda r: r["uploaded"], default=grouped[0])
    _res = {"chapters": grouped, "latest": latest, "adult": is_adult}
    if _part:
        _res["partial"] = True
    return _res


def _wc_browse(row, payload):
    from bs4 import BeautifulSoup

    sid = row[3]
    page = payload["page"]
    limit = 24
    offset = (page - 1) * limit
    q = (payload.get("query") or "").strip()
    genre = _KY_GENRES.get(payload.get("genre") or "")
    is_latest = payload.get("type") == "LATEST" and not q and not genre

    if is_latest:
        r_lat = _ky_resilient(
            f"https://weebcentral.com/latest-updates/{page}",
            headers={"Referer": "https://weebcentral.com/"},
            timeout=16.0,
            impersonate=True,
            expect="html",
        )
        if r_lat:
            soup_lat = BeautifulSoup(r_lat.text, "html.parser")
            cards = []
            seen = set()
            for art in soup_lat.select("article"):
                m_a = art.select_one("a[href*='/series/']")
                if not m_a:
                    continue
                href = _ky_join("https://weebcentral.com/", m_a.get("href") or "")
                if href in seen:
                    continue
                seen.add(href)
                title = (art.get("data-tip") or "").strip()
                if not title:
                    t_nd = art.select_one(".truncate.font-semibold")
                    title = t_nd.get_text(" ", strip=True) if t_nd else ""
                img = art.select_one("img")
                cover = (img.get("src") or img.get("data-src") or "") if img else ""
                if not cover:
                    m_id = _ky_re.search(r"/series/([A-Za-z0-9]+)", href)
                    if m_id:
                        cover = f"https://temp.compsci88.com/cover/normal/{m_id[1]}.webp"
                last = None
                ch_a = art.select_one("a[href*='/chapters/']")
                if ch_a:
                    ch_href = _ky_join("https://weebcentral.com/", ch_a.get("href") or "")
                    sp = ch_a.select_one("span")
                    ch_txt = " ".join((sp.get_text(" ", strip=True) if sp else ch_a.get_text(" ", strip=True)).split())
                    t_nd = ch_a.select_one("time")
                    up = _ky_parse_ts((t_nd.get("datetime") or t_nd.get_text(" ", strip=True)) if t_nd else "")
                    last = {
                        "id": _ky_stable_id(ch_href),
                        "name": (ch_txt or "Chapter")[:240],
                        "url": ch_href,
                        "number": _ky_extract_ch_num(ch_txt, ch_href),
                        "uploaded": up,
                    }
                cards.append(_ky_register_card(sid, title or "Untitled", href, cover=cover, mode="py", last=last))
            if cards:
                return {"cards": cards, "more": len(cards) >= 24, "proxy": False}

    sort_by = "Latest Updates" if is_latest else "Popularity"
    params = {
        "limit": str(limit),
        "offset": str(offset),
        "sort": sort_by,
        "order": "Descending",
        "display_mode": "Minimal Display",
    }
    if q:
        params["text"] = q
    if genre:
        params["included_tag"] = genre[2]
        if payload.get("type") == "LATEST":
            params["sort"] = "Latest Updates"

    r = _ky_resilient(
        "https://weebcentral.com/search/data",
        params=params,
        headers={"Referer": "https://weebcentral.com/", "HX-Request": "true"},
        timeout=16.0,
        impersonate=True,
        expect="html",
    )
    if not r:
        raise _KYMessage("ارتباط با Weeb Central برقرار نشد.")
    soup = BeautifulSoup(r.text, "html.parser")

    cards = []
    seen = set()
    for art in soup.select("article"):
        a = art.select_one("a[href*='/series/']")
        if not a:
            continue
        href = _ky_join("https://weebcentral.com/", a.get("href") or "")
        if href in seen:
            continue
        seen.add(href)
        h2 = art.select_one("h2")
        title = (h2.get_text(" ", strip=True) if h2 else a.get("data-tip") or a.get_text(" ", strip=True))
        img = art.select_one("img")
        cover = (img.get("src") or img.get("data-src") or "") if img else ""
        if not cover:
            m_id = _ky_re.search(r"/series/([A-Za-z0-9]+)", href)
            if m_id:
                cover = f"https://temp.compsci88.com/cover/normal/{m_id[1]}.webp"
        tags = [sp.get_text(" ", strip=True) for sp in art.select("span")]
        cards.append(_ky_register_card(sid, title, href, cover=cover, adult=_ky_mature(tags), mode="py"))
    return {"cards": cards, "more": len(cards) >= limit, "proxy": False}


def _wc_chapters(row, mid):
    from bs4 import BeautifulSoup

    sid = row[3]
    manga_url = _KY_KNOWN[(sid, mid)]
    m = _ky_re.search(r"/series/([A-Za-z0-9]+)", manga_url)
    if not m:
        raise _KYMessage("شناسهٔ اثر Weeb Central نامعتبر است.")
    series_id = m[1]

    r = _ky_resilient(
        f"https://weebcentral.com/series/{series_id}/full-chapter-list",
        headers={"Referer": manga_url, "HX-Request": "true"},
        timeout=20.0,
        impersonate=True,
        expect="html",
    )
    if not r:
        raise _KYMessage("فهرست فصل‌های Weeb Central دریافت نشد.")
    soup = BeautifulSoup(r.text, "html.parser")

    rows = []
    for a in soup.select("a[href*='/chapters/']"):
        href = _ky_join("https://weebcentral.com/", a.get("href") or "")
        lbl = a.select_one("span.grow > span:first-child") or a.select_one("span.grow")
        text = " ".join((lbl.get_text(" ", strip=True) if lbl else a.get_text(" ", strip=True)).split())
        m_num = _ky_re.search(r"(?:chapter|ch\.?|episode|ep\.?)\s*([0-9]+(?:\.[0-9]+)?)", text, _ky_re.I)
        num = float(m_num[1]) if m_num else None
        date_node = a.select_one("time")
        uploaded = _ky_parse_ts(date_node.get("datetime") if date_node else "")
        cid = _ky_stable_id(href)
        _KY_CHAPTERS[(sid, mid, cid)] = href
        rows.append(
            {
                "id": cid,
                "name": (text or "Chapter")[:240],
                "url": href,
                "number": num,
                "uploaded": uploaded,
                "scanlator": "",
            }
        )
    if not rows:
        raise _KYMessage("فصلی پیدا نشد.")
    grouped = _ky_group_chapters(rows)
    latest = max(grouped, key=lambda r: r["uploaded"], default=grouped[0])
    return {"chapters": grouped, "latest": latest, "adult": False}


def _mpill_browse(row, payload):
    from bs4 import BeautifulSoup

    sid = row[3]
    q = (payload.get("query") or "").strip()
    page = payload["page"]
    genre = _KY_GENRES.get(payload.get("genre") or "")
    is_latest = payload.get("type") == "LATEST" and not q and not genre
    if q or genre:
        url = f"https://mangapill.com/search?q={_ky_quote(q)}&page={page}" + (f"&genre={_ky_quote(genre[2])}" if genre else "")
    elif is_latest:
        url = "https://mangapill.com/chapters"
    else:
        url = "https://mangapill.com/mangas/new"

    r = _ky_resilient(url, headers={"Referer": "https://mangapill.com/"}, timeout=16.0, impersonate=True, expect="html")
    if not r:
        raise _KYMessage("ارتباط با MangaPill برقرار نشد.")
    soup = BeautifulSoup(r.text, "html.parser")

    cards = []
    seen = set()
    if is_latest:
        for ch_a in soup.select("a[href*='/chapters/']"):
            ch_href = _ky_join("https://mangapill.com/", ch_a.get("href") or "")
            card_box = ch_a.parent
            for _ in range(3):
                if card_box and card_box.select_one("a[href*='/manga/']"):
                    break
                card_box = card_box.parent if card_box else None
            if not card_box:
                continue
            m_a = card_box.select_one("a[href*='/manga/']")
            if not m_a:
                continue
            href = _ky_join("https://mangapill.com/", m_a.get("href") or "")
            if not _ky_re.search(r"/manga/\d+/", href) or href in seen:
                continue
            title = " ".join(m_a.get_text(" ", strip=True).split())
            if not title or len(title) < 2:
                continue
            seen.add(href)
            img = card_box.select_one("img")
            cover = (img.get("data-src") or img.get("src") or "") if img else ""
            if cover.startswith("/"):
                cover = _ky_join("https://mangapill.com/", cover)
            ch_txt = ""
            for ca in card_box.select("a[href*='/chapters/']"):
                txt_cand = " ".join(ca.get_text(" ", strip=True).split()).lstrip("#").strip()
                if txt_cand:
                    ch_txt = txt_cand
                    break
            ch_num = _ky_extract_ch_num(ch_txt, ch_href)
            if not ch_txt and ch_num is not None:
                ch_txt = str(int(ch_num)) if float(ch_num).is_integer() else str(ch_num)
            t_node = card_box.select_one("time-ago, time")
            up = _ky_parse_ts((t_node.get("datetime") or t_node.get_text(" ", strip=True)) if t_node else "")
            last = {
                "id": _ky_stable_id(ch_href),
                "name": (f"Chapter {ch_txt}" if ch_txt and ch_txt[0].isdigit() else (ch_txt or "Chapter"))[:240],
                "url": ch_href,
                "number": ch_num,
                "uploaded": up,
            }
            cards.append(_ky_register_card(sid, title, href, cover=cover, mode="py", last=last))
        if cards:
            return {"cards": cards[:60], "more": False, "proxy": False}

    for a in soup.select("a[href*='/manga/']"):
        href = _ky_join("https://mangapill.com/", a.get("href") or "")
        if not _ky_re.search(r"/manga/\d+/", href) or href in seen:
            continue
        card_box = a.parent
        title_node = a.select_one("div, .font-black, .text-lg") or a
        title = " ".join(title_node.get_text(" ", strip=True).split())
        if not title and card_box:
            t2 = card_box.select_one("a[href*='/manga/'] div, .font-black")
            if t2:
                title = " ".join(t2.get_text(" ", strip=True).split())
        if not title or len(title) < 2:
            continue
        seen.add(href)
        img = (a.select_one("img") or (card_box.select_one("img") if card_box else None))
        cover = (img.get("data-src") or img.get("src") or "") if img else ""
        if cover.startswith("/"):
            cover = _ky_join("https://mangapill.com/", cover)
        cards.append(_ky_register_card(sid, title, href, cover=cover, mode="py"))
    return {"cards": cards[:60], "more": bool(q and len(cards) >= 20), "proxy": False}


def _mpill_chapters(row, mid):
    from bs4 import BeautifulSoup

    sid = row[3]
    manga_url = _KY_KNOWN[(sid, mid)]
    r = _ky_resilient(manga_url, headers={"Referer": "https://mangapill.com/"}, timeout=16.0, impersonate=True, expect="html")
    if not r:
        raise _KYMessage("صفحهٔ اثر در MangaPill باز نشد.")
    soup = BeautifulSoup(r.text, "html.parser")

    rows = []
    for a in soup.select("a[href*='/chapters/']"):
        href = _ky_join("https://mangapill.com/", a.get("href") or "")
        name = " ".join(a.get_text(" ", strip=True).split())
        num = _ky_extract_ch_num(name, href)
        cid = _ky_stable_id(href)
        _KY_CHAPTERS[(sid, mid, cid)] = href
        rows.append(
            {"id": cid, "name": (name or "Chapter")[:240], "url": href, "number": num, "uploaded": 0, "scanlator": ""}
        )
    if not rows:
        raise _KYMessage("فصلی برای این اثر در MangaPill پیدا نشد.")
    grouped = _ky_group_chapters(rows)
    return {"chapters": grouped, "latest": grouped[0], "adult": False}


def _asura_browse(row, payload):
    import html as _h
    from bs4 import BeautifulSoup

    sid = row[3]
    page = payload["page"]
    q = (payload.get("query") or "").strip()
    is_latest = payload.get("type") == "LATEST" and not q

    if is_latest and page == 1:
        r_home = _ky_resilient("https://asurascans.com/", headers={"Referer": "https://asurascans.com/"}, timeout=16.0, impersonate=True, expect="html")
        if r_home:
            prem_map = {}
            now_ms = int(_ky_time.time() * 1000)
            try:
                raw_h = _h.unescape(r_home.text)
                for m_ch in _ky_re.finditer(r'"number":\[0,([0-9.]+)\].*?"comic_public_url":\[0,"([^"]+)"\].*?"is_premium":\[0,(true|false)\]', raw_h):
                    c_path = m_ch[2].split("?")[0].rstrip("/")
                    c_num = float(m_ch[1])
                    is_p = (m_ch[3] == "true")
                    prem_map[(c_path, c_num)] = is_p
            except Exception:
                pass
            s_home = BeautifulSoup(r_home.text, "html.parser")
            sec = None
            for h2 in s_home.select("h2"):
                if "Latest Updates" in h2.get_text():
                    sec = h2.find_parent("section") or (h2.parent.parent if h2.parent else None)
                    break
            if sec:
                cards = []
                seen = set()
                for card_box in sec.select(".grid > div"):
                    a_m = card_box.select_one("a[href*='/comics/']")
                    if not a_m:
                        continue
                    href = _ky_join("https://asurascans.com/", a_m.get("href") or "").split("?")[0]
                    if "/chapter/" in href or href in seen:
                        continue
                    img = card_box.select_one("img")
                    title = (img.get("alt") or "").strip() if img else ""
                    if not title:
                        for node in card_box.select("a[href*='/comics/']:not([href*='/chapter/'])"):
                            t = " ".join(node.get_text(" ", strip=True).split())
                            if len(t) >= 2:
                                title = t
                                break
                    if not title or len(title) < 2:
                        continue
                    seen.add(href)
                    cover = (img.get("src") or img.get("data-src") or "") if img else ""
                    last = None
                    ch_a = card_box.select_one("a[href*='/chapter/']")
                    if ch_a:
                        ch_href = _ky_join("https://asurascans.com/", ch_a.get("href") or "").split("?")[0]
                        t_node = ch_a.select_one("time")
                        up = _ky_parse_ts((t_node.get("datetime") or t_node.get_text(" ", strip=True)) if t_node else "")
                        sp = ch_a.select_one("span")
                        ch_txt = " ".join((sp.get_text(" ", strip=True) if sp else ch_a.get_text(" ", strip=True)).split())
                        ch_num = _ky_extract_ch_num(ch_txt, ch_href)
                        c_rel = _ky_split(href).path.rstrip("/")
                        is_locked = bool(ch_num is not None and prem_map.get((c_rel, float(ch_num))))
                        last = {
                            "id": _ky_stable_id(ch_href),
                            "name": (ch_txt or "Chapter")[:240],
                            "url": ch_href,
                            "number": ch_num,
                            "uploaded": up,
                        }
                        if is_locked:
                            last["locked"] = True
                    cards.append(_ky_register_card(sid, title, href, cover=cover, mode="py", last=last))
                if cards:
                    return {"cards": cards[:60], "more": True, "proxy": False}

    url = f"https://asurascans.com/browse?page={page}"
    if q:
        url += f"&search={_ky_quote(q)}"
    elif not is_latest:
        url += "&sort=popular"

    r = _ky_resilient(url, headers={"Referer": "https://asurascans.com/"}, timeout=16.0, impersonate=True, expect="html")
    if not r:
        raise _KYMessage("ارتباط با Asura Scans برقرار نشد.")
    soup = BeautifulSoup(r.text, "html.parser")

    cards = []
    seen = set()
    for a in soup.select("a[href*='/comics/']"):
        href = _ky_join("https://asurascans.com/", a.get("href") or "").split("?")[0]
        if "/chapter/" in href or href in seen:
            continue
        img = a.select_one("img")
        title = (img.get("alt") or "").strip() if img else ""
        if not title:
            for node in a.select("span, h2, h3, div"):
                t = " ".join(node.get_text(" ", strip=True).split())
                if len(t) >= 2 and not _ky_re.fullmatch(r"[\d.]+|manhwa|manga|manhua|ongoing|completed", t, _ky_re.I):
                    title = t
                    break
        if not title:
            title = " ".join(a.get_text(" ", strip=True).split())
        if not title or len(title) < 2:
            continue
        seen.add(href)
        cover = (img.get("src") or img.get("data-src") or "") if img else ""
        cards.append(_ky_register_card(sid, title, href, cover=cover, mode="py"))
    return {"cards": cards[:60], "more": len(cards) >= 12, "proxy": False}


def _asura_chapters(row, mid):
    import html as _h
    from bs4 import BeautifulSoup

    sid = row[3]
    manga_url = _KY_KNOWN[(sid, mid)]
    r = _ky_resilient(manga_url, headers={"Referer": "https://asurascans.com/"}, timeout=16.0, impersonate=True, expect="html")
    if not r:
        raise _KYMessage("صفحهٔ اثر در Asura Scans باز نشد.")

    rows = []
    seen = set()
    now_ms = int(_ky_time.time() * 1000)
    base_series = manga_url.split("?", 1)[0].rstrip("/")
    try:
        unesc = _h.unescape(r.text)
        m_ch = _ky_re.search(r'"chapters":\[1,(\[\[0,.*?\]\])\],"seriesSlug"', unesc)
        if m_ch:
            arr = _ky_json.loads(m_ch[1])
            for entry in arr:
                if not isinstance(entry, list) or len(entry) < 2 or not isinstance(entry[1], dict):
                    continue
                obj = entry[1]
                slug = str((obj.get("slug") or [0, ""])[1] or "").strip()
                num_raw = (obj.get("number") or [0, None])[1]
                if not slug and num_raw is None:
                    continue
                try:
                    num = float(num_raw) if num_raw is not None else _ky_extract_ch_num(slug)
                except Exception:
                    num = _ky_extract_ch_num(slug)
                num_s = str(int(num)) if num is not None and float(num).is_integer() else (str(num) if num is not None else slug)
                href = f"{base_series}/chapter/{num_s}" if num is not None else f"{base_series}/{slug}"
                if href in seen:
                    continue
                seen.add(href)
                ctitle = str((obj.get("title") or [0, ""])[1] or "").strip()
                name = f"Chapter {num_s} - {ctitle}" if ctitle else f"Chapter {num_s}"
                pub_raw = (obj.get("published_at") or [0, ""])[1] or (obj.get("created_at") or [0, ""])[1] or (obj.get("time_ago") or [0, ""])[1]
                uploaded = _ky_parse_ts(pub_raw)
                is_prem = bool((obj.get("is_premium") or [0, False])[1])
                eau_raw = (obj.get("early_access_until") or [0, None])[1]
                unlock_at = _ky_parse_ts(eau_raw) if eau_raw else 0
                is_locked = is_prem or (unlock_at > now_ms)
                cid = _ky_stable_id(href)
                _KY_CHAPTERS[(sid, mid, cid)] = href
                rec = {
                    "id": cid,
                    "name": name[:240],
                    "url": href,
                    "number": num,
                    "uploaded": uploaded,
                    "scanlator": "Asura Scans",
                }
                if is_locked:
                    rec["locked"] = True
                    if unlock_at > now_ms:
                        rec["unlock_at"] = unlock_at
                rows.append(rec)
    except Exception:
        pass

    soup = BeautifulSoup(r.text, "html.parser")
    for a in soup.select("a[href*='/chapter/']"):
        href = _ky_join("https://asurascans.com/", a.get("href") or "").split("?")[0]
        if href in seen:
            continue
        text = " ".join(a.get_text(" ", strip=True).split())
        if text.lower() in ("first chapter", "new chapter", "latest chapter"):
            continue
        seen.add(href)
        m_num = _ky_re.search(r"/chapter/([0-9]+(?:\.[0-9]+)?)", href)
        num = float(m_num[1]) if m_num else None
        uploaded = 0
        ch_name = ""
        for node in a.find_all(["span", "div", "p", "time", "h3"]):
            t = " ".join(node.get_text(" ", strip=True).split())
            if not t:
                continue
            dt_val = node.get("datetime") or t
            ts = _ky_parse_ts(dt_val)
            if ts > 0 and not _ky_re.search(r"\b(?:chapter|ch\.?)\b", t, _ky_re.I):
                uploaded = ts
            elif not ch_name and _ky_re.search(r"\b(?:chapter|ch\.?)\s*[0-9]", t, _ky_re.I):
                ch_name = t
        if not uploaded:
            m_tail = _ky_re.search(
                r"(\d+\s+(?:second|minute|hour|day|week|month|year)s?\s+ago|(?:a|an|last)\s+(?:second|minute|hour|day|week|month|year)(?:\s+ago)?|[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4}|just now|yesterday|today)\s*$",
                text,
                _ky_re.I,
            )
            if m_tail:
                uploaded = _ky_parse_ts(m_tail[1])
                if not ch_name:
                    ch_name = text[:m_tail.start()].strip()
        name = ch_name or text or (f"Chapter {m_num[1]}" if m_num else "Chapter")
        if num is None:
            num = _ky_extract_ch_num(name, href)
        cid = _ky_stable_id(href)
        _KY_CHAPTERS[(sid, mid, cid)] = href
        rows.append(
            {"id": cid, "name": name[:240], "url": href, "number": num, "uploaded": uploaded, "scanlator": "Asura Scans"}
        )
    if not rows:
        raise _KYMessage("فصلی برای این اثر در Asura Scans پیدا نشد.")
    by_num = {}
    deduped = []
    for rec in rows:
        num = rec.get("number")
        if num is None:
            deduped.append(rec)
            continue
        ex = by_num.get(num)
        if ex is None:
            by_num[num] = rec
            deduped.append(rec)
        elif (bool(rec.get("locked")), rec.get("uploaded") or 0) > (
            bool(ex.get("locked")), ex.get("uploaded") or 0
        ):
            deduped[deduped.index(ex)] = rec
            by_num[num] = rec
    rows = deduped
    rows.sort(key=lambda x: x["number"] if x["number"] is not None else -1, reverse=True)
    grouped = _ky_group_chapters(rows)
    return {"chapters": grouped, "latest": grouped[0], "adult": False}


def _comix_extract_json(html_text):
    out = []
    for m in _ky_re.finditer(r"<script[^>]*id=[\"']initial-data[\"'][^>]*>(.*?)</script>", html_text, _ky_re.S | _ky_re.I):
        try:
            out.append(_ky_json.loads(m[1]))
        except Exception:
            pass
    if not out:
        for m in _ky_re.finditer(r"<script[^>]*>(\{\"page\":.*?\})</script>", html_text, _ky_re.S):
            try:
                out.append(_ky_json.loads(m[1]))
            except Exception:
                pass
    return out


def _comix_card_from_item(sid, item, base_host, adult_allowed=True):
    if not isinstance(item, dict):
        return None
    hid = item.get("hid") or ""
    slug = item.get("slug") or ""
    title = item.get("title") or ""
    if not hid or not title:
        return None
    raw_url = item.get("url") or ""
    if raw_url.startswith("/"):
        link = _ky_join(base_host + "/", raw_url)
    elif slug:
        link = f"{base_host}/title/{hid}-{slug}"
    else:
        link = f"{base_host}/title/{hid}"
    poster = item.get("poster") or {}
    cover = poster.get("medium") or poster.get("large") or poster.get("small") or ""
    if cover.startswith("/"):
        cover = _ky_join(base_host + "/", cover)
    cr = str(item.get("contentRating") or item.get("content_rating") or "").lower()
    adult = bool(item.get("is_nsfw")) or cr in ("erotica", "pornographic")
    lc = item.get("latestChapter") or item.get("latest_chapter")
    up = _ky_parse_ts(
        item.get("chapterUpdatedAt")
        or item.get("chapter_updated_at")
        or item.get("chapterUpdatedAtFormatted")
        or item.get("updatedAt")
        or item.get("updatedAtFormatted")
        or ""
    )
    last = None
    if lc is not None:
        try:
            num = float(lc)
            num_s = str(int(num)) if num.is_integer() else str(num)
            last = {"name": f"Chapter {num_s}", "number": num, "url": link, "uploaded": up}
        except Exception:
            pass
    elif up > 0:
        last = {"name": "فصل‌ها", "number": None, "url": link, "uploaded": up}
    return _ky_register_card(sid, title, link, cover=cover, adult=adult, mode="py", last=last)


def _comix_browse(row, payload):
    from bs4 import BeautifulSoup

    sid = row[3]
    q = (payload.get("query") or "").strip()
    page = payload["page"]
    ch = _ky_chapter_reader()
    cards = []
    seen = set()
    more = False

    genre = _KY_GENRES.get(payload.get("genre") or "")
    gq = f"&genres_in%5B%5D={genre[1]}" if genre and genre[1] else ""
    if genre and not genre[1]:
        return {"cards": [], "more": False, "proxy": False, "genreUnsupported": True}
    if q:
        api_pq = f"/api/v1/manga?keyword={_ky_quote(q)}&page={page}&limit=28{gq}"
    elif gq:
        api_pq = f"/api/v1/manga?order%5B{'chapter_updated_at' if payload.get('type') == 'LATEST' else 'score'}%5D=desc&page={page}&limit=28{gq}"
    elif payload.get("type") == "LATEST":
        api_pq = f"/api/v1/manga?order%5Bchapter_updated_at%5D=desc&page={page}&limit=28"
    else:
        api_pq = f"/api/v1/manga?order%5Bscore%5D=desc&page={page}&limit=28"

    data, used_host = ch._comix_api_get(api_pq)
    if data and isinstance(data.get("result"), dict):
        res = data["result"]
        for item in res.get("items") or []:
            c = _comix_card_from_item(sid, item, used_host)
            if c and c["url"] not in seen:
                seen.add(c["url"])
                cards.append(c)
        meta = res.get("meta") or {}
        more = int(meta.get("page") or page) < int(meta.get("lastPage") or 1)
        if cards or gq:
            return {"cards": cards[:60], "more": more, "proxy": False}

    r = None
    used_base = "https://comix.ws"
    for host in ch._comix_hosts():
        target = f"{host}/browse?keyword={_ky_quote(q)}&page={page}" if q else f"{host}/home"
        r = _ky_resilient(target, headers={"Referer": host + "/"}, timeout=14.0, impersonate=True, expect="html")
        if r and len(r.text) > 3000:
            used_base = host
            break
    if not r:
        raise _KYMessage("ارتباط با Comix برقرار نشد.")
    txt = r.text

    for block in _comix_extract_json(txt):
        queries = block.get("queries") or {}
        for qval in queries.values():
            items = qval if isinstance(qval, list) else (qval.get("items") or qval.get("data") or []) if isinstance(qval, dict) else []
            for item in items:
                c = _comix_card_from_item(sid, item, used_base)
                if c and c["url"] not in seen:
                    seen.add(c["url"])
                    cards.append(c)
    if not cards:
        soup = BeautifulSoup(txt, "html.parser")
        for a in soup.select("a[href*='/title/']"):
            href = _ky_join(used_base + "/", a.get("href") or "").split("?")[0]
            if href.count("/") > 4 or href in seen:
                continue
            title = " ".join(a.get_text(" ", strip=True).split())
            if not title:
                continue
            seen.add(href)
            img = a.select_one("img")
            cover = _ky_join(used_base + "/", img.get("src") or "") if img and img.get("src") else ""
            cards.append(_ky_register_card(sid, title, href, cover=cover, mode="py"))
    return {"cards": cards[:60], "more": bool(q and len(cards) >= 20), "proxy": False}


def _comix_chapters(row, mid):
    from bs4 import BeautifulSoup

    sid = row[3]
    manga_url = _KY_KNOWN[(sid, mid)]
    p = _ky_split(manga_url)
    pref_host = f"{p.scheme}://{p.netloc}" if p.netloc else "https://comix.ws"
    m_hid = _ky_re.search(r"/title/([^/?#]+)", p.path)
    hid = m_hid[1].split("-", 1)[0] if m_hid else ""

    ch = _ky_chapter_reader()
    rows = []
    seen = set()

    comix_partial = False
    if hid:
        page_num = 1
        last_page = 1
        used_base = pref_host
        while page_num <= last_page and page_num <= 50:
            data = None
            got_host = ""
            for _try in range(4):
                data, got_host = ch._comix_api_get(
                    f"/api/v1/manga/{hid}/chapters?page={page_num}&limit=100&order%5Bnumber%5D=desc&v=0&w=0",
                    preferred_host=used_base,
                    referer=manga_url,
                )
                if data and isinstance(data.get("result"), dict):
                    break
                _ky_time.sleep(0.6 * (_try + 1))
            if not data or not isinstance(data.get("result"), dict):
                if page_num == 1:
                    break
                comix_partial = True
                page_num += 1
                continue
            used_base = got_host or used_base
            res = data["result"]
            meta = res.get("meta") or {}
            last_page = int(meta.get("lastPage") or 1)
            items = res.get("items") or []
            if not items:
                break
            for it in items:
                if not isinstance(it, dict):
                    continue
                ch_id = it.get("id")
                num = it.get("number")
                raw_u = it.get("url") or ""
                if raw_u:
                    href = _ky_join(used_base + "/", raw_u).split("?")[0]
                elif ch_id:
                    num_slug = str(int(num)) if isinstance(num, (int, float)) and float(num).is_integer() else str(num or "")
                    href = f"{used_base}/title/{m_hid[1]}/{ch_id}-chapter-{num_slug}"
                else:
                    continue
                if href in seen:
                    continue
                seen.add(href)
                try:
                    num_f = float(num) if num is not None else None
                except Exception:
                    num_f = None
                num_s = (str(int(num_f)) if num_f.is_integer() else str(num_f)) if num_f is not None else ""
                ch_title = (it.get("name") or "").strip()
                name = f"Chapter {num_s}" if num_s else (ch_title or "Chapter")
                if ch_title and num_s and ch_title.lower() not in name.lower():
                    name = f"{name} - {ch_title}"
                grp = it.get("group") or {}
                scanlator = (grp.get("name") or ("Official" if it.get("isOfficial") else "")).strip()
                uploaded = _ky_parse_ts(it.get("createdAt") or it.get("createdAtFormatted") or "")
                cid = _ky_stable_id(href)
                _KY_CHAPTERS[(sid, mid, cid)] = href
                rows.append({
                    "id": cid,
                    "name": name[:240],
                    "url": href,
                    "number": num_f,
                    "uploaded": uploaded,
                    "scanlator": scanlator[:90],
                })
            page_num += 1

    if not rows:
        r = None
        used_base = pref_host
        for host in ch._comix_hosts(pref_host):
            cand = host + p.path
            r = _ky_resilient(cand, headers={"Referer": host + "/"}, timeout=14.0, impersonate=True, expect="html")
            if r and len(r.text) > 2000:
                used_base = host
                break
        if not r:
            raise _KYMessage("صفحهٔ اثر در Comix باز نشد.")
        soup = BeautifulSoup(r.text, "html.parser")
        for a in soup.select("a[href*='/title/']"):
            href = _ky_join(used_base + "/", a.get("href") or "").split("?")[0]
            if href in seen or href.rstrip("/") == manga_url.rstrip("/"):
                continue
            if not _ky_re.search(r"/title/[^/]+/\d+", href):
                continue
            seen.add(href)
            text = " ".join(a.get_text(" ", strip=True).split())
            m_num = _ky_re.search(r"chapter[- ]?([0-9]+(?:\.[0-9]+)?)", href + " " + text, _ky_re.I)
            num = float(m_num[1]) if m_num else None
            cid = _ky_stable_id(href)
            _KY_CHAPTERS[(sid, mid, cid)] = href
            rows.append({"id": cid, "name": (text or "Chapter")[:240], "url": href, "number": num, "uploaded": 0, "scanlator": ""})
        if not rows:
            for m_u in _ky_re.finditer(r'"(?:first|latest)ChapterUrl"\s*:\s*"([^"]+)"', r.text):
                href = _ky_join(used_base + "/", m_u[1].replace("\\/", "/")).split("?")[0]
                if href in seen or not _ky_re.search(r"/title/[^/]+/\d+", href):
                    continue
                seen.add(href)
                m_num = _ky_re.search(r"chapter[- ]?([0-9]+(?:\.[0-9]+)?)", href, _ky_re.I)
                num = float(m_num[1]) if m_num else None
                cid = _ky_stable_id(href)
                _KY_CHAPTERS[(sid, mid, cid)] = href
                rows.append({"id": cid, "name": f"Chapter {m_num[1]}" if m_num else "Chapter", "url": href, "number": num, "uploaded": 0, "scanlator": ""})

    if not rows:
        raise _KYMessage("فصلی برای این اثر در Comix پیدا نشد.")
    grouped = _ky_group_chapters(rows)
    out = {"chapters": grouped, "latest": grouped[0], "adult": False}
    if comix_partial:
        out["partial"] = True
    return out


_XCOMIC_BASES = ("https://xcomic.me", "https://comik.to", "https://xcomic.net")
_XCOMIC_FLAG_LANGS = {
    "🇬🇧": "en", "🇺🇸": "en", "🇦🇺": "en", "🇨🇦": "en",
    "🇮🇷": "fa", "🇸🇦": "ar", "🇪🇬": "ar",
    "🇫🇷": "fr", "🇩🇪": "de", "🇮🇹": "it", "🇵🇱": "pl",
    "🇪🇸": "es", "🇲🇽": "es-419", "🇦🇷": "es-419",
    "🇵🇹": "pt", "🇧🇷": "pt-BR",
    "🇷🇺": "ru", "🇺🇦": "uk", "🇹🇷": "tr",
    "🇮🇩": "id", "🇻🇳": "vi", "🇹🇭": "th",
    "🇯🇵": "ja", "🇰🇷": "ko", "🇨🇳": "zh", "🇹🇼": "zh-Hant", "🇭🇰": "zh-Hant",
}


def _xcomic_browse(row, payload):
    from bs4 import BeautifulSoup

    sid, want_lang = row[3], (row[2] or "").lower()
    q = (payload.get("query") or "").strip()
    page = payload["page"]
    r = None
    used_base = _XCOMIC_BASES[0]
    for base in _XCOMIC_BASES:
        url = f"{base}/search?word={_ky_quote(q)}&page={page}" if q else f"{base}/?page={page}"
        r = _ky_resilient(url, headers={"Referer": base + "/"}, timeout=14.0, impersonate=True, expect="html")
        if r and len(r.text) > 5000:
            used_base = base
            break
    if not r:
        raise _KYMessage("ارتباط با XCOMIC برقرار نشد.")
    soup = BeautifulSoup(r.text, "html.parser")

    cards = []
    seen = set()
    for a in soup.select("a[href*='/title/']"):
        href = _ky_clean_url(a.get("href") or "", used_base).split("?")[0]
        if href.count("/") > 4 or href in seen:
            continue
        img = a.select_one("img") or (a.parent.select_one("img") if a.parent else None)
        title = (img.get("alt") if img and img.get("alt") else "") or " ".join(a.get_text(" ", strip=True).split())
        title = title.strip()
        if not title or len(title) < 2:
            continue
        seen.add(href)
        cover = _ky_clean_url((img.get("data-src") or img.get("src") or "") if img else "", used_base)
        last = None
        box = a.find_parent(class_=lambda c: c and "flex" in str(c)) or a.parent
        if box:
            best_key = None
            for ch_a in box.select("a[href*='/chapter/']"):
                ch_href = _ky_clean_url(ch_a.get("href") or "", used_base).split("?")[0]
                ch_txt = _ky_re.sub(r"[\uf000-\uf8ff]+", "", " ".join(ch_a.get_text(" ", strip=True).split())).strip()
                if not ch_txt:
                    continue
                ch_row = ch_a.parent.parent if (ch_a.parent and ch_a.parent.parent) else ch_a.parent
                up = 0
                lang_hit = 0
                if ch_row:
                    row_txt = " ".join(ch_row.get_text(" ", strip=True).split())
                    if want_lang not in ("", "all"):
                        for fl, lc in _XCOMIC_FLAG_LANGS.items():
                            if fl in row_txt and (lc.lower() == want_lang or (want_lang in ("es", "pt") and lc.lower().startswith(want_lang))):
                                lang_hit = 1
                                break
                    for nd in ch_row.find_all(["time", "span", "div"], recursive=True):
                        t_raw = nd.get("data-time") or nd.get("datetime") or nd.get_text(" ", strip=True)
                        if not t_raw:
                            continue
                        if not nd.get("data-time") and not nd.get("datetime") and _ky_re.search(r"\b(?:chapter|ch\.?|vol)\b", nd.get_text(" ", strip=True), _ky_re.I):
                            continue
                        t_val = _ky_parse_ts(t_raw)
                        if t_val > 0:
                            up = t_val
                            break
                num_v = _ky_extract_ch_num(ch_txt, ch_href)
                cand = {
                    "id": _ky_stable_id(ch_href),
                    "name": ch_txt[:240],
                    "url": ch_href,
                    "number": num_v,
                    "uploaded": up,
                }
                ck = (lang_hit, up, float(num_v) if num_v is not None else -1.0)
                if best_key is None or ck > best_key:
                    best_key = ck
                    last = cand
        cards.append(_ky_register_card(sid, title, href, cover=cover, mode="py", last=last))
    return {"cards": cards[:60], "more": len(cards) >= 20, "proxy": False}


def _xcomic_parse_html_chapters(soup, used_base, manga_url, sid, mid, seen, rows):
    for a in soup.select("a[href*='/chapter/'], a[href*='/title/']"):
        href = _ky_clean_url(a.get("href") or "", used_base).split("?")[0]
        if href in seen or href.rstrip("/") == manga_url.rstrip("/"):
            continue
        if "/chapter/" not in href and href.count("/") <= 4:
            continue
        raw_text = " ".join(a.get_text(" ", strip=True).split())
        text = _ky_re.sub(r"[\uf000-\uf8ff]+", "", raw_text).strip()
        if not text:
            continue
        uploaded = 0
        row_box = a.parent
        for _ in range(3):
            if not row_box:
                break
            for nd in row_box.find_all(["time", "span", "div"], recursive=True):
                nt = " ".join(nd.get_text(" ", strip=True).split())
                dt_raw = nd.get("data-time") or nd.get("datetime") or nt
                if not dt_raw or (not nd.get("data-time") and not nd.get("datetime") and (nt == raw_text or len(nt) > 40 or _ky_re.search(r"\b(?:chapter|ch\.?|vol)\b", nt, _ky_re.I))):
                    continue
                ts = _ky_parse_ts(dt_raw)
                if ts > 0:
                    uploaded = ts
                    break
            if uploaded:
                break
            row_box = row_box.parent
        seen.add(href)
        num = _ky_extract_ch_num(text, href)
        cid = _ky_stable_id(href)
        _KY_CHAPTERS[(sid, mid, cid)] = href
        rows.append({"id": cid, "name": text[:240], "url": href, "number": num, "uploaded": uploaded, "scanlator": ""})


def _xcomic_chapters(row, mid):
    import html as _h
    from email.utils import parsedate_to_datetime as _parse_rfc2822
    from bs4 import BeautifulSoup

    sid, want_lang = row[3], (row[2] or "").lower()
    manga_url = _ky_clean_url(_KY_KNOWN[(sid, mid)])
    p = _ky_split(manga_url)
    cand_base = f"{p.scheme}://{p.netloc}" if p.netloc else _XCOMIC_BASES[0]
    used_base = cand_base if cand_base in _XCOMIC_BASES else _XCOMIC_BASES[0]
    bases = [used_base] + [b for b in _XCOMIC_BASES if b != used_base]

    rows = []
    seen = set()

    rss_resp = None
    for base in bases:
        rss_url = f"{base}/rss{p.path.rstrip('/')}.xml"
        rss_resp = _ky_resilient(rss_url, headers={"Referer": base + "/"}, timeout=14.0, impersonate=True, expect="any")
        if rss_resp and rss_resp.status_code == 200 and "<item>" in rss_resp.text:
            used_base = base
            break
        rss_resp = None

    if rss_resp:
        for m_item in _ky_re.finditer(r"<item>(.*?)</item>", rss_resp.text, _ky_re.S):
            blk = m_item[1]
            m_link = _ky_re.search(r"<link>\s*([^<\s]+)\s*</link>", blk)
            if not m_link:
                continue
            href = _ky_clean_url(_h.unescape(m_link[1]).strip(), used_base).split("?")[0]
            if href in seen:
                continue
            m_title = _ky_re.search(r"<title>(.*?)</title>", blk, _ky_re.S)
            raw_title = _h.unescape(m_title[1]).strip() if m_title else "Chapter"
            ch_part = raw_title
            m_ch_split = _ky_re.search(r"((?:Vol(?:ume)?\.?\s*\d+\s*)?(?:Ch(?:apter)?\.?|Ep(?:isode)?\.?)\s*[0-9]+(?:\.[0-9]+)?.*)$", raw_title, _ky_re.I)
            if m_ch_split:
                ch_part = m_ch_split[1].strip()
            elif " - " in raw_title:
                ch_part = raw_title.rsplit(" - ", 1)[-1].strip()
            uploaded = 0
            m_pub = _ky_re.search(r"<pubDate>(.*?)</pubDate>", blk)
            if m_pub:
                try:
                    uploaded = int(_parse_rfc2822(m_pub[1].strip()).timestamp() * 1000)
                except Exception:
                    uploaded = 0
            seen.add(href)
            num = _ky_extract_ch_num(ch_part or raw_title, href)
            cid = _ky_stable_id(href)
            _KY_CHAPTERS[(sid, mid, cid)] = href
            rows.append({"id": cid, "name": ch_part[:240], "url": href, "number": num, "uploaded": uploaded, "scanlator": ""})

    r = None
    for base in [used_base] + [b for b in bases if b != used_base]:
        cand = base + p.path
        r = _ky_resilient(cand, headers={"Referer": base + "/"}, timeout=14.0, impersonate=True, expect="html")
        if r and len(r.text) > 5000:
            used_base = base
            break
    if r:
        soup = BeautifulSoup(r.text, "html.parser")
        _xcomic_parse_html_chapters(soup, used_base, manga_url, sid, mid, seen, rows)

        source_cands = []
        fallback_cands = []
        for card in soup.select(".border.border-base-300"):
            a_src = card.select_one("a[href*='/source/']")
            if not a_src:
                continue
            src_href = _ky_clean_url(a_src.get("href") or "", used_base).split("?")[0]
            if "/source/" not in src_href:
                continue
            src_path = _ky_split(src_href).path
            txt = " ".join(card.get_text(" ", strip=True).split())
            m_cnt = _ky_re.search(r"(\d+)\s+chapters?", txt, _ky_re.I)
            cnt = int(m_cnt[1]) if m_cnt else 0
            flag = txt.split(" ", 1)[0] if txt else ""
            card_lang = (_XCOMIC_FLAG_LANGS.get(flag) or "").lower()
            fallback_cands.append((cnt, src_path))
            if want_lang in ("", "all") or card_lang == want_lang or (want_lang == "es" and card_lang.startswith("es")) or (want_lang == "pt" and card_lang.startswith("pt")):
                source_cands.append((cnt, src_path))
        pick_srcs = source_cands if source_cands else fallback_cands
        pick_srcs.sort(key=lambda x: x[0], reverse=True)
        pick_urls = [_ky_join(used_base + "/", sh) for _, sh in pick_srcs[:8]]
        if pick_urls:
            def _fetch_src_page(su):
                rs = _ky_resilient(su, headers={"Referer": manga_url}, timeout=12.0, impersonate=True, expect="html")
                return rs.text if rs and len(rs.text) > 2000 else ""
            with _KYPool(max_workers=4) as pool:
                for html_txt in pool.map(_fetch_src_page, pick_urls):
                    if html_txt:
                        _xcomic_parse_html_chapters(BeautifulSoup(html_txt, "html.parser"), used_base, manga_url, sid, mid, seen, rows)
    elif not rows:
        raise _KYMessage("صفحهٔ اثر در XCOMIC باز نشد.")

    if not rows:
        raise _KYMessage("فصلی برای این اثر در XCOMIC پیدا نشد.")
    grouped = _ky_group_chapters(rows)
    return {"chapters": grouped, "latest": grouped[0], "adult": False}


def _mf_lang(lang):
    return {"es-419": "es-la", "pt-BR": "pt-br"}.get(lang, lang)


def _mf_browse(row, payload):
    sid, lang = row[3], _mf_lang(row[2])
    page = payload["page"]
    q = (payload.get("query") or "").strip()
    ch = _ky_chapter_reader()
    params = [("languages[]", lang), ("page", str(page)), ("limit", "50")]
    if q:
        params.append(("keyword", q))
    elif payload.get("type") == "LATEST":
        params.append(("order[chapter_updated_at]", "desc"))
    else:
        params.append(("order[views_30d]", "desc"))
    data = ch._mf_api("/api/v2/titles", params)
    if not data:
        raise _KYMessage("ارتباط با MangaFire برقرار نشد.")
    cards = []
    for item in data.get("data") or []:
        hid = str(item.get("id") or "")
        slug = str(item.get("slug") or "")
        title = str(item.get("title") or "")
        if not hid or not title:
            continue
        link = f"https://mangafire.to/title/{hid}-{slug}" if slug else f"https://mangafire.to/title/{hid}"
        poster = item.get("poster") or {}
        cover = poster.get("medium") or poster.get("large") or poster.get("small") or ""
        last = None
        lc = item.get("latest_chapter") or item.get("latestChapter")
        up = _ky_parse_ts(item.get("chapter_updated_at") or item.get("chapterUpdatedAt") or "")
        if lc is not None:
            try:
                num = float(lc)
                num_s = str(int(num)) if num.is_integer() else str(num)
                last = {"name": f"Chapter {num_s}", "number": num, "url": link, "uploaded": up}
            except Exception:
                pass
        elif up > 0:
            last = {"name": "فصل‌ها", "number": None, "url": link, "uploaded": up}
        cards.append(_ky_register_card(sid, title, link, cover=cover, ref=hid, mode="py", last=last))
    meta = data.get("meta") or {}
    has_next = bool(meta.get("has_more") or meta.get("hasNext") or page < int(meta.get("last_page") or 1))
    return {"cards": cards, "more": has_next, "proxy": False}

def _mf_chapters(row, mid):
    _part = False
    sid, lang = row[3], _mf_lang(row[2])
    manga_url = _KY_KNOWN[(sid, mid)]
    hid = _KY_WORK_REF.get((sid, mid))
    if not hid:
        last = manga_url.rstrip("/").rsplit("/", 1)[-1]
        hid = last.split(".")[-1] if "." in last else last.split("-")[0]
    if not hid:
        raise _KYMessage("شناسهٔ اثر MangaFire پیدا نشد.")
    ch_mod = _ky_chapter_reader()
    rows = []
    page = 1
    while page <= 40:
        data = None
        for _try in range(3):
            try:
                data = ch_mod._mf_api(
                    f"/api/v2/titles/{hid}/chapters",
                    [("language", lang), ("order", "desc"), ("page", str(page)), ("limit", "200"), ("with_total", "1")],
                    referer=manga_url,
                )
            except Exception:
                data = None
            if data:
                break
        if not data:
            _part = bool(rows)
            break
        items = data.get("data") or []
        for item in items:
            cid_api = item.get("id")
            if not cid_api:
                continue
            num = item.get("number")
            cname = (item.get("name") or "").strip()
            num_str = str(int(num)) if isinstance(num, (int, float)) and float(num).is_integer() else str(num or "")
            label = f"Chapter {num_str}" if num_str else (cname or "Chapter")
            if num_str and cname:
                label = f"Chapter {num_str}: {cname}"
            ch_url = f"https://mangafire.to/chapter/{cid_api}"
            cid = _ky_stable_id(ch_url)
            _KY_CHAPTERS[(sid, mid, cid)] = ch_url
            rows.append(
                {
                    "id": cid,
                    "name": label[:240],
                    "url": ch_url,
                    "number": float(num) if num is not None else None,
                    "uploaded": _ky_parse_ts(item.get("created_at") or item.get("createdAt")),
                    "scanlator": str(item.get("type") or "")[:60],
                }
            )
        meta = data.get("meta") or {}
        last_page = int(meta.get("last_page") or meta.get("lastPage") or 1)
        if not items or page >= last_page:
            break
        if page == 40 and last_page > 40:
            _part = True
        page += 1
    if not rows:
        raise _KYMessage("فصلی برای این زبان در MangaFire پیدا نشد.")
    grouped = _ky_group_chapters(rows)
    numbered = [r for r in grouped if isinstance(r.get("number"), (int, float))]
    latest = max(numbered, key=lambda r: r["number"]) if numbered else grouped[0]
    _res = {"chapters": grouped, "latest": latest, "adult": False}
    if _part:
        _res["partial"] = True
    return _res


def _geko_browse(row, payload):
    from bs4 import BeautifulSoup

    sid, base = row[3], row[1].rstrip("/")
    q = (payload.get("query") or "").strip()
    params = {"page": str(payload["page"])}
    if q:
        params["q"] = q
    else:
        params["sort"] = "latest" if payload.get("type") == "LATEST" else "popular_weekly"
    url = base + "/browse-comics/data/?" + _ky_urlencode(params)
    r = _ky_resilient(url, headers={"Referer": base + "/browse-comics/"}, timeout=16.0, impersonate=True, expect="json")
    data = None
    if r is not None:
        try:
            data = r.json()
        except Exception:
            data = None
    if not isinstance(data, dict) or "results_html" not in data:
        raise _KYMessage("ارتباط با MangaGeko برقرار نشد.")
    soup = BeautifulSoup(data.get("results_html") or "", "html.parser")
    cards = []
    seen = set()
    for art in soup.select("article.comic-card"):
        a = art.select_one(".comic-card__title a") or art.select_one(".comic-card__cover a")
        if not a:
            continue
        href = _ky_join(base + "/", a.get("href") or "")
        title = " ".join(a.get_text(" ", strip=True).split())
        img = art.select_one(".comic-card__cover img")
        if not title and img:
            title = (img.get("alt") or "").strip()
        if not title or "/manga/" not in href or href in seen:
            continue
        seen.add(href)
        cover = (img.get("src") or "") if img else ""
        cards.append(_ky_register_card(sid, title, href, cover))
    return {"cards": cards, "hasNextPage": payload["page"] < int(data.get("num_pages") or 1)}


def _generic_cms_browse(row, payload):
    from bs4 import BeautifulSoup

    sid, base = row[3], row[1].rstrip("/")
    ch_mod = _ky_chapter_reader()
    q = (payload.get("query") or "").strip()
    page = payload["page"]
    candidates = (
        [f"{base}/?s={_ky_quote(q)}&post_type=wp-manga", f"{base}/?s={_ky_quote(q)}", f"{base}/search?q={_ky_quote(q)}"]
        if q
        else [
            f"{base}/genre/all?sort={'latest' if payload.get('type') == 'LATEST' else 'popular'}&page={page}",
            base + (f"/page/{page}/" if page > 1 else "/"),
            f"{base}/manga/?m_orderby={'latest' if payload.get('type') == 'LATEST' else 'views'}",
        ]
    )
    if not ("saiyanmanga.com" in base or "mangagoku.com" in base):
        candidates = candidates[1:] if not q else candidates
    html_text = ""
    for target in candidates:
        r = _ky_resilient(target, headers={"Referer": base + "/"}, timeout=14.0, impersonate=True, expect="html")
        if r and len(r.text) > 1500:
            html_text = r.text
            break
    if not html_text:
        raise _KYTransport("اتصال به سایت با تمام روش‌ها برقرار نشد.")
    soup = BeautifulSoup(html_text, "html.parser")

    cards = []
    seen = set()
    selectors = (
        ".page-item-detail .item-thumb a",
        ".c-tabs-item__content .tab-thumb a",
        ".bs .bsx a",
        ".utao .uta a.series",
        ".listupd .bsx a",
        "a[href*='/manga/']",
        "a[href*='/comic/']",
        "a[href*='/series/']",
        "a[href*='/title/']",

        "a[href*='/manhwa/']", "a[href*='/manhua/']", "a[href*='/webtoon/']", "a[href*='/webtoons/']",
        "a[href*='/komik/']", "a[href*='/comics/']", "a[href*='/serie/']", "a[href*='/obra/']", "a[href*='/obras/']",
        "a[href*='/truyen-tranh/']", "a[href*='/truyen/']", "a[href*='/book/']", "a[href*='/books/']",
        "a[href*='/mangas/']", "a[href*='/seri/']", "a[href*='/detail/']", "a[href*='/read/']",
    )
    for sel in selectors:
        nodes = soup.select(sel)
        if not nodes:
            continue
        for a in nodes:
            href = ch_mod._restore_goog_url(_ky_join(base + "/", a.get("href") or "").split("?")[0])
            if not _ky_public_home(href) or href.rstrip("/") == base or href in seen:
                continue

            href = _ky_re.sub(r"/(?:chapter|ch|episode|ep)[-_]?\d+(?:[.-]\d+)?/?$", "/", href, flags=_ky_re.I)
            if href.rstrip("/") == base or href in seen:
                continue

            _segs = [x for x in _ky_split(href).path.split("/") if x]
            if not _segs or (len(_segs) == 1 and _segs[0].lower() in ("manga", "comic", "comics", "series", "title", "manhwa", "manhua", "webtoon", "webtoons", "list", "mangas", "project", "projects", "komik", "serie", "obra", "obras", "truyen", "truyen-tranh", "book", "books", "seri", "detail", "read")):
                continue
            if _segs[-1].lower() in ("random", "list", "latest", "popular", "new", "all", "page", "genres", "az-list") or any(x.lower().endswith(("-genre", "genre", "genres", "-list")) for x in _segs[:-1] + ([_segs[0]] if len(_segs) == 1 else [])):
                continue
            if len(_segs) >= 2 and _segs[-2].lower() == "page" and _segs[-1].isdigit():
                continue
            if _ky_re.search(r"/(?:chapter|episode|genre|tag|login|register|wp-admin)/", href, _ky_re.I):
                continue
            box = a.find_parent(class_=_ky_re.compile(r"page-item-detail|c-tabs-item|bsx|utao|card|item|group")) or a.parent
            img = a.select_one("img") or (box.select_one("img") if box else None)
            title = (a.get("title") or (img.get("alt") if img else "") or "").strip()
            if not title and box:
                hn = box.select_one("h3, h4, h2, .post-title, .tt")
                if hn:
                    title = " ".join(hn.get_text(" ", strip=True).split())
            if not title:
                title = " ".join(a.get_text(" ", strip=True).split())
            if not title or len(title) < 2:
                continue
            seen.add(href)
            cover = (img.get("data-src") or img.get("data-lazy-src") or img.get("src") or "") if img else ""
            cover = ch_mod._restore_goog_url(cover)
            if cover.startswith("/"):
                cover = _ky_join(base + "/", cover)
            last = None
            if box:
                for sp in box.select("span"):
                    st = " ".join(sp.get_text(" ", strip=True).split())
                    if _ky_re.fullmatch(r"(?:Ch(?:apter)?\.?\s*)[0-9]+(?:\.[0-9]+)?", st, _ky_re.I):
                        last = {
                            "id": _ky_stable_id(href + "|" + st),
                            "name": st[:240],
                            "url": href,
                            "number": _ky_extract_ch_num(st),
                            "uploaded": 0,
                        }
                        break
            cards.append(_ky_register_card(sid, title, href, cover=cover, mode="py", last=last))
        if len(cards) >= 3:
            break
    if not cards:
        raise _KYMessage("قالب این سایت در حالت پایتونی پشتیبانی نشد.")
    return {"cards": cards[:60], "more": len(cards) >= 16, "proxy": False}


def _generic_cms_chapters(row, mid):
    from bs4 import BeautifulSoup

    sid, base = row[3], row[1].rstrip("/")
    ch_mod = _ky_chapter_reader()
    manga_url = ch_mod._restore_goog_url(_KY_KNOWN[(sid, mid)])
    m_api = _ky_re.search(r"^(https?://[^/]+)/manga/([^/?#]+)", manga_url)
    if m_api and any(d in manga_url for d in ("saiyanmanga.com", "mangagoku.com")):
        r_api = _ky_resilient(
            f"{m_api[1]}/api/manga/{_ky_quote(m_api[2])}/chapters?limit=-1",
            headers={"Referer": manga_url, "Accept": "application/json"},
            timeout=14.0,
            impersonate=True,
            expect="json",
        )
        if r_api:
            try:
                api_chs = (_ky_json.loads(r_api.text).get("data") or {}).get("chapters") or []
                if api_chs:
                    rows = []
                    base_sm = f"{m_api[1]}/manga/{m_api[2]}/"
                    for it in api_chs:
                        cslug = str(it.get("chapter_slug") or "").strip()
                        if not cslug:
                            continue
                        cu = base_sm + cslug
                        cid = _ky_stable_id(cu)
                        _KY_CHAPTERS[(sid, mid, cid)] = cu
                        cname = str(it.get("chapter_name") or cslug).strip()
                        cnum = it.get("chapter_num")
                        try:
                            num_f = float(cnum) if cnum is not None else _ky_extract_ch_num(cname, cu)
                        except Exception:
                            num_f = _ky_extract_ch_num(cname, cu)
                        rows.append({
                            "id": cid,
                            "name": cname[:240],
                            "url": cu,
                            "number": num_f,
                            "uploaded": _ky_parse_ts(it.get("updated_at") or it.get("created_at") or ""),
                            "scanlator": "",
                        })
                    if rows:
                        grouped = _ky_group_chapters(rows)
                        latest = max(grouped, key=lambda r: r["uploaded"], default=grouped[0])
                        return {"chapters": grouped, "latest": latest, "adult": False}
            except Exception:
                pass

    r = _ky_resilient(manga_url, headers={"Referer": base + "/"}, timeout=16.0, impersonate=True, expect="html")
    if not r:
        raise _KYMessage("صفحهٔ اثر باز نشد.")
    soup = BeautifulSoup(r.text, "html.parser")
    nodes = soup.select(".wp-manga-chapter a, #chapterlist a, .eplister a, .chapter-list a, ul.main li a, .chapters a")
    if "wp-manga" in r.text.lower() and len(soup.select(".wp-manga-chapter a")) < 3:

        sess = _ky_http(impersonate=True)
        try:
            ajax_nodes = []
            try:
                r2 = sess.sess.post(manga_url.rstrip("/") + "/ajax/chapters/", headers={"Referer": manga_url, "X-Requested-With": "XMLHttpRequest"}, timeout=15.0)
                if r2.status_code == 200:
                    ajax_nodes = BeautifulSoup(r2.text, "html.parser").select(".wp-manga-chapter a")
            except Exception:
                pass
            if not ajax_nodes:
                m_id = _ky_re.search(r'data-id=["\'](\d+)["\']|"manga_id"\s*:\s*"?(\d+)|postid-(\d+)', r.text)
                pid = next((x for x in (m_id.groups() if m_id else ()) if x), "")
                if pid:
                    try:
                        r3 = sess.sess.post(base + "/wp-admin/admin-ajax.php", data={"action": "manga_get_chapters", "manga": pid},
                                            headers={"Referer": manga_url, "X-Requested-With": "XMLHttpRequest"}, timeout=15.0)
                        if r3.status_code == 200:
                            ajax_nodes = BeautifulSoup(r3.text, "html.parser").select(".wp-manga-chapter a")
                    except Exception:
                        pass
            if len(ajax_nodes) > len(nodes):
                nodes = ajax_nodes
        finally:
            sess.close()
    if not nodes:
        nodes = soup.select("a[href*='chapter']")
    try:
        for a in soup.select("a[href*='all-chapters']"):
            href_all = _ky_join(base + "/", a.get("href") or "")
            if href_all and href_all.rstrip("/") != manga_url.rstrip("/"):
                r_all = _ky_resilient(href_all, headers={"Referer": manga_url}, timeout=16.0, impersonate=True, expect="html")
                if r_all:
                    all_nodes = BeautifulSoup(r_all.text, "html.parser").select("a[href*='chapter']")
                    if len(all_nodes) > len(nodes):
                        nodes = all_nodes
                break
    except Exception:
        pass
    try:
        page_links = []
        for a in soup.select(".pagination a, .wp-pagenavi a, nav.navigation a, .page-numbers a, a.page-numbers"):
            href = _ky_join(base + "/", a.get("href") or "")
            if href and href.rstrip("/") != manga_url.rstrip("/") and href not in page_links and _ky_public_home(href):
                page_links.append(href)
        for href in page_links[:12]:
            r_pg = _ky_resilient(href, headers={"Referer": manga_url}, timeout=14.0, impersonate=True, expect="html")
            if not r_pg:
                continue
            pg_nodes = BeautifulSoup(r_pg.text, "html.parser").select(
                ".wp-manga-chapter a, #chapterlist a, .eplister a, .chapter-list a, ul.main li a, .chapters a"
            )
            if pg_nodes:
                nodes = list(nodes) + list(pg_nodes)
    except Exception:
        pass

    rows = []
    seen = set()
    for a in nodes:
        href = ch_mod._restore_goog_url(_ky_join(base + "/", a.get("href") or "").split("#")[0])
        if not _ky_public_home(href) or href in seen or href.rstrip("/") == manga_url.rstrip("/"):
            continue
        text = " ".join(a.get_text(" ", strip=True).split())
        if not text:
            continue
        seen.add(href)
        num = _ky_extract_ch_num(text, href)
        uploaded = 0
        row_box = a.parent
        for _ in range(2):
            if not row_box:
                break
            for dt_el in row_box.select("time, .chapter-release-date, .chapterdate, span"):
                dt_raw = dt_el.get("datetime") or dt_el.get_text(" ", strip=True)
                ts = _ky_parse_ts(dt_raw)
                if ts > 0:
                    uploaded = ts
                    break
            if uploaded:
                break
            row_box = row_box.parent
        cid = _ky_stable_id(href)
        _KY_CHAPTERS[(sid, mid, cid)] = href
        rows.append({"id": cid, "name": text[:240], "url": href, "number": num, "uploaded": uploaded, "scanlator": ""})
    if not rows:
        raise _KYMessage("فصلی پیدا نشد.")
    grouped = _ky_group_chapters(rows)
    return {"chapters": grouped, "latest": grouped[0], "adult": False}


def _ky_artifact(url, dest, digest):
    import requests

    def sha(p):
        h = _ky_hash.sha256()
        with p.open("rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                h.update(chunk)
        return h.hexdigest()

    if dest.exists() and (not digest or sha(dest) == digest):
        return
    part = dest.with_suffix(".partial")
    mirrors = [url, "https://gh-proxy.com/" + url, "https://ghfast.top/" + url]
    last_exc = None
    try:
        for cand in mirrors:
            try:
                with requests.get(cand, stream=True, timeout=(15, 120)) as response:
                    response.raise_for_status()
                    with part.open("wb") as f:
                        for block in response.iter_content(1024 * 1024):
                            f.write(block)
                if digest and sha(part) != digest:
                    part.unlink(missing_ok=True)
                    raise _KYMessage("فایل موتور منابع کامل دانلود نشد.")
                part.replace(dest)
                return
            except Exception as exc:
                last_exc = exc
                part.unlink(missing_ok=True)
        raise last_exc
    finally:
        part.unlink(missing_ok=True)


def _ky_java(root):
    import tarfile
    import zipfile

    java = _ky_shutil.which("java")
    if java:
        v = _ky_sub.run([java, "-version"], capture_output=True, timeout=10)
        m = _ky_re.search(rb'version "(\d+)', v.stderr + v.stdout)
        if m and int(m[1]) >= 21:
            return java

    sys_name = _ky_platform.system()
    mach = _ky_platform.machine().lower()
    if sys_name == "Linux" and mach in ("x86_64", "amd64"):
        url, digest, is_zip = _KY_JRE_X64, _KY_JRE_X64_SHA, False
        rel_exe = "jre/bin/java"
    elif sys_name == "Linux" and mach in ("aarch64", "arm64"):
        url, digest, is_zip = _KY_JRE_ARM, "", False
        rel_exe = "jre/bin/java"
    elif sys_name == "Windows" and mach in ("amd64", "x86_64"):
        url, digest, is_zip = _KY_JRE_WIN, "", True
        rel_exe = "jre/bin/java.exe"
    else:
        raise _KYMessage("برای اجرای این افزونه روی این سیستم Java 21 لازم است.")

    runtime = root / "runtime"
    runtime.mkdir(mode=0o700, exist_ok=True)
    exe = runtime / rel_exe
    if not exe.exists():
        archive = root / ("runtime.zip" if is_zip else "runtime.tar.gz")
        _ky_artifact(url, archive, digest)
        with _ky_temp.TemporaryDirectory(dir=root) as wd:
            if is_zip:
                with zipfile.ZipFile(archive) as zf:
                    zf.extractall(wd)
                next(_KYPath(wd).glob("*/bin/java.exe")).parents[1].rename(runtime / "jre")
            else:
                with tarfile.open(archive) as tar:
                    tar.extractall(wd, filter="data")
                next(_KYPath(wd).glob("*/bin/java")).parents[1].rename(runtime / "jre")
        archive.unlink(missing_ok=True)
    return str(exe)


class _KYEngine:
    def __init__(self, proxy=""):
        self.proxy = proxy
        self.lock = _ky_thread.RLock()
        self.process = None
        self.port = 0 if proxy else int(_ky_os.getenv("MANGA_LOCAL_SUWAYOMI_PORT") or 0)
        self.ready = False
        self.packages = {}
        self.opener = _ky_http_std.build_opener(_ky_http_std.ProxyHandler({}))

    def request(self, path, payload=None, limit=25000000, timeout=75):
        if not self.port or not path.startswith("/api/"):
            raise _KYMessage("موتور منابع حاضر نیست.")
        req = _ky_http_std.Request(
            "http://127.0.0.1:" + str(self.port) + path,
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        with self.opener.open(req, timeout=timeout) as f:
            data = f.read(limit + 1)
        if len(data) > limit:
            raise _KYMessage("اندازهٔ پاسخ بیش از حد مجاز است.")
        return data

    def query(self, query, **variables):
        result = _ky_json.loads(
            self.request(
                "/api/graphql",
                _ky_json.dumps(dict(query=query, variables=variables)).encode(),
            )
        )
        if result.get("errors"):
            info = str(result["errors"][0].get("message", "")).splitlines()[0][:220]
            if _ky_re.search(r"(?i)challenge|captcha|cloudflare", info):
                raise _KYMessage("سایت محافظت Cloudflare دارد — از مرورگر داخلی یا «فقط افزودن لینک» استفاده کنید.")
            if _ky_re.search(r"(?i)\b401\b|login required", info):
                raise _KYMessage("برای این منبع ورود به سایت لازم است.")
            if _ky_re.search(r"\b429\b", info):
                raise _KYMessage("تعداد درخواست‌ها زیاد است. کمی بعد تلاش کنید.")
            if _ky_re.search(r"\b(403|451)\b", info):
                raise _KYMessage("سایت دسترسی سرور را نپذیرفت.")
            if _ky_re.search(
                r"(?i)timed? ?out|unknownhost|connection (reset|refused)|unable to resolve|failed to connect|unexpected end of stream|no route|unreachable|\b50[0234]\b",
                info,
            ):
                raise _KYTransport("اتصال سرور به سایت برقرار نشد.")
            if "No chapters found" in info:
                raise _KYMessage("این منبع برای زبان انتخابی فصل قابل خواندن ندارد.")
            if "CEF" in info or "WebView" in info:
                raise _KYMessage("این افزونه به مرورگر نیاز دارد — از «دریافت با دستگاه» یا روش پایتونی استفاده کنید.")
            raise _KYMessage("این منبع پاسخ نداد. زبان، دسترسی سایت یا نیاز به ورود را بررسی کنید.")
        return next(iter(result["data"].values()))

    def start(self):
        import atexit
        import socket

        if self.port and (self.process is None or self.process.poll() is None):
            return
        self.port = 0
        self.ready = False
        root = _KYPath(
            _ky_os.getenv("MANGA_SOURCE_HOME") or (_KYPath.home() / ".cache" / "manga-sources")
        ).resolve()
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        java = _ky_java(root)
        jar = root / "suwayomi-2.4.2373.jar"
        _ky_artifact(_KY_SERVER, jar, _KY_SERVER_SHA)
        if self.proxy:
            root = root / "fallback"
            root.mkdir(mode=0o700, parents=True, exist_ok=True)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        opts = [
            "-Xms40m",
            "-Xmx420m",
            "-XX:ActiveProcessorCount=2",
            "-Djava.awt.headless=true",
            "-Duser.home=" + str(root),
        ]
        certs = _KYPath("/etc/ssl/certs/java/cacerts")
        if certs.is_file() and _KYPath(java).is_relative_to(root):
            opts.append("-Djavax.net.ssl.trustStore=" + str(certs))
        for proto in ("http", "https"):
            use_proxy = self.proxy if proto == "https" else ""
            px = _ky_split(use_proxy or _ky_os.getenv(proto.upper() + "_PROXY", ""))
            if px.hostname and px.port and not px.username:
                opts.extend([f"-D{proto}.proxyHost={px.hostname}", f"-D{proto}.proxyPort={px.port}"])
        if self.proxy and self.proxy != _ky_os.getenv("HTTPS_PROXY"):
            opts.append("-Dhttp.nonProxyHosts=localhost|127.*|[::1]|github.com|*.github.com|*.githubusercontent.com|cdn.jsdelivr.net|gh-proxy.com")
        conf = {
            "ip": "127.0.0.1",
            "port": port,
            "rootDir": root / "data",
            "webUIEnabled": "false",
            "systemTrayEnabled": "false",
            "kcefEnabled": "false",
        }
        opts.extend("-Dsuwayomi.tachidesk.config.server." + k + "=" + str(v) for k, v in conf.items())
        env = {
            k: v
            for k, v in _ky_os.environ.items()
            if k.upper() in {"PATH", "SYSTEMROOT", "TEMP", "TMP", "TMPDIR", "LANG", "LC_ALL", "JAVA_HOME", "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY"}
        }
        env["HOME"] = str(root)
        with (root / "runtime.log").open("wb") as log:
            self.process = _ky_sub.Popen(
                [java, *opts, "-jar", str(jar)],
                cwd=root,
                env=env,
                stdout=log,
                stderr=log,
                stdin=_ky_sub.DEVNULL,
            )
        self.port = port
        atexit.register(self.process.terminate)
        for _ in range(120):
            if self.process.poll() is not None:
                break
            try:
                self.query("{sources{nodes{id}}}")
                return
            except Exception:
                _ky_time.sleep(0.5)
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=4)
            except _ky_sub.TimeoutExpired:
                self.process.kill()
        self.port = 0
        raise _KYMessage("موتور منابع شروع نشد. وضعیت Java و فضای خالی را بررسی کنید.")

    def install(self, source):
        row = _ky_catalog().get(source)
        if not row:
            raise _KYMessage("منبع انتخاب‌شده معتبر نیست.")
        with self.lock:
            self.start()
            if not self.ready:
                stores = self.query("{extensionStores{nodes{indexUrl}}}")
                if not any(s["indexUrl"] == _KY_STORE for s in stores["nodes"]):
                    self.query(
                        "mutation($url:String!){addExtensionStore(input:{indexUrl:$url}){extensionStore{name}}}",
                        url=_KY_STORE,
                    )
                entries = self.query("mutation{fetchExtensions(input:{}){extensions{pkgName isInstalled}}}")
                self.packages = {e["pkgName"]: e["isInstalled"] for e in entries["extensions"]}
                self.ready = True
            pkg = row[4]
            if pkg not in self.packages:
                raise _KYMessage("افزونه از فهرست رسمی حذف شده یا نسخهٔ سازگار ندارد.")
            if not self.packages[pkg]:
                r = self.query(
                    "mutation($p:String!){updateExtension(input:{id:$p,patch:{install:true}}){extension{isInstalled}}}",
                    p=pkg,
                )
                self.packages[pkg] = r["extension"]["isInstalled"]
            return row


_KY_ENGINE = _KYEngine()
_KY_FALLBACK = None
_KY_PROXY_LOCK = _ky_thread.RLock()


def _ky_web():
    return bool(
        _ky_os.getenv("SPACE_ID")
        or _ky_os.getenv("HF_SPACE_ID")
        or _ky_os.getenv("RAILWAY_STATIC_URL")
        or _ky_os.getenv("MANGA_WEB") == "1"
    )


def _ky_proxifly():
    val = _ky_os.getenv("MANGA_SOURCE_PROXY", "").strip().lower()
    return _ky_web() and val in ("", "proxifly")


def _ky_public_proxy_routes():
    from concurrent.futures import ThreadPoolExecutor as _TPE

    now = _ky_time.monotonic()
    with _KY_PROXY_LOCK:
        cached_routes = globals().get("_KY_PROXY_ROUTES_CACHE")
        if cached_routes and now < cached_routes[0] and cached_routes[1]:
            return cached_routes[1]

    ch = _ky_chapter_reader()
    cands = ch._fetch_proxifly_candidates()
    http_routes = [c for c in cands if c.startswith("http://") and (":443" in c or ":8080" in c or ":8443" in c or ":3128" in c)]
    if not http_routes:
        http_routes = [c for c in cands if c.startswith("http://")]

    def _alive(addr):
        try:
            r = ch._ChapterHTTP._get_via_proxy(
                "https://api.mangadex.org/ping",
                {"User-Agent": "MangaTranslator/1.0"},
                None,
                3.0,
                addr,
            )
            if r and r.status_code == 200:
                return addr
        except Exception:
            pass
        return None

    alive = []
    if http_routes:
        with _TPE(max_workers=10) as ex:
            for r in ex.map(_alive, http_routes[:20]):
                if r:
                    alive.append(r)
                    if len(alive) >= 2:
                        break
    res = tuple(alive or http_routes[:2])
    with _KY_PROXY_LOCK:
        globals()["_KY_PROXY_ROUTES_CACHE"] = (now + (600.0 if alive else 90.0), res)
    return res


def _ky_fallback():
    global _KY_FALLBACK
    if _KY_FALLBACK is not None and getattr(_KY_FALLBACK, "has_results", False):
        return _KY_FALLBACK
    routes = _ky_public_proxy_routes() if _ky_proxifly() else ()
    address = routes[0] if routes else (_ky_os.getenv("MANGA_SOURCE_PROXY", "").strip() if _ky_web() else "")
    if not address or not address.startswith("http://"):
        return None
    with _KY_ENGINE.lock:
        if _KY_FALLBACK is None:
            _KY_FALLBACK = _KYEngine(address)
        return _KY_FALLBACK


def _ky_proxy_browse(fetch):
    global _KY_FALLBACK
    with _KY_PROXY_LOCK:
        engine = _ky_fallback()
        if engine is None:
            raise _KYMessage("پروکسی منابع در دسترس نیست.")
        if not _ky_proxifly():
            return engine, fetch(engine)
        routes = (engine.proxy,) if getattr(engine, "has_results", False) else _ky_public_proxy_routes()
        for address in routes:
            if engine.proxy != address:
                if engine.process is not None and engine.process.poll() is None:
                    engine.process.terminate()
                    try:
                        engine.process.wait(timeout=5)
                    except _ky_sub.TimeoutExpired:
                        engine.process.kill()
                        engine.process.wait()
                engine = _KY_FALLBACK = _KYEngine(address)
            try:
                result = fetch(engine)
            except (_KYTransport, TimeoutError, ConnectionError):
                continue
            engine.has_results = True
            return engine, result
        raise _KYMessage("پروکسی به این سایت وصل نشد. کمی بعد دوباره تلاش کنید.")


def _ky_clean_url(raw_url, base_url=""):
    u = str(raw_url or "").strip()
    if not u:
        return ""
    if base_url:
        u = _ky_join(base_url.rstrip("/") + "/", u)
    try:
        u = _ky_chapter_reader()._restore_goog_url(u)
    except Exception:
        pass
    return u


def _ky_link(row, record):
    link = _ky_join(row[1] + "/", record.get("realUrl") or record.get("url") or "")
    if not _ky_public_home(link) or len(link) > 4096 or _ky_re.search(r"[\r\n\t]", link):
        return ""
    return link


def _suwayomi_browse(row, payload):
    def fetch(engine):
        engine.install(row[3])
        return engine.query(
            "mutation($i:FetchSourceMangaInput!){fetchSourceManga(input:$i){mangas{id title url realUrl genre thumbnailUrl} hasNextPage}}",
            i={k: v for k, v in payload.items() if k in ("source", "page", "query", "type")},
        )

    engine = _KY_ENGINE
    try:
        result = fetch(engine)
    except Exception:
        if _ky_proxifly() or (_ky_web() and _ky_os.getenv("MANGA_SOURCE_PROXY")):
            engine, result = _ky_proxy_browse(fetch)
        else:
            raise
    cards = []
    seen_urls = set()
    for item in result["mangas"][:100]:
        mid = item["id"] if engine is _KY_ENGINE else -item["id"]
        url = _ky_link(row, item)
        if not url or url.rstrip("/") == row[1].rstrip("/") or url.rstrip("/") in seen_urls:
            continue
        seen_urls.add(url.rstrip("/"))
        thumb = item.get("thumbnailUrl") or ""
        if thumb.startswith(("http://", "https://")) and mid:
            _KY_COVERS[(row[3], mid)] = thumb
        cards.append(
            _ky_register_card(
                row[3],
                item["title"],
                url,
                adult=_ky_mature(item.get("genre")),
                mode="suwayomi",
                mid_override=mid,
            )
        )
    return {"cards": cards, "more": result["hasNextPage"], "proxy": engine is not _KY_ENGINE}


def _suwayomi_details(row, mid):
    sid = row[3]
    engine = _KY_ENGINE if mid > 0 else (_KY_FALLBACK or _KY_ENGINE)
    with engine.lock:
        if not engine.port or (engine.process is not None and engine.process.poll() is not None):
            engine.install(sid)
    result = engine.query(
        "mutation($id:Int!){fetchMangaAndChapters(input:{id:$id,fetchManga:true,fetchChapters:true}){manga{genre} chapters{id name url realUrl chapterNumber sourceOrder uploadDate scanlator}}}",
        id=abs(mid),
    )
    rows = []
    for item in result["chapters"]:
        cid = item["id"]
        url = _ky_link(row, item)
        if not url or url.rstrip("/") == row[1].rstrip("/"):
            continue
        _KY_CHAPTERS[(sid, mid, cid)] = url
        uploaded = _ky_parse_ts(item.get("uploadDate"))
        rows.append(
            {
                "id": cid,
                "name": item["name"][:240],
                "url": url,
                "number": item.get("chapterNumber"),
                "uploaded": uploaded,
                "scanlator": (item.get("scanlator") or "")[:90],
            }
        )
    manga_url = _KY_KNOWN.get((sid, mid), "")
    if ("saiyanmanga.com" in manga_url or "mangagoku.com" in manga_url) and len(rows) <= 20:
        m_api = _ky_re.search(r"^(https?://[^/]+)/manga/([^/?#]+)", manga_url)
        if m_api:
            r_sm = _ky_resilient(
                f"{m_api[1]}/api/manga/{_ky_quote(m_api[2])}/chapters?limit=-1",
                headers={"Referer": manga_url, "Accept": "application/json"},
                timeout=14.0,
                impersonate=True,
                expect="json",
            )
            if r_sm:
                try:
                    sm_chs = (_ky_json.loads(r_sm.text).get("data") or {}).get("chapters") or []
                    if len(sm_chs) > len(rows):
                        rows = []
                        base_sm = f"{m_api[1]}/manga/{m_api[2]}/"
                        for it in sm_chs:
                            cslug = str(it.get("chapter_slug") or "").strip()
                            if not cslug:
                                continue
                            cu = base_sm + cslug
                            cid = _ky_stable_id(cu)
                            _KY_CHAPTERS[(sid, mid, cid)] = cu
                            cname = str(it.get("chapter_name") or cslug).strip()
                            cnum = it.get("chapter_num")
                            try:
                                num_f = float(cnum) if cnum is not None else _ky_extract_ch_num(cname, cu)
                            except Exception:
                                num_f = _ky_extract_ch_num(cname, cu)
                            rows.append({
                                "id": cid,
                                "name": cname[:240],
                                "url": cu,
                                "number": num_f,
                                "uploaded": _ky_parse_ts(it.get("updated_at") or it.get("created_at") or ""),
                                "scanlator": "",
                            })
                except Exception:
                    pass
    grouped = _ky_group_chapters(rows)
    latest = max(grouped, key=lambda r: r["uploaded"], default=grouped[0] if grouped else None)
    return {
        "chapters": grouped,
        "latest": latest,
        "adult": row[5] == "NSFW" or _ky_mature((result.get("manga") or {}).get("genre")),
    }


def _suwayomi_pages(chapter, url, engine=None):
    engine = engine or _KY_ENGINE
    hit = _ky_cached(url)
    if hit:
        return hit
    data = engine.query("mutation($id:Int!){fetchChapterPages(input:{chapterId:$id}){pages}}", id=chapter)
    pages = data["pages"]
    if not 1 <= len(pages) <= 600:
        raise _KYMessage("چپتر خالی است یا بیش از ۶۰۰ صفحه دارد.")
    directory = _ky_cache_root()
    _ky_prune(directory, r"[0-9a-f]{64}")
    final = directory / _ky_hash.sha256(url.encode()).hexdigest()
    with _ky_temp.TemporaryDirectory(dir=directory) as tmp:
        target = _KYPath(tmp) / "pages"
        target.mkdir()

        def download(pair):
            i, route = pair
            if not _ky_re.fullmatch(r"/api/v1/manga/\d+/chapter/\d+/page/\d+(?:\?format=\w+)?", route):
                raise _KYMessage("مسیر دریافت صفحه معتبر نیست.")
            for attempt in range(3):
                try:
                    raw = engine.request(route)
                    break
                except Exception as exc:
                    if getattr(exc, "code", None) in (401, 403, 429, 451) or attempt == 2:
                        raise
                    _ky_time.sleep(0.5 * (attempt + 1))
            ext = _ky_image(raw)
            (target / f"p{i:04d}.{ext}").write_bytes(raw)
            return len(raw)

        with _KYPool(max_workers=3) as pool:
            total = 0
            for length in pool.map(download, enumerate(pages, 1)):
                total += length
                if total > 400 * 1024**2:
                    raise _KYMessage("حجم این فصل بیش از حد مجاز است.")
        with _KY_LOCK:
            if not _ky_cached(url):
                if final.exists():
                    _ky_shutil.rmtree(final)
                target.rename(final)
    return _ky_cached(url)


_ky_pages = _suwayomi_pages


def _ky_browse(row, payload):
    sid = row[3]
    key = (sid, payload["type"], payload["query"] or "", payload["page"], bool(payload.get("adult")), payload.get("genre") or "")
    now = _ky_time.time()
    cached = _KY_BROWSE.get(key)
    if cached and now - cached[0] < _KY_CACHE_TTL_S:
        _ky_hydrate_browse(sid, cached[1])
        return cached[1]

    disk_key = ["browse", sid, payload["type"], payload["query"] or "", payload["page"], bool(payload.get("adult"))] + ([payload["genre"]] if payload.get("genre") else [])
    disk_hit = _ky_disk_cache_get("browse", disk_key)
    if disk_hit is not None:
        ts, data = disk_hit
        if isinstance(data, dict) and "cards" in data:
            _ky_hydrate_browse(sid, data)
            if len(_KY_BROWSE) >= 400:
                _KY_BROWSE.pop(next(iter(_KY_BROWSE)), None)
            _KY_BROWSE[key] = (ts, data)
            return data

    def _compute():
        cached2 = _KY_BROWSE.get(key)
        if cached2 and _ky_time.time() - cached2[0] < _KY_CACHE_TTL_S:
            _ky_hydrate_browse(sid, cached2[1])
            return cached2[1]

        kind = _py_kind_for(row)
        result = None
        if kind == "mangadex":
            result = _md_browse(row, payload)
        elif kind == "weebcentral":
            result = _wc_browse(row, payload)
        elif kind == "mangapill":
            result = _mpill_browse(row, payload)
        elif kind == "asura":
            result = _asura_browse(row, payload)
        elif kind == "comix":
            result = _comix_browse(row, payload)
        elif kind == "xcomic":
            try:
                result = _xcomic_browse(row, payload)
            except Exception:
                if not _ky_is_android():
                    result = _suwayomi_browse(row, payload)
                else:
                    raise
        elif kind == "mangafire":
            result = _mf_browse(row, payload)
        elif kind == "mangageko":
            result = _geko_browse(row, payload)
        else:
            if _ky_is_android():
                result = _generic_cms_browse(row, payload)
            else:
                try:
                    result = _suwayomi_browse(row, payload)
                except Exception as su_exc:
                    try:
                        result = _generic_cms_browse(row, payload)
                    except Exception:
                        raise su_exc

        if isinstance(result, dict) and payload.get("type") == "LATEST" and not payload.get("query") and result.get("cards"):
            cards = list(result["cards"])
            if any((c.get("last") or {}).get("uploaded") for c in cards):
                cards.sort(key=lambda c: (c.get("last") or {}).get("uploaded") or 0, reverse=True)
                result = dict(result, cards=cards)

        _ky_save_state()
        if isinstance(result, dict) and (result.get("cards") or not payload.get("query")):
            if len(_KY_BROWSE) >= 400:
                _KY_BROWSE.pop(next(iter(_KY_BROWSE)), None)
            _KY_BROWSE[key] = (_ky_time.time(), result)
            _ky_disk_cache_set("browse", disk_key, result)
        return result

    return _ky_singleflight(("browse",) + key, _compute)


def _ky_chapters_incomplete(data, kind=""):
    if not isinstance(data, dict):
        return False
    if data.get("partial"):
        return True
    chs = data.get("chapters") or []
    if not chs or kind == "mangadex":
        return False
    nums = set()
    for c in chs:
        for v in [c] + list(c.get("versions") or []):
            try:
                n = float(v.get("number"))
                if n >= 1:
                    nums.add(int(n))
            except Exception:
                pass
    if not nums:
        return False
    hi, lo = max(nums), min(nums)
    if hi > 3000:
        return False
    if len(chs) <= 3 and hi >= 10:
        return True
    span = hi - lo + 1
    return span >= 12 and len(nums) < 0.5 * span


def _ky_details(row, mid):
    sid = row[3]
    manga_url = _KY_KNOWN.get((sid, mid), "")
    key = (sid, mid)
    now = _ky_time.time()
    cached = _KY_INFO.get(key)
    if cached and now - cached[0] < _KY_CACHE_TTL_S:
        _ky_hydrate_details(sid, mid, cached[1])
        return cached[1]

    disk_key = ["details", sid, manga_url or str(mid), row[2]]
    disk_hit = _ky_disk_cache_get("details", disk_key)
    if disk_hit is not None:
        ts, data = disk_hit
        if isinstance(data, dict) and "chapters" in data and not _ky_chapters_incomplete(data, _py_kind_for(row)):
            _ky_hydrate_details(sid, mid, data)
            if len(_KY_INFO) >= 600:
                _KY_INFO.pop(next(iter(_KY_INFO)), None)
            _KY_INFO[key] = (ts, data)
            return data

    def _compute():
        cached2 = _KY_INFO.get(key)
        if cached2 and _ky_time.time() - cached2[0] < _KY_CACHE_TTL_S:
            _ky_hydrate_details(sid, mid, cached2[1])
            return cached2[1]

        mode = _KY_ENGINE_MODE.get((sid, mid))
        kind = _py_kind_for(row)
        _t0 = _ky_time.time()
        try:
            data = _ky_details_once(row, mid, mode, kind)
        except Exception:
            _ky_time.sleep(2.0)
            data = _ky_details_once(row, mid, mode, kind)
        if _ky_chapters_incomplete(data, kind) and _ky_time.time() - _t0 < 45.0:

            alts = []
            try:
                alts.append(_ky_details_once(row, mid, mode, kind))
            except Exception:
                pass
            if kind in ("comix", "mangafire", "asura", "mangapill", "weebcentral") and not _ky_is_android():
                try:
                    alts.append(_suwayomi_details(row, mid))
                except Exception:
                    pass
            for alt in alts:
                if isinstance(alt, dict) and len(alt.get("chapters") or []) > len(data.get("chapters") or []):
                    data = alt
        if _ky_chapters_incomplete(data, kind):
            data["partial"] = True
        else:
            data.pop("partial", None)
        if data.get("chapters"):
            data["chapters"] = _ky_sort_chapters(data["chapters"])
            numbered = [r for r in data["chapters"] if isinstance(r.get("number"), (int, float))]
            if numbered:
                data["latest"] = max(numbered, key=lambda r: (r["number"], r.get("uploaded") or 0))
            else:
                data["latest"] = max(data["chapters"], key=lambda r: r.get("uploaded") or 0)
        if len(_KY_INFO) >= 600:
            _KY_INFO.pop(next(iter(_KY_INFO)), None)
        if data.get("partial"):

            _KY_INFO[key] = (_ky_time.time() - _KY_CACHE_TTL_S + _KY_PARTIAL_TTL_S, data)
        else:
            _KY_INFO[key] = (_ky_time.time(), data)
            if data.get("chapters"):
                _ky_disk_cache_set("details", disk_key, data)
        return data

    return _ky_singleflight(("details", sid, manga_url or mid), _compute)


def _ky_details_once(row, mid, mode, kind):
    if True:
        with _KY_META_SLOTS:
            if mode == "suwayomi" and not _ky_is_android() and kind not in ("comix", "mangadex", "weebcentral", "mangapill", "asura", "mangafire"):
                try:
                    data = _suwayomi_details(row, mid)
                except Exception as su_exc:
                    if kind == "xcomic":
                        data = _xcomic_chapters(row, mid)
                    else:
                        try:
                            data = _generic_cms_chapters(row, mid)
                        except Exception:
                            raise su_exc
            elif kind == "mangadex":
                data = _md_chapters(row, mid)
            elif kind == "weebcentral":
                data = _wc_chapters(row, mid)
            elif kind == "mangapill":
                data = _mpill_chapters(row, mid)
            elif kind == "asura":
                data = _asura_chapters(row, mid)
            elif kind == "comix":
                data = _comix_chapters(row, mid)
            elif kind == "xcomic":
                try:
                    data = _xcomic_chapters(row, mid)
                except Exception:
                    if not _ky_is_android():
                        data = _suwayomi_details(row, mid)
                    else:
                        raise
            elif kind == "mangafire":
                data = _mf_chapters(row, mid)
            elif _ky_is_android():
                data = _generic_cms_chapters(row, mid)
            else:
                try:
                    data = _suwayomi_details(row, mid)
                except Exception as su_exc:
                    try:
                        data = _generic_cms_chapters(row, mid)
                    except Exception:
                        raise su_exc

        return data


def _ky_download_chapter_py(link):
    hit = _ky_cached(link)
    if hit:
        return hit
    if _ky_dex_id(link):
        return _ky_dex_download(link)

    reader = _ky_chapter_reader()
    root = _ky_cache_root()
    _ky_prune(root, r"[0-9a-f]{64}")
    final = root / _ky_hash.sha256(link.encode()).hexdigest()
    with _ky_temp.TemporaryDirectory(dir=root) as wd:
        dest = _KYPath(wd) / "pages"
        dest.mkdir()
        try:
            files = reader._chapter_read(link, dest)
        except Exception as exc:
            raise _KYMessage(str(exc)) from exc
        if not files:
            raise _KYMessage("تصویری از این فصل دریافت نشد.")
        with _KY_LOCK:
            if not _ky_cached(link):
                if final.exists():
                    _ky_shutil.rmtree(final)
                dest.rename(final)
    return _ky_cached(link)


def _ky_extract_cover_from_page(manga_url, referer):
    r = _ky_resilient(manga_url, headers={"Referer": referer}, timeout=12.0, impersonate=True, expect="html")
    if not r:
        return ""
    m = _ky_re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']', r.text, _ky_re.I)
    if not m:
        m = _ky_re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']', r.text, _ky_re.I)
    if m:
        return _ky_join(manga_url, m[1].strip())
    return ""


def _ky_fetch_cover(row, mid):
    sid = row[3]
    manga_url = _KY_KNOWN.get((sid, mid), "")
    cov_key = (sid, manga_url or str(mid))
    now = _ky_time.time()
    mem_hit = _KY_COVER_CACHE.get(cov_key)
    if mem_hit and now - mem_hit[0] < _KY_COVER_TTL_S:
        return mem_hit[1]
    disk_hit = _ky_disk_cache_get("cover", ["cover", sid, manga_url or str(mid)])
    if disk_hit is not None:
        ts, data = disk_hit
        if isinstance(data, dict) and data.get("cover"):
            if len(_KY_COVER_CACHE) >= 400:
                _KY_COVER_CACHE.pop(next(iter(_KY_COVER_CACHE)), None)
            _KY_COVER_CACHE[cov_key] = (ts, data)
            return data

    def _compute_cover():
        raw = None
        if _KY_ENGINE_MODE.get((sid, mid)) == "suwayomi" and not _ky_is_android():
            try:
                eng = _KY_ENGINE if mid > 0 else (_KY_FALLBACK or _KY_ENGINE)
                raw = eng.request(f"/api/v1/manga/{abs(mid)}/thumbnail", limit=8_000_000, timeout=20)
            except Exception:
                raw = None
        if not raw:
            cover_url = _KY_COVERS.get((sid, mid), "")
            if not cover_url and manga_url:
                if _py_kind_for(row) == "mangadex":
                    m_id = _ky_re.search(r"/title/([a-f0-9-]+)", manga_url)
                    if m_id:
                        rm = _ky_resilient(
                            f"https://api.mangadex.org/manga/{m_id[1]}?includes[]=cover_art",
                            headers={"User-Agent": "MangaTranslator/1.0", "Accept": "application/json"},
                            timeout=12.0,
                            impersonate=False,
                            expect="json",
                        )
                        if rm:
                            try:
                                d = _ky_json.loads(rm.text).get("data") or {}
                                for rel in d.get("relationships") or []:
                                    if rel.get("type") == "cover_art":
                                        fn = (rel.get("attributes") or {}).get("fileName")
                                        if fn:
                                            cover_url = f"https://uploads.mangadex.org/covers/{m_id[1]}/{fn}.256.jpg"
                                            break
                            except Exception:
                                pass
                if not cover_url:
                    cover_url = _ky_extract_cover_from_page(manga_url, row[1] + "/")
                if cover_url:
                    _KY_COVERS[(sid, mid)] = cover_url
                    _ky_save_state()
            if not cover_url or not _ky_public_home(cover_url):
                return {"cover": ""}
            is_md = "uploads.mangadex.org" in cover_url or "mangadex.org" in cover_url
            cov_hdrs = {
                "User-Agent": "MangaTranslator/1.0" if is_md else (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
                ),
                "Referer": row[1] + "/",
                "Accept": "image/avif,image/webp,image/png,image/jpeg,*/*;q=0.8",
            }
            r = _ky_resilient(
                cover_url,
                headers=cov_hdrs,
                timeout=14.0,
                impersonate=not is_md,
                expect="image",
            )
            if not r:
                return {"cover": ""}
            raw = r.content

        try:
            from PIL import Image
            with Image.open(_KYBytes(raw)) as im:
                if im.width * im.height > 24_000_000:
                    return {"cover": ""}
                im.thumbnail((260, 390))
                buf = _KYBytes()
                im.convert("RGB").save(buf, format="JPEG", quality=78)
            res = {"cover": "data:image/jpeg;base64," + _ky_b64.b64encode(buf.getvalue()).decode()}
            if len(_KY_COVER_CACHE) >= 400:
                _KY_COVER_CACHE.pop(next(iter(_KY_COVER_CACHE)), None)
            _KY_COVER_CACHE[cov_key] = (_ky_time.time(), res)
            _ky_disk_cache_set("cover", ["cover", sid, manga_url or str(mid)], res)
            return res
        except Exception:
            return {"cover": ""}

    return _ky_singleflight(("cover", sid, manga_url or mid), _compute_cover)


_KY_CF_HOSTS = frozenset(['01.apkomik.com', '01.komikzoid.id', '01.sektekomik.id', '1668manga.com', '18comic.vip', '18mh.org', '2tencb.pro', '3xyaoi.com', 'acervohentai.com', 'ailurascans.com', 'akuma.moe', 'allporncomic.io', 'apcomics.org', 'apenasmaisumyaoi.com', 'ar.kenmanga.com', 'arabshentai.com', 'arcurafansub.com', 'asacomi.jp', 'bakaloli.eu', 'banchanscan.fr', 'begatranslation.com', 'beta.taimumangas.com', 'bibibi-comic.com', 'bigcomics.jp', 'blackparadiseyaoi.com', 'bloomscans.com', 'bokugents.com', 'boratscans.com', 'brainrotcomics.com', 'cafecomyaoi.com.br', 'championcross.jp', 'chochox.com', 'cn.baozimh.com', 'comic-growl.com', 'comic-room-base.com', 'comic-ryu.jp', 'comic.j-nbooks.jp', 'comicpash.jp', 'comicride.jp', 'comics.manga-bang.com', 'comirela.com', 'cosplayrule34.com', 'crunchyscan.st', 'daomeoden.net', 'dbook.docomo.ne.jp', 'ddt.hastateam.com', 'digitalcomicmuseum.com', 'dilar.tube', 'doctruyen3qhub.co', 'doujinku.org', 'dragontea.ink', 'drecomi-plus.jp', 'elan.school', 'empreguetes.wtf', 'en-hijala.com', 'epsilonscan.to', 'epsilonsoft.to', 'ero18x.com', 'euphoriascan.com', 'evil-manga.eu', 'fastscan.org', 'g-comi.jp', 'gafeland.com', 'gaiatoon.com', 'gcomics.online', 'hachiraw.net', 'hanamiheaven.org', 'hanayume.com', 'hattorimanga.net', 'hattoriscans.com', 'hayacomic.jp', 'hentai-img.com', 'hentaihand.com', 'hentairead.com', 'hentairead.io', 'hentaiteca.net', 'heros-web.com', 'hipertoon.com', 'hmcdrscan.site', 'honto.jp', 'hotcabaretscan.com', 'hotcomics.io', 'housesaikai.net', 'ikuhentai.net', 'japscan.st', 'kagane.moe', 'kaizenscan.com', 'kaliscan.org', 'kana-konoha.st', 'kansai.mag-garden.co.jp', 'kimicomi.com', 'korelimanga.com', 'kumaraw.com', 'kuromangas.com', 'lectortmo.online', 'lectorxd.com', 'lecturacelestialmoon.site', 'leitor.borutoexplorer.com.br', 'leitordemangas.com', 'lunatoons.net', 'luratoons.net', 'luvevalandn1.co', 'lycantoons.com', 'mabrute.com', 'manga-oni.com', 'manga-tr.com', 'manga-tube.me', 'manga-zegra.com', 'manga.detectiveconanar.com', 'manga.fod.fujitv.co.jp', 'mangabu.jp', 'mangadar.com', 'mangadash.net', 'mangadot.to', 'mangadraft.st', 'mangahub.fr', 'mangakusu.com', 'mangalix.com', 'mangalt.jp', 'mangamen.com', 'mangamoins.com', 'manganyx.com', 'mangaruu.com', 'mangas-origines.st', 'mangasbrasuka.org', 'mangasnosekai.com', 'mangaspa.nikkan-spa.jp', 'mangastop.net', 'mangatek.com', 'mangawt.com', 'mangtto.com', 'manhuarmtl.com', 'manhuaus.com', 'manhwa-latino.com', 'manhwa-online.com', 'manhwa-raw.com', 'manhwa68.com', 'manhwacomics.com', 'manhwadesu.rest', 'manhwaread.com', 'manhwaweb.com', 'manshen.mikeno.xyz', 'megabanana.mx', 'meitoon.org', 'merlintoon.net', 'meshmanga.com', 'mgread.io', 'millascan.com', 'mimihentai.moe', 'minitwoscan.com', 'mitaku.net', 'moetruyen.net', 'mrtenzus.com', 'mtlmanga.org', 'mugiwarasoficial.org', 'myreadingmanga.info', 'namicomic.jp', 'nebulosascan.com', 'neko-hentai.net', 'nettruyenar.com', 'nettruyenviet10.com', 'nettruyenx.net', 'nhattruyenqq.com', 'nhentai.com', 'ninjacomics.xyz', 'niverafansub.dev', 'nocfsb.com', 'novelcrow.com', 'novema.jp', 'noxmangas.org', 'okutoon.net', 'omniscan.site', 'one-piece-fans2.com', 'onisaga.com', 'only-yuri-scan-trad.fr', 'orckumangas.com', 'orimanga.net', 'panomic.online', 'paradise-bl.com', 'piacomic.jp', 'plotnofansub.com', 'pornhwareader.com', 'r1.richtoon.top', 'ragescans.com', 'ragnarscans2.com', 'randowis.com', 'ravenscans.org', 'readcomicsonline.ru', 'reader.hastateam.com', 'readhunters.xyz', 'readrealm.co', 'readtoon.com', 'rimacomiplus.jp', 's1.shinigami.mx', 'sbxh9.com', 'senkuro.me', 'seraphic-deviltry.com', 'setsuscans.com', 'shijiescans.com', 'siyahmelek.my', 'sleepytranslations.com', 'solaris-scans.fr', 'soraraw.com', 'stellarsaber.pro', 'streamex.hn', 'studio.booklista.co.jp', 'sushiscan.st', 'takecomic.jp', 'theblank.net', 'thegioitruyen.vn', 'thelibraryofohara.com', 'themanga.site', 'tonizu.top', 'toon-es.com', 'toonfr.com', 'toonhey.com', 'topcomicporno.net', 'truyenggvn.com', 'truyenqq.com.vn', 'univers-otaku.st', 'v6.luvyaa.co', 'vercomicsporno.com', 'vermangasporno.com', 'vermanhwa.com', 'vi-hentai.moe', 'web1.mgkomik.cc', 'webtoonoku.org', 'whytoon.com', 'wildtoon.com', 'ww2.readsakadays.com', 'ww4.readsololeveling.org', 'ww6.readchainsawman.com', 'ww6.readjujutsukaisen.com', 'ww7.readbleachmanga.com', 'www.8comic.com', 'www.cmoa.jp', 'www.hentai.name', 'www.hentaivnx.com', 'www.mangago.me', 'www.mangaportali.com', 'www.manhwa18.today', 'www.toongod.org', 'www.toptruyenzone15.com', 'www.visionhaze.com', 'www.webtoon.xyz', 'www.xomanga.site', 'www.zipcomic.com', 'x-manga.org', 'yabai.si', 'yaoi.only-yuri-scan-trad.fr', 'yaoiscan.com', 'younganimal.com', 'youngchampion.jp', 'yurei-scan.fr', 'zenithscans.com'])
_KY_DOWN_HOSTS = frozenset(['01.pramramadhan.my.id', '2.mintmanga.one', 'afroditscans.com', 'api.noyteam.online', 'api.tulinh.workers.dev', 'averisfansub.site', 'batcave.biz', 'blacktoon426.com', 'cmanhua.com', 'comic-fuz.com', 'comivex.com', 'dream-manga.com', 'fenixproject.website', 'flowercomics.jp', 'global.manga-up.com', 'grimscans.com', 'hachiraw.win', 'hentalk.pw', 'hv2tcomics.net', 'im.manga-chan.me', 'kotokotek.wixsite.com', 'kuromanga.id', 'laranjatoons.com', 'lavibitwindroomgl.fun', 'm.2024manga.com', 'm.bikamanhua.com', 'm.dumanwu1.com', 'm.rumanhua.org', 'm.rumanhua2.com', 'm.scan-manga.com', 'manga-bay.biz', 'manga-lionz.org', 'manga-mee.jp', 'manga-one.com', 'manga-park.com', 'manga.line.me', 'manga.madokami.al', 'manga18free.com', 'mangacloud.online', 'mangakulesi.com', 'mangaplus-creators.jp', 'manhwazone.com', 'mantrazscanss.lat', 'mirrorkomik.info', 'nekoproject.org', 'nirvanamanga.com', 'omicaso.org', 'reapertrans.com', 'rizzfables.com', 'ru.com-x.life', 'ryukomik.com', 's2read.com', 'scan-inmortal.com', 'squadxfbs.com', 'tenshimanga.com', 'tidalscans.com', 'toonlivre.net', 'truyenhentai18.net', 'uhkvqrxmcapgtpspglrp.moedot.net', 'universe.leagueoflegends.com', 'v2.komiknesiaku.com', 'visorikigai.gettocaboca.com', 'web.usagi.one', 'ww10.readblackclover.com', 'www.11toon.com', 'www.311s.com', 'www.bilimanga.net', 'www.blastwave-comic.com', 'www.bookwalker.com.tw', 'www.corocoro.jp', 'www.ganganonline.com', 'www.harimanga.us.com', 'www.jjaptoon008.com', 'www.liumanhua.com', 'www.mangaclub.net', 'www.manhuathai.com', 'www.manhwatoon.com', 'www.miaoqumh.org', 'www.noranofansub.com', 'www.qimanwu.app', 'www.schlockmercenary.com', 'yaoi-chan.me', 'ymcdnyfqdapp.ikmmh.com', 'zebrack-comic.shueisha.co.jp'])

def _ky_site_health(row):
    if _py_kind_for(row) != 'auto':
        return 'ok'
    h = (_ky_split(row[1]).hostname or '').lower()
    if h in _KY_DOWN_HOSTS:
        return 'down'
    if h in _KY_CF_HOSTS:
        return 'cf'
    return 'ok'


def _ky_call(req):
    _ky_load_state()
    op = req.get("op")
    sid = str(req.get("source", ""))
    adult = req.get("adult") is True
    if op == "catalog":
        return {
            "sources": [
                [r[0], r[1], r[2], r[3], r[5], r[6], _ky_site_health(r)]
                for r in _ky_catalog().values()
                if adult or r[5] != "NSFW"
            ],
            "proxyMode": "",
            "proxyConfigured": False,
        }
    if op == "comix_secure":
        _ch = _ky_chapter_reader()
        _d = _ch._comix_secure_source(force=bool(req.get("force")))
        return {"src": _d.get("src") or "", "kid": _ch._COMIX_KEY_STATE["kid"], "stale": bool(_ch._COMIX_KEY_META.get("stale"))}
    if op == "comix_key_set":
        _ch = _ky_chapter_reader()
        changed = _ch._comix_set_key(str(req.get("kid") or "")[:16], str(req.get("material") or ""))
        if changed:
            _ch._COMIX_KEY_META["stale"] = False

            for k in [k for k in list(_KY_INFO) if _py_kind_for(_ky_catalog().get(k[0]) or ["", "", "", "", ""]) == "comix"]:
                _KY_INFO.pop(k, None)
        return {"saved": bool(changed), "kid": _ch._COMIX_KEY_STATE["kid"]}
    row = _ky_catalog().get(sid)
    if not row and req.get("origin_name"):
        oname = str(req.get("origin_name") or "").strip().lower()
        olang = str(req.get("origin_lang") or "").strip().lower()
        for r in _ky_catalog().values():
            if r[0].strip().lower() == oname and (not olang or r[2].strip().lower() == olang):
                row = r
                sid = r[3]
                break
    if (
        not row
        or op not in ("browse", "cover", "chapters", "brief", "get", "batch", "pages")
        or (row[5] == "NSFW" and not adult)
    ):
        raise _KYMessage("درخواست یا منبع نامعتبر است.")

    if op == "browse":
        query = str(req.get("q", "")).strip()[:150]
        if _ky_re.search(r"://|[\x00-\x1f]", query):
            raise _KYMessage("فقط نام اثر را وارد کنید.")
        payload = {
            "source": sid,
            "page": min(500, max(1, int(req.get("page", 1)))),
            "query": query or None,
            "type": "SEARCH" if query else "LATEST" if req.get("latest") else "POPULAR",
            "adult": adult,
        }
        genre = str(req.get("genre") or "").strip().lower()
        if genre:
            if genre not in _KY_GENRES:
                raise _KYMessage("ژانر نامعتبر است.")
            if _py_kind_for(row) not in _KY_GENRE_KINDS:
                return dict(cards=[], more=False, proxy=False, genreUnsupported=True)
            payload["genre"] = genre
        result = _ky_browse(row, payload)
        return dict(result, cards=[c for c in result["cards"] if adult or not c["adult"]])

    if op == "batch":
        items = req.get("items")
        if not isinstance(items, list) or not 1 <= len(items) <= 5:
            raise _KYMessage("بستهٔ فصل‌ها معتبر نیست.")
        saved = []
        for item in items:
            try:
                entry = _ky_call(
                    {
                        "op": "get",
                        "source": sid,
                        "manga": int(item["manga"]),
                        "chapter": int(item["chapter"]),
                        "url": item.get("url") or "",
                        "manga_url": item.get("manga_url") or "",
                        "adult": adult,
                    }
                )
                saved.append({"count": entry["count"], "url": entry["url"]})
            except Exception as e:
                saved.append(
                    {
                        "error": str(e)
                        if isinstance(e, _KYMessage)
                        else "دریافت ممکن نشد. دوباره تلاش کنید."
                    }
                )
        return {"items": saved}

    mid = int(req.get("manga") or 0)
    req_url = str(req.get("manga_url") or req.get("url") or "").strip()
    if (sid, mid) not in _KY_KNOWN:
        if op in ("chapters", "brief", "cover") and req_url and _ky_public_home(req_url):
            _KY_KNOWN[(sid, mid)] = req_url
            _KY_ENGINE_MODE[(sid, mid)] = "py"
            _ky_save_state()
        elif op in ("get", "pages") and req.get("manga_url") and _ky_public_home(req["manga_url"]):
            _KY_KNOWN[(sid, mid)] = req["manga_url"]
        elif op in ("get", "pages") and req.get("url") and _ky_public_home(req["url"]):
            _KY_KNOWN[(sid, mid)] = req["url"]
        else:
            raise _KYMessage("فهرست منبع را دوباره باز کنید.")
    elif op in ("chapters", "brief", "cover") and req_url and req_url != _KY_KNOWN[(sid, mid)]:
        if _ky_public_home(req_url):
            _KY_KNOWN[(sid, mid)] = req_url
            _ky_save_state()

    if op in ("chapters", "brief"):
        data = _ky_details(row, mid)
        if data["adult"] and not adult:
            return {"adult": True, "chapters": [], "latest": None}
        if op == "brief":
            return {"latest": data["latest"], "adult": data["adult"]}
        return data

    known = _KY_INFO.get((sid, mid))
    if known and known[1]["adult"] and not adult:
        raise _KYMessage("فیلتر سنی فعال است.")

    if op == "cover":
        return _ky_fetch_cover(row, mid)

    cid = int(req.get("chapter") or 0)
    link = _KY_CHAPTERS.get((sid, mid, cid))
    if not link:
        ch_url = str(req.get("url") or "").strip()
        if ch_url and _ky_public_home(ch_url):
            link = ch_url
            _KY_CHAPTERS[(sid, mid, cid)] = link
        else:
            raise _KYMessage("فهرست فصل‌ها را دوباره باز کنید.")

    with _KY_DOWNLOAD_SLOTS:
        files = _ky_cached(link)
        if not files and op == "get":
            if _KY_ENGINE_MODE.get((sid, mid)) == "suwayomi" and not _ky_is_android():
                try:
                    eng = _KY_ENGINE if mid > 0 else (_KY_FALLBACK or _KY_ENGINE)
                    files = _suwayomi_pages(cid, link, engine=eng)
                except Exception:
                    files = _ky_download_chapter_py(link)
            else:
                files = _ky_download_chapter_py(link)
    if not files:
        raise _KYMessage("حافظهٔ فصل منقضی شد. آن را دوباره دریافت کنید.")
    return {"url": link, "count": len(files), "paths": files}


_KY_INDEX = (
    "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"
    "5MvrZO20OTwnG/hON3Wyx+DezKtTyPOq9XZicqMkrEzSYUvKmHxb//dNiWa3z0LPCbTZ7VPQx2D8+PXsh6CNjnydeV9JoY+kZ4br"
    "0Eyc7GLrk/fvdh4F5TIPu/0b5I5C+vMpymYQqPDomOgknayWWct8ghW8D1Q0bxKkGLNNZ7v1iSZux+K9l5BIR6WTVEnBvHQJ6fSd"
    "sRTFZDeWSOwIQ+ED/d//dBIlnlXr2a7oKn6tUoqUrwb1J4ceFn9/Q+4WEWS13mWNDe8WH/ZyR8wjZyGc3T1+jm/cFI+zx5CC1h4z"
    "nnHryOA1Gt6p0Olpi6347KcL5I5BGRoSDWaShp76VoMTXoG3QkurES31CZVMndaJ4rMbDSR2DEY3+2K5uzrB6WbXcTjsSxAUawOT"
    "wXnFJEuqZGr3JXetpBzadVldXYYscSBuxY9DuypfwRoGA1Ky5BXTmk4Qz0kBCeVGMFJzFwTlOkb2cSTIzYWShIbme1oaZqR1zIF3"
    "QL9LmH9syldw3tJoPzCoQp9Nh9JSQSs4iWP1sHhv4zNyge2OlSh4FNrbp1ewPvWRShwqzoJKDfcY0o7pJ9A+4A1m9fYpH864fMGY"
    "64yixQvGOFJHY1rH/k6Afk6/XHxB3/G6fyF3HQZmXShpfTeI+coYTRKeDEBrSUelX6RD1htEzCB2BOirYvtabJuGN4MtK7imbUpG"
    "oHeGS3QJGRE0275N0GyMJf/5srhefFGcOC1XGL8utn0bAtUr5JAaMniFhyZOoMAgG6Jel0HkW9gQ3dccg7henqKlsUGFkkIA1GlG"
    "7ovDAZTQ72Y/rVF+7ms3iB2F8unV9Vs/xdM1Bu9hRHjFydzkUnLvdXpgmyStyrewfYPgMUh3J7O56+W38NCywVsvLdCSrTRCFe3e"
    "QhHtRoG7vT2Fd3s7CwGT8ItidLgwbwItC7RQAi1bFza5iuKzx00gd4yyfTnB+NJux3ClphEpAQ+DDrfhxie0X+iu1K5yJu5012lX"
    "Y7J2vpgX/fuIatUemtc0HjdjjH4lz9p1FJh91iB3FK6yaU6CetdhtK9MPVmzGm2TJMJezguTbtZed8/IrU6j4BFor6u/nkCtnvpZ"
    "oCFwaT2uV6Q2XnubngVKot4i5kVix0A8iclfLwaJC4I5p2kzOpDfOW70iIlcvMUkLsYs12W9O4m6X2Own3FDTgkoBch8NWS9hm7P"
    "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"
    "AH/7GRs="
)
