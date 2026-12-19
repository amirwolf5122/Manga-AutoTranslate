
from collections import deque
import secrets
import json
import os
import re
import threading
import time

APP_VER = "1.14.574"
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
    rx1 = max(0, min(pw - 8, rx1))
    rx2 = max(rx1 + 8, min(pw, rx2))
    ry1 = max(0, min(ph - 8, ry1))
    ry2 = max(ry1 + 8, min(ph, ry2))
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
        for p in imgs:
            if p and os.path.abspath(str(p)) == os.path.abspath(str(page_path)):
                return str(p), imgs.index(p) + 1
        if page_path and os.path.isfile(str(page_path)):
            return str(page_path), 0
        return "", 0

    def _slot_of_page(self, page_i):

        if self.ctx.get("platform") == "android":
            j = self.ctx.get("job") or {}
            imgs = list(j.get("images") or [])
            if 0 <= page_i < len(imgs):
                return page_i + 1
            return 0
        return page_i + 1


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
                gpu=False, device_pref="cpu", clean_method="lama-manga",
                reading_order=str(cfg.get("reading_order") or "rtl"),
                retouch_mode=True,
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
        try:
            f = str(self.cfg.get("font") or "").strip()
            if f and os.path.isfile(f) and not self.closed and not self.queue:
                inst = self._engine()
                if inst is not None and getattr(inst, "provider_type", "") == "gemini-free":
                    threading.Thread(
                        target=lambda: _manga().gemini_free_client()._ensure_boot(timeout=15.0),
                        daemon=True, name="rt-gf-boot").start()
        except Exception:
            pass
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
                    batch.append(self.queue.pop(0))
            if not batch:
                continue
            self.last_busy = time.time()
            try:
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
        inst = self._engine()


        by_page = {}
        spanning = []
        for it in batch:
            if it.get("parts"):
                spanning.append(it)
                continue
            pk = it["page_key"]
            by_page.setdefault(pk, []).append(it)

        page_states = []
        for pk, items in by_page.items():
            st = self._page_ocr_clean(inst, items)
            if st is not None:
                page_states.append(st)


        for it in spanning:
            try:
                page_states.append(self._selection_state(inst, it))
            except Exception as exc:
                self._emit({"kind": "region", "rid": it["rid"], "phase": "error",
                            "msg": str(exc)[:160]})

        all_items = []
        for st in page_states:
            for ent in st["entries"]:
                if ent["regions"]:
                    for r in ent["regions"]:
                        all_items.append((ent["rid"], r))
        if all_items and not self.closed:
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
        rid = item["rid"]
        self._emit({"kind": "region", "rid": rid, "phase": "ocr"})
        crops, offsets = [], []
        width = height = 0
        for part in item["parts"]:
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
            width = width or r-x
            h = max(1, round((b-y)*width/(r-x)))
            if (height+h)*width > 16000000:
                raise ValueError("ناحیهٔ کوچک‌تری انتخاب کنید")
            crop = img[y:b, x:r]
            if r-x != width:
                crop = _cv2().resize(crop, (width, h))
            crops.append(crop.copy())
            offsets.append((part, rect, height, height+h))
            height += h
        canvas = _np().concatenate(crops, axis=0)
        rect = (0, 0, width, height)
        regs = self._ocr_region(inst, canvas, rect, one_balloon=True)
        if not regs:
            raise ValueError("متنی در این ناحیه پیدا نشد")
        self._emit({"kind": "region", "rid": rid, "phase": "translating",
                    "src": "\n".join(r.source_text for r in regs)})
        return {"img": canvas, "offsets": offsets,
                "entries": [{"rid": rid, "rect": rect, "regions": regs}]}

    def _page_ocr_clean(self, inst, items):
        first = items[0]
        page_path = first["page_path"]
        page_i = first["page_i"]
        live_path = first.get("live_path") or ""
        img = self._imread(page_path)
        if img is None:
            for it in items:
                self._emit({"kind": "region", "rid": it["rid"], "phase": "error",
                            "msg": "صفحه پیدا نشد"})
            return None
        live_img = None
        if live_path and os.path.isfile(live_path):
            live_img = self._imread(live_path)
        entries = []
        for it in items:
            rid = it["rid"]
            try:
                rect = it.get("rect")
                if rect is None and it.get("from_live"):
                    if live_img is None:
                        self._emit({"kind": "region", "rid": rid,
                                    "phase": "error",
                                    "msg": "تصویر زندهٔ این صفحه در دسترس نیست"})
                        entries.append({"rid": rid, "rect": None,
                                        "regions": []})
                        continue
                    rect, _sc = _rect_from_fractions_web(
                        img, live_img, it.get("k", 0),
                        it.get("fx", 0), it.get("fy", 0),
                        it.get("fw", 0), it.get("fh", 0), it.get("sliced", True))
                self._emit({"kind": "region", "rid": rid, "phase": "ocr"})
                regs = self._ocr_region(inst, img, rect)
                if not regs:
                    self._emit({"kind": "region", "rid": rid, "phase": "error",
                                "msg": "متنی در این ناحیه پیدا نشد"})
                    entries.append({"rid": rid, "rect": rect, "regions": []})
                    continue
                self._emit({"kind": "region", "rid": rid, "phase": "translating",
                            "src": "\n".join(r.source_text for r in regs)})
                entries.append({"rid": rid, "rect": rect, "regions": regs})
            except Exception as e:
                self._emit({"kind": "region", "rid": rid, "phase": "error",
                            "msg": str(e)[:160]})
        return {"page_i": page_i, "page_path": page_path,
                "live_path": live_path, "img": img, "entries": entries,
                "slices": first.get("slices") or []}

    def _ocr_region(self, inst, img, rect, one_balloon=False):
        m = _manga()
        try:
            h, w = img.shape[:2]
            x0, y0, x1, y1 = map(int, rect)
            rect = (max(0, x0), max(0, y0), min(w, x1), min(h, y1))
            if rect[2] - rect[0] < 5 or rect[3] - rect[1] < 5:
                return []
            res = tuple(inst._ocr_crop(img, rect, page_cache={}))
        except Exception:
            return []
        try:
            text, polys, angs, ltexts, blks = (res + ("", [], [], [], []))[:5]
        except Exception:
            return []
        if not polys or not str(text).strip():
            return []
        if not ltexts or len(ltexts) != len(polys):
            ltexts = [text] + [""] * (len(polys) - 1)
            blks = []
        if one_balloon or not blks or len(blks) != len(polys):
            blks = [0] * len(polys)
        groups = {}
        for i, b in enumerate(blks):
            try:
                bid = int(b)
            except Exception:
                bid = 0
            groups.setdefault(bid, []).append(i)
        np = _np()
        out = []
        for bid, idxs in groups.items():
            try:
                pp = [np.asarray(polys[i], dtype=np.int32)
                      for i in idxs if i < len(polys)]
                pp = [p for p in pp if getattr(p, "size", 0) >= 6]
                txt = " ".join(
                    str(ltexts[i] or "").strip() for i in idxs
                    if i < len(ltexts)).strip()
                if not txt or not pp:
                    continue
                if _looks_farsi(txt):
                    continue
                xs = [float(p[:, 0].min()) for p in pp]
                ys = [float(p[:, 1].min()) for p in pp]
                xe = [float(p[:, 0].max()) for p in pp]
                ye = [float(p[:, 1].max()) for p in pp]
                x0, y0 = int(min(xs)), int(min(ys))
                x1, y1 = int(max(xe)), int(max(ye))
                r = m.TextRegion(
                    id=1000 + bid,
                    boxes=[pp[0]],
                    source_text=txt,
                    rect=(x0, y0, max(8, x1 - x0), max(8, y1 - y0)),
                    angle=0.0,
                    kind="dialogue",
                    bubble_style="normal",
                    det_class="text_bubble",
                    ocr_polys=pp,
                )
                out.append(r)
            except Exception:
                continue
        return out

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
        _sref = [(s, f) for s, f in self.hist[-6:] if s and f]
        try:
            prompt = m.mt_user_prompt(
                rules or "", pages, japanese=_jp, style_ref=_sref or None,
                context="")
        except Exception:
            prompt = json.dumps([["p1", payload]])
        sys_i = ""
        try:
            sys_i = m.mt_system_instruction(japanese=_jp, uncensored=_uncens)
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
        rendered = img.copy()
        rids = []
        for ent in entries:
            x, y, r, b = ent["rect"]
            rendered[y:b, x:r] = result[y:b, x:r]
            rids.append(ent["rid"])
        if self.closed:
            return
        if "offsets" in st:
            pages = {}
            for part, rect, start, end in st["offsets"]:
                path = part["page_path"]
                if path not in pages:
                    pages[path] = (part, self._imread(path))
                page = pages[path][1]
                x, y, r, b = rect
                patch = rendered[start:end]
                if patch.shape[:2] != (b-y, r-x):
                    patch = _cv2().resize(patch, (r-x, b-y))
                page[y:b, x:r] = patch
            for part, page in pages.values():
                self._store_page(inst, part, page)
        else:
            self._store_page(inst, st, rendered)
        for rid in rids:
            self._emit({"kind": "region", "rid": rid, "phase": "rendered"})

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


        slot = self._slot_of_page(st["page_i"])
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
            if (not live_path) or (not os.path.abspath(live_path) ==
                                   os.path.abspath(page_path)):
                src_img = rendered
            _rewrite_slices(slices, src_img)

        if slot > 0 or self.ctx.get("platform") == "android":
            self._emit({"kind": "page", "slot": slot,
                        "page": st["page_i"],
                        "page_path": str(page_path)})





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
    token = secrets.token_hex(16)
    ctx = dict(params.get("ctx") or {})
    cfg = dict(params.get("cfg") or {})
    with _LOCK:
        sess = _Session(token, ctx, cfg)
        _BY_TOKEN[token] = sess
    sess._emit({"kind": "open"})
    return {"ok": True, "token": token,
            "models": sess.models,
            "cur": sess.cfg.get("model") or ""}


def _normalize_add_item(sess, params, platform):
    if platform == "android":
        page_path = str(params.get("page") or params.get("img") or "")
        if not page_path or not os.path.isfile(page_path):
            raise ValueError("صفحهٔ هدف پیدا نشد")
        out_path, page_i = sess._out_page_android(page_path)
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
        x1 = int(max(0, min(w - 8, x1)))
        x2 = int(min(w, max(x1 + 8, x2)))
        yy1 = int(max(0, min(h - 8, yy1)))
        yy2 = int(min(h, max(yy1 + 8, yy2)))
        return {
            "rid": None, "page_key": "p%s" % out_path,
            "page_path": out_path or page_path,
            "live_path": live_path, "page_i": page_i - 1,
            "rect": (x1, yy1, x2, yy2), "from_live": False, "k": 0,
            "slices": _slices_of(params),
        }
    page_i = _fint(params.get("page"), -1)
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
        rids = sess.add_batch(built, flush=True)
        return {"ok": True, "rid": rids[0], "rids": rids}
    try:
        item = _normalize_add_item(sess, params, platform)
    except ValueError as e:
        return {"ok": False, "error": str(e)}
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
    try:
        params = json.loads(params_json) if params_json else {}
    except Exception:
        params = {}
    return api(op, params)
