import os
import re
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PY_SRC = os.path.join(ROOT, "android", "app", "src", "main", "python")
ASSETS_DIR = os.path.join(ROOT, "android", "app", "src", "main", "assets")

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
names.extend(["reader_review.py", "languages.py", "locales.py"])
for n in names:
    shutil.copy2(os.path.join(SRC_SEC, n), os.path.join(DST_SEC, n))
shutil.copy2(os.path.join(SRC_SEC, "retouch_core.py"), os.path.join(DST_SEC, "retouch_core.py"))
print("کپی شد: manga_sections (%d فایل + retouch_core)" % len(names))


with open(os.path.join(ROOT, "manga_app.py"), "r", encoding="utf-8") as f:
    app_src = f.read()
m = re.search(r'_MT_SOURCE_JS\s*=\s*r"""(.*?)"""', app_src, re.S)
if not m:
    raise RuntimeError("_MT_SOURCE_JS not found in manga_app.py")
source_js = m.group(1)

os.makedirs(ASSETS_DIR, exist_ok=True)
sources_html = """<!DOCTYPE html>
<html lang="fa" dir="rtl">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1">
  <style>
    html,body{margin:0;padding:0;background:#0a0c16;color:#ebf1fa;font-family:sans-serif;height:100%}
  </style>
</head>
<body>
  <div id="mt_source_mount"></div>
  <script>
    window.__mtNativeBridge = true;
    window.__mtPending = {};
    window.__mtSeq = 0;
    window.__mtNativeCall = function(payloadJson) {
      return new Promise(function(resolve, reject) {
        var id = String(++window.__mtSeq);
        window.__mtPending[id] = {resolve: resolve, reject: reject};
        try {
          window.MtAndroid.callLibrary(payloadJson, id);
        } catch (e) {
          delete window.__mtPending[id];
          reject(e);
        }
      });
    };
    window.__mtNativeResolve = function(id, rawJson) {
      var slot = window.__mtPending[id];
      if (!slot) return;
      delete window.__mtPending[id];
      slot.resolve(rawJson);
    };
    window.__mtFillLinks = function(text) {
      window.__mtPickedLinks = String(text || '');
      return true;
    };
  </script>
  <script>
""" + source_js + """
  </script>
</body>
</html>
"""
with open(os.path.join(ASSETS_DIR, "sources.html"), "w", encoding="utf-8") as f:
    f.write(sources_html)
print("ساخته شد: assets/sources.html (%d بایت)" % len(sources_html))
print("آماده بیلد ✅")
