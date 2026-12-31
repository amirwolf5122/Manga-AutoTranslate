"""Keiyoushi 2838+ catalogue: browserless Python connectors + generic CMS + headless Suwayomi fallback.

Tier 1 (zero Java, zero Playwright): pure-Python connectors for MangaDex, Weeb Central,
MangaPill, Asura Scans, Comix, XCOMIC, and generic Madara/Themesia CMS detection. Works on
Android, Windows, Linux, and HF Space.
Tier 2 (desktop/server): headless Suwayomi (kcefEnabled=false, zero Playwright) for all
remaining Keiyoushi extensions, with automatic fallback to browserless 48_chapters.
"""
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


# Keiyoushi's gzip-compressed ExtensionRepo protobuf. Only metadata is read
# here. Installation and package verification stay with Suwayomi.
_KY_DIRECTORY_URL = "https://raw.githubusercontent.com/keiyoushi/extensions/repo/index.pb"
_KY_DIRECTORY_PERIOD = 6 * 3600
_ky_next_directory = 0
_ky_directory_lock = _ky_thread.Lock()


def _ky_fields(blob):
    pos = 0

    def integer():
        nonlocal pos
        value = 0
        for shift in range(0, 70, 7):
            if pos >= len(blob):
                break
            byte = blob[pos]
            pos += 1
            value |= (byte & 127) << shift
            if byte < 128:
                return value
        raise ValueError("invalid protobuf integer")

    while pos < len(blob):
        key = integer()
        wire = key & 7
        if not key >> 3:
            raise ValueError("invalid protobuf tag")
        if wire == 0:
            yield key >> 3, integer()
            continue
        if wire not in (1, 2, 5):
            raise ValueError("unsupported protobuf field")
        size = (integer() if wire == 2 else 8 if wire == 1 else 4)
        end = pos + size
        if end > len(blob):
            raise ValueError("truncated protobuf field")
        if wire == 2:
            yield key >> 3, blob[pos:end]
        pos = end


def _ky_parse_directory(raw):
    limit = 8 << 20
    if raw.startswith(b"\x1f\x8b"):
        with _ky_gzip.GzipFile(fileobj=_KYBytes(raw)) as stream:
            raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("oversized extension directory")
    repo = dict(_ky_fields(raw))
    if repo.get(1) != b"Keiyoushi":
        raise ValueError("unknown directory")
    rows = {}
    for tag, package in _ky_fields(repo[101]):
        if tag != 1:
            continue
        parts = list(_ky_fields(package))
        ext = dict(parts)
        pkg = ext[2].decode()
        if not _ky_re.fullmatch(r"eu\.kanade\.tachiyomi\.extension\.[\w.]+", pkg):
            continue
        rating = {1: "SAFE", 2: "MIXED", 3: "NSFW"}.get(ext.get(7), "NSFW")
        icon = dict(_ky_fields(ext[3])).get(2, b"").decode()
        if not icon.startswith("https://cdn.jsdelivr.net/gh/keiyoushi/"):
            icon = ""
        for field, data in parts:
            if field != 8:
                continue
            src = dict(_ky_fields(data))
            sid = str(src[1])
            name, lang, url = (src[i].decode().strip() for i in (2, 3, 4))
            if name and lang and sid.isdigit() and _ky_public_home(url):
                rows[sid] = [name, url.rstrip("/"), lang, sid, pkg, rating, icon]
    return rows


def _ky_fetch_directory():
    with _ky_http_std.urlopen(_KY_DIRECTORY_URL, timeout=5) as response:
        rows = _ky_parse_directory(response.read((2 << 20) + 1))
    if len(rows) < 1000:
        raise ValueError("incomplete extension directory")
    return rows


def _ky_refresh_directory():
    global _ky_next_directory
    with _ky_directory_lock:
        now = _ky_time.monotonic()
        if now < _ky_next_directory:
            return
        try:
            rows = _ky_fetch_directory()
        except Exception:
            _ky_next_directory = now + 600
            return
        # Preserve the order of featured sites and old bookmark IDs.
        _ky_catalog().update(rows)
        _ky_next_directory = now + _KY_DIRECTORY_PERIOD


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
    if _ky_re.fullmatch(r"[0-9]+\s*(seconds?|secs?|minutes?|mins?|hours?|hrs?|days?|weeks?|wks?|months?|mos?|years?|yrs?)", low):
        s += " ago"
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
        "%d.%m.%Y",
        "%m-%d-%Y",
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
            versions.sort(key=lambda v: (not v.get("locked"), v.get("uploaded") or 0), reverse=True)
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


# ---- ژانرها: کلید یکسان در برنامه → نام/شناسهٔ هر منبع ----
_KY_GENRES = {
    # slug: (MangaDex tag name, Comix genre id, MangaPill/WeebCentral name)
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


def _md_language(lang):
    code = (lang or "all").lower()
    return {"es-419": "es-la", "fil": "tl", "zh-hans": "zh", "zh-hant": "zh-hk"}.get(code, code)


def _md_browse(row, payload):
    sid, lang = row[3], _md_language(row[2])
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
    sid, lang = row[3], _md_language(row[2])
    uuid = _KY_WORK_REF.get((sid, mid))
    if not uuid:
        m = _ky_re.search(r"/title/([a-f0-9-]+)", _KY_KNOWN.get((sid, mid), ""))
        uuid = m[1] if m else ""
    if not uuid:
        raise _KYMessage("شناسهٔ اثر MangaDex پیدا نشد.")

    rows = []
    offset = 0
    is_adult = False
    while offset < 10000:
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
        if offset >= total:
            break
        if not batch or offset >= 10000:
            _part = True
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
                        match = _ky_re.search(r"/chapter/(\d+(?:\.\d+)?)/?$", _ky_split(ch_href).path)
                        ch_num = float(match[1]) if match else _ky_extract_ch_num(ch_txt, ch_href)
                        if match and _ky_extract_ch_num(ch_txt) != ch_num:
                            ch_txt = "Chapter " + match[1]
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
        if href in seen or not _ky_split(href).path.startswith(_ky_split(manga_url).path.rstrip("/") + "/chapter/"):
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
        if m_num and _ky_extract_ch_num(name) != num:
            name = "Chapter " + m_num[1]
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
        if _ky_split(href).hostname != _ky_split(used_base).hostname or href in seen or href.rstrip("/") == manga_url.rstrip("/"):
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
            if not row_box or len(row_box.select("a[href*='/chapter/']", limit=2)) > 1:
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

    partial = False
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
        if r and ("/source/" in r.text or len(r.text) > 5000):
            used_base = base
            break
    if r:
        soup = BeautifulSoup(r.text, "html.parser")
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
        # Title pages only list the newest release in each edition. Walk
        # the selected edition's own numbered pages, never another title.
        pick_srcs = source_cands if source_cands else fallback_cands
        if not pick_srcs:
            _xcomic_parse_html_chapters(soup, used_base, manga_url, sid, mid, seen, rows)
        for expected, src_path in sorted(pick_srcs, reverse=True)[:3]:
            if not _ky_re.fullmatch(r"/source/[a-zA-Z0-9_-]+", src_path):
                continue
            edition, edition_seen = [], set()
            last = page_no = 1
            while page_no <= min(25, last):
                url = used_base + src_path + (f"?page={page_no}" if page_no > 1 else "")
                rs = _ky_resilient(url, headers={"Referer": manga_url}, timeout=12.0, impersonate=True, expect="html")
                if not rs:
                    break
                part = BeautifulSoup(rs.text, "html.parser")
                before = len(edition)
                _xcomic_parse_html_chapters(part, used_base, manga_url, sid, mid, edition_seen, edition)
                if len(edition) == before:
                    break
                for a in part.select("a[href*='page=']"):
                    dest = _ky_split(_ky_join(url, a["href"]))
                    if (dest.path == src_path and dest.hostname == _ky_split(used_base).hostname
                            and _ky_re.fullmatch(r"page=[0-9]{1,4}", dest.query)):
                        last = max(last, int(dest.query[5:]))
                page_no += 1
            if edition:
                rows = edition
                count = len({c["number"] for c in edition if c.get("number") is not None})
                partial = page_no <= last or count < expected
                break
    elif not rows:
        raise _KYMessage("صفحهٔ اثر در XCOMIC باز نشد.")

    if not rows:
        raise _KYMessage("فصلی برای این اثر در XCOMIC پیدا نشد.")
    grouped = _ky_group_chapters(rows)
    return {"chapters": grouped, "latest": grouped[0], "adult": False, "partial": partial}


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

    base = row[1].rstrip("/")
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
    if _ky_split(base).hostname == "assortedscans.com":
        candidates = [base + "/reader/"]
    if _ky_split(base).hostname == "asmotoon.com":
        candidates = [base + ("/?q=" + _ky_quote(q) if q else "/")]
    parsed = False
    for target in candidates:
        try:
            r = _ky_resilient(target, headers={"Referer": base + "/"}, timeout=14.0, impersonate=True, expect="html")
        except Exception:
            if len(candidates) == 1:
                raise
            continue
        if not r or not r.text:
            continue
        parsed = True
        soup = BeautifulSoup(r.text, "html.parser")
        # A valid home page may contain only navigation. Try the catalogue
        # before treating a site as unsupported.
        if soup.select_one('meta[name="generator"][content^="MangAdventure"], section.series .series-title a[href*="/reader/"]'):
            if not target.endswith("/reader/"):
                directory = _ky_resilient(base + "/reader/", headers={"Referer": base + "/"}, expect="html")
                if directory:
                    soup = BeautifulSoup(directory.text, "html.parser")
            return _reader_library(row, payload, soup)
        if _ky_split(base).hostname == "asmotoon.com":
            items, seen = [], set()
            for a in soup.select(".ru-title a[href]") + soup.select("a[data-slide-card][title][href]"):
                href = _ky_join(base + "/", a["href"])
                title = (a.get("title") or a.get_text(" ", strip=True)).strip()
                if href in seen or not title or q.casefold() not in title.casefold() or not _ky_re.fullmatch(
                        _ky_re.escape(base) + r"/[a-zA-Z0-9_-]+/?", href):
                    continue
                seen.add(href)
                box = a.find_parent("article") or a
                img = box.select_one("img")
                cover = (img.get("data-src") or img.get("src")) if img else ""
                items.append(_ky_register_card(row[3], title, href, cover=cover))
            offset = (page - 1) * 24
            return {"cards": items[offset:offset+24], "more": len(items) > offset+24}
        result = _cms_cards(row, soup)
        if result["cards"]:
            return result
    if not parsed:
        raise _KYTransport("اتصال به سایت با تمام روش‌ها برقرار نشد.")
    if q:
        return {"cards": [], "more": False}
    raise _KYMessage("قالب این سایت در حالت پایتونی پشتیبانی نشد.")


def _reader_library(row, payload, soup):
    """MangAdventure keeps all works and their recent chapters on /reader/."""
    sid, base = row[3], row[1].rstrip("/")
    query = (payload.get("query") or "").strip().casefold()
    cards, seen = [], set()
    for box in soup.select("section.series"):
        a = box.select_one(".series-title a[href]")
        if not a:
            continue
        url = _ky_join(base + "/", a["href"])
        title = a.get_text(" ", strip=True)
        if not title or query not in title.casefold() or url in seen or not _ky_re.fullmatch(
                _ky_re.escape(base) + r"/reader/[^/?#]+/?", url):
            continue
        seen.add(url)
        image = box.select_one("img.cover")
        cover = _ky_join(base + "/", image["src"]) if image and image.get("src") else ""
        chapter = box.select_one(".series-chapter a[href]")
        last = None
        if chapter:
            link = _ky_join(base + "/", chapter["href"])
            stamp = chapter.parent.select_one("time[datetime]")
            label = chapter.get_text(" ", strip=True)
            if link.startswith(url.rstrip("/") + "/"):
                last = {"url": link, "name": label, "id": _ky_stable_id(link),
                        "number": _ky_extract_ch_num(label, link),
                        "uploaded": _ky_parse_ts(stamp["datetime"]) if stamp else 0}
        cards.append(_ky_register_card(sid, title, url, cover=cover, last=last))
    if payload.get("type") == "LATEST":
        cards.sort(key=lambda c: (c.get("last") or {}).get("uploaded", 0), reverse=True)
    offset = (payload["page"] - 1) * 24
    return {"cards": cards[offset:offset+24], "more": len(cards) > offset+24}


def _cms_cards(row, soup):
    sid, base = row[3], row[1].rstrip("/")
    ch_mod = _ky_chapter_reader()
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
        "a[href*='/title/']", "a[href*='/titles/']", "a[href*='/project/']", "a[href*='/projects/']", "a[href*='/webcomic/']",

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
            if not _segs or (len(_segs) == 1 and _segs[0].lower() in ("manga", "comic", "comics", "series", "title", "manhwa", "manhua", "webtoon", "webtoons", "list", "mangas", "titles", "webcomic", "project", "projects", "komik", "serie", "obra", "obras", "truyen", "truyen-tranh", "book", "books", "seri", "detail", "read")):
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
    return {"cards": cards[:60], "more": len(cards) >= 16, "proxy": False}


def _ky_localized_number(work, target, label, host):
    """Match localized reader links to this work, excluding recommendations."""
    slug = work.rsplit("/", 1)[-1]
    if not slug or work.count("/") < 2:
        return None
    part = target.rstrip("/")
    if part.startswith(work + "/"):
        part = part[len(work)+1:]
    else:
        part = _ky_re.sub(r"^/(?:leer|ler|oku|capitulo|comic-episode)/", "/", part).lstrip("/")
        if not part.startswith((slug + "/", slug + "-")):
            return None
        part = part[len(slug)+1:]
        if _ky_re.fullmatch(r"\d+(?:\.\d+)?", part) and _ky_re.match(r"^/(?:leer|ler|oku|capitulo)/", target):
            return float(part)
    if _ky_re.fullmatch(r"leer/\d+", part):
        heading = _ky_re.search(r"\bcap(?:[ií]tulo)?\.?\s*(\d+(?:\.\d+)?)", label, _ky_re.I)
        if heading:
            return float(heading[1])
    if host == "aethonwebcomics.com":
        part = part.removesuffix("-sneak-peek")
    match = (_ky_re.fullmatch(r"(?:capitulo/)?(?:capitulo|cap|bolum|chuong|chap|episode|leer)[-_/](\d+(?:\.\d+)?)(?:-son)?", part, _ky_re.I)
             or _ky_re.fullmatch(r"(\d+(?:[.-]\d+)?)-bolum(?:-oku)?", part, _ky_re.I))
    return float(match[1].replace("-", ".")) if match else None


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
    if _ky_split(base).hostname == "asmotoon.com":
        listing = soup.select_one("#chapters-list[data-series-uid][data-series-slug]")
        if listing:
            params = {"_chapters_html": "1", "series_uid": listing["data-series-uid"], "series_slug": listing["data-series-slug"]}
            res = _ky_resilient(base + "/", params=params, headers={"Referer": manga_url}, expect="json")
            data = _ky_json.loads(res.text) if res else {}
            if data.get("success"):
                soup = BeautifulSoup(data.get("rows_html") or "", "html.parser")
    nodes = soup.select("a.chapter-row[data-ch-label][href], #series-chapters .chapter > a[href], .wp-manga-chapter a, #chapterlist a, .eplister a, .chapter-list a, ul.main li a, .chapters a")
    host = _ky_split(manga_url).hostname
    selector = {
        "flamecomics.xyz": 'a[class*="chapterWrapper"][href]',
        "demonicscans.org": "a.chplinks[href]",
        "1manga.co": "a[href*='/chapter/']",
        "www.webtoons.com": "li._episodeItem[data-episode-no] a[href]",
    }.get(host)
    if selector:
        nodes = soup.select(selector)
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
    # Follow only numbered next links belonging to this work.
    series = _ky_split(manga_url)
    work_path = series.path.rstrip("/")
    family = _ky_re.match(r"^/(?:manga|manhwa|series|comic|comics|webtoon|title|novel)/", work_path, _ky_re.I)
    partial = False
    current = soup
    followed = False
    for page in range(2, 27):
        page_query = f"page={page}"
        if host == "manhwaz.cc":
            page_query = f"chapterPage={page}"
            nxt = current.select_one(f'a[href$="?{page_query}"]')
        elif host == "www.webtoons.com":
            page_query = f"{series.query}&page={page}"
            nxt = current.select_one(f'.paginate a[href$="?{page_query}"]')
        else:
            nxt = current.select_one("a[rel~=next][href], .pagination a.next[href]")
        if not nxt:
            break
        href = _ky_join(manga_url, nxt["href"])
        dest = _ky_split(href)
        if (dest.scheme != series.scheme or dest.netloc != series.netloc or
                dest.path.rstrip("/") != work_path or dest.query != page_query or dest.fragment):
            break
        followed = True
        if page > 25:
            partial = True
            break
        try:
            r_pg = _ky_resilient(href, headers={"Referer": manga_url}, timeout=14.0, impersonate=True, expect="html")
            current = BeautifulSoup(r_pg.text, "html.parser")
            pg_nodes = current.select(selector or ".wp-manga-chapter a, #chapterlist a, .eplister a, .chapter-list a, ul.main li a, .chapters a, a[href*='/chapter/'], a[href*='/episode/'], a[data-chapter-row][href]")
            if not pg_nodes:
                partial = True
                break
            nodes = list(nodes) + list(pg_nodes)
        except Exception:
            partial = True
            break
    if not followed:
        # صفحه‌بندیِ فهرست فصل‌ها (Madara/Themesia): بقیهٔ صفحه‌ها را هم بگیر تا فهرست ناقص نماند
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

    localized = {}
    for a in soup.select("a[href]"):
        try:
            target = _ky_split(_ky_join(base + "/", a["href"]))
        except ValueError:
            continue
        if target.hostname != series.hostname:
            continue
        num = _ky_localized_number(work_path, target.path, a.get_text(" ", strip=True), series.hostname)
        if num is not None:
            localized[target.path] = num
            nodes.append(a)
    rows = []
    seen = set()
    for a in nodes:
        href = ch_mod._restore_goog_url(_ky_join(base + "/", a.get("href") or "").split("#")[0])
        if not _ky_public_home(href) or href in seen or href.rstrip("/") == manga_url.rstrip("/"):
            continue
        target = _ky_split(href).path
        if (family and target.startswith(family[0]) and _ky_re.search(r"/(?:chapter|episode|ch)[/-]", target, _ky_re.I)
                and not target.startswith(work_path + "/")):
            continue
        text = a.get("data-ch-label") or " ".join(a.get_text(" ", strip=True).split())
        if selector:
            if _ky_split(href).hostname != host:
                continue
            if host == "1manga.co":
                match = _ky_re.match(r"^#\s*(\d+(?:\.\d+)?)", text)
                if not match or not target.startswith("/chapter/" + work_path.split("/")[-1] + "/"):
                    continue
                text = "Chapter " + match[1]
            elif host == "flamecomics.xyz" and not target.startswith(work_path + "/"):
                continue
            elif host == "demonicscans.org":
                raw = dict(_ky_qsl(_ky_split(href).query)).get("chapter", "")
                if not _ky_re.fullmatch(r"\d+(?:\.\d+)?", raw) or target != "/chaptered.php":
                    continue
                text = "Chapter " + raw
            elif host == "www.webtoons.com":
                item = a.find_parent("li", attrs={"data-episode-no":True})
                if not item or dict(_ky_qsl(_ky_split(href).query)).get("title_no") != dict(_ky_qsl(series.query)).get("title_no"):
                    continue
                text = "Episode " + item["data-episode-no"]
        if not text and target in localized:
            text = f"Chapter {localized[target]:g}"
        if not text:
            continue
        seen.add(href)
        num = localized[target] if target in localized else _ky_extract_ch_num(text, href)
        if a.find_parent(id="series-chapters"):
            if not href.startswith(manga_url.rstrip("/") + "/"):
                continue
            part = _ky_split(href).path.rstrip("/").split("/")[-1]
            if _ky_re.fullmatch(r"[0-9]+(?:[.][0-9]+)?", part):
                num = float(part)
        uploaded = _ky_parse_ts(a.get("data-ch-date"))
        # Chapter links may be direct children of a list with thousands of
        # siblings. Never scan that entire list for each link or borrow its date.
        row_box = a
        for _ in range(3):
            if uploaded or not row_box:
                break
            if row_box is not a and len(row_box.find_all("a", href=True, limit=2)) > 1:
                break
            for dt_el in row_box.select("time, .chapter-release-date, .chapterdate, .date, small, span"):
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
        item = {"id": cid, "name": text[:240], "url": href, "number": num, "uploaded": uploaded, "scanlator": ""}
        if a.get("data-ch-locked") == "1":
            item["locked"] = True
        rows.append(item)
    if not rows:
        raise _KYMessage("فصلی پیدا نشد.")
    grouped = _ky_group_chapters(rows)
    grouped = _ky_sort_chapters(grouped)
    for tab in soup.select("button, [role=tab]"):
        count = _ky_re.fullmatch(r"(?:cap[ií]tulos|chapters|bölümler)\s*\(?\s*(\d+)\s*\)?", tab.get_text(" ", strip=True), _ky_re.I)
        if count and int(count[1]) > len(rows):
            partial = True
    return {"chapters": grouped, "latest": grouped[0], "adult": False, "partial": partial}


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
        self.updates = set()
        self.next_check = 0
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
            now = _ky_time.monotonic()
            if not self.ready or now >= self.next_check:
                try:
                    entries = self.query("mutation{fetchExtensions(input:{}){extensions{pkgName isInstalled hasUpdate}}}")
                    self.packages = {e["pkgName"]: e["isInstalled"] for e in entries["extensions"]}
                    self.updates = {e["pkgName"] for e in entries["extensions"] if e.get("hasUpdate")}
                    self.next_check = now + _KY_DIRECTORY_PERIOD
                    self.ready = True
                except Exception:
                    if not self.ready:
                        raise
                    self.next_check = now + 600
            pkg = row[4]
            if pkg not in self.packages:
                raise _KYMessage("افزونه از فهرست رسمی حذف شده یا نسخهٔ سازگار ندارد.")
            installed = self.packages[pkg]
            if not installed or pkg in self.updates:
                patch = "update" if installed else "install"
                try:
                    result = self.query(
                        "mutation($p:String!){updateExtension(input:{id:$p,patch:{" + patch + ":true}}){extension{isInstalled hasUpdate}}}",
                        p=pkg,
                    )
                    self.packages[pkg] = result["extension"]["isInstalled"]
                except Exception:
                    if not installed:
                        raise
                    # Keep the working installed copy until the next check.
                    self.next_check = min(self.next_check, now + 600)
                self.updates.discard(pkg)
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
    ttl = 300 if payload["type"] == "LATEST" else _KY_CACHE_TTL_S
    now = _ky_time.time()
    cached = _KY_BROWSE.get(key)
    if cached and now - cached[0] < ttl:
        _ky_hydrate_browse(sid, cached[1])
        return cached[1]

    disk_key = ["browse", sid, payload["type"], payload["query"] or "", payload["page"], bool(payload.get("adult"))] + ([payload["genre"]] if payload.get("genre") else [])
    disk_hit = _ky_disk_cache_get("browse", disk_key, ttl=ttl)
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
        if cached2 and _ky_time.time() - cached2[0] < ttl:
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
            try:
                result = _mf_browse(row, payload)
            except Exception:
                if _ky_is_android():
                    raise
                result = _suwayomi_browse(row, payload)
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
    """فهرستِ فصلِ ناقص را تشخیص می‌دهد (صفحه‌ای از API نرسیده یا فقط اولین/آخرین فصل آمده)."""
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


def _ky_details(row, mid, fresh=False):
    sid = row[3]
    manga_url = _KY_KNOWN.get((sid, mid), "")
    key = (sid, mid)
    ttl = 15 if fresh else 300
    now = _ky_time.time()
    cached = _KY_INFO.get(key)
    if cached and now - cached[0] < ttl:
        _ky_hydrate_details(sid, mid, cached[1])
        return cached[1]

    disk_key = ["details", sid, manga_url or str(mid), row[2]]
    disk_hit = _ky_disk_cache_get("details", disk_key, ttl=ttl)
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
        if cached2 and _ky_time.time() - cached2[0] < ttl:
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

            _KY_INFO[key] = (_ky_time.time() - 300 + _KY_PARTIAL_TTL_S, data)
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
        _ky_refresh_directory()
        return {
            "sources": [
                [r[0], r[1], r[2], r[3], r[5], r[6], _ky_site_health(r)]
                for r in list(_ky_catalog().values())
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
        _ky_refresh_directory()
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
        data = _ky_details(row, mid, fresh=req.get("fresh") is True)
        if data["adult"] and not adult:
            return {"adult": True, "chapters": [], "latest": None}
        if op == "brief":
            return {"latest": data["latest"], "adult": data["adult"], "partial": bool(data.get("partial"))}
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
    "pGWkb9Xb9hlZIxl64Gl8f1sexgmx8SaQPtqFT0YeR7JmGZIRGDNGIWA4fdPuuufknuMIPI30t7dPRXHhibqqw/C4aYFWIc3KYKKd"
    "VD6dcd09JDfjCDyN8e+K/eac7wONDfavoRMXV51o0GGUlIane1gfInxupoCdxvO7al2e82xobMjTOuOQ2q0MKVOkJCcEB3c8mwif"
    "mydgJ/JEufPPi/0F2auGPrm6RhGo4c51ocmMptNWG8e5l+lXIwC8jk/KzruFnsj96XjJ+uk4zJ9S3hirtUU9Bu1g6KbTfTq+hnZB"
    "sNNYfl8W+/OLejDdx/HR3Qgpygy13S23OIqkTb8J2vePyT25LfI01j80RXV5/B4wOlrPxjjBSEO2WtJJJJRIX8+H9hG5+QbcaWz/"
    "umxGO7hogPQRqerleZ33cJFjlSO9ygtlDVpW0grXKe26w/d7bB+WsWf3CXca7z9cffv77y6X9tMVPWK0sg3inzmj341CIJaaIKuf"
    "APYK8xxwJ/GlfXB5VV/HEMOYny89Ohlqks/eOKdMQnnYat1d1Ne5U/Rb2Ekcvz5ef9WUF8fR5nh9Q8PjuBrOlPPaWMVJoUKeZHJU"
    "QguXO6jmhDyJ892fjyvEp8u20nzbr5LsImRmc2tIXGkUBE63GLIXre9Nhkl16wPr3xS79TnXLY0NE+yMDLVEJDOo7OyUtSZ5jrcR"
    "P3vgCXAnEa3b/PoR03qYdC+1Ri6O85xLKxQ3U+a0jkD5p7SODZ0zES2iE91BLqEHPbyQWngzO6LXtzGrzIZ20IxMPYdCQGx+RGMK"
    "rOWOO7QYJWHsktJ+3xrRVcya8ygeiZ6DHn5lx938iIZAZSTkc2Y4Q56glt6I2RFdB0ejNGTeKYMWZSguaJSfH9EyRquSrsDhhNLc"
    "KbJ21OyIlttYg4AWLiqOk1oIo87J+RENsTLwndI+lbjakt4LM0OeVyp4DrX1pN5ri97N3Crp5fwE700IqOAeISMCiSKoHTlLolXs"
    "D4kGqETQI4RkllrgTfANcWZxjeW9tMaTKqjmJ3hjjBedLz7UX0agMVnmZn5Ld1MGB7hVDMm4XqD7gUipHvbmiGKPktHiOALlNRyF"
    "1qsZ6vWbkK4kHemAdIpKhUpbSs5QGAXnoHaeo9iHVyR90YbFzpDoIZRxJKPFWTpbtCI7TTsxP6kbby+s8kimFrR0LYlgp+c3o7GA"
    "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"
    "nEzgecCyOMHlvD1rRl90KulzL22LNXTUBtKGxBb6SjDHDbociYQaHyfSuX21J9KT3LVff/aHzy4ctZviqYg+j1NdP1I6mOUhYdxJ"
    "GI060WZqoXJr1y1s+uQ+Fdtqf7jgGQdPOmaYWq2MJ7rKc2+YdSytpPBm+Iys89rhJrN9v/hd3ewuS9/R36DxF5pMoLwfnT4KcaPW"
    "Q71OOoYGcHlrMA2Rk1kHI+lCZoXRYd/I2BvGWYG4Bvqf8WjIzdNcICe03A6QE3I64d0Xm5Gy+fHjdhnLka3ogyV9j7JL5NAa8d7O"
    "ME7SmmtpEmqnNUegrTZZTcXm+K4FncBzV48jjjbt0HARC+WMgldHWO9JkxY8LbJqc4LPWZKzg020BX+SY/RxYI9aITkUJ2O0Tswn"
    "/LlwpJX5glSKKzZKpevquUur08ai5h3aFwXLQCakaMAsGsDldXEMkScs3kh6/7Atni5YX63iB8AYVZiVuGIwUqGVoEboL0tezeE7"
    "do/LPN0n7KkvoKkPl3Pe9LZwVJitUQKlAK2hOVcolpekMPdgGQlDae5xJ5JdkyVUFRd018WhKs5sf+WZDsUdmfLBcZnQqatf5AHw"
    "NdZ4AJ5I+v34mrAFOl0Sxmt+JUh/JE0SGxp5SDYpvOEEllnP6HEnkv3qCMwLujdhOLruogzDLYPBNZoRkuhKr9Kn96Z7SPb5jcgT"
    "Of/qvrgtLyVYdX87klxOGh36F3BGyrPHzfcEyVW1D8kvtwLyVMo/fPYC4UMxjN3A6SRwGlsnBEdcoUxyZMQvdci5f6tufgl2ItNf"
    "F5eb966ohmnujim0KlC4MuQCPXMmrOW7onqNhXxXTN253zbVLdl6lwrIVd1+MupahthCuCaFF6SMaOaSGiBFxPr0qJx3aCPsiezh"
    "3Vh8F9xyFy9gCddB67KL6zu8Atj7WjmJpm0G3asT6sT1r+AE+Rov4YQ+9TWUxf4F8b0Pw+feeWeER0VXRnvbpK/4ffeM7Is+Ik+k"
    "/EO5utRIDjR4cn70rWiswm2xYcja8GRymAk6ySE+Jztp4P4rKJ+17x7QPmvebRHzbiQLyXbotDmNckR7Fdb4ixOJ13dP9SVrjJ7R"
    "toy0MKfQVtQrbVGeZwLv9jHZ795ui8MUd3Uk/YeivjzCnmjwjLJBiClTzjFctAlUPUin/BQfkn2egTuR71nwdMR57m+Og25C9pQx"
    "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"
    "w7YivfCEPCtguQZLTHUNTOV7+2vfuP21b11IebSMzhQCXbxRdUZq2F3A+AHDRwsK3cPsOLmC2zlexHVZgtdEv/H8nyd65YFsWuWA"
    "Yu6nAc8bPFIcyszeO2y//c9A9fZXntugerTEux7X6/ebPrVYTRscFSPAaJfolXEKyxooMckalcryje/++MKRO87yahY4Fw9fzo1S"
    "jBmvwPbDG0dJYboCS2gYAdUVLJnsK89X/27znYTcumw2a63AQsAWA36KdYopTUogOh+usdLSXcGSF+LP//e3vv2LLbpn6K3H+pLV"
    "OqyVFbCfYrkFFBvzhLMj5DocZWlNB2QaQDv06u1f/O0bP/jCZpeOzodZa/HV3gmnjMPERthbOSUlATkGoMSdGTDJJv3Df/nwR1te"
    "S3GtyFvcbNDAVD5EdTNpvaD1XwBK3X8BlBwTiecq/6El3tKbnJXYurWhcKcduC8wVpkyVsA4JW2fASwxyYBJjhW8cNE52TaHjAZe"
    "OExhGnqBMTukveTkUmyhk27L659eeuKN7/zsQqZn+f5gus0Wz6qNUE4rpbQFt5SR2EZoCc8TgHAETCL9X/833ztf6w=="
)
