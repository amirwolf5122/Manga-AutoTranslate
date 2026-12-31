
"""Reader corrections. One worker per viewer, one provider call per ready batch."""
from collections import deque
import base64
from pathlib import Path
from manga_sections import reader_review as review
import secrets
import json
import os
import re
import threading
import time

APP_VER = "1.14.639"
BATCH_WINDOW = 0.32
SESSION_TTL = 3600

_LOCK = threading.RLock()
_BY_TOKEN = {}
_GC_AT = 0.0

_PERSIAN_RE = re.compile(r'[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]')
_TOKEN_RE = re.compile(r'^[A-Za-z0-9_-]{6,32}$')


def _looks_farsi(t: str) -> bool:
    t = str(t or "").strip()
    if not t:
        return False
    n = max(1, len(t))
    f = len(_PERSIAN_RE.findall(t))
    return f >= max(3, int(n * 0.5))


def _cv2():
    import cv2
    return cv2


def _np():
    import numpy as np
    return np


def _manga():
    import manga
    return manga


def _gc_sessions():
    global _GC_AT
    now = time.time()
    if now - _GC_AT < 60:
        return
    _GC_AT = now
    dead = []
    with _LOCK:
        for tok, s in _BY_TOKEN.items():
            if s.closed or (s.phase == "idle" and now - s.last_busy > SESSION_TTL):
                dead.append(tok)
        for tok in dead:
            s = _BY_TOKEN.pop(tok)
            try:
                s.close()
            except Exception:
                pass


def _token_of(params: dict) -> str:
    tok = str((params or {}).get("token") or "")
    if not _TOKEN_RE.match(tok):
        return ""
    return tok


def _get(token: str):
    _gc_sessions()
    with _LOCK:
        return _BY_TOKEN.get(token)


def _fsj(v, d=0.0):
    try:
        return float(v)
    except Exception:
        return d


def _fint(v, d=0):
    try:
        return int(v)
    except Exception:
        return d





def _rect_from_fractions_web(page_img, live_img, k, fx, fy, fw, fh, sliced=True):
    lh, lw = live_img.shape[:2]
    k = max(0, int(k or 0))
    base = k * 2000 if sliced else 0
    slice_h = min(2000, lh - base) if sliced else lh
    if slice_h <= 0:
        raise ValueError("برش تصویر معتبر نیست")
    x1 = _fsj(fx) * lw
    x2 = (_fsj(fx) + _fsj(fw)) * lw
    y1 = base + _fsj(fy) * slice_h
    y2 = base + (_fsj(fy) + _fsj(fh)) * slice_h
    scale = float(page_img.shape[1]) / float(lw)
    rx1 = int(max(0, round(x1 * scale)))
    rx2 = int(round(x2 * scale))
    sy = page_img.shape[0] / float(lh)
    ry1 = int(max(0, round(y1 * sy)))
    ry2 = int(round(y2 * sy))
    ph, pw = page_img.shape[:2]
    rx1 = max(0, min(pw - 1, rx1))
    rx2 = max(rx1 + 1, min(pw, rx2))
    ry1 = max(0, min(ph - 1, ry1))
    ry2 = max(ry1 + 1, min(ph, ry2))
    return (rx1, ry1, rx2, ry2), scale


class _Session:
    def __init__(self, token, ctx, cfg):
        self.token = token
        self.ctx = dict(ctx or {})
        self.cfg = dict(cfg or {})
        self.created = time.time()
        self.last_busy = time.time()
        self.closed = False
        self.ev_seq = 0
        self.phase = "idle"
        self.last_error = ""
        self.regions = {}
        self.queue = []
        self.qcond = threading.Condition(threading.Lock())
        self.models = list(self.cfg.get("models") or [])
        self.hist = []
        self.undo = []
        self.redo = []
        self.eng_key = None
        self.eng = None
        self._eng_lock = threading.Lock()
        self.events = deque(maxlen=512)
        self.event_lock = threading.Lock()
        self.next_id = 0
        self.initial_cfg = dict(self.cfg)
        self.providers = {self.cfg.get("provider", "gemini"): dict(self.cfg)}
        threading.Thread(target=self._worker, daemon=True,
                         name="mt-retouch-" + token[:8]).start()


    def _live_dir(self):
        c = self.ctx
        if c.get("live_dir"):
            return str(c["live_dir"])
        j = c.get("job") or {}
        ld = j.get("live") or ""
        if ld and os.path.isdir(ld):
            return str(ld)
        return ""

    def _output(self):
        return self.ctx.get("out_v") or (self.ctx.get("job") or {}).get("out_file_path") or ""

    def _cache(self):
        return _manga().MangaTranslator._cache_dir_for(self._output()) if self._output() else ""

    def _record(self, page_i):
        d = self._live_dir()
        return review.read(review.page_record(d, page_i+1)) if d else {}

    def _indexed_page(self, page_i):
        return review.result_path(self._cache(), self._record(page_i).get("file"))

    def _chapter(self):
        d = self._live_dir()
        return review.read(Path(d)/".originals"/"chapter.json") if d else {}

    def _review(self):
        d = self._live_dir()
        rows = []
        if d:
            for path in sorted((Path(d)/".originals").glob("*.json")):
                if path.stem.isdigit():
                    slot = int(path.stem)
                    rows.extend(dict(r, slot=slot) for r in review.read(path).get("rows", []))
        return dict(ok=True, rows=rows, undo=bool(self.undo), redo=bool(self.redo),
                    export=bool(self._chapter().get("files")) and
                    Path(self._output()).suffix.lower() in (".pdf", ".zip", ".html"))

    def _context(self, inst, items):
        chapter = self._chapter()
        glossary = dict(chapter.get("glossary") or {})
        for line in str(self.cfg.get("glossary") or "").splitlines():
            key, _, val = line.partition("=")
            if key.strip() and val.strip():
                glossary[key.strip()] = val.strip()
        inst._name_glossary = glossary
        inst._chapter_brief = str(chapter.get("brief") or "")[:1400]
        self.context = (inst._glossary_prompt_block()[:4000] + inst._brief_prompt_block()
                        if hasattr(inst, "_glossary_prompt_block") else "")
        # Include nearby speech, not the old translation of the selected line.
        refs = []
        sources = {r.source_text for _, r in items}
        for page in getattr(self, "selection_pages", []):
            for i in (page, page-1, page+1):
                if i < 0:
                    continue
                for row in self._record(i).get("rows", []):
                    if row["src"] not in sources and row["fa"] and not row["flags"]:
                        refs.append((row["src"], row["fa"]))
                if len(refs) >= 6:
                    break
            if len(refs) >= 6:
                break
        return refs[:6]

    def _live_page(self, page_i):
        d = self._live_dir()
        if not d:
            return ""
        p = os.path.join(d, "live_%04d.jpg" % (page_i + 1))
        return p if os.path.isfile(p) else ""

    def _out_page_web(self, page_i):
        c = self.ctx
        out_v = c.get("out_v") or ""
        if not out_v:
            return ""
        try:
            m = _manga()
            cache = m.MangaTranslator._cache_dir_for(out_v)
        except Exception:
            return ""
        if not os.path.isdir(cache):
            return ""
        exact = self._indexed_page(page_i)
        if exact:
            return str(exact)
        best = ""
        best_mt = -1.0
        prefix = "%04d_" % (page_i + 1)
        try:
            for name in sorted(os.listdir(cache)):
                if not name.startswith("out") or not os.path.isdir(
                        os.path.join(cache, name)):
                    continue
                dd = os.path.join(cache, name)
                for f in sorted(os.listdir(dd)):
                    if not f.startswith(prefix):
                        continue
                    fp = os.path.join(dd, f)
                    if not os.path.isfile(fp):
                        continue
                    try:
                        mt = os.path.getmtime(fp)
                    except OSError:
                        continue
                    if mt >= best_mt:
                        best_mt = mt
                        best = fp
        except Exception:
            return ""
        return best

    def _out_page_android(self, page_path):
        j = self.ctx.get("job") or {}
        imgs = list(j.get("images") or [])
        path = os.path.abspath(page_path)
        # During streaming the reader opens live pages before job.images exists.
        match = re.fullmatch(r"live_(\d+)\.jpg", os.path.basename(path))
        if match:
            slot = int(match[1])
            live = self._live_page(slot-1)
            if live and os.path.abspath(live) == path:
                return live, slot
        for i, p in enumerate(imgs, 1):
            if p and os.path.abspath(str(p)) == path:
                # The output list can omit failed pages. Keep the actual slot.
                match = re.match(r"^(\d{4,})_", os.path.basename(path))
                return str(p), int(match[1]) if match else i
        return "", 0

    def _original(self, page_i):
        live = self._live_dir()
        if live and page_i >= 0:
            src = os.path.join(live, ".originals", "%04d.src" % (page_i+1))
            if os.path.isfile(src):
                image = self._imread(src)
                if image is not None:
                    return image
        raise ValueError("اصل این صفحه موجود نیست. فصل را دوباره پردازش کنید.")

    def original_preview(self, params):
        """Return just the visible source slice. No client-supplied file reads."""
        if self.ctx.get("platform") == "android":
            path, slot = self._out_page_android(str(params.get("page") or ""))
            page_i = slot-1
        else:
            page_i = _fint(params.get("page"), -1)
            path = self._live_page(page_i) if page_i >= 0 else ""
        if not path:
            raise ValueError("صفحه پیدا نشد")
        # A preview needs just the display dimensions, not a second bitmap.
        try:
            from PIL import Image
            with Image.open(path) as display:
                height = display.height
        except (OSError, ImportError):
            page = self._imread(path)
            if page is None:
                raise ValueError("صفحه پیدا نشد")
            height = page.shape[0]
        if self.ctx.get("platform") == "android":
            start = _fint(params.get("y0"))
            end = _fint(params.get("y1")) or height
        elif params.get("sliced", True):
            start = _fint(params.get("k")) * 2000
            end = min(start + 2000, height)
        else:
            start, end = 0, height
        if not 0 <= start < end <= height:
            raise ValueError("برش تصویر معتبر نیست")
        src = self._original(page_i)
        h, w = src.shape[:2]
        crop = src[round(start*h/height):round(end*h/height)]
        cv2 = _cv2()
        scale = min(1., 1000/w, 4096/max(1, len(crop)))
        if scale < 1:
            crop = cv2.resize(crop, (max(1, round(w*scale)), max(1, round(len(crop)*scale))),
                              interpolation=cv2.INTER_AREA)
        ok, data = cv2.imencode(".jpg", crop, [cv2.IMWRITE_JPEG_QUALITY, 90])
        if not ok:
            raise ValueError("نمایش تصویر اصلی ممکن نشد")
        return {"ok": True, "jpeg": base64.b64encode(data).decode("ascii")}

    def _emit(self, obj):
        with self.event_lock:
            self.ev_seq += 1
            self.events.append(dict(obj, seq=self.ev_seq))

    def events_tail(self, off):
        self.last_busy = time.time()
        with self.event_lock:
            after = _fint(off, 0)
            rows = [x for x in self.events if x["seq"] > after]
            return {"ok": True, "off": self.ev_seq, "phase": self.phase,
                    "data": "\n".join(json.dumps(x, ensure_ascii=False) for x in rows)}


    def _engine(self):
        if self.closed:
            return None
        if self.eng is not None:
            return self.eng
        with self._eng_lock:
            if self.closed:
                return None
            if self.eng is not None:
                return self.eng
            return self._build_engine_locked()

    def _build_engine_locked(self):
        m = _manga()
        cfg = self.cfg
        prov = str(cfg.get("provider") or "gemini").strip() or "gemini"
        model = str(cfg.get("model") or "").strip()
        if model.lower() == "auto":
            model = ""
        keys = str(cfg.get("api_key") or "").strip()
        base = str(cfg.get("api_base") or "").strip() or None
        langs = [str(x) for x in (cfg.get("ocr_langs") or []) if str(x).strip()] \
            or ["en"]
        font = str(cfg.get("font") or "").strip() or None
        temp = cfg.get("temperature")
        top_p = cfg.get("top_p")
        key = (prov, base or "", keys, model, str(temp), str(top_p))
        if key != self.eng_key and getattr(self, "_eng_building", None) is None:
            self._eng_building = key
        try:
            kw = dict(
                api_key=keys or "",
                provider=prov,
                model_name=model or None,
                api_base=base,
                font_path=font,
                ocr_langs=langs,
                gpu=None, device_pref=cfg.get("device") or "auto",
                clean_method=cfg.get("clean_method") or "lama-manga",
                reading_order=cfg.get("reading_order") or None,
                retouch_mode=True, target_lang=cfg.get("target_lang", "fa"),
            )
            if cfg.get("prompt_mode") is not None:
                kw["prompt_mode"] = str(cfg.get("prompt_mode") or "professional")
            if cfg.get("instruction_text") is not None:
                kw["instruction_text"] = str(cfg.get("instruction_text") or "")
            if cfg.get("deep_thinking") is not None:
                kw["deep_thinking"] = bool(cfg.get("deep_thinking"))
            if cfg.get("safety_settings") is not None:
                kw["safety_settings"] = bool(cfg.get("safety_settings"))
            if cfg.get("max_tokens_mode") is not None:
                kw["max_tokens_mode"] = str(cfg.get("max_tokens_mode") or "auto")
            if cfg.get("max_tokens_custom") is not None:
                try:
                    kw["max_tokens_custom"] = int(cfg.get("max_tokens_custom") or 4096)
                except Exception:
                    pass
            if cfg.get("api_timeout") is not None:
                try:
                    kw["api_timeout"] = float(cfg.get("api_timeout") or 30.0)
                except Exception:
                    pass
            try:
                if temp is not None:
                    kw["translation_temperature"] = float(temp)
                if top_p is not None:
                    kw["translation_top_p"] = float(top_p)
            except Exception:
                pass
            tones = cfg.get("active_tones")
            kw.update(style_fonts=tones is None or bool(tones), active_tones=tones)
            inst = m.MangaTranslator(**kw)
            inst.font_by_style.update(cfg.get("font_by_style") or {})
        except Exception as e:
            self._eng_building = None
            raise RuntimeError("آماده‌سازی موتور ناموفق: %s" % str(e)[:160])
        self._eng_building = None
        self.eng = inst
        self.eng_key = key
        return inst

    def _switch_model(self, change):


        if change.get("model") == "__initial__":
            cfg = dict(self.initial_cfg)
        else:
            provider = change.get("provider") or self.cfg.get("provider", "gemini")
            cfg = dict(self.providers.get(provider, self.initial_cfg))
            if provider not in self.providers:
                cfg.update(provider=provider, api_base="", api_key="")
            cfg.update({k: change[k] for k in ("model", "api_key", "api_base",
                        "temperature", "top_p") if change.get(k) is not None})
        self.cfg = cfg
        self.providers[cfg.get("provider", "gemini")] = dict(cfg)
        self.eng = None
        self.eng_key = None
        self._emit({"kind": "model", "model": cfg.get("model", "")})

    def add(self, item):
        with self.qcond:
            if self.closed:
                raise RuntimeError("نمایشگر بسته شده است")
            self.next_id += 1
            item["rid"] = self.next_id
            self.last_busy = time.time()
            self.queue.append(item)
            self.qcond.notify_all()
            return item["rid"]

    def add_batch(self, items, flush: bool = False):
        rids = []
        with self.qcond:
            if self.closed:
                raise RuntimeError("نمایشگر بسته شده است")
            for item in (items or []):
                self.next_id += 1
                item["rid"] = self.next_id
                if flush:
                    item["flush"] = True
                self.queue.append(item)
                rids.append(item["rid"])
            self.last_busy = time.time()
            self.qcond.notify_all()
        return rids

    def close(self):
        if self.closed:
            return
        self.closed = True
        with self.qcond:
            self.qcond.notify_all()
        try:
            self._emit({"kind": "closed"})
        except Exception:
            pass

    def _worker(self):
        # Search, comparison, undo and export need no OCR models or provider.
        # Initialize the engine on the first selection, especially on mobile.
        while not self.closed:
            batch = []
            with self.qcond:
                while not self.queue and not self.closed:
                    self.qcond.wait(timeout=30)
                    if time.time() - self.last_busy > SESSION_TTL and not self.queue:
                        self.closed = True
                if self.closed:
                    return
                if "switch" in self.queue[0]:
                    self._switch_model(self.queue.pop(0)["switch"])
                    continue
                if not any(i.get("flush") for i in self.queue):
                    deadline = time.monotonic() + BATCH_WINDOW
                    while not self.closed and len(self.queue) < 24 and not any(
                            "switch" in i or i.get("flush") for i in self.queue):
                        remaining = deadline - time.monotonic()
                        if remaining <= 0:
                            break
                        self.qcond.wait(remaining)
                if self.closed:
                    return
                while self.queue and len(batch) < 24 and "switch" not in self.queue[0]:
                    if "tool" in self.queue[0]:
                        if not batch:
                            batch.append(self.queue.pop(0))
                        break
                    batch.append(self.queue.pop(0))
            if not batch:
                continue
            self.last_busy = time.time()
            try:
                if "tool" in batch[0]:
                    self._tool(batch[0])
                else:
                    self._process(batch)
            except Exception as e:
                self.last_error = str(e)[:200]
                self.phase = "error"
                for it in batch:
                    try:
                        self._emit({"kind": "region", "rid": it["rid"],
                                    "phase": "error",
                                    "msg": self.last_error})
                    except Exception:
                        pass
                try:
                    self._emit({"kind": "error", "msg": self.last_error})
                except Exception:
                    pass
            self.phase = "idle"
            self.last_busy = time.time()


    def _imread(self, path):
        m = _manga()
        try:
            return m.MangaTranslator._imread_any(path)
        except Exception:
            return None

    def _process(self, batch):

        self.phase = "engine"
        for it in batch:
            self._emit({"kind": "region", "rid": it["rid"],
                        "phase": "queued"})
        if (all(i.get("manual") for i in batch) and not getattr(self, "eng", None)
                and getattr(self, "cfg", None) and not self.cfg.get("api_key")):
            # Offline corrections use the local OCR/renderer even with no API key.
            orig = self.cfg
            try:
                self.cfg = dict(orig, provider="ollama", model="", api_base="")
                inst = self._engine()
            finally:
                self.cfg = orig
                self.eng = None
        else:
            inst = self._engine()

        # One gesture = one source crop and one translation, even on one page.
        page_states = []
        for it in batch:
            try:
                state = self._selection_state(inst, it)
                if it.get("manual"):
                    state["entries"][0]["regions"][0].translated_text = it["manual"]
                page_states.append(state)
            except Exception as exc:
                self._emit({"kind": "region", "rid": it["rid"], "phase": "error",
                            "msg": str(exc)[:160]})

        all_items = []
        for st in page_states:
            for ent in st["entries"]:
                if ent["regions"]:
                    for r in ent["regions"]:
                        if not r.translated_text:
                            all_items.append((ent["rid"], r))
        if all_items and not self.closed:
            self.selection_pages = list(dict.fromkeys(it["page_i"] for it in batch))
            self._translate_turn(inst, all_items)


        for st in page_states:
            if self.closed:
                return
            try:
                self._page_render_write(inst, st)
            except Exception as e:
                for ent in st["entries"]:
                    self._emit({"kind": "region", "rid": ent["rid"],
                                "phase": "error", "msg": str(e)[:160]})
                self._emit({"kind": "error", "msg": str(e)[:200]})

    def _selection_state(self, inst, item):
        """Read only the selected pixels, in display order, as one OCR crop."""
        rid = item["rid"]
        self._emit({"kind": "region", "rid": rid, "phase": "ocr"})
        crops, offsets = [], []
        width = height = 0
        for part in item.get("parts") or [item]:
            img = self._imread(part["page_path"])
            if img is None:
                raise ValueError("تصویر صفحه در دسترس نیست")
            rect = part.get("rect")
            if rect is None:
                live = self._imread(part["live_path"])
                if live is None:
                    raise ValueError("تصویر زنده در دسترس نیست")
                rect, _ = _rect_from_fractions_web(
                    img, live, part["k"], part["fx"], part["fy"],
                    part["fw"], part["fh"], part["sliced"])
            x, y, r, b = rect
            # Map from output coordinates, but recognize at source resolution.
            src = self._original(part["page_i"])
            sy = src.shape[0] / img.shape[0]
            sx = src.shape[1] / img.shape[1]
            crop = src[round(y*sy):round(b*sy), round(x*sx):round(r*sx)]
            if not crop.size:
                raise ValueError("کادر انتخاب‌شده خالی است")
            width = width or crop.shape[1]
            h = max(1, round(crop.shape[0]*width/crop.shape[1]))
            if (height+h)*width > 16000000:
                raise ValueError("ناحیهٔ کوچک‌تری انتخاب کنید")
            if crop.shape[1] != width:
                crop = _cv2().resize(crop, (width, h))
            crops.append(crop.copy())
            offsets.append((part, rect, height, height+h))
            height += h
        canvas = crops[0] if len(crops) == 1 else _np().concatenate(crops, axis=0)
        rect = (0, 0, width, height)
        regs = self._ocr_region(inst, canvas, rect)
        if not regs:
            raise ValueError("متنی در این ناحیه پیدا نشد")
        self._emit({"kind": "region", "rid": rid, "phase": "translating",
                    "src": "\n".join(r.source_text for r in regs)})
        return {"img": canvas, "offsets": offsets,
                "entries": [{"rid": rid, "rect": rect, "regions": regs}]}

    def _ocr_region(self, inst, img, rect):
        # The crop is already bounded by the gesture. Use the recognizer's
        # complete reading order, even when per-line metadata is incomplete.
        if min(img.shape[:2]) < 5:
            return []
        text, polys = inst._ocr_crop(img, rect, page_cache={})[:2]
        text = str(text or "").strip()
        if not text or _looks_farsi(text) or polys is None:
            return []
        np = _np()
        pp = [np.asarray(p, dtype=np.int32).reshape(-1, 2)
              for p in polys if np.size(p) >= 6]
        if not pp:
            return []
        points = np.concatenate(pp)
        x, y = map(int, points.min(axis=0))
        right, bottom = map(int, points.max(axis=0))
        return [_manga().TextRegion(
            id=1000, boxes=[pp[0]], source_text=text,
            rect=(x, y, max(8, right-x), max(8, bottom-y)),
            angle=0.0, kind="dialogue", bubble_style="normal",
            det_class="text_bubble", ocr_polys=pp,
        )]

    def _translate_turn(self, inst, all_items):
        m = _manga()
        self.phase = "translating"
        payload = [[i + 1, r.source_text] for i, (rid, r) in enumerate(all_items)]
        for idx, (_, region) in enumerate(all_items, 1):
            region.id = idx
        pages = [{"filename": "p1", "dialogues": payload}]
        try:
            _pm = m.resolve_prompt_mode(
                getattr(inst, "prompt_mode", "professional"),
                getattr(inst, "provider", "gemini"),
                getattr(inst, "model_name", ""),
            )
            rules = (getattr(inst, "custom_instruction", "") or "").strip() \
                or m.PROMPT_PRESETS.get(_pm, "")
        except Exception:
            rules = ""
        try:
            _jp = bool(inst._ocr_lang_flags()[2])
        except Exception:
            _jp = False
        _uncens = not bool(getattr(inst, "safety_settings", False))
        _sref = [(src, fa) for src, fa in self.hist[-3:] if src and fa]
        _sref.extend(self._context(inst, all_items))
        try:
            prompt = m.mt_user_prompt(
                rules or "", pages, japanese=_jp, style_ref=_sref or None,
                context=self.context, target_lang=getattr(inst, "target_lang", "fa"))
        except Exception:
            prompt = json.dumps([["p1", payload]])
        sys_i = ""
        try:
            sys_i = m.mt_system_instruction(japanese=_jp, uncensored=_uncens, target_lang=getattr(inst, "target_lang", "fa"))
        except Exception:
            sys_i = ""

        state = self
        partials = {}

        def on_item(pages2):
            try:
                for pg in (pages2 or []):
                    trs = (pg or {}).get("translations") or []
                    for tr in trs:
                        try:
                            i = int(tr.get("id") or tr.get("i") or 0) - 1
                        except Exception:
                            continue
                        if 0 <= i < len(all_items):
                            rid, r = all_items[i]
                            fa = str(tr.get("fa") or tr.get("fa_text") or "").strip()
                            if fa and fa != partials.get(i):
                                partials[i] = fa
                                state._emit({"kind": "region", "rid": rid,
                                             "phase": "translating",
                                             "partial": fa})
            except Exception:
                pass

        _chars = sum(len(r.source_text or "") for _, r in all_items)
        _tout = min(180.0, max(
            float(getattr(inst, "api_timeout", 30.0) or 30.0),
            35.0 + 1.5 * len(all_items) + _chars / 40.0,
        ))
        txt = ""
        try:
            txt = inst._translate_via_provider(
                prompt, sys_i, timeout=_tout, on_item=on_item) or ""
        except Exception as e:
            for rid, r in all_items:
                state._emit({"kind": "region", "rid": rid, "phase": "error",
                             "msg": ("ترجمه ناموفق: " + str(e)[:120])})
            return
        try:
            if txt:
                inst._parse_translation_response(
                    txt, [r for _, r in all_items], None)
        except Exception:
            pass
        for rid, r in all_items:
            fa = (r.translated_text or "").strip()
            if fa:
                self.hist.append((r.source_text or "", fa))
                self.hist = self.hist[-6:]
                self._emit({"kind": "region", "rid": rid,
                            "phase": "translating", "partial": fa})
            else:
                self._emit({"kind": "region", "rid": rid, "phase": "error",
                            "msg": "ترجمهٔ این ناحیه ناموفق ماند"})

    def _page_render_write(self, inst, st):
        img = st["img"]
        entries = [ent for ent in st["entries"] if ent["regions"] and
                   all(str(r.translated_text or "").strip() for r in ent["regions"])]
        if not entries or self.closed:
            return


        self.phase = "clean"
        regs = [r for ent in entries for r in ent["regions"]]
        for ent in entries:
            self._emit({"kind": "region", "rid": ent["rid"], "phase": "clean"})
        inst._classify_balloon_tones(img, regs)
        cleaned = inst.clean_image(img, regs)
        self.phase = "render"
        result = inst.render_translations(cleaned, regs, img)
        if self.closed:
            return
        # Reload after earlier selections so each patch preserves the rest.
        pages = {}
        for part, rect, start, end in st["offsets"]:
            path = part["page_path"]
            if path not in pages:
                pages[path] = (part, self._imread(path))
            page = pages[path][1]
            x, y, r, b = rect
            patch = result[start:end]
            if patch.shape[:2] != (b-y, r-x):
                patch = _cv2().resize(patch, (r-x, b-y))
            page[y:b, x:r] = patch
        changes = []
        for path, (part, page) in pages.items():
            previous = self._record(part["page_i"])
            data = dict(previous)
            rows = list(data.get("rows", []))
            height, width = page.shape[:2]
            rects = [rect for p, rect, _, _ in st["offsets"] if p["page_path"] == path]
            x = min(v[0] for v in rects)/width
            y = min(v[1] for v in rects)/height
            right = max(v[2] for v in rects)/width
            bottom = max(v[3] for v in rects)/height
            def inside(row):
                a, b, w, h = row["box"]
                return x <= a+w/2 <= right and y <= b+h/2 <= bottom
            rows = [r for r in rows if not inside(r)]
            if part is st["offsets"][0][0]:
                r = regs[0]
                flags = review.issues(r.source_text, r.translated_text,
                                      getattr(r, "_review_size", 0), width, target=getattr(r, "_target_lang", "fa"))
                rows.append(dict(box=[x,y,right-x,bottom-y], src=r.source_text,
                                 fa=r.translated_text, flags=flags))
            data["rows"] = sorted(rows, key=lambda row: row["box"][1])
            changes.append((part, Path(path).read_bytes(), previous, data))
        try:
            for part, _, _, data in changes:
                path = part["page_path"]
                self._store_page(inst, part, pages[path][1])
                self._save_record(part, data)
        except Exception:
            for part, raw, previous, _ in changes:
                self._restore(part, raw, previous)
            raise
        step = [(part, before, previous, Path(part["page_path"]).read_bytes(), data)
                for part, before, previous, data in changes]
        self._remember(step)
        for ent in entries:
            rid = ent["rid"]
            self._emit({"kind": "region", "rid": rid, "phase": "rendered"})

    def _save_record(self, part, data):
        live = self._live_dir()
        if live:
            data = dict(data, stamp=os.stat(part["page_path"]).st_mtime_ns)
            if data.get("file") and self._indexed_page(part["page_i"]) == Path(part["page_path"]).resolve():
                review.save(review.cache_record(part["page_path"]), data)
            review.save(review.page_record(live, part["page_i"]+1), data)

    def _remember(self, step):
        # Keep the exact encoded bytes: repeated undo/redo never recompresses a page.
        if not hasattr(self, "undo"):
            self.undo, self.redo = [], []
        self.redo.clear()
        self.undo.append(step)
        while len(self.undo) > 10 or sum(len(c[1])+len(c[3]) for s in self.undo for c in s) > 24*1024**2:
            self.undo.pop(0)
        self._emit({"kind":"history", "undo":bool(self.undo), "redo":False})

    def _restore(self, part, raw, data):
        review.write_atomic(part["page_path"], raw)
        self._save_record(part, data)
        self._publish_page(part, self._imread(part["page_path"]))

    def _tool(self, item):
        action = item["tool"]
        self.phase = action
        if action == "export":
            writer = object.__new__(_manga().MangaTranslator)
            review.export(self._live_dir(), self._output(), self._cache(), writer)
            msg = "فایل خروجی به‌روز شد. دوباره دانلودش کنید."
        else:
            backward = action == "undo"
            src, dst = (self.undo, self.redo) if backward else (self.redo, self.undo)
            if not src:
                raise ValueError("تغییری برای بازگرداندن نیست")
            step = src[-1]
            old, new = (3,1) if backward else (1,3)
            for change in step:
                if Path(change[0]["page_path"]).read_bytes() != change[old]:
                    raise ValueError("صفحه تغییر کرده. برای حفظ تغییرات، بازگردانی متوقف شد.")
            applied = []
            try:
                for change in step:
                    applied.append(change)
                    self._restore(change[0], change[new], change[new+1])
            except Exception:
                for change in applied:
                    self._restore(change[0], change[old], change[old+1])
                raise
            dst.append(src.pop())
            self._emit({"kind":"history", "undo":bool(self.undo), "redo":bool(self.redo)})
            msg = "تغییر برگشت" if backward else "تغییر دوباره اعمال شد"
        self._emit({"kind":"region", "rid":item["rid"], "phase":"rendered", "msg":msg})

    def _store_page(self, inst, st, rendered):
        page_path = st["page_path"]
        base, ext = os.path.splitext(page_path)
        tmp = base + ".rt-" + self.token[:8] + ext
        try:
            inst._write_image(rendered, tmp, final=False)
            if self.closed:
                return
            os.replace(tmp, page_path)
        finally:
            if os.path.isfile(tmp):
                os.unlink(tmp)


        self._publish_page(st, rendered)

    def _publish_page(self, st, rendered):
        page_path = st["page_path"]
        slot = st["page_i"] + 1
        live_path = st.get("live_path") or ""
        live_dir = self._live_dir()
        updated_live = None
        if slot > 0 and live_dir and (self.ctx.get("platform") == "web" or
                                      os.path.abspath(page_path) != os.path.abspath(live_path)):
            try:
                _live_write(live_dir, slot, rendered)
                if live_path:
                    updated_live = self._imread(live_path)
            except Exception:
                pass



        slices = [sl for sl in (st.get("slices") or [])
                  if os.path.abspath(sl["p"]) != os.path.abspath(page_path)]
        if slices:
            src_img = updated_live if updated_live is not None else rendered
            if not st.get("display_path"):
                src_img = rendered
            _rewrite_slices(slices, src_img)

        if slot > 0 or self.ctx.get("platform") == "android":
            self._emit({"kind": "page", "slot": slot,
                        "page": st["page_i"],
                        "page_path": st.get("display_path") or str(page_path)})





def _live_write(d, slot, bgr):
    import cv2
    from PIL import Image
    h, w = bgr.shape[:2]
    tw = 900
    if w > tw:
        bgr = cv2.resize(bgr, (tw, max(1, round(h * tw / w))),
                         interpolation=cv2.INTER_AREA)
    out = os.path.join(d, "live_%04d.jpg" % int(slot))
    try:
        Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)).save(
            out, format="JPEG", quality=80, optimize=True, progressive=True)
    except Exception:
        cv2.imwrite(out, bgr, [cv2.IMWRITE_JPEG_QUALITY, 80])

    if bgr.shape[0] > 2000:
        _rewrite_slices([{"p": os.path.join(d, "w_%04d_%d.jpg" % (slot, 1 + y//2000)),
                          "y0": y, "y1": min(y+2000, bgr.shape[0])}
                         for y in range(0, bgr.shape[0], 2000)], bgr)
    try:
        cnt = os.path.join(d, ".count")
        n = 0
        try:
            with open(cnt, encoding="utf-8") as f:
                n = int(f.read().strip() or "0")
        except Exception:
            n = 0
        with open(cnt, "w", encoding="utf-8") as f:
            f.write(str(max(n, int(slot))))
    except Exception:
        pass
    try:
        with open(os.path.join(d, "mtimes.txt"), "a", encoding="utf-8") as f:
            f.write("%d %d\n" % (int(slot), int(time.time() * 1000)))
    except Exception:
        pass


def _rewrite_slices(slices, page_bgr):
    import cv2
    if page_bgr is None or not hasattr(page_bgr, "shape"):
        return
    ph, pw = page_bgr.shape[:2]
    for s in (slices or []):
        try:
            p = str(s.get("p") or "")
            if not p:
                continue
            y0 = _fint(s.get("y0"), 0)
            y1 = _fint(s.get("y1"), 0)
            if y1 <= y0:
                y1 = min(ph, y0 + 1)
            y0 = max(0, min(ph, y0))
            y1 = max(y0 + 1, min(ph, y1))
            crop = page_bgr[y0:y1, 0:pw]
            if crop is None or crop.size == 0:
                continue
            tmp = p + ".tmp.jpg"
            cv2.imwrite(tmp, crop, [cv2.IMWRITE_JPEG_QUALITY, 88])
            if os.path.isfile(tmp):
                os.replace(tmp, p)
        except Exception:
            continue


def _imwrite_fallback(path, bgr):
    import cv2
    try:
        cv2.imwrite(path, bgr)
    except Exception:
        pass





def api(op, params):
    params = dict(params or {})
    op = str(op or "").strip()
    try:
        _gc_sessions()
        if op == "open":
            return _api_open(params)
        tok = _token_of(params)
        if not tok:
            return {"ok": False, "error": "توکن نامعتبر"}
        sess = _get(tok)
        if sess is None:
            return {"ok": False, "error": "سشن یافت نشد — دوباره مداد را بزن"}
        if op == "tools":
            action = params.get("action")
            if action == "review":
                return sess._review()
            if action not in ("undo", "redo", "export"):
                raise ValueError("ابزار نامعتبر")
            return {"ok": True, "rid": sess.add({"tool":action, "flush":True})}
        if op == "original":
            return sess.original_preview(params)
        if op == "add":
            return _api_add(sess, params)
        if op == "model":
            return _api_model(sess, params)
        if op == "events":
            return sess.events_tail(params.get("off"))
        if op == "status":
            return {"ok": True, "phase": sess.phase,
                    "queue": len(sess.queue),
                    "error": sess.last_error}
        if op == "close":
            with _LOCK:
                _BY_TOKEN.pop(tok, None)
            sess.close()
            return {"ok": True}
        return {"ok": False, "error": "عملیات ناشناخته"}
    except Exception as e:
        return {"ok": False, "error": str(e)[:200]}


def _api_open(params):
    from manga_sections.languages import direction
    token = secrets.token_hex(16)
    ctx = dict(params.get("ctx") or {})
    cfg = dict(params.get("cfg") or {})
    with _LOCK:
        sess = _Session(token, ctx, cfg)
        _BY_TOKEN[token] = sess
    sess._emit({"kind": "open"})
    return {"ok": True, "token": token,
            "direction": direction(cfg.get("target_lang") or "fa"),
            "models": sess.models,
            "cur": sess.cfg.get("model") or ""}


def _normalize_add_item(sess, params, platform):
    if platform == "android":
        page_path = str(params.get("page") or params.get("img") or "")
        out_path, page_i = sess._out_page_android(page_path)
        if not out_path or page_i < 1 or not os.path.isfile(out_path):
            raise ValueError("صفحهٔ هدف پیدا نشد")
        live_path = sess._live_page(page_i - 1) if page_i > 0 else ""
        img = sess._imread(out_path or page_path)
        if img is None:
            raise ValueError("تصویر صفحه خوانده نشد")
        h, w = img.shape[:2]
        y0 = _fint(params.get("y0"), 0)
        y1 = _fint(params.get("y1"), 0)
        if y1 <= y0:
            y1 = h
        sh = max(1, y1 - y0)
        x1 = _fsj(params.get("fx")) * w
        x2 = (_fsj(params.get("fx")) + _fsj(params.get("fw"))) * w
        yy1 = y0 + _fsj(params.get("fy")) * sh
        yy2 = y0 + (_fsj(params.get("fy")) + _fsj(params.get("fh"))) * sh
        x1 = max(0, min(w-1, round(x1)))
        x2 = min(w, max(x1+1, round(x2)))
        yy1 = max(0, min(h-1, round(yy1)))
        yy2 = min(h, max(yy1+1, round(yy2)))
        display_path = ""
        if live_path and os.path.abspath(out_path) == os.path.abspath(live_path):
            exact = sess._indexed_page(page_i-1)
            if exact:
                from PIL import Image
                with Image.open(exact) as full:
                    sx, sy = full.width/w, full.height/h
                x1, x2 = round(x1*sx), round(x2*sx)
                yy1, yy2 = round(yy1*sy), round(yy2*sy)
                display_path, out_path = out_path, str(exact)
        return {
            "display_path": display_path,
            "rid": None, "page_key": "p%s" % out_path,
            "page_path": out_path or page_path,
            "live_path": live_path, "page_i": page_i - 1,
            "rect": (x1, yy1, x2, yy2), "from_live": False, "k": 0,
            "slices": _slices_of(params),
        }
    page_i = _fint(params.get("page"), -1)
    if page_i < 0:
        raise ValueError("صفحه پیدا نشد")
    live_path = sess._live_page(page_i)
    page_path = sess._out_page_web(page_i) or live_path
    if not page_path:
        raise ValueError("صفحهٔ خروجی این اسلات پیدا نشد")
    return {
        "rid": None, "page_key": "p%d" % page_i, "page_path": page_path,
        "live_path": live_path, "page_i": page_i, "from_live": True,
        "k": _fint(params.get("k"), 0),
        "sliced": params.get("sliced", True),
        "fx": _fsj(params.get("fx")), "fy": _fsj(params.get("fy")),
        "fw": _fsj(params.get("fw")), "fh": _fsj(params.get("fh")),
        "slices": [],
    }


def _api_add(sess, params):
    if sess.closed:
        return {"ok": False, "error": "سشن بسته است"}
    platform = sess.ctx.get("platform") or "web"
    manual = str(params.get("manual") or "").strip()
    if len(manual) > 1500:
        return {"ok":False, "error":"متن دستی بیش از ۱۵۰۰ نویسه است"}
    raw_items = params.get("items")
    if isinstance(raw_items, str):
        try:
            raw_items = json.loads(raw_items)
        except Exception:
            raw_items = None
    if isinstance(raw_items, list) and raw_items:
        groups = {}
        for idx, sub in enumerate(raw_items):
            if not isinstance(sub, dict):
                continue
            try:
                key = ("group", _fint(sub["group"], idx)) if "group" in sub else ("item", idx)
                groups.setdefault(key, []).append(_normalize_add_item(sess, sub, platform))
            except ValueError as e:
                return {"ok": False, "error": str(e)}
        built = [parts[0] if len(parts) == 1 else dict(parts[0], parts=parts)
                 for parts in groups.values()]
        if not built:
            return {"ok": False, "error": "هیچ ناحیه‌ای انتخاب نشده است"}
        if manual:
            if len(built) != 1:
                return {"ok":False, "error":"برای ویرایش فقط یک کادر انتخاب کنید"}
            built[0]["manual"] = manual
        rids = sess.add_batch(built, flush=True)
        return {"ok": True, "rid": rids[0], "rids": rids}
    try:
        item = _normalize_add_item(sess, params, platform)
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    item["manual"] = manual
    if params.get("flush"):
        item["flush"] = True
    return {"ok": True, "rid": sess.add(item)}


def _slices_of(params):
    out = []
    sl = params.get("slices")
    if isinstance(sl, str):
        try:
            sl = json.loads(sl)
        except Exception:
            sl = None
    for s in (sl or []):
        if isinstance(s, dict) and s.get("p"):
            out.append({"p": str(s.get("p")),
                        "y0": _fint(s.get("y0")), "y1": _fint(s.get("y1"))})
    return out


def _api_model(sess, params):
    model = str(params.get("model") or "").strip()
    if not model:
        return {"ok": False, "error": "نام مدل خالی است"}
    sess.add({"switch": dict(params, model=model)})
    return {"ok": True, "model": model}


def retouch_api(op, params_json):
    """نقطهٔ ورودِ اندروید (bridge.retouch_api)."""
    try:
        params = json.loads(params_json) if params_json else {}
    except Exception:
        params = {}
    return api(op, params)
