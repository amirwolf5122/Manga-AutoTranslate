import os
import re
import shutil
import sys
import traceback

LOGS = []

_GITHUB_RAW = ("https://raw.githubusercontent.com/"
               "amirwolf5122/Manga-AutoTranslate/main/")
_UPDATE_FILES = ("manga.py", "manga_app.py", "manga_sections/retouch_core.py")

_UPDATE_MIRRORS = (
    "https://raw.githubusercontent.com/amirwolf5122/Manga-AutoTranslate/main/",
    "https://cdn.jsdelivr.net/gh/amirwolf5122/Manga-AutoTranslate@main/",
    "https://gh-proxy.com/raw.githubusercontent.com/amirwolf5122/Manga-AutoTranslate/main/",
)

def _fetch_bytes(url, timeout=20):
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()

def _local_ver(files_dir, name):

    for base in (os.path.dirname(os.path.abspath(__file__)), files_dir):
        try:
            p = os.path.join(base, name)
            if os.path.isfile(p):
                return _pyfile_ver(p)
        except Exception:
            pass
    return "0"

def _log(msg):
    LOGS.append(str(msg))
    del LOGS[:-40]
    print("[launcher] %s" % msg, flush=True)

def status():
    try:
        files_dir = os.environ.get("MANGA_FILES_DIR") or os.getcwd()
        upd = os.path.join(files_dir, "updates")
        out = list(LOGS)
        for n in ("manga.py", "manga_app.py", "manga_sections/retouch_core.py"):
            p = os.path.join(upd, n)
            if os.path.isfile(p):
                out.append("%s: هست (%d بایت)" % (n, os.path.getsize(p)))
            else:
                out.append("%s: نیست!" % n)
        return "\n".join(out)
    except Exception as e:
        return "status error: %s" % e

def _read_ver_from_str(src):
    m = re.search(r'APP_VER\s*=\s*"([^"]+)"', src or "")
    return m.group(1) if m else "0"

def _cmp_ver(a, b):
    try:
        pa = [int(x) for x in a.split(".")]
        pb = [int(x) for x in b.split(".")]
    except Exception:
        return 0
    while len(pa) < len(pb):
        pa.append(0)
    while len(pb) < len(pa):
        pb.append(0)
    return (pa > pb) - (pa < pb)

def _file_ver(upd_dir, name):
    try:
        with open(os.path.join(upd_dir, ".ver_" + name.replace("/", "_")), encoding="utf-8") as f:
            return f.read().strip()
    except Exception:
        return "0"

def _stamp(upd_dir, name, ver):
    try:
        with open(os.path.join(upd_dir, ".ver_" + name.replace("/", "_")), "w", encoding="utf-8") as f:
            f.write(ver)
    except Exception:
        pass

def _pyfile_ver(path):
    try:
        with open(path, encoding="utf-8") as f:
            return _read_ver_from_str(f.read(8192))
    except Exception:
        return "0"

def check_bundled(files_dir):

    upd = os.path.join(files_dir, "updates")
    os.makedirs(upd, exist_ok=True)
    for n in ("manga.py", "manga_app.py", "manga_sections/retouch_core.py"):
        p = os.path.join(upd, n)
        if os.path.isfile(p) and os.path.getsize(p) < 1000:
            try:
                os.remove(p)
                _log("فایل خراب/خالی حذف شد: %s" % n)
            except Exception:
                pass

def _fetch_mirrors(name, min_size=8, timeout=20):
    last_err = None
    for base in _UPDATE_MIRRORS:
        try:
            data = _fetch_bytes(base + name, timeout=timeout)
            if len(data) < min_size:
                raise RuntimeError("فایل ناقص (%d بایت)" % len(data))
            return data
        except Exception as e:
            last_err = e
    raise last_err if last_err else RuntimeError("همهٔ منابع ناموفق")

def _review_compatible(sec_dir, version):
    if _cmp_ver(version, "1.14.651") < 0:
        return True
    try:
        with open(os.path.join(sec_dir, "reader_review.py"), "rb") as f:
            return _review_helpers(f.read())
    except OSError:
        return False


def _review_helpers(data):
    return all(b"def " + name + b"(" in data for name in
               (b"review_bounds", b"lettering_overflow", b"series_chapter",
                b"previous_dialogue", b"remember_dialogue"))


def _update_engine_sections(upd_dir, engine_ver, bundled_ver):

    sec_dir = os.path.join(upd_dir, "manga_sections")
    stamp = os.path.join(upd_dir, ".ver_manga_sections")
    bundled_ver = str(bundled_ver or "0").strip()
    # Chaquopy can ship only bytecode. The extracted engine still has a
    # version even when _local_ver cannot read a bundled .py file.
    current = _pyfile_ver(os.path.join(sec_dir, "00_base.py"))
    if current != "0" and _cmp_ver(engine_ver or "0", current) < 0:
        return




    if (not engine_ver or engine_ver == "0"
            or _cmp_ver(engine_ver, bundled_ver) <= 0):
        if os.path.isdir(sec_dir):
            sec_ver = "0"
            try:
                with open(os.path.join(sec_dir, "00_base.py"),
                          encoding="utf-8") as f:
                    m = re.search(r'APP_VER\s*=\s*"([^"]+)"',
                                  f.read(8192))
                if m:
                    sec_ver = m.group(1)
            except Exception:
                pass
            if sec_ver == "0":
                try:
                    with open(stamp, encoding="utf-8") as f:
                        sec_ver = (f.read().strip() or "0")
                except Exception:
                    sec_ver = "0"
            if _cmp_ver(sec_ver, bundled_ver) < 0:
                shutil.rmtree(sec_dir, ignore_errors=True)
                try:
                    os.remove(stamp)
                except Exception:
                    pass
                _log("بخشهایِ قدیمیِ updates حذف شد (v%s < v%s) — بخشهایِ"
                     " همراهِ APK بهترند." % (sec_ver, bundled_ver))
        return
    try:
        with open(stamp, encoding="utf-8") as f:
            if (f.read().strip() == engine_ver and current == engine_ver
                    and _review_compatible(sec_dir, engine_ver)):
                return
    except Exception:
        pass
    man = _fetch_mirrors("manga_sections/MANIFEST", min_size=8, timeout=12)
    names = [ln.strip() for ln in man.decode("utf-8", "ignore").split("\n")
             if ln.strip() and not ln.strip().startswith("#")
             and ln.strip().endswith(".py")]
    if not names:
        _log("MANIFEST خالی بود — بخشها دستنخورده ماندند.")
        return
    names = [os.path.basename(n) for n in names]
    if _cmp_ver(engine_ver, "1.14.639") >= 0:
        names.extend(["reader_review.py", "languages.py", "locales.py"])
    os.makedirs(sec_dir, exist_ok=True)
    staged = []
    for n in names:
        try:
            data = _fetch_mirrors("manga_sections/" + n, min_size=64)
            if n == "00_base.py" and _read_ver_from_str(data[:8192].decode("utf-8", "ignore")) != engine_ver:
                raise ValueError("Engine version mismatch")
            if n == "reader_review.py" and _cmp_ver(engine_ver, "1.14.651") >= 0 and not _review_helpers(data):
                raise ValueError("Reader version mismatch")
            with open(os.path.join(sec_dir, n + ".new"), "wb") as f:
                f.write(data)
            staged.append(n)
        except Exception as e:
            _log("بخش %s ناموفق: %s" % (n, str(e)[:60]))
            for s in staged:
                try:
                    os.remove(os.path.join(sec_dir, s + ".new"))
                except Exception:
                    pass
            return
    try:
        with open(os.path.join(sec_dir, "MANIFEST.new"), "wb") as f:
            f.write(man)
        os.replace(os.path.join(sec_dir, "MANIFEST.new"),
                   os.path.join(sec_dir, "MANIFEST"))
    except Exception:
        pass
    ordered = [n for n in staged if n != "00_base.py"]
    if "00_base.py" in staged:
        ordered.append("00_base.py")
    for n in ordered:
        os.replace(os.path.join(sec_dir, n + ".new"),
                   os.path.join(sec_dir, n))
    for n in os.listdir(sec_dir):
        if n.endswith(".py") and n[:1].isdigit() and n not in names:
            try:
                os.remove(os.path.join(sec_dir, n))
                _log("بخشِ زامبی حذف شد: %s" % n)
            except Exception:
                pass
    try:
        with open(stamp, "w", encoding="utf-8") as f:
            f.write(engine_ver or "?")
    except Exception:
        pass
    _log("بخشهایِ موتور همگام شد (%d فایل، v%s)." % (len(names), engine_ver))

def apply_updates(files_dir):

    upd_dir = os.path.join(files_dir, "updates")
    engine_remote_ver = None
    os.makedirs(upd_dir, exist_ok=True)
    check_bundled(files_dir)
    if os.path.isdir(upd_dir) and upd_dir not in sys.path:
        sys.path.insert(0, upd_dir)

    def _download(name, dst):
        last_err = None
        for base in _UPDATE_MIRRORS:
            try:
                data = _fetch_bytes(base + name, timeout=20)
                if len(data) < 10000:
                    raise RuntimeError("فایل ناقص (%d بایت)" % len(data))
                with open(dst, "wb") as f:
                    f.write(data)
                return data
            except Exception as e:
                last_err = e
                host = base.split("/")[2] if "/" in base else base
                _log("منبع %s برای %s جواب نداد: %s" % (host, name, str(e)[:60]))
        raise last_err if last_err else RuntimeError("همهٔ منابع ناموفق")

    downloads = {}
    for name in _UPDATE_FILES:
        new_p = os.path.join(upd_dir, name + ".new")
        os.makedirs(os.path.dirname(new_p), exist_ok=True)
        try:
            data = _download(name, new_p)
        except Exception as e:
            _log("بررسی آپدیت %s ناموفق: %s" % (name, str(e)[:80]))
            try:
                if os.path.isfile(new_p):
                    os.remove(new_p)
            except Exception:
                pass
            continue
        try:
            remote_ver = _read_ver_from_str(
                data.decode("utf-8", "ignore")[:8192])
        except Exception:
            remote_ver = "0"
        downloads[name] = (data, remote_ver)
        if name == "manga.py" and remote_ver != "0":
            engine_remote_ver = remote_ver

    try:
        _update_engine_sections(upd_dir, engine_remote_ver,
                                _local_ver(files_dir, "manga.py"))
    except Exception:
        traceback.print_exc()



    if engine_remote_ver:
        sections = os.path.join(upd_dir, "manga_sections")
        if (_pyfile_ver(os.path.join(sections, "00_base.py")) != engine_remote_ver
                or not _review_compatible(sections, engine_remote_ver)):
            _log("نسخهٔ موتور با بخش‌ها سازگار نیست. نسخهٔ فعلی حفظ شد.")
            return upd_dir

    for name in _UPDATE_FILES:
        p = os.path.join(upd_dir, name)
        if not os.path.isfile(p):
            continue
        try:
            iv = _pyfile_ver(p)
            bv = _local_ver(files_dir, name)
            if iv != "0" and bv != "0" and _cmp_ver(iv, bv) < 0:
                os.remove(p)
                _stamp(upd_dir, name, "0")
                _log("%s داخلِ updates قدیمیتر از APK بود و حذف شد "
                     "(v%s < v%s)." % (name, iv, bv))
        except Exception:
            traceback.print_exc()

    for name in _UPDATE_FILES:
        if name not in downloads:
            continue
        data, remote_ver = downloads[name]
        new_p = os.path.join(upd_dir, name + ".new")
        os.makedirs(os.path.dirname(new_p), exist_ok=True)
        try:
            cur = _file_ver(upd_dir, name)
            if cur == "0":
                cur = _local_ver(files_dir, name)
            installed_p = os.path.join(upd_dir, name)
            try:
                with open(installed_p, "rb") as f:
                    same_bytes = (f.read() == data)
            except Exception:
                same_bytes = False
            newer = remote_ver != "0" and _cmp_ver(remote_ver, cur) > 0
            changed = not same_bytes
            not_older = remote_ver != "0" and _cmp_ver(remote_ver, cur) >= 0
            if newer or (changed and not_older):
                os.replace(new_p, installed_p)
                _stamp(upd_dir, name, remote_ver)
                _log("آپدیت نصب شد: %s v%s (قبلی v%s%s) — از اجرای بعدی فعال می‌شود."
                     % (name, remote_ver, cur,
                        "" if newer else " — هش عوض شده بود"))
            else:
                try:
                    os.remove(new_p)
                except Exception:
                    pass
                _stamp(upd_dir, name, remote_ver if remote_ver != "0" else cur)
                _log("%s به‌روز است (v%s)." % (name, cur))
        except Exception:
            traceback.print_exc()

    return upd_dir

def _pip_runtime(files_dir):

    site = os.path.join(files_dir, "site_pkgs")
    os.makedirs(site, exist_ok=True)
    if site not in sys.path:
        sys.path.append(site)
    if os.path.isfile(os.path.join(site, ".pip_done")):
        return

    missing = []
    for mod in ("pydantic", "httpx", "openai"):
        try:
            __import__(mod)
        except Exception:
            missing.append(mod)
    if not missing:
        try:
            open(os.path.join(site, ".pip_done"), "w").write("ok")
        except Exception:
            pass
        _log("SDKها داخل APK موجودند — pip رد شد.")
        return
    _log("غایب: %s — نصب با pip …" % ", ".join(missing))
    try:
        from pip._internal.cli.main import main as _pipmain
    except Exception:
        try:
            import pip as _p
            _pipmain = getattr(_p, "main", None)
        except Exception:
            _pipmain = None
    if _pipmain is None:
        _log("pip runtime در دسترس نیست — SDKها با MangaTranslator نصب می‌شوند.")
        return
    groups = [
        ["pydantic==1.10.17"],
        ["typing-extensions", "sniffio", "certifi", "idna", "h11", "httpcore",
         "anyio", "httpx", "distro"],
        ["openai==1.35.13"],
    ]
    for args in groups:
        try:
            _log("pip install: " + " ".join(args))
            rc = _pipmain(["install", "--no-cache-dir", "--no-deps",
                           "--target", site, "--quiet"] + args)
            _log(("✔ " if rc == 0 else "✘ نشد: ") + " ".join(args))
        except SystemExit as e:
            _log("pip exit: %s" % e)
        except Exception as e:
            _log("pip خطا: %s" % e)
    try:
        open(os.path.join(site, ".pip_done"), "w").write("ok")
    except Exception:
        pass

def main(files_dir=None, native_dir=None, dns_servers=None):
    files_dir = files_dir or os.environ.get("MANGA_FILES_DIR") or os.getcwd()
    os.environ["MANGA_FILES_DIR"] = files_dir
    os.chdir(files_dir)
    os.environ.setdefault("HOME", files_dir)
    if dns_servers:
        try:
            ds = str(dns_servers).strip()
            if ds:
                os.environ["WAASOLVER_DNS"] = ds
        except Exception:
            pass
    try:
        if not os.environ.get("SSL_CERT_FILE"):
            import certifi
            ca = certifi.where()
            if ca and os.path.isfile(ca):
                os.environ["SSL_CERT_FILE"] = ca
    except Exception:
        pass
    try:
        if not os.environ.get("SSL_CERT_DIR"):
            ca_dirs = [d for d in (
                "/apex/com.android.conscrypt/cacerts",
                "/system/etc/security/cacerts",
            ) if os.path.isdir(d)]
            if ca_dirs:
                os.environ["SSL_CERT_DIR"] = ":".join(ca_dirs)
    except Exception:
        pass
    try:


        if native_dir:
            _waa = os.path.join(str(native_dir), "libwaasolver.so")
            if os.path.isfile(_waa):
                os.environ["MANGA_WAASOLVER_BIN"] = _waa
    except Exception:
        pass
    try:
        import socket
        socket.setdefaulttimeout(20)
    except Exception:
        pass

    try:
        import faulthandler as _fhd
        try:
            _fhd.disable()
        except Exception:
            pass
        _FAULT_FH = open(os.path.join(files_dir, "fault_log.txt"),
                         "a", buffering=1)
        _fhd.enable(file=_FAULT_FH)
    except Exception:
        pass

    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    try:
        _upd0 = os.path.join(files_dir, "updates")
        os.makedirs(_upd0, exist_ok=True)
        if _upd0 not in sys.path:
            sys.path.insert(0, _upd0)
    except Exception:
        traceback.print_exc()
    try:
        _pip_runtime(files_dir)
    except Exception:
        traceback.print_exc()

    try:
        import manga_app
    except BaseException:
        traceback.print_exc()
        _log("import manga_app ناموفق بود.")
        return
    try:
        fonts_dir = os.path.join(files_dir, "fonts")
        os.makedirs(fonts_dir, exist_ok=True)
        old_fonts = os.path.join(files_dir, "updates", "fonts")
        if os.path.isdir(old_fonts):
            for f in os.listdir(old_fonts):
                dst = os.path.join(fonts_dir, f)
                if not os.path.isfile(dst):
                    try:
                        os.rename(os.path.join(old_fonts, f), dst)
                    except Exception:
                        pass
            shutil.rmtree(old_fonts, ignore_errors=True)
        manga_app.FONT_DIR = fonts_dir
    except Exception:
        traceback.print_exc()
    try:
        import threading
        threading.Thread(target=_bg_updates_fonts,
                         args=(files_dir, ), daemon=True).start()
    except Exception:
        traceback.print_exc()

def _bg_updates_fonts(files_dir):
    try:
        upd_dir = apply_updates(files_dir)
        if os.path.isdir(upd_dir) and upd_dir not in sys.path:
            sys.path.append(upd_dir)
    except Exception:
        traceback.print_exc()
    try:
        import manga_app
        n = manga_app.download_fonts(log=_log)
        if n:
            _log("%d فونت دانلود شد." % n)
        else:
            _log("فونت‌ها آماده‌اند.")
    except Exception:
        traceback.print_exc()
        _log("دانلود فونت ناموفق بود — دفعه بعد دوباره تلاش می‌شود.")

if __name__ == "__main__":
    main()
