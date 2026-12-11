import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PY_SRC = os.path.join(ROOT, "android", "app", "src", "main", "python")

for name in ("manga.py", "manga_app.py"):
    src = os.path.join(ROOT, name)
    dst = os.path.join(PY_SRC, name)
    shutil.copy2(src, dst)
    print("کپی شد:", name)

SRC_SEC = os.path.join(ROOT, "manga_sections")
DST_SEC = os.path.join(PY_SRC, "manga_sections")
shutil.rmtree(DST_SEC, ignore_errors=True)
os.makedirs(DST_SEC, exist_ok=True)
names = []
with open(os.path.join(SRC_SEC, "MANIFEST"), "r", encoding="utf-8") as f:
    for ln in f.read().split("\n"):
        n = ln.strip()
        if n and not n.startswith("#") and n.endswith(".py"):
            names.append(n)
for n in names:
    shutil.copy2(os.path.join(SRC_SEC, n), os.path.join(DST_SEC, n))
print("کپی شد: manga_sections (%d فایل)" % len(names))
print("آماده بیلد ✅")
