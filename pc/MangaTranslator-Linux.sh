#!/usr/bin/env bash
set -u

REPO="amirwolf5122/Manga-AutoTranslate"
SELF_DIR="$(cd "$(dirname "$0")" && pwd)"
if [ -f "$SELF_DIR/manga_app.py" ]; then
    APP="$SELF_DIR"
else
    APP="$HOME/.manga-translator"
fi
MODE="auto"
for a in "$@"; do
    case "$a" in
        --web|--desktop|--cli) MODE="${a#--}" ;;
    esac
done
PY=python3

echo "[i] Manga Translator — $APP"

if ! command -v python3 >/dev/null 2>&1; then
    echo "[X] python3 پیدا نشد. نصب: sudo apt install python3 python3-pip python3-tk"
    exit 1
fi

if [ ! -f "$APP/manga.py" ]; then
    echo "[*] نصبِ اولیه — دانلودِ فقطِ فایلهای لازم (موتور خودش بخشها را میگیرد)…"
    mkdir -p "$APP"
    python3 - "$APP" <<'PYEOF'
import os, sys, urllib.request
app = sys.argv[1]
mirrors = [
    "https://raw.githubusercontent.com/amirwolf5122/Manga-AutoTranslate/main/",
    "https://gh-proxy.com/raw.githubusercontent.com/amirwolf5122/Manga-AutoTranslate/main/",
    "https://cdn.jsdelivr.net/gh/amirwolf5122/Manga-AutoTranslate@main/",
]



files = {
    "manga.py": b"APP_VER",
    "manga_app.py": b"def run_web",
    "manga_sections/retouch_core.py": b"def retouch_api",
    "manga_sections/reader_review.py": b"def rows_for",
    "manga_sections/languages.py": b"def target_name",
    "manga_sections/locales.py": b"LANGUAGES =",
    "requirements.txt": b"numpy",
    "VERSION": b"versionCode",
}
for name, marker in files.items():
    dst = os.path.join(app, name)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if os.path.isfile(dst):
        continue
    for base in mirrors:
        try:
            req = urllib.request.Request(base + name,
                                          headers={"User-Agent": "Mozilla/5.0"})
            blob = urllib.request.urlopen(req, timeout=120).read()
            if len(blob) > 16 and marker in blob:
                with open(dst, "wb") as f:
                    f.write(blob)
                break
        except Exception:
            continue
    else:
        if not os.path.isfile(dst):
            sys.exit("[X] دانلودِ %s ناموفق بود — بعداً دوباره اجرا کن." % name)
print("[OK] فایلها نصب شد.")
PYEOF
    if [ ! -f "$APP/manga.py" ]; then
        echo "[X] نصب کامل نشد."
        exit 1
    fi
fi

if [ "$(uname)" != "Darwin" ]; then
    if ! python3 -c "import ctypes.util,sys; sys.exit(0 if ctypes.util.find_library('GL') else 1)" 2>/dev/null \
       && ! ldconfig -p 2>/dev/null | grep -q "libGL.so.1"; then
        echo "[i] libGL.so.1 نیست — نصب میکنم (لازمِ OpenCV)…"
        if command -v apt-get >/dev/null 2>&1; then
            (sudo apt-get install -y -qq libgl1 libglib2.0-0 || apt-get install -y -qq libgl1 libglib2.0-0) 2>/dev/null \
                || echo "[!] دستی نصب کن: sudo apt install libgl1 libglib2.0-0"
        fi
    fi
fi

cd "$APP"

if ! "$PY" -c "import gradio" >/dev/null 2>&1; then
    echo "[i] نصبِ بستههای لازم — بارِ اول کمی طول میکشد…"
    "$PY" -m pip install -q --prefer-binary gradio || echo "[!] gradio نصب نشد"
fi
if ! "$PY" -c "import cv2" >/dev/null 2>&1; then

    "$PY" -m pip install -q --only-binary=:all: opencv-python-headless pillow numpy || true
fi
if ! "$PY" -c "import cv2" >/dev/null 2>&1; then
    echo "[X] cv2 بالا نیامد (کتابخانهٔ سیستم؟) — sudo apt install libgl1 libglib2.0-0"
    exit 1
fi

has_display() {
    [ "$(uname)" = "Darwin" ] && return 0
    [ -n "${DISPLAY:-}" ] || [ -n "${WAYLAND_DISPLAY:-}" ] \
        || [ "${XDG_SESSION_TYPE:-}" = "x11" ] || [ "${XDG_SESSION_TYPE:-}" = "wayland" ]
}

if [ "$MODE" = "auto" ] && has_display && "$PY" -c "import tkinter" >/dev/null 2>&1; then
    MODE="desktop"
elif [ "$MODE" = "auto" ]; then
    MODE="web"
fi

case "$MODE" in
    desktop)
        echo "[i] حالتِ دسکتاپ (پنجرهٔ اپ)…"
        exec "$PY" manga_app.py --desktop
        ;;
    cli)
        exec "$PY" manga_app.py --cli
        ;;
    web)
        echo "[i] رابطِ وب: http://127.0.0.1:7860 — Ctrl+C برای توقف."
        while true; do
            "$PY" -u manga_app.py --web
            echo "[!] سرور بسته شد — ۳ ثانیه دیگر بالا میآید…"
            sleep 3
        done
        ;;
esac
