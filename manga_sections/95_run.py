# BUILD-STRIP-START
class _MangaTranslatorBody_95:
# BUILD-STRIP-END
    def _cache_jsonable(v):
        import numpy as _np
        if isinstance(v, _np.ndarray):
            return {"__nd": v.tolist(), "dt": str(v.dtype)}
        if isinstance(v, (_np.floating, _np.integer)):
            return float(v)
        if isinstance(v, (list, tuple)):
            return [MangaTranslator._cache_jsonable(x) for x in v]
        if isinstance(v, dict):
            return {str(k): MangaTranslator._cache_jsonable(x)
                    for k, x in v.items()}
        if isinstance(v, (str, int, float, bool)) or v is None:
            return v
        return None

    @staticmethod
    def _region_to_cache(r) -> dict:
        d = {}
        try:
            for k, v in vars(r).items():
                j = MangaTranslator._cache_jsonable(v)
                if j is None and v is not None:
                    continue
                d[k] = j
        except Exception:
            return {}
        return d

    @staticmethod
    def _region_from_cache(d):
        import numpy as _np

        def _und(v):
            def _one(x):
                a = _np.asarray(x["__nd"])
                try:
                    if x.get("dt"):
                        a = a.astype(_np.dtype(str(x["dt"])))
                except Exception:
                    pass
                return a
            if isinstance(v, dict) and "__nd" in v:
                return _one(v)
            if isinstance(v, list) and v and all(
                    isinstance(x, dict) and "__nd" in x for x in v):
                return [_one(x) for x in v]
            return v
        r = TextRegion(id=int(d.get("id", 0) or 0), boxes=[])
        for k, v in d.items():
            try:
                setattr(r, k, _und(v))
            except Exception:
                continue
        def _isarrlist(v):
            return isinstance(v, list) and (
                not v or all(hasattr(x, "shape") for x in v))
        if not _isarrlist(getattr(r, "boxes", None)):
            try:
                r.boxes = [_np.asarray(_und(b), dtype=_np.int32)
                           for b in (d.get("boxes") or [])]
            except Exception:
                r.boxes = []
        if not _isarrlist(getattr(r, "ocr_polys", None)):
            try:
                r.ocr_polys = [_np.asarray(_und(p), dtype=_np.float32)
                               for p in (d.get("ocr_polys") or [])]
            except Exception:
                r.ocr_polys = []
        try:
            if isinstance(getattr(r, "rect", None), list):
                r.rect = tuple(r.rect)
        except Exception:
            pass
        return r

    @staticmethod
    def _cache_dir_for(output_path: str) -> str:
        _p = str(output_path or "")
        root, ext = os.path.splitext(_p)
        if ext.lower() in (".pdf", ".zip", ".html", ".psd",
                           ".webp", ".png", ".jpg", ".jpeg"):
            return root + ".cache"
        return _p + ".cache"

    @staticmethod
    def _trans_sig_of(provider: str, model: str, api_base: str,
                      prompt_mode: str, instruction: str,
                      fake: bool, temperature: float, top_p: float,
                      deep_thinking: bool = True,
                      safety_settings: bool = False,
                      max_tokens=None,
                      brief: bool = False,
                      glossary_sig: str = "") -> str:
        import hashlib as _hl
        try:
            prov = str(provider or "").strip().lower()
            mdl = str(model or "").strip()
            ab = (str(api_base or "").strip().lower()
                  if prov == "custom" else "")
            pm = str(prompt_mode or "professional").strip().lower() or "professional"
            instr = str(instruction or "").strip()
            try:
                _mt = ("mt%d" % int(max_tokens)) if max_tokens else "mt-"
            except Exception:
                _mt = "mt-"
            parts = [
                "t3", prov, mdl, ab, pm,
                (_hl.sha256(instr.encode("utf-8", "ignore")).hexdigest()[:12]
                 if instr else "-"),
                "fake" if fake else "real",
                "%.2f" % float(temperature if temperature is not None else 0.7),
                "%.2f" % float(top_p if top_p is not None else 0.9),
                "think" if deep_thinking else "nothink",
                "sbn" if safety_settings else "nosbn",
                _mt,
                "brf" if brief else "nbrf",
                (str(glossary_sig).strip() or "-"),
            ]
            return _hl.sha256("|".join(parts).encode("utf-8", "ignore")).hexdigest()[:16]
        except Exception:
            return ""

    @staticmethod
    def _glossary_sig_of(items) -> str:
        try:
            if not items:
                return ""
            import hashlib as _hl
            _j = "\n".join(f"{str(k)}={str(v)}"
                            for k, v in sorted(items.items()))
            return _hl.sha256(
                _j.encode("utf-8", "ignore")).hexdigest()[:10]
        except Exception:
            return ""

    @staticmethod
    def _chapter_store_root() -> str:
        _env = str(os.environ.get("MANGA_CHAPTER_STORE") or "").strip()
        if _env:
            return _env
        return os.path.join(os.path.expanduser("~"),
                            ".cache", "manga_translator_chapters")

    @staticmethod
    def _chapter_store_max() -> int:
        try:
            _n = int(os.environ.get("MANGA_CHAPTER_STORE_MAX") or 20)
        except Exception:
            _n = 20
        return max(0, min(200, _n))

    @staticmethod
    def _strip_target_height():
        default = 4000 if _on_android() else 8000
        # Desktop users can trade throughput for a shorter time to first page.
        return 4000 if os.getenv("MANGA_STRIP_HEIGHT") == "4000" else default

    def _ocr_cache_tag(self):
        mobile = getattr(self.ocr, "_mobile", None)
        engine_tag = ("mlkit2-" + mobile.mlkit_script if getattr(mobile, "mlkit", None)
                      is not None else "ocr9")
        return (engine_tag + ":%s:%s:%s:%s:%s:%s") % (
            getattr(getattr(self.ocr, "engine", None), "variant", "default"),
            self.repair_page_seams,
            self.det is not None, getattr(self.ocr, "_small_models", False),
            _pc_det_medium(), os.environ.get("MANGA_PAGE_DET_RESCUE", "auto"))

    def _clean_model_signature(self):
        options = ("ALL", "CPU_SIDE", "PATCH_SIDE", "MIN_SIDE", "CPU_FAST", "NOFFT", "BACKEND")
        return "mask9:" + ":".join(os.environ.get("MANGA_LAMA_" + k, "") for k in options)

    def _chapter_pipeline_sig(self, trans_sig: str) -> str:
        import hashlib as _hl
        try:
            def _fp(p) -> str:
                try:
                    p = str(p or "")
                    if not p or not os.path.isfile(p):
                        return p or "-"
                    st = os.stat(p)
                    return "%s:%d:%d" % (os.path.basename(p),
                                         st.st_size, int(st.st_mtime))
                except Exception:
                    return "?"

            _fonts = [_fp(getattr(self, "font_path", None) or "")]
            try:
                _fbs = getattr(self, "font_by_style", None) or {}
                for _k in sorted(_fbs.keys()):
                    _fonts.append("%s=%s" % (_k, _fp(_fbs.get(_k))))
            except Exception:
                pass
            parts = [
                "adaptive-strips-v2", self._ocr_cache_tag(), self._clean_model_signature(),
                str(self._strip_target_height()),
                str(APP_VER),
                trans_sig or "-", getattr(self, "target_lang", "fa"),
                ",".join(sorted(str(x) for x in (
                    getattr(self, "ocr_langs", None) or []))),
                "%.3f" % float(getattr(self, "det_confidence", 0.16) or 0.16),
                "%.3f" % float(getattr(self, "min_confidence", 0.12) or 0.12),
                "2p" if getattr(self, "two_pass_ocr", True) else "1p",
                str(getattr(self, "clean_method", "") or ""),
                "cleanonly" if getattr(self, "clean_only", False) else "full",
                "sfx" if getattr(self, "clean_sfx", False) else "nosfx",
                str(getattr(self, "img_format", "webp") or "webp"),
                str(int(getattr(self, "img_quality", 90) or 90)),
                str(int(getattr(self, "max_output_width", 0) or 0)),
                str(getattr(self, "reading_order", "rtl") or "rtl"),
                str(int(getattr(self, "mask_padding", 3) or 3)),
                "%.3f" % float(getattr(self, "pad_ratio", 0.06) or 0.06),
                "%.3f" % float(getattr(self, "mag_ratio", 1.35) or 1.35),
                str(int(getattr(self, "inpaint_radius", 3) or 3)),
                "stylefonts" if getattr(self, "style_fonts", False) else "onefont",
                ",".join(sorted(str(t) for t in (
                    getattr(self, "active_tones", None) or []))),
                "dbg" if getattr(self, "debug", False) else "nodbg",
                "fake" if getattr(self, "fake_translate", False) else "real",
                "|".join(_fonts),
            ]
            return _hl.sha256("|".join(parts).encode(
                "utf-8", "ignore")).hexdigest()[:20]
        except Exception:
            return ""

    @staticmethod
    def _chapter_store_key(url: str, sig: str) -> str:
        import hashlib as _hl
        _u = re.sub(r"[?#].*$", "", str(url or "").strip().rstrip("/"))
        return _hl.sha256(("u:" + _u + "|s:" + str(sig or "")
                           ).encode("utf-8", "ignore")).hexdigest()[:24]

    @staticmethod
    def _chapter_store_meta_path(key: str) -> str:
        return os.path.join(MangaTranslator._chapter_store_root(),
                            key, "meta.json")

    @staticmethod
    def _chapter_store_get(url: str, sig: str) -> Optional[List[str]]:
        try:
            key = MangaTranslator._chapter_store_key(url, sig)
            root = MangaTranslator._chapter_store_root()
            meta_p = os.path.join(root, key, "meta.json")
            with open(meta_p, encoding="utf-8") as _fh:
                meta = json.load(_fh) or {}
            if str(meta.get("sig") or "") != str(sig or ""):
                return None
            pages = meta.get("pages") or []
            if not pages:
                return None
            files = []
            for _pg in pages:
                _f = os.path.join(root, key, str(_pg.get("f") or ""))
                if not _pg.get("f") or not os.path.isfile(_f):
                    return None
                files.append(_f)
            return files
        except Exception:
            return None

    @staticmethod
    def _chapter_store_put(url: str, sig: str,
                           page_files: List[str],
                           statuses: List[str]) -> bool:
        try:
            if not page_files:
                return False
            root = MangaTranslator._chapter_store_root()
            key = MangaTranslator._chapter_store_key(url, sig)
            ch_dir = os.path.join(root, key)
            pages_meta = []
            tmp_dir = os.path.join(root, ".tmp_" + key)
            shutil.rmtree(tmp_dir, ignore_errors=True)
            os.makedirs(tmp_dir, exist_ok=True)
            for i, f in enumerate(page_files):
                _st = statuses[i] if i < len(statuses) else "done"
                if _st != "done":
                    continue
                ext = os.path.splitext(f)[1].lower() or ".jpg"
                name = "p%03d%s" % (i + 1, ext)
                shutil.copyfile(f, os.path.join(tmp_dir, name))
                pages_meta.append({"f": name, "s": _st})
            if not pages_meta:
                shutil.rmtree(tmp_dir, ignore_errors=True)
                return False
            meta = {
                "url": str(url or ""),
                "sig": str(sig or ""),
                "pages": pages_meta,
                "ts": int(time.time()),
            }
            with open(os.path.join(tmp_dir, "meta.json"), "w",
                      encoding="utf-8") as _fh:
                json.dump(meta, _fh, ensure_ascii=False)
            shutil.rmtree(ch_dir, ignore_errors=True)
            os.replace(tmp_dir, ch_dir)
            MangaTranslator._chapter_store_prune()
            return True
        except Exception:
            return False

    @staticmethod
    def _chapter_store_prune() -> None:
        try:
            root = MangaTranslator._chapter_store_root()
            max_n = MangaTranslator._chapter_store_max()
            entries = []
            for name in os.listdir(root):
                if name.startswith(".tmp_") or name.startswith("."):
                    continue
                mp = os.path.join(root, name, "meta.json")
                try:
                    with open(mp, encoding="utf-8") as _fh:
                        _m = json.load(_fh) or {}
                    entries.append((int(_m.get("ts") or 0), name))
                except Exception:
                    entries.append((0, name))
            if len(entries) <= max_n:
                return
            entries.sort()
            for _, name in entries[:max(0, len(entries) - max_n)]:
                shutil.rmtree(os.path.join(root, name), ignore_errors=True)
        except Exception:
            pass

    def _strip_cut(self, band, target):
        """Pick a row in a bounded window. Return whether a gutter separates both sides."""
        h, w = band.shape[:2]
        guard = max(10, min(w // 40, h // 10))
        gray = cv2.cvtColor(band, cv2.COLOR_BGR2GRAY)
        lo = cv2.reduce(gray, 1, cv2.REDUCE_MIN).ravel()
        hi = cv2.reduce(gray, 1, cv2.REDUCE_MAX).ravel()
        # A gap between text lines is not a gutter. Require a clear, full-width
        # band with margin on both sides, including the outline of a balloon.
        radius = min(max(guard * 2, w // 20), h // 6)
        k = np.ones((2 * radius + 1, 1), np.uint8)
        flat = (cv2.dilate(hi[:, None], k).ravel()
                - cv2.erode(lo[:, None], k).ravel()) <= 12
        flat[:radius] = flat[-radius:] = False
        candidates = np.flatnonzero(flat)
        if candidates.size:
            y = int(candidates[np.argmin(abs(candidates - target))])
            return y, True

        # No clean gutter in this window. Keep all overlapping speech and
        # narration boxes together, including nested text and balloon boxes.
        allowed = np.ones(h, dtype=bool)
        allowed[:guard] = allowed[-guard:] = False
        boxes = self._plain_boundary(band, target)
        detect = getattr(getattr(self, "det", None), "detect_boundary", None)
        if detect is not None:
            try:
                boxes.extend(detect(band) or [])
            except JobCancelled:
                raise
            except Exception as exc:
                print(f"[!] بررسی حباب در مرز نوار ناموفق بود: {exc}")
        for box in boxes:
            x, top, right, bottom = map(int, box["rect"])
            if right - x > .95*w and bottom - top > .93*h:
                continue
            allowed[max(0, top-guard):bottom+guard+1] = False

        # Also avoid unlabelled lettering and borders on textured backgrounds.
        small = cv2.resize(gray, (min(384, w), h), interpolation=cv2.INTER_AREA)
        grad = cv2.morphologyEx(small, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8))
        ink = np.minimum(grad, 96).mean(axis=1).astype(np.float32)
        cost = cv2.blur(ink[:, None], (1, 2*guard+1)).ravel()
        cost += np.abs(np.arange(h)-target) * (4.0 / h)
        if not allowed.any():
            return None, False
        cost[~allowed] = np.inf
        return int(cost.argmin()), False

    def _chapter_strips(self, images, target):
        """Stream a single chapter. Each input row belongs to exactly one strip."""
        rows, size, width = [], 0, None
        repair = self.repair_page_seams
        for image in images:
            _raise_if_stop()
            if image is None or not image.size:
                continue
            if width != image.shape[1]:
                if size:
                    yield (rows[0] if len(rows) == 1 else np.concatenate(rows)), True
                    rows, size = [], 0
                width = image.shape[1]
            extra = min(target // 5, max(128, width)) if repair else 0
            offset = 0
            while offset < len(image):
                take = min(target + extra - size, len(image) - offset)
                rows.append(image[offset:offset+take])
                size += take
                offset += take
                if size < target + extra:
                    continue
                _raise_if_stop()
                block = rows[0] if len(rows) == 1 else np.concatenate(rows)
                cut, safe = target, True
                if extra:
                    y, safe = self._strip_cut(block[target-extra:], extra)
                    origin = target - extra
                    if y is None:
                        # Large bubble or overlapping boxes fill the window.
                        # Search higher up without buffering another page.
                        origin -= extra
                        y, safe = self._strip_cut(block[origin:], target-origin)
                    if y is not None:
                        cut = origin + y
                    # If both windows are entirely occupied, the ownership
                    # pass will read across the uncertain seam.
                yield block[:cut], safe
                size -= cut
                # A view would retain the whole preceding page on mobile.
                rows = [block[cut:].copy()] if size else []
                del block
        if size:
            yield (rows[0] if len(rows) == 1 else np.concatenate(rows)), True

    def run(self, input_path: str, output_path: str, resume: bool = True,
            clean_old: bool = True) -> None:
        try:
            self._run_impl(input_path, output_path, resume, clean_old)
        finally:
            _set_extract_phase(False)

    @staticmethod
    def _chapter_inputs(paths):
        """One collection of loose images, one chapter per document or folder."""
        chapters, loose = [], []
        for path in paths:
            ext = os.path.splitext(path)[1].lower()
            if os.path.isdir(path) or ext in (".pdf", ".zip", ".cbz"):
                chapters.append((path, None))
            elif ext in IMAGE_EXTS:
                if not loose:
                    chapters.append((path, loose))
                loose.append(path)
        return chapters

    def _run_chapter_queue(self, chapters, output_path, cache, resume):
        # Share only the final pages. OCR, seam repair, progress and translation
        # caches use chapter-local indices, even when every archive starts at 1.jpg.
        pages, debug = [], []
        out = os.path.join(cache, "out_queue")
        dbg = os.path.join(cache, "debug_queue")
        for folder in (out, dbg):
            shutil.rmtree(folder, ignore_errors=True)
            os.makedirs(folder)
        with open(os.path.join(cache, "last_out.json"), "w", encoding="utf-8") as f:
            json.dump(dict(dir="out_queue", clean_only=bool(getattr(self, "clean_only", False)),
                           ts=int(time.time())), f)
        count = len(chapters)
        for index, (source, files) in enumerate(chapters, 1):
            if stop_requested():
                raise JobCancelled("لغو ترجمه")
            print(f"[*] شروع ترجمهٔ فصل {index}/{count}", flush=True)
            queue = dict(index=index, count=count, offset=len(pages), out=out, debug=dbg)
            result = self._run_impl(source, output_path, resume, False, queue, files)
            if stop_requested():
                raise JobCancelled("لغو ترجمه")
            if not result:
                print(f"[!] دریافت یا پردازش فصل {index}/{count} ناموفق بود.", flush=True)
                continue
            current, current_debug, exhausted = result
            pages.extend(current)
            debug.extend(current_debug)
            print(f"[✓] فصل {index}/{count} · {len(current)} صفحه به نمایش اضافه شد.", flush=True)
            if exhausted:
                break
        if not pages:
            raise ValueError("هیچ فصلی برای نمایش آماده نشد.")
        _live_total_write(len(pages))
        print("[*] ذخیرهٔ نهایی خروجی‌ها...", flush=True)
        self._save_run_outputs(pages, debug, out, dbg, output_path)
        live = os.environ.get("MANGA_LIVE_DIR")
        if live:
            from manga_sections import reader_review
            reader_review.export_plan(live, output_path, pages, out,
                                      self._name_glossary, self._chapter_brief)

    def _run_impl(self, input_path: str, output_path: str,
                  resume: bool = True, clean_old: bool = True, queue=None, files=None):
        offset = queue["offset"] if queue else 0

        def live_slot(page_index):
            return offset + page_index + 1

        # A translator may be reused across several chapter jobs.
        self._previous_dialogue = ""
        _series = None
        if (getattr(self, "story_brief_enabled", False) and
                not getattr(self, "fake_translate", False) and not getattr(self, "clean_only", False)):
            from manga_sections import reader_review as _memory
            try:
                _series = _memory.series_chapter(input_path, getattr(self, "target_lang", "fa"), output_path)
                self._previous_dialogue = _memory.previous_dialogue(_series)
                if self._previous_dialogue:
                    print("[*] حافظهٔ داستان از فصل قبلی بارگذاری شد.")
            except (AttributeError, ValueError, OSError):
                _series = None
        self._chapter_style_samples = []
        self._brief_corpus = []
        self._chapter_brief = ""
        self._style_retry_mode = self._style_retried = False
        self._extraction_done = False
        _set_extract_phase(True)
        _t_run = time.time()
        if clean_old:
            self._cleanup_previous_artifacts(output_path, keep_outputs=False)

        cache_dir = MangaTranslator._cache_dir_for(output_path)
        # Web and Android already use language-specific filenames. Isolate CLI resumes too.
        suffix = _langs.suffix(getattr(self, "target_lang", "fa"))
        if suffix and not cache_dir.endswith(suffix + ".cache"):
            cache_dir = cache_dir[:-6] + suffix + ".cache"
        if queue:
            cache_dir = os.path.join(cache_dir, "queue", str(queue["index"]))
        if not resume:
            shutil.rmtree(cache_dir, ignore_errors=True)

        try:
            self.set_glossary_output_dir(
                os.path.dirname(os.path.abspath(output_path)) or ".")
        except Exception:
            pass

        src_dir = os.path.join(cache_dir, "src")

        try:
            import hashlib as _hl_dl0
            _dl_parts = [p.strip() for p in re.split(
                r"[,\n\r\t]+", str(input_path or "")) if p.strip()]
            _dl_new = _hl_dl0.sha256(
                "\n".join(_dl_parts).encode("utf-8", "ignore")).hexdigest()[:16]
        except Exception:
            _dl_new = ""
        _fp_key_path = os.path.join(cache_dir, "input.json")
        _dl_prev = None
        try:
            with open(_fp_key_path, encoding="utf-8") as _fh:
                _dl_prev = (json.load(_fh) or {}).get("dl")
        except Exception:
            _dl_prev = None
        if _dl_prev is not None and str(_dl_prev) != str(_dl_new):
            print("[*] ورودیِ این خروجی عوض شد — کش کامل از نو میشود "
                  "(شامل دانلودها).")
            for _sub in ("src", "normalized", "extract", "stitched"):
                shutil.rmtree(os.path.join(cache_dir, _sub),
                              ignore_errors=True)
            try:
                for _n in os.listdir(cache_dir):
                    if (_n == "out" or _n.startswith("out_")
                            or _n.startswith("clean")
                            or _n.startswith("dbgspill")):
                        shutil.rmtree(os.path.join(cache_dir, _n),
                                      ignore_errors=True)
            except Exception:
                pass
            try:
                os.remove(os.path.join(cache_dir, "trans.json"))
            except Exception:
                pass
            try:
                with open(_fp_key_path, "w", encoding="utf-8") as _fh:
                    json.dump({"dl": _dl_new, "fp": ""}, _fh)
            except Exception:
                pass

        def _same_dl(_p: str, _c: bytes) -> bool:
            try:
                if not os.path.isfile(_p) or os.path.getsize(_p) != len(_c):
                    return False
                with open(_p, "rb") as _fh:
                    _old = _fh.read(4096)
                return _old == _c[:len(_old)]
            except Exception:
                return False

        cache_tag = "_pages_v4"
        def _clean_style_tag() -> str:
            import hashlib as _hl
            try:
                parts = [
                    str(getattr(self, "clean_method", "") or "").strip().lower(),
                    self._clean_model_signature(),
                    1 if getattr(self, "force_lama", False) else 0,
                    1 if getattr(self, "clean_sfx", False) else 0,
                    int(getattr(self, "mask_padding", 3) or 0),
                    round(float(getattr(self, "pad_ratio", 0.06) or 0), 4),
                    int(getattr(self, "inpaint_radius", 3) or 0),
                    round(float(getattr(self, "mag_ratio", 1.35) or 0), 4),
                    str(getattr(self, "img_format", "jpg") or "jpg").lower(),
                    int(getattr(self, "img_quality", 90) or 90),
                    int(getattr(self, "max_width", 0) or 0),
                ]
                return _hl.sha256(
                    "|".join(str(p) for p in parts).encode()).hexdigest()[:8]
            except Exception:
                return ""
        style_tag = _clean_style_tag()
        out_dir = os.path.join(cache_dir, "out" + cache_tag
                               + (("_style-" + style_tag) if style_tag else "")
                               + ("_cleanonly" if getattr(self, "clean_only", False)
                                  else ""))
        def _clean_img_tag() -> str:
            import hashlib as _hl
            try:
                parts = [
                    str(getattr(self, "clean_method", "") or "").strip().lower(),
                    self._clean_model_signature(),
                    1 if getattr(self, "force_lama", False) else 0,
                    1 if getattr(self, "clean_sfx", False) else 0,
                    int(getattr(self, "mask_padding", 3) or 0),
                    round(float(getattr(self, "pad_ratio", 0.06) or 0), 4),
                    int(getattr(self, "inpaint_radius", 3) or 0),
                    round(float(getattr(self, "mag_ratio", 1.35) or 0), 4),
                    1 if getattr(self, "clean_only", False) else 0,
                    1 if _gate_default_off("MANGA_CLEAN_TEXTFREE") else 0,
                ]
                return _hl.sha256(
                    "|".join(str(p) for p in parts).encode()).hexdigest()[:8]
            except Exception:
                return ""
        clean_cache_dir = os.path.join(
            cache_dir, "clean" + cache_tag + "_c-" + (_clean_img_tag() or "x"))
        os.makedirs(src_dir, exist_ok=True)
        os.makedirs(out_dir, exist_ok=True)

        try:
            for _nm in os.listdir(cache_dir):
                if not ((_nm == "out" or _nm.startswith("out_")
                         or _nm.startswith("dbgspill"))
                        and os.path.isdir(os.path.join(cache_dir, _nm))):
                    continue
                if _nm in (os.path.basename(out_dir), "out"):
                    continue
                shutil.rmtree(os.path.join(cache_dir, _nm),
                              ignore_errors=True)
        except Exception:
            pass

        try:
            _gc_root = os.path.dirname(os.path.abspath(output_path))
            _cur_cache = os.path.abspath(cache_dir)
            for _nm in os.listdir(_gc_root):
                if clean_old and _nm.endswith(".cache"):
                    _p = os.path.abspath(os.path.join(_gc_root, _nm))
                    if _p != _cur_cache and os.path.isdir(_p):
                        shutil.rmtree(_p, ignore_errors=True)
        except Exception:
            pass

        try:
            with open(os.path.join(cache_dir, "last_out.json"), "w",
                      encoding="utf-8") as _fh:
                json.dump({"dir": os.path.basename(out_dir),
                           "clean_only": bool(getattr(self, "clean_only",
                                                      False)),
                           "ts": int(time.time())}, _fh)
        except Exception:
            pass

        title_skips = self._extract_title_skips_from_path(input_path)
        self._title_skip_patterns = title_skips
        MangaTranslator._title_skip_patterns = title_skips
        MangaTranslator._title_skip_enabled = False

        _local_fix_files = files
        _ch_plan: List[dict] = []
        urls: Optional[List[str]] = None
        if not queue and not self._is_url(input_path):
            paths = []
            if os.path.isdir(input_path):
                paths = sorted((os.path.join(input_path, name) for name in os.listdir(input_path)
                                if not name.startswith(".") and name != "__MACOSX"),
                               key=self._natural_sort_key)
                paths = [path for path in paths if not os.path.isdir(path) or
                         any(os.path.splitext(n)[1].lower() in IMAGE_EXTS for n in os.listdir(path))]
            elif not os.path.isfile(input_path) and re.search(r"[,\n\r\t]", input_path):
                parts = [s.strip().removeprefix("file://") for s in
                         re.split(r"[,\n\r\t]+", input_path) if s.strip()]
                if parts and all(os.path.isfile(path) for path in parts):
                    paths = parts
            chapters = self._chapter_inputs(paths)
            if len(chapters) > 1:
                return self._run_chapter_queue(chapters, output_path, cache_dir, resume)
            if chapters:
                path, _local_fix_files = chapters[0]
                if not _local_fix_files:
                    input_path = path

        if _local_fix_files is not None:
            image_files = _local_fix_files
            print(f"[*] {len(image_files)} فایل محلی انتخاب شد — بدون دانلود.")
        elif (self._is_url(input_path) or (not os.path.exists(input_path) and
                ("," in input_path or "*" in input_path or "\n" in input_path.strip()))):
            urls = self._expand_input_urls(input_path)
            if not urls:
                print("[!] هیچ لینک معتبری پیدا نشد.", file=sys.stderr)
                return

            _probe_urls = [u for u in urls
                           if not (u.lower().startswith("file://")
                                   or self._is_direct_image_url(u)
                                   or _ky_dex_id(u)
                                   or _ky_cached(u))]
            _probe_image = set()
            if _probe_urls and len(urls) > 1:
                try:
                    from concurrent.futures import ThreadPoolExecutor as _TPE

                    def _probe(u: str) -> tuple:
                        try:
                            from urllib.parse import urlparse as _up
                            h = {
                                "User-Agent": (
                                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                                    "Chrome/120.0.0.0 Safari/537.36")}
                            try:
                                _ou = _up(u)
                                h["Referer"] = (
                                    f"{_ou.scheme or 'https'}:"
                                    f"//{_ou.netloc}/")
                            except Exception:
                                pass
                            r = _HTTP_HEAD(u, headers=h, timeout=8,
                                           allow_redirects=True)
                            ct = (r.headers.get("Content-Type") or "").lower()
                            if not ct.startswith("image/"):
                                h["Range"] = "bytes=0-255"
                                r2 = _HTTP_GET(u, headers=h, timeout=8,
                                               stream=True)
                                ct = (r2.headers.get("Content-Type") or "").lower()
                                r2.close()
                            return (u, ct.startswith("image/"))
                        except Exception:
                            return (u, False)

                    with _TPE(max_workers=min(8, len(_probe_urls))) as _ex:
                        for _u, _ok in _ex.map(_probe, _probe_urls):
                            if _ok:
                                _probe_image.add(_u)
                    if _probe_image:
                        print(f"[*] {len(_probe_image)} لینک با چکِ Content-Type "
                              f"«تصویر مستقیم» شناخته شد.")
                except Exception:
                    pass
            all_direct = all(
                self._is_direct_image_url(u) or u in _probe_image for u in urls)
            if (not queue and len(urls) > 1 and not all_direct
                    and os.environ.get("MANGA_LIVE_DIR")
                    and not any(self._is_direct_image_url(u) or u in _probe_image for u in urls)):
                chapters = [(u, None) for u in dict.fromkeys(urls)]
                return self._run_chapter_queue(chapters, output_path, cache_dir, resume)
            if len(urls) == 1:
                print(f"[*] دانلود تصاویر از لینک: {urls[0]}")
                try:
                    image_files = self._download_images_from_url(
                        urls[0], src_dir)
                except Exception as e:
                    print(f"[!] دانلود لینک ناموفق: {str(e)[:160]}",
                          file=sys.stderr)
                    image_files = []
                if not image_files:
                    print("[!] هیچ تصویری از این لینک گرفته نشد — اگر سایت "
                          "لینک‌هایش را قفل می‌کند، فصل را در «مرورگر "
                          "داخلی» باز کن و «استخراج با دانلود» را بزن.",
                          file=sys.stderr)
                    return
            elif all_direct:
                print(f"[*] {len(urls)} تصویر مستقیم — دانلود یک‌جا به عنوان صفحاتِ مستقل...")
                os.makedirs(src_dir, exist_ok=True)
                image_files = []
                headers = {
                    "User-Agent": (
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/120.0.0.0 Safari/537.36"
                    )
                }
                for i, u in enumerate(urls, 1):
                    try:
                        if u.lower().startswith("data:image/"):
                            _dp = MangaTranslator._save_data_image(u, src_dir, i)
                            if _dp:
                                image_files.append(_dp)
                                print(f"    [+] {i}/{len(urls)} base64 ذخیره شد")
                            else:
                                print(f"    [!] base64 نامعتبر ({i}/{len(urls)})")
                            continue
                        _lp = u[7:] if u.lower().startswith("file://") else u
                        if (os.path.isfile(_lp)
                                and os.path.splitext(_lp)[1].lower() in IMAGE_EXTS):
                            _ub = os.path.splitext(os.path.basename(_lp))[0]
                            _ub = re.sub(r'[\\/:*?"<>|]+', "_", _ub).strip("._ ")[:80]
                            _lext = os.path.splitext(_lp)[1].lower()
                            out_file = os.path.join(src_dir, f"{_ub or f'page_{i:03d}'}{_lext}")
                            _kk = 2
                            while (os.path.exists(out_file)
                                   and os.path.getsize(out_file) != os.path.getsize(_lp)):
                                out_file = os.path.join(src_dir, f"{_ub or f'page_{i:03d}'}-{_kk}{_lext}")
                                _kk += 1
                            if not os.path.exists(out_file):
                                shutil.copyfile(_lp, out_file)
                            image_files.append(out_file)
                            print(f"    [+] {i}/{len(urls)} فایل محلی کپی شد")
                            continue
                        if (re.match(r"^[A-Za-z]:[\\/]", u)
                                or u.startswith("\\\\")
                                or (u.startswith("/")
                                    and not u.lower().startswith("//"))):
                            print(f"    [!] فایلِ محلی پیدا نشد: {_lp[:140]}",
                                  file=sys.stderr)
                            continue
                        u = self._normalize_image_url(u)
                        _hu = {
                            "User-Agent": (
                                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                                "AppleWebKit/537.36 (KHTML, like Gecko) "
                                "Chrome/120.0.0.0 Safari/537.36"
                            )}
                        try:
                            from urllib.parse import urlparse as _up2
                            _ou2 = _up2(u)
                            _hu["Referer"] = (
                                f"{_ou2.scheme or 'https'}:"
                                f"//{_ou2.netloc}/")
                        except Exception:
                            pass
                        _ub0 = os.path.splitext(os.path.basename(u.split("?")[0]))[0]
                        _ub0 = re.sub(r'[\\/:*?"<>|]+', "_", _ub0).strip("._ ")[:80]
                        if not re.search(r"\d", _ub0):
                            _ub0 = f"page_{i:03d}"
                        _hit0 = None
                        for _e0 in (".jpg", ".jpeg", ".png", ".webp"):
                            _c0 = os.path.join(src_dir, (_ub0 or f"page_{i:03d}") + _e0)
                            if os.path.isfile(_c0) and os.path.getsize(_c0) > 0:
                                _hit0 = _c0
                                break
                        if _hit0 is not None:
                            image_files.append(_hit0)
                            print(f"    [+] {i}/{len(urls)} از کشِ دانلود")
                            continue
                        r = None
                        try:
                            r = _HTTP_GET(u, headers=_hu, timeout=60)
                            r.raise_for_status()
                        except Exception:
                            r = None
                        if r is None and "Referer" in _hu:
                            try:
                                _hn = dict(_hu)
                                _hn.pop("Referer", None)
                                _hn["Accept"] = (
                                    "image/jpeg,image/png,image/webp,*/*;q=0.8")
                                r = _HTTP_GET(u, headers=_hn, timeout=60)
                                r.raise_for_status()
                            except Exception:
                                r = None
                        if r is None:
                            print(f"    [!] دانلود ناموفق ({u[:90]}…)")
                            continue
                        content = r.content
                        ext = os.path.splitext(u.split("?")[0])[1].lower() or ".jpg"
                        if ext not in IMAGE_EXTS:
                            if content[:3] == b"\xff\xd8\xff":
                                ext = ".jpg"
                            elif content[:8] == b"\x89PNG\r\n\x1a\n":
                                ext = ".png"
                            elif content[:4] == b"RIFF":
                                ext = ".webp"
                            else:
                                ext = ".jpg"
                        test_img, _reblob = MangaTranslator._decode_image_bytes(content)
                        if test_img is None:
                            print(f"    [!] تصویر نامعتبر: {u[:90]}")
                            continue
                        if _reblob is not None:
                            content, ext = _reblob, ".jpg"
                        _ub = os.path.splitext(os.path.basename(u.split("?")[0]))[0]
                        _ub = re.sub(r'[\\/:*?"<>|]+', "_", _ub).strip("._ ")[:80]
                        if not re.search(r"\d", _ub):
                            _ub = f"page_{i:03d}"
                        out_file = os.path.join(src_dir, f"{_ub or f'page_{i:03d}'}{ext}")
                        _kk = 2
                        while (os.path.exists(out_file)
                               and not _same_dl(out_file, content)):
                            out_file = os.path.join(src_dir, f"{_ub or f'page_{i:03d}'}-{_kk}{ext}")
                            _kk += 1
                        if not os.path.exists(out_file):
                            with open(out_file, "wb") as f:
                                f.write(content)
                        image_files.append(out_file)
                        print(f"    [+] {i}/{len(urls)} ذخیره شد")
                    except Exception as e:
                        print(f"    [!] دانلود ناموفق ({u[:80]}…): {e}")
                if not image_files:
                    print("[!] هیچ تصویری دانلود نشد.", file=sys.stderr)
                    return
            else:
                print(f"[*] {len(urls)} لینک فصل — اول دانلودِ همهٔ تصاویر، "
                      f"بعد استخراج/پاکسازی/ترجمهٔ یک‌جا…")
                try:
                    _ch_sig = self._chapter_pipeline_sig(
                        MangaTranslator._trans_sig_of(
                            provider=getattr(self, "provider", ""),
                            model=getattr(self, "model_name_raw",
                                          getattr(self, "model_name", "")),
                            api_base=getattr(self, "api_base", ""),
                            prompt_mode=getattr(self, "prompt_mode",
                                                "professional"),
                            instruction=(getattr(self, "custom_instruction", "")
                                         or ""),
                            fake=bool(getattr(self, "fake_translate", False)),
                            temperature=float(getattr(self,
                                                      "translation_temperature",
                                                      0.7) or 0.7),
                            top_p=float(getattr(self, "translation_top_p",
                                                0.9) or 0.9),
                            deep_thinking=bool(getattr(self, "deep_thinking",
                                                       True)),
                            safety_settings=bool(getattr(self,
                                                         "safety_settings",
                                                         False)),
                            max_tokens=getattr(self, "max_output_tokens",
                                               None),
                            brief=bool(getattr(self, "story_brief_enabled",
                                               False)),
                            glossary_sig=MangaTranslator._glossary_sig_of(
                                getattr(self, "_name_glossary", None) or {}),
                        ))
                except Exception:
                    _ch_sig = ""
                _ch_store_on = (bool(_ch_sig)
                                and MangaTranslator._chapter_store_max() > 0
                                and not bool(getattr(self, "translate_retranslate",
                                                     False))
                                and not bool(getattr(self, "debug", False)))
                os.makedirs(src_dir, exist_ok=True)
                image_files = []
                _seen_ch: set = set()
                for i, url in enumerate(urls, 1):
                    if stop_requested():
                        raise JobCancelled("لغو توسط کاربر")
                    print(f"\n{'='*60}")
                    print(f"[فصل {i}/{len(urls)}] {url}")
                    print(f"{'='*60}")
                    _hit_pages = None
                    if _ch_store_on:
                        try:
                            _hit_pages = MangaTranslator._chapter_store_get(
                                url, _ch_sig)
                        except Exception:
                            _hit_pages = None
                    if _hit_pages is not None:
                        print(f"    [✓] این فصل قبلاً کامل پردازش شده — "
                              f"{len(_hit_pages)} صفحه از انبارِ فصلها "
                              f"(بدونِ دانلود/استخراج/ترجمه).")
                        _ch_plan.append({"kind": "store", "url": url,
                                         "pages": _hit_pages})
                        continue
                    try:
                        files_i = self._download_images_from_url(
                            url, src_dir, shared_seen=_seen_ch)
                    except Exception as e:
                        print(f"[!] دانلود لینک {i} ناموفق: {str(e)[:120]}")
                        files_i = []
                    if not files_i:
                        print(f"[!] لینک {i}: هیچ تصویری دانلود نشد — رد شد.")
                        continue
                    _ch_files_i: List[str] = []
                    for j, fsrc in enumerate(files_i, 1):
                        _nb = f"{i:02d}_{j:03d}_" + os.path.splitext(os.path.basename(fsrc))[0]
                        _nb = re.sub(r'[\\/:*?"<>|]+', "_", _nb).strip("._ ")[:100] \
                            or f"link{i:02d}_page_{j:03d}"
                        _ext = os.path.splitext(fsrc)[1].lower() or ".jpg"
                        out_file = os.path.join(src_dir, f"{_nb}{_ext}")
                        try:
                            _fsrc_t = os.path.getmtime(fsrc)
                        except Exception:
                            _fsrc_t = 0.0
                        _dup_ok = False
                        try:
                            if (os.path.exists(out_file)
                                    and os.path.abspath(out_file) != os.path.abspath(fsrc)
                                    and os.path.getsize(out_file) == os.path.getsize(fsrc)):
                                with open(out_file, "rb") as _fa, open(fsrc, "rb") as _fb:
                                    _dup_ok = (_fa.read(4096) == _fb.read(4096))
                        except Exception:
                            _dup_ok = False
                        if _dup_ok:
                            if _fsrc_t >= _t_run:
                                try:
                                    os.remove(fsrc)
                                except Exception:
                                    pass
                            image_files.append(out_file)
                            _ch_files_i.append(out_file)
                            continue
                        _k = 2
                        while (os.path.exists(out_file)
                               and os.path.abspath(out_file) != os.path.abspath(fsrc)):
                            out_file = os.path.join(src_dir, f"{_nb}-{_k}{_ext}")
                            _k += 1
                        try:
                            if os.path.abspath(out_file) != os.path.abspath(fsrc):
                                shutil.move(fsrc, out_file)
                        except Exception:
                            out_file = fsrc
                        image_files.append(out_file)
                        _ch_files_i.append(out_file)
                    print(f"    [+] لینک {i}: {len(files_i)} تصویر آماده "
                          f"(مجموع: {len(image_files)})")
                    if _ch_files_i:
                        _ch_files_i.sort(key=MangaTranslator._natural_sort_key)
                        _ch_plan.append({"kind": "new", "url": url,
                                         "files": _ch_files_i,
                                         "sig": _ch_sig})
                if not image_files and not any(
                        _p.get("kind") == "store" for _p in _ch_plan):
                    print("[!] هیچ تصویری دانلود نشد.", file=sys.stderr)
                    return
                if image_files:
                    image_files.sort(key=MangaTranslator._natural_sort_key)
                _n_from_store = sum(len(_p.get("pages") or [])
                                    for _p in _ch_plan
                                    if _p.get("kind") == "store")
                print(f"[✓] آماده‌شده: {len(image_files)} تصویرِ تازه"
                      + (f" + {_n_from_store} صفحه از انبارِ فصلها"
                         if _n_from_store else "")
                      + " → شروعِ استخراج/پاکسازی/ترجمه…")

        elif input_path.lower().endswith((".zip", ".cbz")):
            print(f"[*] استخراج فایل zip: {input_path}")
            image_files = self._extract_zip(input_path, src_dir)
            if not queue:
                folders = {}
                for path in image_files:
                    folders.setdefault(os.path.dirname(path), []).append(path)
                if len(folders) > 1:
                    chapters = sorted(folders.items(), key=lambda pair: self._natural_sort_key(pair[0]))
                    return self._run_chapter_queue(chapters, output_path, cache_dir, resume)
        elif input_path.lower().endswith(".pdf"):
            print(f"[*] استخراج صفحات از PDF: {input_path}")
            image_files = self._pdf_to_images(input_path, src_dir)
        elif os.path.isdir(input_path):
            image_files = sorted(
                (f for f in glob.glob(os.path.join(input_path, "*"))
                 if os.path.splitext(f)[1].lower() in IMAGE_EXTS),
                key=MangaTranslator._natural_sort_key,
            )
        elif os.path.isfile(input_path) and os.path.splitext(input_path)[1].lower() in IMAGE_EXTS:
            image_files = [input_path]
        else:
            raise ValueError(f"نوع ورودی پشتیبانی نمی‌شه: {input_path}")

        if not image_files:
            if any(_p.get("kind") == "store" for _p in _ch_plan):
                pass
            else:
                print("[!] هیچ تصویری برای پردازش پیدا نشد.", file=sys.stderr)
                return

        _norm_files: List[str] = []
        _pre_norm_files = list(image_files)
        for _f in image_files:
            _nf = MangaTranslator._normalize_input_image_file(_f, src_dir)
            if _nf != _f:
                print(f"    [~] {os.path.basename(_f)} کدکِ گوشی نداشت → "
                      f"به JPG تبدیل شد: {os.path.basename(_nf)}")
            _norm_files.append(_nf)
        if _norm_files:
            image_files = _norm_files
            _norm_map_paths = dict(zip(_pre_norm_files, _norm_files))
            for _pl in _ch_plan:
                if _pl.get("kind") == "new" and _pl.get("files"):
                    _pl["files"] = [
                        _norm_map_paths.get(f, f) for f in _pl["files"]]

        if len(image_files) >= 1:
            widths: List[int] = []
            valid_files: List[str] = []
            for f in image_files:
                _w_hdr = 0
                try:
                    with Image.open(f) as _pim:
                        _w_hdr = int(_pim.size[0])
                except Exception:
                    _w_hdr = 0
                if _w_hdr <= 0:
                    im0 = cv2.imread(f)
                    if im0 is None:
                        continue
                    _w_hdr = int(im0.shape[1])
                    del im0
                widths.append(_w_hdr)
                valid_files.append(f)
            if valid_files:
                wmap = dict(enumerate(widths))
                cap = self.max_output_width if self.max_output_width and self.max_output_width > 0 else 0
                if cap:
                    for i in list(wmap.keys()):
                        if wmap[i] > cap:
                            wmap[i] = cap
                norm_dir = os.path.join(cache_dir, "normalized")
                os.makedirs(norm_dir, exist_ok=True)
                _norm_map_path = os.path.join(norm_dir, "map.json")
                _norm_map: Dict[str, str] = {}
                try:
                    with open(_norm_map_path, encoding="utf-8") as _fh:
                        _norm_map = {str(k): str(v) for k, v in
                                     (json.load(_fh) or {}).items()}
                except Exception:
                    _norm_map = {}
                normalized_files = []
                changed = 0
                _reused_norm = 0
                _norm_dirty = False
                cluster_summary: Dict[int, int] = {}
                _norm_pairs: List[Tuple[str, str]] = []
                for i, f in enumerate(valid_files):
                    _key_n = None
                    try:
                        _key_n = f"{os.path.basename(f)}|{os.path.getsize(f)}"
                    except Exception:
                        _key_n = None
                    if _key_n and _key_n in _norm_map:
                        _cand_n = os.path.join(norm_dir, _norm_map[_key_n])
                        if os.path.isfile(_cand_n):
                            normalized_files.append(_cand_n)
                            _norm_pairs.append((f, _cand_n))
                            _reused_norm += 1
                            continue
                    orig_w = widths[i]
                    tw = wmap.get(i, orig_w)
                    cluster_summary[tw] = cluster_summary.get(tw, 0) + 1
                    if orig_w == tw:
                        normalized_files.append(f)
                        _norm_pairs.append((f, f))
                        continue
                    im = MangaTranslator._imread_any(f)
                    if im is None:
                        continue
                    im = self._normalize_page_width(im, target_w=tw)
                    if im.shape[1] != orig_w:
                        changed += 1
                    ext_n = ".png" if im.shape[0] > 65000 else ".jpg"
                    _nb = os.path.splitext(os.path.basename(f))[0]
                    _nb = re.sub(r'[\\/:*?"<>|]+', "_", _nb).strip() or f"page_{i+1:03d}"
                    out_n = os.path.join(norm_dir, f"{_nb}{ext_n}")
                    _k = 2
                    while os.path.exists(out_n):
                        out_n = os.path.join(norm_dir, f"{_nb}-{_k}{ext_n}")
                        _k += 1
                    self._write_image(im, out_n, quality=96)
                    if _key_n:
                        _norm_map[_key_n] = os.path.basename(out_n)
                        _norm_dirty = True
                    normalized_files.append(out_n)
                    _norm_pairs.append((f, out_n))
                if _norm_dirty:
                    try:
                        with open(_norm_map_path, "w", encoding="utf-8") as _fh:
                            json.dump(_norm_map, _fh, ensure_ascii=False)
                    except Exception:
                        pass
                if normalized_files:
                    image_files = normalized_files
                    groups = ", ".join(f"{w}px×{c}" for w, c in sorted(cluster_summary.items()))
                    print(
                        f"[*] نرمال‌سازی عرض هوشمند: {changed}/{len(normalized_files)} صفحه تغییر کرد | "
                        f"خوشه‌ها: {groups}"
                        + (f" (سقف={cap}px)" if cap else "")
                        + (f" | {_reused_norm} صفحه از کشِ نرمال‌سازی"
                           if _reused_norm else "")
                    )
                    _vmap = dict(_norm_pairs)
                    for _pl in _ch_plan:
                        if _pl.get("kind") == "new" and _pl.get("files"):
                            _pl["files"] = [
                                _vmap[f] for f in _pl["files"]
                                if f in _vmap]

        # Only uncertain boundaries within one chapter need a second check.
        _uncertain = set()
        try:
            _strip_h = self._strip_target_height()
            _strip_dir = os.path.join(cache_dir, f"adaptive{_strip_h}")
            os.makedirs(_strip_dir, exist_ok=True)
            def _make_strips(files, tag):
                out = []
                # Widths within 100px count as one (800 ~ 900): cluster
                # them to the most common width so strips are uniform.
                _widths = []
                for _f in files:
                    try:
                        with Image.open(_f) as _pim:
                            _widths.append(int(_pim.size[0]))
                    except Exception:
                        _widths.append(0)
                _clusters = []
                for _w in sorted({w for w in _widths if w > 0}):
                    if _clusters and _w - _clusters[-1][0] <= 100:
                        _clusters[-1].append(_w)
                    else:
                        _clusters.append([_w])
                _common = {}
                for _cl in _clusters:
                    _best = max(_cl, key=lambda w: _widths.count(w))
                    for _w in _cl:
                        _common[_w] = _best
                def images():
                    for f in files:
                        _raise_if_stop()
                        im = self._imread_any(f)
                        if im is None:
                            raise ValueError(f"تصویر خوانده نشد: {os.path.basename(f)}")
                        width = _common.get(im.shape[1], im.shape[1])
                        if im.shape[1] != width:
                            im = cv2.resize(im, (width, max(1, round(
                                im.shape[0] * width / im.shape[1]))))
                        yield im

                previous_safe = True
                for im, safe in self._chapter_strips(images(), _strip_h):
                    path = os.path.join(_strip_dir, f"{tag}_{len(out):04d}.jpg")
                    self._write_image(im, path, quality=96)
                    if not previous_safe:
                        _uncertain.add(path)
                    previous_safe = safe
                    out.append(path)
                return out
            _new_files = []
            _planned = [pl for pl in _ch_plan
                        if pl.get("kind") == "new" and pl.get("files")]
            if _planned:
                _orig_planned = {f for pl in _planned for f in pl["files"]}
                _updates = []
                for _ci, _pl in enumerate(_planned):
                    _strips = _make_strips(_pl["files"], f"ch{_ci}")
                    _updates.append((_pl, _strips))
                    _new_files.extend(_strips)
                _rest = [f for f in image_files if f not in _orig_planned]
                if _rest:
                    _new_files.extend(_make_strips(_rest, "rest"))
                for _pl, _strips in _updates:
                    _pl["files"] = _strips
            else:
                _new_files = _make_strips(image_files, "all")
            if _new_files:
                print(f"[*] ارتفاع هدف نوار {_strip_h}px: "
                      f"{len(image_files)} صفحه → {len(_new_files)} نوار")
                image_files = _new_files
        except JobCancelled:
            raise
        except Exception as _se:
            print(f"[!] برش نوار انجام نشد، ادامه با صفحه‌ها: {_se}")
            _uncertain = set(image_files[1:])
            for _pl in _ch_plan:
                if _pl.get("files"):
                    _uncertain.discard(_pl["files"][0])

        _live_total_write(offset + len(image_files), queue)
        starts = set(image_files) - _uncertain
        _index = {f: i for i, f in enumerate(image_files)}
        _heights = {}

        def _read_source(path):
            im = self._imread_any(path)
            i = _index.get(path)
            if im is None or i not in _edges:
                return im
            _heights[i] = len(im)
            other = self._imread_any(image_files[i+1])
            bottom = max(b for _, _, _, b in _edges[i])
            depth = max(bottom, min(480, round(im.shape[1]*.45)))
            return np.concatenate((im, other[:depth]), axis=0)

        def _original(i, im):
            if i not in _heights or im is None:
                return im
            h = _heights[i]
            view = im[:h]
            if isinstance(view, _DebugPageVis):
                view.ovl = getattr(im, "ovl", None)
                if getattr(im, "base", None) is not None:
                    view.base = im.base[:h]
            return view

        extract_dir = os.path.join(cache_dir, "extract")

        def _files_fingerprint(files):
            import hashlib as _hl
            try:
                h = _hl.sha256()
                h.update(("ver=" + str(APP_VER) + "\n").encode("utf-8", "ignore"))
                h.update((self._ocr_cache_tag() + "\n").encode())
                try:
                    h.update(("langs=" + ",".join(sorted(str(x) for x in (
                        getattr(self, "ocr_langs", None) or []))) + "\n"
                    ).encode("utf-8", "ignore"))
                except Exception:
                    pass
                h.update(("detconf=%.3f\n" % float(
                    getattr(self, "det_confidence", 0.16) or 0.16)).encode())
                h.update(("twopass=%d\n" % (
                    1 if getattr(self, "two_pass_ocr", True) else 0)).encode())
                h.update(repr((self.repair_page_seams, [i for i,f in enumerate(files)
                                                       if f in starts])).encode())
                for f in files:
                    try:
                        st = os.stat(f)
                        h.update(("%s|%d|" % (
                            os.path.basename(f), st.st_size)
                        ).encode("utf-8", "ignore"))
                        with open(f, "rb") as _fh:
                            h.update(_fh.read(524288))
                        h.update(b"\n")
                    except Exception:
                        h.update((os.path.basename(f) + "|?\n"
                        ).encode("utf-8", "ignore"))
                return h.hexdigest()[:16]
            except Exception:
                return ""

        _fp_new = _files_fingerprint(image_files)
        # Cache the geometry with the ordered input, never a finished translation.
        _geometry = os.path.join(cache_dir, "boundaries.json")
        _edges = None
        if resume and _fp_new and os.path.isfile(_geometry):
            try:
                with open(_geometry, encoding="utf-8") as fh:
                    data = json.load(fh)
                if data["fp"] == _fp_new:
                    _edges = {int(i): rects for i, rects in data["edges"].items()}
            except (OSError, ValueError, KeyError, TypeError):
                pass
        if _edges is None:
            _start_scan = time.monotonic()
            _edges = self._boundary_context(image_files, starts) if _uncertain else {}
            print(f"[TIME] boundaries={time.monotonic()-_start_scan:.2f}s")
            try:
                with open(_geometry, "w", encoding="utf-8") as fh:
                    json.dump({"fp": _fp_new, "edges": _edges}, fh)
            except OSError:
                pass
        print(f"[*] {len(image_files)} صفحهٔ مستقل، {len(_edges)} مرز با متن یا حباب")
        _fp_path = os.path.join(cache_dir, "input.json")
        _fp_old = ""
        try:
            with open(_fp_path, encoding="utf-8") as _fh:
                _fp_old = str((json.load(_fh) or {}).get("fp") or "")
        except Exception:
            _fp_old = ""
        if _fp_new and _fp_old and _fp_new != _fp_old:
            print("[*] ورودی/تنظیمات تغییر کرد — استخراج از اول.")
            shutil.rmtree(os.path.join(cache_dir, "extract"),
                          ignore_errors=True)
            try:
                for _n in os.listdir(cache_dir):
                    if (_n == "out" or _n.startswith("out_")
                            or _n.startswith(("clean", "edges_"))):
                        shutil.rmtree(os.path.join(cache_dir, _n),
                                      ignore_errors=True)
            except Exception:
                pass
            try:
                os.remove(os.path.join(cache_dir, "trans.json"))
            except Exception:
                pass
        try:
            with open(_fp_path, "w", encoding="utf-8") as _fh:
                json.dump({"fp": _fp_new, "dl": _dl_new}, _fh)
        except Exception:
            pass

        _sig_cur = MangaTranslator._trans_sig_of(
            provider=getattr(self, "provider", ""),
            model=getattr(self, "model_name_raw",
                          getattr(self, "model_name", "")),
            api_base=getattr(self, "api_base", ""),
            prompt_mode=getattr(self, "prompt_mode", "professional"),
            instruction=(getattr(self, "custom_instruction", "") or ""),
            fake=bool(getattr(self, "fake_translate", False)),
            temperature=float(getattr(self, "translation_temperature", 0.7) or 0.7),
            top_p=float(getattr(self, "translation_top_p", 0.9) or 0.9),
            deep_thinking=bool(getattr(self, "deep_thinking", True)),
            safety_settings=bool(getattr(self, "safety_settings", False)),
            max_tokens=getattr(self, "max_output_tokens", None),
            brief=bool(getattr(self, "story_brief_enabled", False)),
            glossary_sig=MangaTranslator._glossary_sig_of(
                getattr(self, "_name_glossary", None) or {}),
        )
        _state_path = os.path.join(cache_dir, "state.json")
        _sig_prev = ""
        _fake_prev = None
        _target_changed = False
        try:
            with open(_state_path, encoding="utf-8") as _fh:
                _st_j = json.load(_fh) or {}
            _sig_prev = str(_st_j.get("trans_sig") or "")
            _target_changed = _st_j.get("target", "fa") != getattr(self, "target_lang", "fa")
            _fake_prev = _st_j.get("fake")
            if _fake_prev is not None:
                _fake_prev = bool(_fake_prev)
        except Exception:
            pass
        _trans_store_path = os.path.join(cache_dir, "trans.json")
        _done_pages_path = os.path.join(cache_dir, "done_pages.json")
        _preview_dir = os.path.join(cache_dir, "preview" + cache_tag)
        _trans_store: Dict[str, dict] = {"sig": _sig_cur, "items": {}}
        _done_pages: Dict[str, dict] = {}
        _trans_store_lock = threading.Lock()
        _fake_toggled = (_fake_prev is not None
                         and _fake_prev != bool(getattr(self, "fake_translate", False)))
        _fresh_translate = (bool(getattr(self, "translate_retranslate", False))
                            or _fake_toggled or _target_changed)
        if _fake_toggled:
            print("[*] حالتِ تست عوض شد — ترجمه‌ها با حالتِ تازه از نو "
                  "ساخته میشوند (استخراج/پاکسازی از کش می‌ماند).")
        if _fresh_translate:
            if not _fake_toggled:
                print("[*] «از اول ترجمه کن» — ترجمه‌های قبلی پاک و همهٔ "
                      "حباب‌ها از نو ترجمه میشوند (استخراج/پاکسازی از کش "
                      "می‌ماند).")
            for _rmp in (_trans_store_path, _done_pages_path):
                try:
                    os.remove(_rmp)
                except Exception:
                    pass
            shutil.rmtree(_preview_dir, ignore_errors=True)
            try:
                for _n in os.listdir(cache_dir):
                    if ((_n == "out" or _n.startswith("out_"))
                            and not _n.endswith("_cleanonly")):
                        shutil.rmtree(os.path.join(cache_dir, _n),
                                      ignore_errors=True)
            except Exception:
                pass
        elif _sig_prev and _sig_cur and _sig_prev != _sig_cur:
            print("[*] مدل/پرامپتِ ترجمه عوض شد — حالتِ ادامه: حباب‌های "
                  "ترجمه‌شده سرِ جایشان می‌مانند و فقط مانده‌ها با مدلِ "
                  "جدید ترجمه میشوند.")
        _trans_apply = False
        if resume and os.path.isfile(_trans_store_path):
            try:
                with open(_trans_store_path, encoding="utf-8") as _fh:
                    _ts_j = json.load(_fh) or {}
                _ts_items = _ts_j.get("items") or {}
                if _ts_items:
                    _trans_store["items"] = {str(k): dict(v) for k, v in
                                             _ts_items.items()}
                    _trans_apply = True
                    print(f"[*] {len(_trans_store['items'])} ترجمهٔ ذخیرهشده "
                          f"از کش برگشت (ادامه از همان‌جا).")
            except Exception:
                pass
        if resume and os.path.isfile(_done_pages_path):
            try:
                with open(_done_pages_path, encoding="utf-8") as _fh:
                    _dp_j = json.load(_fh) or {}
                if isinstance(_dp_j, dict):
                    _done_pages = {str(k): dict(v) for k, v in _dp_j.items()
                                   if isinstance(v, dict)}
            except Exception:
                pass
        if (_sig_cur and not getattr(self, "clean_only", False)):
            try:
                with open(_state_path, "w", encoding="utf-8") as _fh:
                    json.dump({"trans_sig": _sig_cur, "target": getattr(self, "target_lang", "fa"),
                               "fake": bool(getattr(self, "fake_translate", False)),
                               "ts": int(time.time())}, _fh)
            except Exception:
                pass

        def _tkey(page_i: int, idx: int, src: str) -> str:
            import hashlib as _hl
            _h = _hl.sha256((src or "").encode("utf-8", "ignore")).hexdigest()[:10]
            return f"p{page_i}_i{idx}_{_h}"

        def _atomic_json_write(path: str, data) -> None:
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as _fh:
                json.dump(data, _fh, ensure_ascii=False)
            os.replace(tmp, path)

        def _trans_store_save(regions) -> None:
            try:
                _upd = {}
                for _r in (regions or []):
                    _k = getattr(_r, "_tkey", None)
                    _t = (getattr(_r, "translated_text", "") or "").strip()
                    if not _k or not _t:
                        continue
                    if self._is_censored_translation(_t) or self._is_json_garbage_text(_t):
                        continue
                    _upd[_k] = {"t": _t,
                                "s": (getattr(_r, "bubble_style", "") or "")}
                if not _upd:
                    return
                with _trans_store_lock:
                    _trans_store["items"].update(_upd)
                    _items = dict(_trans_store["items"])
                    _atomic_json_write(
                        _trans_store_path, {"sig": _sig_cur, "items": _items})
            except Exception:
                pass

        self._on_partial_save = _trans_store_save

        def _done_page_mark(page_i: int, complete: bool) -> None:
            try:
                with _trans_store_lock:
                    _done_pages[str(page_i)] = {"complete": bool(complete)}
                    _atomic_json_write(_done_pages_path, _done_pages)
            except Exception:
                pass

        processed_files = []
        skipped = 0
        page_ext = "." + (self.img_format or "webp").lstrip(".")
        if page_ext == ".jpeg":
            page_ext = ".jpg"

        _dbg_pages_dir = os.path.join(cache_dir, "debug" + cache_tag)
        if queue:
            out_dir, _dbg_pages_dir = queue["out"], queue["debug"]

        def _dbg_file_of(_of: str) -> str:
            return os.path.join(
                _dbg_pages_dir,
                os.path.splitext(os.path.basename(_of))[0]
                + "_debug" + page_ext)

        def _live_dbg_from_files(page_i: int, out_file: str) -> None:
            try:
                if not getattr(self, "debug", False):
                    return
                if not os.environ.get("MANGA_LIVE_DEBUG_DIR"):
                    return
                _dp = _dbg_file_of(out_file)
                if os.path.isfile(_dp):
                    _vis = MangaTranslator._imread_any(_dp)
                    if _vis is None:
                        return
                    _ovl = None
                    _jp = os.path.splitext(_dp)[0] + ".json"
                    try:
                        with open(_jp, encoding="utf-8") as _jf:
                            _ovl = json.load(_jf)
                    except Exception:
                        _ovl = None
                    _base = None
                    _bp = os.path.join(
                        _dbg_pages_dir,
                        os.path.splitext(os.path.basename(out_file))[0]
                        + "_base" + page_ext)
                    if os.path.isfile(_bp):
                        _base = MangaTranslator._imread_any(_bp)
                    if _ovl is None or _base is None:
                        return
                    _v = _vis.view(_DebugPageVis)
                    _v.ovl = _ovl
                    _v.base = _base
                    _live_dump(_original(page_i, _v), dbg=True, slot=live_slot(page_i))
                    return
                _src = _src_of_page.get(page_i)
                _img = None
                if _src and os.path.isfile(_src):
                    _img = MangaTranslator._imread_any(_src)
                if _img is None:
                    _of_i = os.path.join(out_dir, os.path.splitext(
                        os.path.basename(out_file))[0] + page_ext)
                    if os.path.isfile(_of_i):
                        _img = MangaTranslator._imread_any(_of_i)
                if _img is None:
                    return
                _h, _w = _img.shape[:2]
                _v = _img.view(_DebugPageVis)
                _v.ovl = {"size": [int(_w), int(_h)],
                          "det": [], "pdet": [], "rec": []}
                _v.base = _img
                _live_dump(_original(page_i, _v), dbg=True, slot=live_slot(page_i))
            except Exception:
                pass

        # Either page may finish first. Keep the unmodified lower-page render
        # and the continuation independently, including during retries.
        _edge_lock = threading.Lock()
        _edge_dir = os.path.join(cache_dir, "edges_" + os.path.basename(out_dir))
        _edge_bases = {}
        _edge_ready = set()

        def _edge_file(i, kind):
            return os.path.join(_edge_dir, f"{i:04d}-{kind}.png")

        def _store_edge(i, kind, pixels):
            # Internal pixels must not go through output scaling or lossy encoding.
            ok, data = cv2.imencode(".png", pixels, [cv2.IMWRITE_PNG_COMPRESSION, 1])
            if not ok:
                raise IOError("ذخیرهٔ لبهٔ تصویر انجام نشد")
            data.tofile(_edge_file(i, kind))

        def _write_page(i, arr, path, final=True):
            if i not in _edges and i-1 not in _edges:
                return self._write_image(arr, path, final=final)
            os.makedirs(_edge_dir, exist_ok=True)
            with _edge_lock:
                def apply(j, base):
                    if j-1 in _edge_ready:
                        patch = self._imread_any(_edge_file(j-1, "tail"))
                        if patch is not None:
                            for x, _, right, bottom in _edges[j-1]:
                                base[:bottom, x:right] = patch[:bottom, x:right]
                    return base

                base = _original(i, arr).copy()
                if i-1 in _edges and final:
                    _store_edge(i, "base", base)
                    _edge_bases[i] = path
                if i in _edges:
                    tail = arr[_heights[i]:]
                    if final:
                        _store_edge(i, "tail", tail)
                        _edge_ready.add(i)
                        if i+1 in _edge_bases:
                            dest = _edge_bases[i+1]
                            next_base = self._imread_any(_edge_file(i+1, "base"))
                            if next_base is not None:
                                self._write_image(apply(i+1, next_base), dest, final=True)
                                _live_page_dump(dest, key=dest, slot=live_slot(i + 1))
                self._write_image(apply(i, base), path, final=final)

        def _out_page_truly_complete(page_i: int, out_file: str) -> bool:
            if not (resume and os.path.isfile(out_file)):
                return False
            if page_i in _edges and not os.path.isfile(_edge_file(page_i, "tail")):
                return False
            if page_i-1 in _edges and not os.path.isfile(_edge_file(page_i, "base")):
                return False
            if getattr(self, "clean_only", False) or getattr(self, "fake_translate", False):
                return True
            _dp_ent = _done_pages.get(str(page_i))
            if isinstance(_dp_ent, dict):
                return bool(_dp_ent.get("complete"))
            if os.path.isfile(_done_pages_path):
                return False
            _ex_p = os.path.join(extract_dir, f"page_{page_i:04d}.json")
            if not os.path.isfile(_ex_p):
                return False
            try:
                with open(_ex_p, encoding="utf-8") as _fh:
                    _cd = json.load(_fh) or {}
                _regs_c = _cd.get("regions") or []
                for _ri_c, _rc_d in enumerate(_regs_c):
                    if str(_rc_d.get("kind") or "") != "dialogue":
                        continue
                    _st_c = str(_rc_d.get("source_text") or "").strip()
                    if not _st_c or not source_has_letters(_st_c):
                        continue
                    _tr_c = str(_rc_d.get("translated_text") or "").strip()
                    _it_c = _trans_store["items"].get(_tkey(page_i, _ri_c, _st_c))
                    _tr_s = str((_it_c or {}).get("t") or "").strip()
                    if not (_tr_c or _tr_s):
                        return False
            except Exception:
                return False
            return True

        pending = []
        _reader_live = os.environ.get("MANGA_LIVE_DIR")
        if _reader_live:
            from manga_sections import reader_review as _review
        _src_of_page: Dict[int, str] = {}
        _page_of_src: Dict[str, int] = {}
        _page_status: Dict[int, str] = {}
        for page_i, f in enumerate(image_files):
            _live_original(f, live_slot(page_i))
            _src_of_page[page_i] = f
            _page_of_src[f] = page_i
            _base_f = os.path.splitext(os.path.basename(f))[0]
            out_file = os.path.join(out_dir, f"{live_slot(page_i):04d}_{_base_f}{page_ext}")
            _dbg_pending = (bool(getattr(self, "debug", False))
                            and not os.path.isfile(_dbg_file_of(out_file)))
            if resume and os.path.isfile(out_file) and not _dbg_pending:
                if _out_page_truly_complete(page_i, out_file):
                    if page_i in _edges:
                        _edge_ready.add(page_i)
                    if page_i-1 in _edges:
                        _edge_bases[page_i] = out_file
                    processed_files.append(out_file)
                    if _reader_live:
                        _review.record(_reader_live, live_slot(page_i), out_file)
                    _page_status[page_i] = "done"
                    skipped += 1
                    try:
                        _live_page_dump(out_file, key=out_file, slot=live_slot(page_i))
                    except Exception:
                        pass
                    try:
                        _live_dbg_from_files(page_i, out_file)
                    except Exception:
                        pass
                    continue
                try:
                    os.remove(out_file)
                except Exception:
                    pass
            pending.append((page_i, f, out_file))

        if skipped:
            print(f"[*] {skipped} صفحه از کش (resume).")

        # Short jobs often finish with flat fills before native model startup.
        # These use lazy loading only if a region actually needs LaMa.
        try:
            if len(pending) >= 1 and not getattr(self, "clean_only", False):
                self.preload_lama_async()
        except Exception:
            pass
        try:
            print(f"[TIME] startup={time.time() - _t_run:.1f}s "
                  f"(اماده‌سازی تا اولین صفحه)", flush=True)
        except Exception:
            pass

        _unreadable_streak = {"n": 0}

        def _prefetch_det_one(it):
            _pi, _pf, _pof = it
            try:
                if resume and os.path.isfile(os.path.join(extract_dir, f"page_{_pi:04d}.json")):
                    return None
                _im = _read_source(_pf)
                if _im is None or self._is_mostly_blank(_im):
                    return (_im, None)
                _bx = self.det.detect(_im) if self.det is not None else None
                return (_im, _bx)
            except Exception:
                return None

        _det_ahead_pool = {"p": None}
        _det_ahead_futs = {}
        _pos_of_page = {it[0]: idx for idx, it in enumerate(pending)}

        def _extract_one(item):
            page_i, f, out_file = item
            _raise_if_stop()
            _t_ext = time.time()
            image = None
            _pre_boxes = None
            _fut_cur = _det_ahead_futs.pop(page_i, None)
            if _fut_cur is not None:
                try:
                    _pf_res = _fut_cur.result()
                    if _pf_res is not None:
                        image, _pre_boxes = _pf_res
                except Exception:
                    image, _pre_boxes = None, None
            if _det_ahead_pool["p"] is not None:
                _cur_pos = _pos_of_page.get(page_i, -1)
                _nxt_pos = _cur_pos + 1
                if 0 <= _nxt_pos < len(pending):
                    _nxt_it = pending[_nxt_pos]
                    if _nxt_it[0] not in _det_ahead_futs:
                        try:
                            _det_ahead_futs[_nxt_it[0]] = _det_ahead_pool["p"].submit(
                                _prefetch_det_one, _nxt_it)
                        except Exception:
                            pass
            if page_i == 0:
                if getattr(self, "_ocr_img_parallel", False):
                    MangaTranslator._title_tls.on = True
                else:
                    MangaTranslator._title_skip_enabled = True
            _ex_cache = os.path.join(extract_dir, f"page_{page_i:04d}.json")
            _ex_size = -1
            try:
                _ex_size = os.path.getsize(f)
            except Exception:
                _ex_size = -1
            if resume and os.path.isfile(_ex_cache):
                try:
                    with open(_ex_cache, encoding="utf-8") as _fh:
                        _cdata = json.load(_fh)
                    if int(_cdata.get("src_size") or -2) == _ex_size:
                        image = _read_source(f)
                        if image is not None:
                            regions = [
                                MangaTranslator._region_from_cache(d)
                                for d in (_cdata.get("regions") or [])
                            ]
                            _dbg = None
                            _ovl = _cdata.get("ovl")
                            if _ovl:
                                try:
                                    _dbg = image.view(_DebugPageVis)
                                    _dbg.ovl = _ovl
                                    _dbg.base = image
                                except Exception:
                                    _dbg = None
                            _ctx_put(page_i, {
                                "boxes": _ctx_boxes_from_regions(regions),
                                "quads": _ctx_quads_from_ovl(_ovl),
                            })
                            _n_hit = 0
                            if _trans_apply and regions:
                                for _ii, _r in enumerate(regions):
                                    if getattr(_r, "kind", "") != "dialogue":
                                        continue
                                    _src_t = (_r.source_text or "").strip()
                                    if not _src_t:
                                        continue
                                    _it = _trans_store["items"].get(
                                        _tkey(page_i, _ii, _src_t))
                                    if not _it:
                                        continue
                                    try:
                                        _t_val = str(_it.get("t") or "").strip()
                                        if (_t_val
                                                and not self._is_json_garbage_text(_t_val)
                                                and not self._is_censored_translation(_t_val)):
                                            _r.translated_text = _t_val
                                            _n_hit += 1
                                    except Exception:
                                        continue
                            _hit_note = (f" + {_n_hit} حباب از کشِ ترجمه"
                                         if _n_hit else "")
                            try:
                                self._classify_balloon_tones(image, regions)
                            except Exception:
                                pass
                            print(f"[*] {os.path.basename(f)} — از کشِ "
                                  f"استخراج (ادامه){_hit_note}")
                            return page_i, out_file, image, regions, _dbg
                except Exception:
                    pass
            try:
                image = _read_source(f) if image is None else image
                if image is None:
                    raise ValueError(f"تصویر قابل خواندن نیست: {f}")
                basename = os.path.basename(f)
                if self._is_mostly_blank(image):
                    return page_i, out_file, image, [], None
                print(f"[*] {basename}")
                regions, dbg, page_ctx = self.extract_regions_phase(
                    image, pre_boxes=_pre_boxes)
                regions = self._edge_owner(
                    regions, _heights.get(page_i, len(image)),
                    _edges.get(page_i-1, []), _edges.get(page_i, []))
                _ctx_put(page_i, page_ctx)
                try:
                    _ovl_w = getattr(dbg, "ovl", None)
                    _cdata_w = {
                        "src_size": _ex_size,
                        "regions": [MangaTranslator._region_to_cache(r)
                                    for r in (regions or [])],
                        "ovl": (MangaTranslator._cache_jsonable(_ovl_w)
                                if _ovl_w is not None else None),
                    }
                    os.makedirs(extract_dir, exist_ok=True)
                    with open(_ex_cache, "w", encoding="utf-8") as _fh:
                        json.dump(_cdata_w, _fh, ensure_ascii=False)
                except Exception:
                    pass
                try:
                    print(f"[TIME] page#{page_i + 1} "
                          f"load+extract={time.time() - _t_ext:.1f}s",
                          flush=True)
                except Exception:
                    pass
                return page_i, out_file, image, regions, dbg
            except GeminiQuotaExhausted:
                raise
            except Exception as e:
                _unread = (image is None and not os.path.isfile(f))
                if _unread:
                    _unreadable_streak["n"] += 1
                    if _unreadable_streak["n"] == 3:
                        print("    [!!] چندین تصویرِ پیاپی از کش ناپدید شده‌اند — "
                              "پوشهٔ کش وسطِ اجرا حذف/پاک شده (سشن یا GC دیگر). "
                              "صفحات باقی‌مانده از دست می‌روند؛ ورودی از "
                              "cache/src هم پاک شده باشد، ادامه ممکن نیست.",
                              file=sys.stderr)
                else:
                    _unreadable_streak["n"] = 0
                print(f"    [!] خطا در استخراج {os.path.basename(f)}: {e}", file=sys.stderr)
                _page_status[page_i] = "failed"
                return page_i, out_file, None, None, None
            finally:
                if page_i == 0:
                    MangaTranslator._title_tls.on = False
                    MangaTranslator._title_skip_enabled = False

        def _finish_one(page_i, out_file, image, regions, dbg):
            if image is None:
                return page_i, out_file, None, dbg
            if not regions:
                return page_i, out_file, image, dbg
            _t_fin = time.time()
            _pctx1 = _ctx_get(page_i)
            try:
                result, page_debug = self.finish_page_phase(
                    image, regions, final=True,
                    det_quads=_pctx1.get("quads"),
                    page_boxes=_pctx1.get("boxes"))
                try:
                    print(f"[TIME] page#{page_i + 1} "
                          f"clean+render={time.time() - _t_fin:.1f}s",
                          flush=True)
                except Exception:
                    pass
                dbg_out = page_debug if page_debug is not None else dbg
                return page_i, out_file, result, dbg_out
            except GeminiQuotaExhausted:
                raise
            except Exception as e:
                print(f"    [!] خطا در تکمیل {os.path.basename(out_file)}: {e}", file=sys.stderr)
                return page_i, out_file, None, dbg

        results_by_i = {}

        min_batch = max(1, int(getattr(self, "min_translate_batch", 15) or 15))

        min_batch = max(min_batch, max(1, int(getattr(self, "bubbles_per_request", 15) or 15)))

        extracted_map: Dict[int, tuple] = {}
        self._page_ctx_store: Dict[int, dict] = {}
        _page_ctx_lock = threading.Lock()

        def _ctx_get(p: int) -> dict:
            try:
                with _page_ctx_lock:
                    return self._page_ctx_store.get(p) or {}
            except Exception:
                return {}

        def _ctx_put(p: int, ctx: dict) -> None:
            try:
                with _page_ctx_lock:
                    self._page_ctx_store[p] = ctx or {}
            except Exception:
                pass

        def _ref_img(v):
            if v is None:
                return None
            if isinstance(v, np.ndarray):
                return v
            try:
                return _read_source(str(v))
            except Exception:
                return None

        def _dbg_spill_dir() -> str:
            return os.path.join(cache_dir, "dbgspill" + cache_tag)

        def _dbg_spill(dbg, page_i: int):
            try:
                if dbg is None:
                    return None
                if isinstance(dbg, np.ndarray):
                    _ovl = getattr(dbg, "ovl", None)
                    _d = _dbg_spill_dir()
                    os.makedirs(_d, exist_ok=True)
                    _p = os.path.join(_d, "page_%04d.png" % page_i)
                    import cv2
                    cv2.imwrite(_p, np.asarray(dbg))
                    return {"ovl": _ovl, "burn": _p}
                return dbg
            except Exception:
                return dbg

        def _dbg_view(dbg, image: Optional[np.ndarray]):
            try:
                if dbg is None:
                    return None
                if isinstance(dbg, np.ndarray):
                    return dbg
                _ovl = (dbg or {}).get("ovl")
                _burn = (dbg or {}).get("burn")
                _img = None
                if _burn and os.path.isfile(_burn):
                    _img = MangaTranslator._imread_any(str(_burn))
                if _img is None:
                    return None
                _v = _img.view(_DebugPageVis)
                _v.ovl = _ovl
                _v.base = image
                return _v
            except Exception:
                return None

        def _map_spill_page(page_i: int) -> None:
            try:
                with _clean_cond:
                    _e = extracted_map.get(page_i)
                    if _e is None:
                        return
                    _of, _im, _pc, _regs, _dbg = _e
                    _im2 = _im
                    if isinstance(_im2, np.ndarray):
                        _f = _src_of_page.get(page_i)
                        if _f and os.path.isfile(_f):
                            _im2 = str(_f)
                    _pc2 = _pc
                    if isinstance(_pc2, np.ndarray):
                        _ccp = os.path.join(clean_cache_dir,
                                            "page_%04d.png" % page_i)
                        try:
                            os.makedirs(clean_cache_dir, exist_ok=True)
                            import cv2
                            cv2.imwrite(_ccp, _pc2)
                            if os.path.isfile(_ccp):
                                _pc2 = _ccp
                        except Exception:
                            _pc2 = _pc
                    _dbg2 = _dbg_spill(_dbg, page_i)
                    if (_im2 is not _im) or (_pc2 is not _pc) \
                            or (_dbg2 is not _dbg):
                        extracted_map[page_i] = (_of, _im2, _pc2, _regs, _dbg2)
            except Exception:
                pass

        def _ctx_quads_from_ovl(ovl) -> list:
            out = []
            try:
                for _q in ((ovl or {}).get("pdet") or []):
                    try:
                        out.append(np.asarray(_q, dtype=np.float32)
                                   .reshape(-1, 2))
                    except Exception:
                        continue
            except Exception:
                return []
            return out

        def _ctx_boxes_from_regions(regs) -> list:
            out = []
            for _r0 in (regs or []):
                try:
                    if str(getattr(_r0, "det_class", "") or "") \
                            in ("bubble", "text_bubble"):
                        _x0, _y0 = int(_r0.rect[0]), int(_r0.rect[1])
                        out.append((_x0, _y0, _x0 + int(_r0.rect[2]),
                                    _y0 + int(_r0.rect[3]),
                                    str(getattr(_r0, "det_class", ""))))
                except Exception:
                    continue
            return out

        dialogue_buffer: List[TextRegion] = []
        global_id = 0
        pending_by_page: Dict[int, int] = {}
        page_of_region: Dict[int, int] = {}
        finished_pages: set = set()
        results_by_i: Dict[int, tuple] = {}
        _fin_lock = threading.Lock()
        _prev_busy = threading.Lock()

        def _account_chunk(chunk: List[TextRegion]) -> None:
            for r in chunk:
                pi = page_of_region.get(r.id)
                if pi is None:
                    continue
                left = pending_by_page.get(pi, 0) - 1
                if left <= 0:
                    pending_by_page.pop(pi, None)
                else:
                    pending_by_page[pi] = left

        def _finish_page_now(page_i: int) -> None:
            _raise_if_stop()
            with _fin_lock:
                if page_i in finished_pages:
                    return
                finished_pages.add(page_i)
            try:
                _wait_clean(page_i)
            except Exception:
                pass
            entry = extracted_map.get(page_i)
            if entry is None:
                return
            out_file, image, precleaned, regions, dbg = entry
            image = _ref_img(image)
            precleaned = _ref_img(precleaned)
            dbg = _dbg_spill(dbg, page_i)
            _pctx = _ctx_get(page_i)
            finished_pages.add(page_i)

            extracted_map[page_i] = (out_file, None, None, regions, dbg)
            try:
                if image is None:
                    _page_status.setdefault(page_i, "blank")
                    results_by_i[page_i] = (out_file, None, dbg)
                    return
                if not regions:
                    try:
                        _write_page(page_i, image, out_file, final=True)
                        if _reader_live:
                            _review.record(_reader_live, live_slot(page_i), out_file, [], _original(page_i, image).shape)
                        _live_page_dump(out_file, key=out_file, slot=live_slot(page_i))
                    except Exception as exc:
                        print(f"[!] ذخیرهٔ صفحهٔ {page_i+1} ناموفق: {exc}")
                        _page_status[page_i] = "failed"
                        return
                    try:
                        _live_dbg_from_files(page_i, out_file)
                    except Exception:
                        pass
                    results_by_i[page_i] = (out_file, True, dbg)
                    _page_status[page_i] = "done"
                    _done_page_mark(page_i, True)
                    return
                _t_fin = time.time()
                _has_missing = any(
                    getattr(_r, "kind", "") == "dialogue"
                    and (_r.source_text or "").strip()
                    and source_has_letters(_r.source_text)
                    and not (_r.translated_text or "").strip()
                    for _r in (regions or [])
                )
                result, page_debug = self.finish_page_phase(
                    image, regions, skip_translate=True, precleaned=precleaned,
                    final=True,
                    det_quads=_pctx.get("quads"),
                    page_boxes=_pctx.get("boxes"))
                try:
                    _trans_store_save(regions)
                except Exception:
                    pass
                try:
                    print(f"[TIME] page#{page_i + 1} "
                          f"clean+render={time.time() - _t_fin:.1f}s",
                          flush=True)
                except Exception:
                    pass
                dbg_out = page_debug if page_debug is not None else dbg
                _dbg_view_now = dbg_out if isinstance(dbg_out, np.ndarray) \
                    else _dbg_view(dbg_out, image)
                try:
                    _write_page(page_i, result, out_file, final=True)
                    if _reader_live:
                        _review.record(_reader_live, live_slot(page_i), out_file, regions, _original(page_i, result).shape)
                    results_by_i[page_i] = (out_file, True,
                                            _dbg_spill(dbg_out, page_i))
                    _page_status[page_i] = "done" if not _has_missing else "partial"
                    _done_page_mark(page_i, not _has_missing)
                    _live_page_dump(out_file, key=out_file, slot=live_slot(page_i))
                    if self.debug and _dbg_view_now is not None:
                        _live_dump(_original(page_i, _dbg_view_now), dbg=True, slot=live_slot(page_i))
                    elif self.debug:
                        try:
                            _live_dbg_from_files(page_i, out_file)
                        except Exception:
                            pass
                except Exception as _werr:
                    print(f"  [!] ذخیرهٔ تصویر #{page_i + 1} ناموفق: {_werr}")
                    results_by_i[page_i] = (out_file, None,
                                            _dbg_spill(dbg_out, page_i))
                    _page_status[page_i] = "failed"
                del result
            except GeminiQuotaExhausted as e:
                print(f"\n[!] {e}")
                results_by_i[page_i] = (out_file, None, dbg)
                _page_status[page_i] = "failed"
            except Exception as e:
                print(f"    [!] خطا در تکمیل {os.path.basename(out_file)}: {e}", file=sys.stderr)
                results_by_i[page_i] = (out_file, None, dbg)
                _page_status[page_i] = "failed"

        def _finish_ready_pages() -> None:
            with _qd_lock:
                _inflight = set(_qd_inflight)
            for page_i in sorted(list(extracted_map.keys())):
                if page_i in finished_pages:
                    continue
                if page_i in _inflight:
                    continue
                if pending_by_page.get(page_i, 0) > 0:
                    continue
                if not _clean_ready(page_i):
                    continue
                _finish_page_now(page_i)

        _prev_counts: Dict[int, int] = {}
        _prev_state = {"t": 0.0}
        _prev_lock = threading.Lock()

        def _preview_ready_pages(force: bool = False) -> None:
            now = time.time()
            if not force:
                if now - _prev_state["t"] < 0.65:
                    return
            with _prev_lock:
                if not force and time.time() - _prev_state["t"] < 0.65:
                    return
                _prev_state["t"] = time.time()
            if not _prev_busy.acquire(blocking=False):
                return
            try:
                _preview_ready_pages_run()
            finally:
                _prev_busy.release()

        def _preview_ready_pages_run() -> None:
            if not _reader_live or getattr(self, "clean_only", False):
                return
            for page_i in sorted(list(extracted_map.keys())):
                if page_i in finished_pages:
                    continue
                entry = extracted_map.get(page_i)
                if entry is None:
                    continue
                out_file, image, precleaned, regions, dbg = entry
                # Check cheap metadata before reading spilled page images from storage.
                # Only expose complete dialogue while the rest of the stream is arriving.
                if (page_i in _prev_counts or not regions or precleaned is None
                        or not _clean_ready(page_i) or pending_by_page.get(page_i, 0) <= 0):
                    continue
                spoken = [r for r in regions if r.kind == "dialogue" and
                          not getattr(r, "no_touch", False) and source_has_letters(r.source_text)]
                if not spoken or any(not (r.translated_text or "").strip() for r in spoken):
                    continue
                n_tr = len(spoken)
                image = _ref_img(image)
                precleaned = _ref_img(precleaned)
                if image is None or precleaned is None:
                    continue
                try:
                    _pctxv = _ctx_get(page_i)
                    import copy
                    preview_regions = [copy.copy(r) for r in regions]
                    result, _pd = self.finish_page_phase(
                        image, preview_regions, skip_translate=True, precleaned=precleaned,
                        det_quads=_pctxv.get("quads"), page_boxes=_pctxv.get("boxes"))
                    os.makedirs(_preview_dir, exist_ok=True)
                    _prev_file = os.path.join(
                        _preview_dir, os.path.basename(out_file))
                    _write_page(page_i, result, _prev_file, final=False)
                    _live_page_dump(_prev_file, key=out_file, slot=live_slot(page_i))
                    _prev_counts[page_i] = n_tr
                    del result
                except Exception as _perr:
                    print(f"    [!] پیش‌نمایش صفحهٔ {page_i + 1}: {str(_perr)[:80]}")

        def _flush_translate_buffer(force: bool = False) -> None:
            nonlocal dialogue_buffer
            if not dialogue_buffer:
                return
            if not force and len(dialogue_buffer) < min_batch:
                return
            n = len(dialogue_buffer)
            dialogue_buffer.sort(key=lambda r: page_of_region.get(r.id, 0))
            _groups = [dialogue_buffer]
            dialogue_buffer = []
            if self.provider_type == "gemini-free":
                print(f"[*] ترجمهٔ {n} دیالوگ با Gemini Free در بسته‌های کوچک…")
            else:
                print(f"[*] ترجمهٔ {n} دیالوگ در «یک» درخواست (سبکِ مرجع)…")
            for _g in _groups:
                _translate_chunk_bg(_g)

        def _queue_dialogues(regions: List[TextRegion], page_i: int) -> None:
            nonlocal global_id, dialogue_buffer
            if getattr(self, "clean_only", False):
                return
            if not regions:
                return
            queued = 0
            for _ri, r in enumerate(regions):
                if r.kind != "dialogue":
                    continue
                if not (r.source_text or "").strip():
                    continue
                if not source_has_letters(r.source_text):
                    continue
                try:
                    r._tkey = _tkey(page_i, _ri, r.source_text)
                except Exception:
                    pass
                if (r.translated_text or "").strip():
                    continue
                r.id = global_id
                page_of_region[global_id] = page_i
                r.page_index = page_i
                _pf = _src_of_page.get(page_i)
                r.page_file = (os.path.basename(_pf) if _pf
                               else f"page_{page_i + 1:02d}.png")
                global_id += 1
                dialogue_buffer.append(r)
                queued += 1
            if queued:
                pending_by_page[page_i] = pending_by_page.get(page_i, 0) + queued

        if getattr(self, "clean_only", False):
            print("[*] Clean-only mode — API is not called.")
            min_batch = 15
        else:
            _dev_style = str(getattr(self, "device_pref", "auto") or "auto").strip().lower()
            if _dev_style == "cpu" or not self.use_gpu:
                print(f"[*] استخراج روی CPU با حداکثر {_cpu_ocr_budget()[0]} کارگر، "
                      f"پاکسازی با {self._clean_label()} و ترجمه پس از پایان استخراج.")
            else:
                print(
                    f"[*] سبکِ پردازش: عکس‌ها با تا سه ورکرِ GPU همزمان "
                    f"استخراج میشوند (تک‌عکس: حباب‌های همان عکس روی چند "
                    f"سشنِ GPU همزمان) و هر کارگرِ آزاد عکسِ بعدی را برمی‌دارد؛ "
                    f"پاکسازی هم هم‌زمان تک‌تک از عکسِ اول تا آخر فقط با "
                    f"LaMa روی GPU؛ بعد از اتمامِ کاملِ استخراج: ترجمهٔ همه "
                    + ("در بسته‌های Gemini Free." if self.provider_type == "gemini-free" else "در «یک» درخواست.")
                )

        quota_flag = {"dead": False}
        trans_futures: list = []
        _tr_prog = {"n": 0}
        _tr_prog239_lock = threading.Lock()

        def _translate_chunk_bg(chunk: List[TextRegion]) -> None:
            if not chunk:
                return

            def _job():
                try:
                    if stop_requested():
                        raise JobCancelled("لغو توسط کاربر")
                    self.translate_regions(chunk)
                except GeminiQuotaExhausted as e:
                    print(f"\n[!] {e}")
                    quota_flag["dead"] = True
                except JobCancelled:
                    _account_chunk(chunk)
                    raise
                except Exception as e:
                    print(f"    [!] خطای ترجمه در پس‌زمینه: {e}", file=sys.stderr)
                finally:
                    try:
                        _trans_store_save(chunk)
                    except Exception:
                        pass
                    _account_chunk(chunk)
                    try:
                        with _tr_prog239_lock:
                            _tr_prog["n"] += sum(bool((r.translated_text or "").strip()) for r in chunk)
                            _n = _tr_prog["n"]
                            _t = max(int(global_id or 0), _n)
                        print(f"[*] ترجمه: {_n}/{_t} ناحیه",
                              flush=True)
                    except Exception:
                        pass

            trans_futures.append(trans_pool.submit(_job))

        trans_pool = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="translate")

        def _clean_parallel_n() -> int:
            try:
                _e = int(os.environ.get("MANGA_CLEAN_PAGES", "0") or 0)
            except Exception:
                _e = 0
            if _e > 0:
                return max(1, _e)
            _gpu = False
            try:
                import onnxruntime as _ort
                _gpu = any(("CUDA" in str(p)) or ("Dml" in str(p))
                           for p in _ort.get_available_providers())
            except Exception:
                _gpu = False
            try:
                _cpu = os.cpu_count() or 4
            except Exception:
                _cpu = 4
            if _gpu:
                return 3
            if _on_android():
                return 1 if self.clean_method != "opencv" else max(2, min(3, _cpu // 3))
            return _cpu_ocr_budget()[0]

        _CLEAN_PAGES = _clean_parallel_n()
        clean_pool = ThreadPoolExecutor(
            max_workers=max(1, _CLEAN_PAGES), thread_name_prefix="clean")
        clean_all_futs: list = []
        clean_started: set = set()
        clean_claimed: set = set()
        clean_counted: set = set()
        clean_done_ev: Dict[int, threading.Event] = {}
        pending_clean: set = set()
        extraction_done = {"v": False}
        _clean_cond = threading.Condition()
        _clean_active = {"n": 0}

        def _wait_clean_slot() -> None:
            _sched = str(
                os.environ.get("MANGA_CLEAN_SCHEDULE", "") or
                "").strip().lower()
            _overlap = ("overlap" in _sched or
                        (not _sched and self.clean_method == "opencv"
                         and not self.use_gpu and not _on_android()))
            while True:
                with _clean_cond:
                    if _extract_phase_active():
                        _lim = 1 if _overlap else 0
                    else:
                        _lim = max(1, _CLEAN_PAGES)
                    if _lim > 0 and _clean_active["n"] < _lim:
                        _clean_active["n"] += 1
                        return
                    _clean_cond.wait(timeout=0.5)

        def _leave_clean_slot() -> None:
            with _clean_cond:
                if _clean_active["n"] > 0:
                    _clean_active["n"] -= 1
                _clean_cond.notify_all()


        def _clean_regions_for_page(page_i: int) -> Optional[List[TextRegion]]:
            entry = extracted_map.get(page_i)
            if entry is None:
                return None
            _of, im, _pc, regions, _dbg = entry
            if im is None or not regions:
                return None
            _txt_ok = lambda r: bool(
                str(getattr(r, "source_text", "") or "").strip()
                or str(getattr(r, "translated_text", "") or "").strip())
            regs = [r for r in regions
                    if r.kind == "dialogue"
                    and (((r.source_text or "").strip()
                          or (r.translated_text or "").strip()))]
            if _gate_default_off("MANGA_CLEAN_TEXTFREE"):
                regs = regs + [r for r in regions if r.kind == "text_free"]
            if getattr(self, "clean_sfx", False):
                regs = regs + [r for r in regions
                               if r.kind == "sfx"
                               and (r.translated_text or "").strip()]
            return regs or None

        def _clean_one_page(_p: int) -> bool:
            _did = False
            try:
                if stop_requested():
                    return False
                with _clean_cond:
                    if _p in finished_pages:
                        return False
                    _e = extracted_map.get(_p)
                    if _e is None:
                        return False
                    _of, im, _pc, regions, _dbg = _e
                    if im is None:
                        return False
                    if _pc is not None:
                        return True
                    if _p in clean_claimed:
                        return False
                    clean_claimed.add(_p)
                _did = True
                im = _ref_img(im)
                if im is None:
                    return False
                _cc_path = os.path.join(clean_cache_dir,
                                        "page_%04d.png" % _p)
                if resume and os.path.isfile(_cc_path):
                    _pc_disk = MangaTranslator._imread_any(_cc_path)
                    if (_pc_disk is not None
                            and im is not None
                            and _pc_disk.shape[:2] == im.shape[:2]):
                        with _clean_cond:
                            if _p in finished_pages:
                                return True
                            _cur = extracted_map.get(_p) or _e
                            extracted_map[_p] = (_cur[0], _cur[1], _cc_path,
                                                 _cur[3], _cur[4])
                        try:
                            print(f"[*] صفحهٔ {_p + 1} — پاکسازی از "
                                  f"کشِ دیسک (بدونِ LaMa)", flush=True)
                        except Exception:
                            pass
                        return True
                regs = _clean_regions_for_page(_p)
                if not regs:
                    return True
                if _android_gate("MANGA_PHASE_PRINTS"):
                    print(f"[*] پاکسازی متنِ صفحهٔ {_p + 1}…",
                          flush=True)
                _t0 = time.time()
                _pctxc = _ctx_get(_p)
                if _CLEAN_PAGES > 1:
                    _shim = object.__new__(type(self))
                    _shim.__dict__.update(self.__dict__)
                    _shim._lama_owner = self
                    _pcn = _shim._clean_image_page(
                        im, regs, page_boxes=_pctxc.get("boxes"))
                else:
                    _pcn = self.clean_image(im, regs,
                                            page_boxes=_pctxc.get("boxes"))
                _cc_wrote = False
                try:
                    import cv2 as _cv2
                    os.makedirs(clean_cache_dir, exist_ok=True)
                    _cv2.imwrite(_cc_path, _pcn)
                    _cc_wrote = os.path.isfile(_cc_path)
                except Exception:
                    _cc_wrote = False
                with _clean_cond:
                    if _p in finished_pages:
                        return True
                    _cur = extracted_map.get(_p) or _e
                    extracted_map[_p] = (_cur[0], _cur[1],
                                         (_cc_path if _cc_wrote else _pcn),
                                         _cur[3], _cur[4])
                del _pcn
                try:
                    print(f"[TIME] page#{_p + 1} "
                          f"clean={time.time() - _t0:.1f}s",
                          flush=True)
                except Exception:
                    pass
                return True
            except GeminiQuotaExhausted as e:
                print(f"\n[!] {e}")
                quota_flag["dead"] = True
            except Exception as e:
                print(f"    [!] پاکسازیِ صفحهٔ {_p + 1} ناموفق: "
                      f"{str(e)[:120]}")
                if getattr(self, "debug", False):
                    try:
                        import traceback as _tb
                        _tb.print_exc()
                    except Exception:
                        pass
            finally:
                if _did:
                    with _clean_cond:
                        clean_claimed.discard(_p)
                        if _p not in clean_counted:
                            clean_counted.add(_p)
                            _cn = len(clean_counted)
                            _ctot = len(pending)
                        else:
                            _cn = None
                    if _cn is not None:
                        try:
                            print(f"[*] پاکسازی متن: {_cn}/{_ctot} صفحه",
                                  flush=True)
                        except Exception:
                            pass
            return _did

        def _clean_done_mark(_p: int) -> None:
            _ev = clean_done_ev.get(_p)
            if _ev is not None:
                _ev.set()

        def _clean_pages_bg(pages: List[int]) -> None:
            for _p in dict.fromkeys(pages):
                with _clean_cond:
                    if (_p in clean_started or _p in finished_pages
                            or extraction_done["v"]):
                        continue
                    clean_started.add(_p)
                    if _p not in clean_done_ev:
                        clean_done_ev[_p] = threading.Event()
                    pending_clean.add(_p)
                    _clean_cond.notify_all()

        def _clean_sched_job(_cidx: int = 0) -> None:
            _from_bot = not _reader_live and (_cidx % 2 == 1)
            while True:
                if stop_requested() or quota_flag["dead"]:
                    return
                with _clean_cond:
                    cand = None
                    while True:
                        cand = [p for p in pending_clean
                                if p in extracted_map
                                and p not in finished_pages]
                        if cand:
                            break
                        if extraction_done["v"]:
                            return
                        _clean_cond.wait(timeout=0.5)
                    pi = max(cand) if _from_bot else min(cand)
                    pending_clean.discard(pi)
                _wait_clean_slot()
                try:
                    if _clean_one_page(pi):
                        _clean_done_mark(pi)
                finally:
                    _leave_clean_slot()

        for _cwi in range(max(1, _CLEAN_PAGES)):
            clean_all_futs.append(clean_pool.submit(_clean_sched_job, _cwi))

        def _wait_clean(page_i: int) -> None:
            with _clean_cond:
                _ev = clean_done_ev.get(page_i)
            if _ev is not None:
                _ev.wait(timeout=1800)

        def _clean_ready(page_i: int) -> bool:
            with _clean_cond:
                _ev = clean_done_ev.get(page_i)
            return _ev is None or _ev.is_set()

        def _dispatch_chunk_clean(chunk: List[TextRegion]) -> None:
            _pgs = sorted({page_of_region.get(r.id) for r in chunk
                           if page_of_region.get(r.id) is not None})
            if _pgs:
                _clean_pages_bg(_pgs)

        _ext_lock = threading.Lock()
        _ext_range = {"lo": 0, "hi": len(pending) - 1}
        _ext_quota = {"v": False}
        _ext_err = {"exc": None}
        _qd_lock = threading.Lock()
        _qd_inflight: set = set()

        _ext_prog = {"n": 0}

        def _ext_prog_tick() -> None:
            try:
                with _ext_lock:
                    _ext_prog["n"] += 1
                    _n = _ext_prog["n"]
                print(f"[*] استخراج متن: {_n}/{len(pending)} صفحه",
                      flush=True)
            except Exception:
                pass

        def _claim_ext(from_bottom: bool = False):
            with _ext_lock:
                _lo = _ext_range["lo"]
                _hi = _ext_range["hi"]
                if _lo > _hi:
                    return None
                if from_bottom:
                    _ext_range["hi"] = _hi - 1
                    return pending[_hi]
                _ext_range["lo"] = _lo + 1
                return pending[_lo]

        def _ext_worker(first_item, engine, from_bottom: bool = False) -> None:
            if engine is not None:
                self._ocr_tls.engine = engine
            item = first_item
            while item is not None:
                if stop_requested():
                    return
                if quota_flag["dead"] or _ext_quota["v"]:
                    return
                try:
                    page_i, out_file, image, regions, dbg = _extract_one(item)
                except GeminiQuotaExhausted as e:
                    print(f"\n[!] {e}")
                    _ext_quota["v"] = True
                    return
                except JobCancelled as e:
                    _ext_err["exc"] = e
                    return
                except Exception as e:
                    print(f"    [!] خطای کارگرِ استخراج: {e}",
                          file=sys.stderr)
                    _ext_prog_tick()
                    item = _claim_ext(from_bottom=from_bottom)
                    continue
                _ext_prog_tick()
                with _qd_lock:
                    _qd_inflight.add(page_i)
                extracted_map[page_i] = (out_file, image, None, regions, dbg)
                if getattr(self, "debug", False) and dbg is not None:
                    try:
                        _live_dump(_original(page_i, dbg), dbg=True, slot=live_slot(page_i))
                    except Exception:
                        pass
                try:
                    if image is not None and regions:
                        try:
                            with _qd_lock:
                                _queue_dialogues(regions, page_i)
                        except GeminiQuotaExhausted as e:
                            print(f"\n[!] {e}")
                            _ext_quota["v"] = True
                            return
                        _clean_pages_bg([page_i])
                finally:
                    with _qd_lock:
                        _qd_inflight.discard(page_i)
                try:
                    _finish_ready_pages()
                    _preview_ready_pages()
                except JobCancelled as e:
                    _ext_err["exc"] = e
                    return
                except Exception:
                    pass
                _map_spill_page(page_i)
                item = _claim_ext(from_bottom=from_bottom)

        _ocr_helper = None
        try:
            _ocr_helper = self._ocr_dual_setup()
        except Exception:
            _ocr_helper = None
        _n_pend = len(pending)
        _main_eng = self.__dict__.get("_ocr_main")
        _dev_pref = str(getattr(self, "device_pref", "auto") or "auto").strip().lower()
        _gpu_mode = self._ocr_gpu_active() and _dev_pref != "cpu"
        try:
            _ext_n = int(os.environ.get("MANGA_EXT_WORKERS", "0") or 0)
        except Exception:
            _ext_n = 0
        if _ext_n <= 0:
            if _gpu_mode:
                _ext_n = 3
            elif _on_android():
                _ext_n = 1
            else:
                _ext_n = _cpu_ocr_budget()[0]
            if _gpu_mode and _n_pend >= 4 \
                    and (os.cpu_count() or 2) >= 4:
                try:
                    if self._cuda_vram_gb() >= 8.0:
                        _ext_n = 6
                except Exception:
                    pass
        _ext_n = max(1, min(9, _ext_n))
        if _gpu_mode:
            self._ocr_img_parallel = _n_pend >= 2 and _ext_n >= 2
            _dev_spec = ["g"] * min(_ext_n, max(1, _n_pend)) if _n_pend >= 1 else []
        elif _n_pend >= 2 and _ext_n >= 2:
            self._ocr_img_parallel = True
            _dev_spec = ["c"] * min(_ext_n, _n_pend)
        else:
            self._ocr_img_parallel = False
            _dev_spec = []
        _g_pool = [_main_eng]
        _c_pool = [_main_eng]
        if _gpu_mode:
            if _ocr_helper is not None:
                _g_pool.append(_ocr_helper)
            else:
                try:
                    _g2 = self._ensure_ocr_gpu2()
                except Exception:
                    _g2 = None
                if _g2 is not None:
                    _g_pool.append(_g2)
            if len(_g_pool) >= 2 and _n_pend >= 3 and _ext_n >= 3:
                try:
                    _g3 = self._ensure_ocr_gpu3()
                except Exception:
                    _g3 = None
                if _g3 is not None:
                    _g_pool.append(_g3)
            for _gk in range(4, _ext_n + 1):
                if _n_pend <= len(_g_pool):
                    break
                try:
                    _gk_fn = getattr(self, f"_ensure_ocr_gpu{_gk}", None)
                    _gk_eng = _gk_fn() if callable(_gk_fn) else None
                except Exception:
                    _gk_eng = None
                if _gk_eng is not None:
                    _g_pool.append(_gk_eng)
        elif _n_pend >= 2 and _ext_n >= 2:
            try:
                _c2 = self._ensure_ocr_cpu2()
            except Exception:
                _c2 = None
            if _c2 is not None:
                _c_pool.append(_c2)
            if len(_c_pool) >= 2 and _n_pend >= 3 and _ext_n >= 3:
                try:
                    _c3 = self._ensure_ocr_cpu3()
                except Exception:
                    _c3 = None
                if _c3 is not None:
                    _c_pool.append(_c3)


        if not _gpu_mode and not _on_android():
            _dev_spec = _dev_spec[:len(_c_pool)]
            self._ocr_img_parallel = len(_dev_spec) > 1
        _specs: list = []
        if _n_pend == 1 or not _dev_spec:
            _specs = [None]
        else:
            _gi = _ci = 0
            for _d in _dev_spec:
                if _d == "g":
                    _specs.append(_g_pool[min(_gi, len(_g_pool) - 1)])
                    _gi += 1
                else:
                    _specs.append(_c_pool[min(_ci, len(_c_pool) - 1)])
                    _ci += 1
        try:
            if _n_pend <= 0:
                pass
            elif _gpu_mode:
                if _n_pend == 1:
                    print(f"[*] استخراج: ۱ عکس — چند سشنِ GPU روی "
                          f"حباب‌های همان عکس همزمان.")
                else:
                    print(f"[*] استخراجِ {len(_g_pool)}کارگهٔ GPU: "
                          f"{_n_pend} عکس — هر کارگر که زودتر تمام شود "
                          f"عکسِ بعدی را برمی‌دارد "
                          f"({len(_g_pool)} سشنِ GPU موازی).")
            elif _n_pend >= 2:
                print(f"[*] استخراجِ {min(3, len(_c_pool))}کارگهٔ CPU: "
                      f"{_n_pend} عکس — هر کارگر که زودتر تمام شود "
                      f"عکسِ بعدی را برمی‌دارد.")
            else:
                print(f"[*] استخراج: ۱ عکس.")
        except Exception:
            pass
        if _ext_n == 1 and _gpu_mode and _n_pend >= 2 and self.det is not None:
            try:
                _det_ahead_pool["p"] = ThreadPoolExecutor(
                    max_workers=1, thread_name_prefix="det-ahead")
            except Exception:
                _det_ahead_pool["p"] = None
        _init_specs = _specs[:len(pending)]
        _ext_threads = []
        _lo_i = 0
        _hi_i = len(pending) - 1
        for _wi, _eng in enumerate(_init_specs):
            if _lo_i > _hi_i:
                break
            _from_bot = (len(_init_specs) >= 2 and _wi == 1)
            if _from_bot:
                _it = pending[_hi_i]
                _hi_i -= 1
            else:
                _it = pending[_lo_i]
                _lo_i += 1
            _t = threading.Thread(
                target=_ext_worker, args=(_it, _eng, _from_bot),
                daemon=True, name=f"extract-{_wi}")
            _ext_threads.append(_t)
        _ext_range["lo"] = _lo_i
        _ext_range["hi"] = _hi_i
        for _t in _ext_threads:
            _t.start()
        for _t in _ext_threads:
            _t.join()
        if _det_ahead_pool["p"] is not None:
            try:
                _det_ahead_pool["p"].shutdown(wait=False)
            except Exception:
                pass

        extraction_done["v"] = True
        _set_extract_phase(False)
        with _clean_cond:
            _clean_cond.notify_all()

        if _ext_err["exc"] is not None:
            trans_pool.shutdown(wait=False)
            clean_pool.shutdown(wait=False)
            raise _ext_err["exc"]

        with _clean_cond:
            _backlog = sorted(pending_clean)
        if _backlog:
            print(f"[*] پاکسازی باقی‌مانده با {self._clean_label()} برای {len(_backlog)} صفحه…")

        if stop_requested():
            trans_pool.shutdown(wait=False)
            raise JobCancelled("لغو توسط کاربر")

        self._extraction_done = True
        _set_extract_phase(False)
        _n_dlg_total = int(len(dialogue_buffer))
        if not getattr(self, "clean_only", False):
            print(
                f"[✓] استخراجِ همهٔ {len(pending)} صفحه کامل شد — "
                f"{_n_dlg_total} دیالوگ آمادهٔ ترجمه است."
            )
        else:
            print(f"[✓] استخراجِ همهٔ {len(pending)} صفحه کامل شد "
                  f"(حالتِ فقط-پاکسازی).")
        if dialogue_buffer and not getattr(self, "clean_only", False):
            _flush_translate_buffer(force=True)
        _t_trw = time.time()
        import concurrent.futures as _cfw
        _seen_f: dict = {}
        for _f in trans_futures:
            _seen_f[id(_f)] = _f
        for _f in list(clean_all_futs):
            _seen_f[id(_f)] = _f
        _futures = list(_seen_f.values())
        while _futures:
            if stop_requested():
                break
            _done, _futures = _cfw.wait(
                _futures, timeout=0.7 if _reader_live else 2.0,
                return_when=_cfw.FIRST_COMPLETED)
            if not _done:
                _finish_ready_pages()
                _preview_ready_pages()
                continue
            for _f in _done:
                try:
                    _f.result()
                except Exception:
                    pass
            _finish_ready_pages()
            _preview_ready_pages(force=True)
        try:
            print(f"[TIME] translate_wait={time.time() - _t_trw:.1f}s",
                  flush=True)
        except Exception:
            pass
        if stop_requested():
            trans_pool.shutdown(wait=False)
            raise JobCancelled("لغو توسط کاربر")

        def _collect_empty_dialogues() -> List[TextRegion]:
            _out: List[TextRegion] = []
            for _p in sorted(extracted_map.keys()):
                _entry = extracted_map.get(_p)
                if _entry is None:
                    continue
                _of, _im, _pc, _regs, _dbg = _entry
                for _r in (_regs or []):
                    if getattr(_r, "kind", "") != "dialogue":
                        continue
                    if not (_r.source_text or "").strip():
                        continue
                    if not source_has_letters(_r.source_text):
                        continue
                    if (_r.translated_text or "").strip() \
                            and not self._is_json_garbage_text(
                                _r.translated_text):
                        continue
                    _out.append(_r)
            return _out

        def _rerender_page_after_empty(page_i: int) -> None:
            try:
                _raise_if_stop()
            except Exception:
                return
            _entry = extracted_map.get(page_i)
            if _entry is None:
                return
            _of, _im, _pc, _regs, _dbg = _entry
            if not _regs:
                return
            _f = _src_of_page.get(page_i)
            if not _f or not os.path.isfile(_f):
                return
            _img = _read_source(_f)
            if _img is None:
                return
            try:
                _pctxr = _ctx_get(page_i)
                _res, _pd = self.finish_page_phase(
                    _img, _regs, skip_translate=True,
                    precleaned=None, final=True,
                    det_quads=_pctxr.get("quads"),
                    page_boxes=_pctxr.get("boxes"))
                _write_page(page_i, _res, _of, final=True)
                if _reader_live:
                    _review.record(_reader_live, live_slot(page_i), _of, _regs, _original(page_i, _res).shape)
                _still_miss = any(
                    getattr(_r, "kind", "") == "dialogue"
                    and (_r.source_text or "").strip()
                    and source_has_letters(_r.source_text)
                    and not (_r.translated_text or "").strip()
                    for _r in (_regs or []))
                _page_status[page_i] = "done" if not _still_miss else "partial"
                _done_page_mark(page_i, not _still_miss)
                try:
                    _live_page_dump(_of, key=_of, slot=live_slot(page_i))
                except Exception:
                    pass
                del _res
                print(f"  [✓] صفحهٔ {page_i + 1} با ترجمهٔ پسگیری‌شده دوباره "
                      f"رندر شد")
            except GeminiQuotaExhausted:
                raise
            except Exception as _e:
                print(f"    [!] رندرِ دوبارهٔ صفحهٔ {page_i + 1} ناموفق: "
                      f"{str(_e)[:90]}")

        if (not getattr(self, "clean_only", False)
                and not getattr(self, "fake_translate", False)):
            for _p in sorted(extracted_map.keys()):
                _entry = extracted_map.get(_p)
                if _entry is None:
                    continue
                for _r in (_entry[3] or []):
                    if (_r.translated_text or "").strip() \
                            and self._is_json_garbage_text(_r.translated_text):
                        print(f"    [!] پاسخِ JSONِ ناحیهٔ {getattr(_r, 'id', '?')} "
                              f"دور ریخته شد (برای پسگیریِ دوباره)")
                        _r.translated_text = ""
            _empty_ids_before: Dict[int, int] = {}
            for _r in _collect_empty_dialogues():
                _pg = page_of_region.get(getattr(_r, "id", -1), -1)
                if _pg is not None and _pg >= 0:
                    _empty_ids_before[getattr(_r, "id", -1)] = int(_pg)
            for _er_round in range(1, 4):
                if (self._single_chapter_stream() or stop_requested() or quota_flag["dead"]
                        or getattr(self, "_ais_fatal_err", "")):
                    break
                _empties = _collect_empty_dialogues()
                if not _empties:
                    break
                print(f"[*] پسگیریِ خالیهایِ AI: {_empties.__len__()} حباب "
                      f"بیترجمه در یک درخواستِ دوباره (دورِ {_er_round}/۳)…")
                _empties.sort(key=lambda _r: page_of_region.get(
                    getattr(_r, "id", -1), 0))
                try:
                    self.translate_regions(_empties)
                except (GeminiQuotaExhausted, JobCancelled):
                    raise
                except Exception as _e:
                    print(f"    [!] دوبارهترجمهٔ خالیها ناموفق: "
                          f"{str(_e)[:90]}")
                _trans_store_save(_empties)
                _still = _collect_empty_dialogues()
                if len(_still) >= len(_empties):
                    _switched = False
                    if _er_round < 3:
                        try:
                            _switched = bool(
                                (self._model_cascade and len(self._model_cascade) > 1
                                 and self._switch_to_next_model(reason="پسگیریِ خالی‌ها"))
                                or (self._api_keys and len(self._api_keys) > 1
                                    and self._switch_to_next_key(reason="پسگیریِ خالی‌ها", cycle=True))
                            )
                        except Exception:
                            _switched = False
                    if _switched:
                        continue
                    print(f"[!] دوبارهترجمه پیشرفت نکرد ({len(_still)} حباب "
                          f"همچنان خالی) — قانونِ ۱۹۲: متنِ مبدأ میماند")
                    break
            _refilled_pages = sorted({
                _pg for _rid, _pg in _empty_ids_before.items()
                if _pg in finished_pages
                and any((_r_ref.translated_text or "").strip()
                        for _pg_one in (_pg,)
                        for _r_ref in ((extracted_map.get(_pg_one)
                                        or (None,) * 5)[3] or [])
                        if getattr(_r_ref, "id", None) == _rid)})
            for _p in _refilled_pages:
                _rerender_page_after_empty(int(_p))

        if (not getattr(self, "clean_only", False)
                and not self._single_chapter_stream()
                and not getattr(self, "fake_translate", False)):
            _rv_regions: List[TextRegion] = []
            for _p in sorted(extracted_map.keys()):
                _entry = extracted_map.get(_p)
                if _entry is None:
                    continue
                _rv_regions.extend(_entry[3] or [])
            _rv_ids: set = set()
            try:
                _rv_ids = self._dub_review_pass(_rv_regions)
            except (GeminiQuotaExhausted, JobCancelled):
                raise
            except Exception as _e:
                print(f"[!] بازبینیِ دوبله ناموفق: {str(_e)[:90]}")
            if _rv_ids:
                _rv_pages = sorted({
                    page_of_region.get(_rid, -1)
                    for _rid in _rv_ids
                    if page_of_region.get(_rid, -1) >= 0})
                _rv_changed = [r for r in _rv_regions
                               if getattr(r, "id", None) in _rv_ids]
                try:
                    _trans_store_save(_rv_changed)
                except Exception:
                    pass
                for _p in _rv_pages:
                    _rerender_page_after_empty(int(_p))

        _finish_ready_pages()
        for page_i in sorted(list(extracted_map.keys())):
            _finish_page_now(page_i)
        try:
            trans_pool.shutdown(wait=True)
        except Exception:
            pass
        try:
            clean_pool.shutdown(wait=True)
        except Exception:
            pass

        _t_save = time.time()
        if not queue:
            print("[*] ذخیرهٔ نهایی خروجی‌ها...", flush=True)
        debug_files = []
        for page_i in sorted(results_by_i.keys()):
            out_file, result, dbg = results_by_i[page_i]
            if result is None:
                continue
            if result is True:
                processed_files.append(out_file)
                _page_status.setdefault(page_i, "done")
            else:
                _write_page(page_i, result, out_file, final=True)
                _live_page_dump(out_file, key=out_file,
                                slot=live_slot(page_i))
                processed_files.append(out_file)
                _page_status.setdefault(page_i, "done")
            results_by_i[page_i] = (out_file, None, None)
            if self.debug and dbg is not None:
                try:
                    _bs_img = _ref_img(_src_of_page.get(page_i))
                    dbg = _dbg_view(dbg, _bs_img)
                except Exception:
                    dbg = dbg if isinstance(dbg, np.ndarray) else None
                if dbg is not None:
                    try:
                        _live_dump(_original(page_i, dbg), dbg=True, slot=live_slot(page_i))
                    except Exception:
                        pass
            if self.debug and dbg is not None:
                debug_dir = _dbg_pages_dir
                os.makedirs(debug_dir, exist_ok=True)
                dbg_ext = "." + (getattr(self, "img_format", None) or "webp").lstrip(".")
                if dbg_ext == ".jpeg":
                    dbg_ext = ".jpg"
                dbg_name = os.path.splitext(os.path.basename(out_file))[0] + "_debug" + dbg_ext
                dbg_path = os.path.join(debug_dir, dbg_name)
                self._write_image(_original(page_i, dbg), dbg_path)
                debug_files.append(dbg_path)
                print(f"  [*] DEBUG صفحه ذخیره شد: {dbg_path}")
                try:
                    _ov = getattr(dbg, "ovl", None)
                    _bs = getattr(dbg, "base", None)
                    if _ov is not None and _bs is not None:
                        _base_name = (os.path.splitext(
                            os.path.basename(out_file))[0]
                            + "_base" + dbg_ext)
                        self._write_image(_original(page_i, _bs),
                                          os.path.join(debug_dir,
                                                       _base_name))
                        import json as _json
                        with open(os.path.splitext(dbg_path)[0] + ".json",
                                  "w", encoding="utf-8") as f:
                            _json.dump(_ov, f, ensure_ascii=False)
                except Exception:
                    pass

        # Completed pages from a resumed run can precede earlier pending ones.
        processed_files.sort(key=MangaTranslator._natural_sort_key)
        if _ch_plan:
            if os.environ.get("MANGA_DEBUG_CHSTORE"):
                print(f"[CHSTORE-DBG] plan={len(_ch_plan)} "
                      f"page_of_src={len(_page_of_src)} "
                      f"status={dict(list(_page_status.items())[:12])}",
                      flush=True)
            _final_pages: List[str] = []
            for _pl in _ch_plan:
                if _pl.get("kind") == "store":
                    _final_pages.extend(_pl.get("pages") or [])
                    continue
                _files_ch = _pl.get("files") or []
                if os.environ.get("MANGA_DEBUG_CHSTORE"):
                    print(f"[CHSTORE-DBG] ch={(_pl.get('url') or '')[-40:]} "
                          f"sig={bool(_pl.get('sig'))} "
                          f"files={len(_files_ch)}", flush=True)
                    for _fd in _files_ch[:3]:
                        print(f"[CHSTORE-DBG]   file={_fd} "
                              f"pi={_page_of_src.get(_fd)}", flush=True)
                _pgs_ch: List[str] = []
                _store_files: List[str] = []
                _store_sts: List[str] = []
                _ch_complete = bool(_files_ch)
                for _fch in _files_ch:
                    _pi_ch = _page_of_src.get(_fch)
                    if _pi_ch is None:
                        _ch_complete = False
                        continue
                    _st_ch = _page_status.get(_pi_ch) or "failed"
                    if _st_ch not in ("done", "blank"):
                        _ch_complete = False
                    if _st_ch == "done":
                        _of_ch = None
                        try:
                            _of_ch = (results_by_i.get(_pi_ch)
                                      or (None,))[0]
                        except Exception:
                            _of_ch = None
                        if not _of_ch:
                            _of_ch = os.path.join(
                                out_dir,
                                f"{int(_pi_ch) + 1:04d}_"
                                + os.path.splitext(
                                    os.path.basename(_fch))[0] + page_ext)
                        if os.path.isfile(_of_ch):
                            _pgs_ch.append(_of_ch)
                            _store_files.append(_of_ch)
                            _store_sts.append("done")
                        else:
                            _ch_complete = False
                if (_ch_complete and _store_files and _pl.get("sig")
                        and not _pl.get("no_store")
                        and not bool(getattr(self, "debug", False))):
                    try:
                        _ok_put = MangaTranslator._chapter_store_put(
                            _pl.get("url") or "", _pl["sig"],
                            _store_files, _store_sts)
                        if _ok_put:
                            print(f"[✓] فصل «{(_pl.get('url') or '')[:70]}» "
                                  f"کامل شد → در انبارِ فصلها ذخیره شد "
                                  f"({len(_store_files)} صفحه).")
                    except Exception:
                        pass
                _pgs_ch.sort(key=MangaTranslator._natural_sort_key)
                _final_pages.extend(_pgs_ch)
            _seen_fpg: set = set()
            _dedup_fpg: List[str] = []
            for _fpg in _final_pages:
                if _fpg in _seen_fpg:
                    continue
                _seen_fpg.add(_fpg)
                _dedup_fpg.append(_fpg)
            if len(_dedup_fpg) != len(_final_pages):
                _final_pages = _dedup_fpg
            if _final_pages:
                processed_files = _final_pages
            elif not processed_files:
                print("[!] هیچ خروجی‌ای از فصلها ساخته نشد.", file=sys.stderr)
                return

        if not processed_files:
            print("[!] هیچ خروجی‌ای تولید نشد.", file=sys.stderr)
            return

        _missing_pg = [p for p in processed_files if not os.path.isfile(p)]
        if _missing_pg:
            print(f"    [!] {len(_missing_pg)} صفحهٔ خروجی "
                  "گم شده بود (فایل نیست) — از خروجی حذف شد: "
                  + ", ".join(os.path.basename(p) for p in _missing_pg[:6]))
            processed_files = [p for p in processed_files
                               if os.path.isfile(p)]
            if not processed_files:
                print("[!] هیچ صفحهٔ سالمی برای خروجی نماند.",
                      file=sys.stderr)
                return

        if (_series and extracted_map and not quota_flag["dead"]
                and all(_page_status.get(i) == "done" for i in range(len(image_files)))):
            try:
                _memory.remember_dialogue(_series, (extracted_map[i][3] for i in sorted(extracted_map)))
            except (AttributeError, OSError) as exc:
                print("[!] Story memory:", type(exc).__name__)
        _live_seq_flush()
        if queue:
            if len(processed_files) != len(image_files):
                raise ValueError(f"فصل {queue['index']} کامل نشد. برای ادامه دوباره تلاش کنید.")
            return processed_files, debug_files, quota_flag["dead"]
        self._save_run_outputs(processed_files, debug_files, out_dir, _dbg_pages_dir, output_path)
        if _reader_live:
            _review.export_plan(_reader_live, output_path, processed_files, out_dir,
                                self._name_glossary, self._chapter_brief)
        try:
            print(f"[TIME] save={time.time() - _t_save:.1f}s | "
                  f"total={time.time() - _t_run:.1f}s", flush=True)
        except Exception:
            pass

    def _save_run_outputs(self, processed_files, debug_files, out_dir, debug_dir, output_path):
        out_ext = os.path.splitext(output_path)[1].lower()
        if out_ext == ".pdf":
            self._save_as_pdf(processed_files, output_path)
            print(f"[✓] PDF نهایی ذخیره شد در: {output_path}")

            if self.debug and debug_files:
                dbg_pdf = os.path.splitext(output_path)[0] + "_debug.pdf"
                try:
                    self._save_as_pdf(debug_files, dbg_pdf)
                    print(f"[✓] PDF دیباگ ذخیره شد در: {dbg_pdf}")
                except Exception as e:
                    print(f"  [!] ساخت PDF دیباگ ناموفق: {e}")
        elif out_ext == ".zip":
            self._save_as_zip(out_dir, output_path)
            print(f"[✓] فایل zip نهایی ذخیره شد در: {output_path}")
            if self.debug and debug_files:
                dbg_zip = os.path.splitext(output_path)[0] + "_debug.zip"
                try:
                    self._save_as_zip(debug_dir, dbg_zip)
                    print(f"[✓] ZIP دیباگ ذخیره شد در: {dbg_zip}")
                except Exception as e:
                    print(f"  [!] ساخت ZIP دیباگ ناموفق: {e}")
        elif out_ext == ".html":
            self._save_as_html(processed_files, output_path)
            print(f"[✓] HTML نهایی (با تصاویر base64) ذخیره شد در: {output_path}")
            if self.debug and debug_files:
                dbg_html = os.path.splitext(output_path)[0] + "_debug.html"
                try:
                    self._save_as_html(debug_files, dbg_html)
                    print(f"[✓] HTML دیباگ ذخیره شد در: {dbg_html}")
                except Exception as e:
                    print(f"  [!] ساخت HTML دیباگ ناموفق: {e}")
        elif out_ext == ".psd":
            self._save_as_psd(processed_files, output_path)
            print(f"[✓] PSD نهایی ذخیره شد در: {output_path}")
            if self.debug and debug_files:
                dbg_psd = os.path.splitext(output_path)[0] + "_debug.psd"
                try:
                    self._save_as_psd(debug_files, dbg_psd)
                    print(f"[✓] PSD دیباگ ذخیره شد در: {dbg_psd}")
                except Exception as e:
                    print(f"  [!] ساخت PSD دیباگ ناموفق: {e}")
        elif len(processed_files) == 1 and out_ext in IMAGE_EXTS:
            img = cv2.imread(processed_files[0])
            self._write_image(img, output_path, final=True)
            print(f"[✓] ذخیره شد در: {output_path}")
        else:
            if out_ext != ".pdf":
                output_path = os.path.splitext(output_path)[0] + ".pdf"
            self._save_as_pdf(processed_files, output_path)
            print(f"[✓] PDF نهایی ذخیره شد در: {output_path}")

    def _render_one_region(self, pil_img, draw, image, original_image, region,
                           rbox=None) -> None:
        if rbox is not None:
            try:
                x, y, w, h = (int(rbox[0]), int(rbox[1]),
                              int(rbox[2]), int(rbox[3]))
                if w < 8 or h < 8:
                    rbox = None
            except Exception:
                rbox = None
        if rbox is None:
            x, y, w, h = region.rect
        else:
            x, y, w, h = int(rbox[0]), int(rbox[1]), int(rbox[2]), int(rbox[3])
        if rbox is None:
            try:
                _polys = [np.asarray(p, dtype=np.float32).reshape(-1, 2)
                          for p in (getattr(region, "ocr_polys", None) or [])
                          if np.asarray(p).size >= 6]
                if _polys:
                    _pts = np.concatenate(_polys, axis=0)
                    px0, py0 = float(_pts[:, 0].min()), float(_pts[:, 1].min())
                    px1, py1 = float(_pts[:, 0].max()), float(_pts[:, 1].max())
                    if (px1 - px0) >= 10 and (py1 - py0) >= 8:
                        _off = max(abs((px0 + px1) / 2 - (x + w / 2)) / max(1.0, w),
                                   abs((py0 + py1) / 2 - (y + h / 2)) / max(1.0, h))
                        if _off > 0.35:
                            _padx = max(6, int(0.06 * (px1 - px0)))
                            _pady = max(5, int(0.08 * (py1 - py0)))
                            x = max(0, int(px0 - _padx))
                            y = max(0, int(py0 - _pady))
                            w = int(px1 - px0 + 2 * _padx)
                            h = int(py1 - py0 + 2 * _pady)
            except Exception:
                pass

            try:
                _rpolys = list(getattr(region, "ocr_polys", None) or [])
                if _rpolys:
                    _rvert = self._polys_vertical(_rpolys)
                    _rdense = (not _rvert) and MangaTranslator._polys_dense(_rpolys)
                    if _rvert or _rdense:
                        _rbb = MangaTranslator._text_block_box(
                            _rpolys, region.rect, vert=_rvert)
                        if _rbb is not None:
                            x, y, w, h = (int(_rbb[0]), int(_rbb[1]),
                                          int(_rbb[2]), int(_rbb[3]))
            except Exception:
                pass

            short = len((region.translated_text or "").split()) <= 2
            if short and (w < 90 or h < 50):

                expand = max(4, int(min(w, h) * 0.12))
                x = max(0, x - expand // 2)
                y = max(0, y - expand // 2)
                w = w + expand
                h = h + expand
        else:
            short = len((region.translated_text or "").split()) <= 2

        pad = max(3, int(min(w, h) * (0.05 if short else 0.08)))
        box_w = max(14, w - 2 * pad)
        box_h = max(14, h - 2 * pad)

        style = (getattr(region, "bubble_style", None) or "").strip().lower()

        max_font = self._max_font_for_region(region)

        try:
            _hs = []
            for _p in (getattr(region, "ocr_polys", None) or []):
                _pts = np.asarray(_p, dtype=np.float32).reshape(-1, 2)
                if _pts.shape[0] < 3:
                    continue
                _r = cv2.minAreaRect(_pts)
                _hs.append(float(min(_r[1][0], _r[1][1])))
            if _hs:
                _orig_h = float(np.median(_hs))
                if _orig_h >= 9.0:
                    max_font = max(14, min(int(max_font),
                                           int(round(_orig_h * 1.05))))
        except Exception:
            pass

        text_rgb, stroke_rgb = self._pick_text_and_stroke(image, original_image, region)
        if getattr(region, "panel_light", False):
            text_rgb, stroke_rgb = (250, 253, 255), (12, 32, 62)
        if getattr(self, "target_lang", "fa") != "fa":
            preferred = (getattr(self, "font_by_style", {}) or {}).get(style)
            region._review_size = _langs.draw_text(
                draw, (x + pad, y + pad, box_w, box_h), region.translated_text,
                self.target_lang, preferred, max_font, text_rgb, stroke_rgb, self.font_path)
            return
        level = self._level_dialogue(region)
        if level:
            margin = max(2, round(min(w, h) * .045))
            plan = self._fit_dialogue(region, w - 2*margin, h - 2*margin, style, max_font)
            if plan is not None:
                font, sw, rows = plan
                region._review_size = font.size
                for text, dx, dy in rows:
                    draw.text((x + margin + dx, y + margin + dy), text, font=font,
                              fill=text_rgb, stroke_width=sw, stroke_fill=stroke_rgb)
                return
        font, lines, sw = self._wrap_and_fit(
            draw, region.translated_text, box_w, box_h, style=style, max_size=max_font
        )

        try:
            angle = self._normalize_angle_deg(float(getattr(region, "angle", 0.0) or 0.0))
        except (TypeError, ValueError):
            angle = 0.0

        _ang_src = str(getattr(region, "angle_src", "") or "")
        _src_has_cjk = any(
            (0x3040 <= ord(_ch) <= 0x30FF)
            or (0x3400 <= ord(_ch) <= 0x9FFF)
            or (0xAC00 <= ord(_ch) <= 0xD7AF)
            for _ch in str(getattr(region, "source_text", "") or "")
        )
        _cjk_vert_force_horiz = level or bool(
            _src_has_cjk
            and (
                _ang_src == "cjk_horiz"
                or self._polys_vertical(getattr(region, "ocr_polys", None) or [])
                or abs(angle) >= 65.0
            )
        )
        if _cjk_vert_force_horiz:
            angle = 0.0
        try:
            _rr = getattr(region, "rect", None) or (0, 0, 0, 0)
            _rw2, _rh2 = float(_rr[2]), float(_rr[3])
            if abs(angle) >= 65.0 and _ang_src != "rot" and _rw2 >= 1.15 * _rh2:
                print(f"    [!] وتوی چرخشِ نزدیک‌عمودی [{region.id}]: "
                      f"{angle:+.1f}° → 0.0° (جعبهٔ پهن)")
                angle = 0.0
        except Exception:
            pass
        if (not _cjk_vert_force_horiz) \
                and not bool(getattr(region, "angle_flat_veto", False)) \
                and _ang_src != "rot" and abs(angle) < 45.0:
            try:
                _angs = []
                for _p in (getattr(region, "ocr_polys", None) or []):
                    _a = self._poly_long_side_angle(_p)
                    if abs(_a) >= 1.0:
                        _angs.append(float(_a))
                if len(_angs) >= 2:
                    _med = float(np.median(_angs))
                    _spread = float(np.max(np.abs(np.asarray(_angs) - _med)))
                    if _spread <= 5.0 and abs(_med) >= 3.0:
                        angle = _med
            except Exception:
                pass

        try:
            if (not _cjk_vert_force_horiz) and 3.0 <= abs(angle) <= 45.0 and _ang_src != "rot" and original_image is not None:
                _vpts = None
                for _p in (getattr(region, "ocr_polys", None) or []):
                    try:
                        _pp = np.asarray(_p, dtype=np.float32).reshape(-1, 2)
                    except Exception:
                        continue
                    if _pp.size == 0:
                        continue
                    _vpts = _pp if _vpts is None else np.concatenate([_vpts, _pp], axis=0)
                if _vpts is None:
                    _vpts = np.array([[x, y], [x + w, y],
                                      [x + w, y + h], [x, y + h]], dtype=np.float32)
                _vx0 = max(0, int(_vpts[:, 0].min()) - 2)
                _vy0 = max(0, int(_vpts[:, 1].min()) - 2)
                _vx1 = min(int(original_image.shape[1]), int(_vpts[:, 0].max()) + 3)
                _vy1 = min(int(original_image.shape[0]), int(_vpts[:, 1].max()) + 3)
                _polys_agree = False
                try:
                    _pa = [float(self._poly_long_side_angle(_p))
                           for _p in (getattr(region, "ocr_polys", None) or [])]
                    _pa = [a for a in _pa if abs(a) >= 1.0]
                    if len(_pa) >= 2 \
                            and float(np.std(_pa)) <= 2.5 \
                            and abs(float(np.mean(_pa)) - angle) <= 3.0:
                        _polys_agree = True
                except Exception:
                    _polys_agree = False
                if (not _polys_agree) \
                        and _vx1 - _vx0 >= 40 and _vy1 - _vy0 >= 14:
                    _rmk = MangaTranslator._ocr_poly_mask(
                        (_vy1 - _vy0, _vx1 - _vx0),
                        getattr(region, "ocr_polys", None) or [],
                        _vx0, _vy0)
                    _a_ink, _a_ok = MangaTranslator._ink_slant_measure(
                        original_image[_vy0:_vy1, _vx0:_vx1], _rmk)
                    if _a_ok and abs(_a_ink) < 6.0:
                        _supr = MangaTranslator._ink_slant_support(
                            original_image[_vy0:_vy1, _vx0:_vx1],
                            angle, _rmk)
                        if _supr is not None and _supr >= 1.10:
                            pass
                        else:
                            print(f"    [!] حذف کجیِ کاذب در رندر [{region.id}]: "
                                  f"{angle:+.1f}° → 0.0° (جوهرِ مسطح)")
                            angle = 0.0
                    elif (abs(_a_ink) >= 6.0 and abs(_a_ink) <= 45.0
                            and (_a_ink > 0.0) != (angle > 0.0)):
                        if abs(abs(_a_ink) - abs(angle)) > 15.0:
                            print(f"    [!] وتوی کجیِ ناسازگار در رندر [{region.id}]: "
                                  f"{angle:+.1f}° ← جوهر {_a_ink:+.1f}° → 0.0°")
                            angle = 0.0
                        else:
                            print(f"    [!] اصلاح جهتِ چرخش در رندر [{region.id}]: "
                                  f"{angle:+.1f}° → {_a_ink:+.1f}°")
                            angle = _a_ink
        except Exception:
            pass
        angle = self._normalize_angle_deg(angle)

        if _cjk_vert_force_horiz:
            angle = 0.0
        elif original_image is not None:
            try:
                _arc = MangaTranslator._curve_path_from_ink(
                    original_image, region)
            except Exception:
                _arc = None
            if os.environ.get("MANGA_DEBUG_ROT"):
                try:
                    _np_ = len(getattr(region, "ocr_polys", None) or [])
                    _nl_ = len(MangaTranslator._group_polys_to_lines(
                        getattr(region, "ocr_polys", None) or []))
                    print(f"    [dbg-arc-chk] r{region.id} polys={_np_} "
                          f"lines={_nl_} arc={'YES' if _arc else 'no'}")
                except Exception:
                    pass
            if _arc is not None:
                try:
                    if os.environ.get("MANGA_DEBUG_ROT"):
                        print(f"    [dbg-arc] r{region.id} "
                              f"sag={_arc['sag']} d_ang={_arc['d_ang']} "
                              f"lh={_arc['lh']} ang={_arc['angle']} "
                              f"arc_len={_arc['arc_len']}")
                    if self._render_arc_text(
                            pil_img, draw, region, _arc,
                            text_rgb, stroke_rgb, style, max_font):
                        return
                except Exception:
                    pass

        if abs(angle) < 3:
            bb = font.getbbox("آیگچ", stroke_width=sw)
            glyph_h = bb[3] - bb[1]
            _dbg_pos = bool(os.environ.get("MANGA_DEBUG_POS"))

            n = max(1, len(lines))

            _gap = max(3, int(round(glyph_h * 0.14)))
            line_h = glyph_h + _gap
            _mf_try = int(max_font or 52)
            for _ in range(25):
                if line_h * n + 2 * sw <= box_h:
                    break
                if _mf_try <= 10:
                    break
                _mf_try = max(10, _mf_try - 2)
                try:
                    font, lines, sw = self._wrap_and_fit(
                        draw, region.translated_text, box_w, box_h,
                        style=style, max_size=_mf_try)
                    n = max(1, len(lines))
                    bb = font.getbbox("آیگچ", stroke_width=sw)
                    glyph_h = bb[3] - bb[1]
                    _gap = max(2, int(round(glyph_h * 0.14)))
                    line_h = glyph_h + _gap
                except Exception:
                    break
            region._review_size = font.size
            if line_h * n + 2 * sw > box_h:
                line_h = max(glyph_h + 2,
                             (box_h - 2 * sw) // max(1, n))

            _olines = None
            if not _cjk_vert_force_horiz:
                try:
                    _olines = MangaTranslator._group_polys_to_lines(
                        getattr(region, "ocr_polys", None) or [])
                except Exception:
                    _olines = None
            _align_ok = False
            if (_olines and len(_olines) == n):
                try:
                    _omh = float(np.median([b[3] - b[1] for b in _olines]))
                    if _omh >= 8.0:
                        _align_ok = True
                except Exception:
                    _align_ok = False
            if _align_ok:
                _cy_off = (float(bb[1]) + float(bb[3])) / 2.0
                _y_top = y + 1
                _y_bot = y + pad + box_h - max(4, line_h)
                if _dbg_pos:
                    print(f"    [pos] r{region.id} ALIGN font={getattr(font,'size','?')} "
                          f"n={n} olines={len(_olines)} bb=({bb[1]:.0f},{bb[3]:.0f}) "
                          f"line_h={line_h} y={y} pad={pad} box_h={box_h}")
                _ys: List[int] = []
                _ok_align = True
                for i, line in enumerate(lines):
                    _bx0, _by0, _bx1, _by1 = _olines[i]
                    _cy = (_by0 + _by1) / 2.0
                    _ly = int(round(_cy - _cy_off))
                    if _y_bot >= _y_top:
                        _ly = max(_y_top, min(_ly, _y_bot))
                    _ys.append(_ly)
                _sep = line_h
                for i in range(1, n):
                    if _ys[i] < _ys[i - 1] + _sep:
                        _ys[i] = _ys[i - 1] + _sep
                if _y_bot >= _y_top and _ys[-1] > _y_bot:
                    if _sep * (n - 1) <= (_y_bot - _y_top):
                        _shift = _ys[-1] - _y_bot
                        _ys[0] = max(_y_top, _ys[0] - _shift)
                        for i in range(1, n):
                            _ys[i] = max(_ys[i - 1] + _sep,
                                         min(_ys[i] - _shift, _y_bot))
                    else:
                        _ok_align = False
                if _ok_align:
                    for i, line in enumerate(lines):
                        shaped = self._shape_farsi(line)
                        line_w = draw.textbbox(
                            (0, 0), shaped, font=font, stroke_width=sw)[2]
                        line_x = x + pad + max(0, (box_w - line_w) // 2)
                        line_y = _ys[i]
                        draw.text(
                            (line_x, line_y),
                            shaped,
                            font=font,
                            fill=text_rgb,
                            stroke_width=sw,
                            stroke_fill=stroke_rgb,
                        )
                    return
                _align_ok = False
            if not _align_ok:
                total_h = line_h * n
                start_y = y + pad + max(0, (box_h - total_h) // 2)

                start_y = max(start_y, y + 1)
                if _dbg_pos:
                    print(f"    [pos] r{region.id} BLOCK font={getattr(font,'size','?')} "
                          f"n={n} olines={len(_olines) if _olines else 0} "
                          f"bb=({bb[1]:.0f},{bb[3]:.0f}) line_h={line_h} "
                          f"y={y} pad={pad} box_h={box_h} start_y={start_y}")

                for i, line in enumerate(lines):
                    shaped = self._shape_farsi(line)
                    line_w = draw.textbbox((0, 0), shaped, font=font, stroke_width=sw)[2]
                    line_x = x + pad + max(0, (box_w - line_w) // 2)
                    line_y = start_y + i * line_h

                    draw.text(
                        (line_x, line_y),
                        shaped,
                        font=font,
                        fill=text_rgb,
                        stroke_width=sw,
                        stroke_fill=stroke_rgb,
                    )
        else:

            if abs(angle) < 75.0 and _ang_src != "rot":
                try:
                    _pln = MangaTranslator._group_polys_to_lines(
                        getattr(region, "ocr_polys", None) or [])
                    if os.environ.get("MANGA_DEBUG_ROT"):
                        _pang = [round(self._poly_long_side_angle(p), 1)
                                 for p in (getattr(region, "ocr_polys", None) or [])]
                        print(f"    [dbg-lines] r{region.id} "
                              f"polys={len(_pang)} pangs={_pang} "
                              f"lines={len(_pln)}")
                    if _pln and len(_pln) >= 2:
                        _allp = [np.asarray(p, dtype=np.float32).reshape(-1, 2)
                                 for p in (getattr(region, "ocr_polys", None) or [])
                                 if np.asarray(p).size >= 6]
                        _ln_ang = []
                        for _lb in _pln:
                            _cx0, _cy0, _cx1, _cy1 = _lb
                            _cxs = (_cx0 + _cx1) / 2.0
                            _cys = (_cy0 + _cy1) / 2.0
                            _pw = max(8.0, float(_cx1 - _cx0))
                            _ph = max(8.0, float(_cy1 - _cy0))
                            _aa = []
                            for _pp in _allp:
                                _px = float(_pp[:, 0].mean())
                                _py = float(_pp[:, 1].mean())
                                if abs(_px - _cxs) <= _pw * 0.75 \
                                        and abs(_py - _cys) <= _ph * 0.9:
                                    _va = float(self._poly_long_side_angle(_pp))
                                    if abs(_va) >= 1.0:
                                        _aa.append(_va)
                            _ln_ang.append(float(np.median(_aa)) if _aa else 0.0)
                        _spr = float(np.max(_ln_ang) - np.min(_ln_ang))
                        if os.environ.get("MANGA_DEBUG_ROT"):
                            print(f"    [dbg-curve] r{region.id} "
                                  f"lines={len(_pln)} "
                                  f"angs={[round(a, 1) for a in _ln_ang]} "
                                  f"spr={_spr:.1f}")
                        if _spr >= 8.0 and all(abs(a) <= 85.0 for a in _ln_ang):
                            self._render_curved_lines(
                                pil_img, draw, region, _pln, _ln_ang,
                                text_rgb, stroke_rgb, style, max_font)
                            return
                except Exception:
                    pass

            rx, ry, rw_box, rh_box = x, y, w, h
            poly_u_w, poly_v_h = 0.0, 0.0
            try:
                _rpoly = [np.asarray(p, dtype=np.float32).reshape(-1, 2)
                          for p in (getattr(region, "ocr_polys", None) or [])
                          if np.asarray(p).size >= 6]
                if _rpoly:
                    _rpt = np.concatenate(_rpoly, axis=0)
                    _qx0 = float(_rpt[:, 0].min()) - 3.0
                    _qy0 = float(_rpt[:, 1].min()) - 3.0
                    _qx1 = float(_rpt[:, 0].max()) + 3.0
                    _qy1 = float(_rpt[:, 1].max()) + 3.0
                    if (_qx1 - _qx0) >= 12 and (_qy1 - _qy0) >= 12:
                        rx = max(0, int(_qx0))
                        ry = max(0, int(_qy0))
                        rw_box = int(_qx1 - _qx0)
                        rh_box = int(_qy1 - _qy0)
                    _rad_p = np.radians(angle)
                    _cp, _sp = float(np.cos(_rad_p)), float(np.sin(_rad_p))
                    _up = _rpt[:, 0] * _cp + _rpt[:, 1] * _sp
                    _vp = -_rpt[:, 0] * _sp + _rpt[:, 1] * _cp
                    poly_u_w = float(_up.max() - _up.min())
                    poly_v_h = float(_vp.max() - _vp.min())
            except Exception:
                pass

            def _inscribed_wh(W: float, H: float, ang_deg: float,
                              pu: float, pv: float) -> Tuple[int, int]:
                rad = np.radians(ang_deg)
                c, s = abs(float(np.cos(rad))), abs(float(np.sin(rad)))
                if c - s > 0.15:
                    den = c * c - s * s
                    tw_ = (W * c - H * s) / den
                    th_ = (H * c - W * s) / den
                elif s - c > 0.15:
                    den = s * s - c * c
                    tw_ = (H * s - W * c) / den
                    th_ = (W * s - H * c) / den
                else:
                    diag = 1.38 * min(W, H)
                    if pu >= 16.0 and pv >= 10.0:
                        tot = pu + pv
                        tw_ = diag * max(0.45, min(0.75, pu / max(1.0, tot)))
                        th_ = max(14.0, diag - tw_)
                    else:
                        tw_, th_ = 0.68 * diag, 0.32 * diag
                if tw_ < 16.0 or th_ < 12.0:
                    if s > c:
                        tw_, th_ = H * 0.90, W * 0.90
                    else:
                        tw_, th_ = W * 0.90, H * 0.90
                cap = float(np.hypot(W, H)) * 0.96
                tw_ = float(np.clip(tw_ * 0.94, 18.0, cap))
                th_ = float(np.clip(th_ * 0.94, 14.0, cap))
                return int(tw_), int(th_)

            fit_w, fit_h = _inscribed_wh(float(w), float(h), angle,
                                         poly_u_w, poly_v_h)
            _rw2, _rh2 = _inscribed_wh(float(rw_box), float(rh_box), angle,
                                       poly_u_w, poly_v_h)
            fit_w = max(fit_w, _rw2)
            fit_h = max(fit_h, _rh2)
            if poly_u_w >= 18.0 and poly_v_h >= 12.0:
                _rad_f = np.radians(angle)
                _cf, _sf = abs(float(np.cos(_rad_f))), abs(float(np.sin(_rad_f)))
                _pw_t = min(float(np.hypot(w, h)) * 0.94, poly_u_w * 1.15)
                _ph_t = min(float(np.hypot(w, h)) * 0.94, poly_v_h * 1.25)
                if (_pw_t * _cf + _ph_t * _sf <= max(w, rw_box) * 1.08
                        and _pw_t * _sf + _ph_t * _cf <= max(h, rh_box) * 1.08):
                    fit_w = max(fit_w, int(_pw_t))
                    fit_h = max(fit_h, int(_ph_t))

            font, lines, sw = self._wrap_and_fit(
                draw, region.translated_text, fit_w, fit_h, style=style, max_size=max_font
            )
            region._review_size = font.size
            if os.environ.get("MANGA_DEBUG_ROT"):
                print(f"    [dbg-rot] {getattr(region, 'id', '?')} "
                      f"rect=({x},{y},{w},{h}) text-box=({rx},{ry},"
                      f"{rw_box},{rh_box}) angle={angle:.1f} "
                      f"fit=({fit_w},{fit_h}) lines={len(lines)} "
                      f"font={getattr(font, 'size', '?')}")

            _rbb2 = font.getbbox("آیگچ", stroke_width=sw)
            _gh = max(8, _rbb2[3] - _rbb2[1])
            line_h = _gh + max(3, int(round(_gh * 0.14)))
            tmp_h = line_h * len(lines) + 22 + 2 * sw
            tmp_w = 0
            for line in lines:
                shaped = self._shape_farsi(line)
                lw = draw.textbbox((0, 0), shaped, font=font, stroke_width=sw)[2]
                tmp_w = max(tmp_w, lw)
            tmp_w = max(24, tmp_w + 20 + 2 * sw)

            tmp = Image.new("RGBA", (tmp_w, tmp_h), (0, 0, 0, 0))
            tmp_draw = ImageDraw.Draw(tmp)

            for i, line in enumerate(lines):
                shaped = self._shape_farsi(line)
                line_w = tmp_draw.textbbox((0, 0), shaped, font=font, stroke_width=sw)[2]
                tx = (tmp_w - line_w) // 2
                ty = 11 + sw + i * line_h
                tmp_draw.text(
                    (tx, ty),
                    shaped,
                    font=font,
                    fill=text_rgb + (255,),
                    stroke_width=sw,
                    stroke_fill=stroke_rgb + (255,),
                )

            rotated = tmp.rotate(-angle, expand=True, resample=Image.BICUBIC)

            max_rw = max(24, int(max(w, rw_box) * 1.05))
            max_rh = max(24, int(max(h, rh_box) * 1.05))
            rw0, rh0 = rotated.size
            scale_fit = min(1.0, max_rw / max(1, rw0), max_rh / max(1, rh0))
            if scale_fit < 0.99:
                rotated = rotated.resize(
                    (max(8, int(rw0 * scale_fit)), max(8, int(rh0 * scale_fit))),
                    Image.LANCZOS,
                )
            cx = rx + rw_box // 2
            cy = ry + rh_box // 2
            rw, rh = rotated.size
            paste_x = int(cx - rw / 2)
            paste_y = int(cy - rh / 2)

            pil_img.paste(rotated, (paste_x, paste_y), rotated)

    def _render_curved_lines(self, pil_img, draw, region, line_boxes,
                             line_angles, text_rgb, stroke_rgb,
                             style, max_font) -> None:
        txt = str(getattr(region, "translated_text", "") or "").strip()
        if not txt or not line_boxes:
            return
        try:
            n = len(line_boxes)
            words = txt.split()
            if not words:
                return
            widths = [max(14.0, float(b[2] - b[0])) for b in line_boxes]
            heights = [max(7.0, float(b[3] - b[1])) for b in line_boxes]
            med_h = float(np.median(heights))
            fsize = int(np.clip(round(med_h * 0.92), 10,
                                max(11, int(max_font or 48))))
            sw = self._stroke_width_for(fsize)
            if n == 1:
                chunks = [" ".join(words)]
            elif len(words) <= n:
                chunks = [words[i] if i < len(words) else ""
                          for i in range(n)]
            else:
                total_w = sum(widths)
                chunks = []
                wi = 0
                for li in range(n):
                    if li == n - 1:
                        chunks.append(" ".join(words[wi:]))
                        break
                    _share = (widths[li] / total_w) * (len(words))
                    _take = max(1, int(round(_share)))
                    _take = min(_take, len(words) - wi - (n - li - 1))
                    if _take <= 0 or wi >= len(words):
                        chunks.append("")
                        continue
                    chunks.append(" ".join(words[wi:wi + _take]))
                    wi += _take
                while len(chunks) < n:
                    chunks.append("")
            for li, chunk in enumerate(chunks):
                if not chunk:
                    continue
                _lb = line_boxes[li]
                _ang = float(line_angles[li]) if li < len(line_angles) else 0.0
                _ang = self._normalize_angle_deg(_ang)
                _f = self._load_font(fsize, style=style)
                _sh = self._shape_farsi(chunk)
                _lw = draw.textbbox((0, 0), _sh, font=_f,
                                    stroke_width=sw)[2]
                _fit = max(14.0, widths[li] * 1.12)
                _tries = 0
                while _lw > _fit and fsize - _tries > 10 and _tries < 6:
                    _tries += 1
                    _f = self._load_font(fsize - _tries, style=style)
                    _lw = draw.textbbox((0, 0), _sh, font=_f,
                                        stroke_width=sw)[2]
                _fsize = fsize - _tries
                _sw2 = self._stroke_width_for(_fsize)
                _lh = max(10, int(_fsize * 1.35))
                _tmp_w = max(24, _lw + 12)
                _tmp = Image.new("RGBA", (_tmp_w, _lh + 8), (0, 0, 0, 0))
                _td = ImageDraw.Draw(_tmp)
                _tx = (_tmp_w - _lw) // 2
                _td.text((_tx, 2), _sh, font=_f,
                         fill=tuple(text_rgb)[:3] + (255,),
                         stroke_width=_sw2,
                         stroke_fill=tuple(stroke_rgb)[:3] + (255,))
                _rot = _tmp.rotate(-_ang, expand=True,
                                   resample=Image.BICUBIC)
                _cx = (_lb[0] + _lb[2]) / 2.0
                _cy = (_lb[1] + _lb[3]) / 2.0
                _rw, _rh = _rot.size
                pil_img.paste(_rot, (int(_cx - _rw / 2),
                                     int(_cy - _rh / 2)), _rot)
        except Exception:
            return

    def _render_arc_text(self, pil_img, draw, region, curve, text_rgb,
                         stroke_rgb, style, max_font) -> bool:
        try:
            txt = str(getattr(region, "translated_text", "") or "").strip()
            path_pts = curve.get("path") if isinstance(curve, dict) else None
            if not txt or not path_pts or len(path_pts) < 6:
                return False
            path = np.asarray(path_pts, dtype=np.float64).reshape(-1, 2)
            if path.shape[0] < 6:
                return False
            segs = np.diff(path, axis=0)
            seg_len = np.hypot(segs[:, 0], segs[:, 1])
            if float(seg_len.sum()) < 36.0:
                return False
            cum = np.concatenate([[0.0], np.cumsum(seg_len)])
            arc_len = float(cum[-1])
            tang = segs / np.maximum(seg_len, 1e-6)[:, None]
            lh_src = max(8.0, float(curve.get("lh", 12.0)))
            lh_band = max(8.0, float(curve.get("lh_band", lh_src)))
            try:
                _rh = int(region.rect[3])
            except Exception:
                _rh = int(lh_src * 4)
            _single_src = lh_band <= lh_src * 1.40 + 2.0
            if _single_src:
                try:
                    _step = float(np.median(seg_len))
                    _max_ext = 0.18 * arc_len
                    _img_w, _img_h = pil_img.size
                    _pre = []
                    _p = path[0].copy()
                    _t = -tang[0]
                    _acc = 0.0
                    while _acc < _max_ext:
                        _p = _p + _t * _step
                        if _p[0] < 2 or _p[1] < 2 \
                                or _p[0] > _img_w - 3 or _p[1] > _img_h - 3:
                            break
                        _pre.append(_p.copy())
                        _acc += _step
                    _post = []
                    _p = path[-1].copy()
                    _t = tang[-1]
                    _acc = 0.0
                    while _acc < _max_ext:
                        _p = _p + _t * _step
                        if _p[0] < 2 or _p[1] < 2 \
                                or _p[0] > _img_w - 3 or _p[1] > _img_h - 3:
                            break
                        _post.append(_p.copy())
                        _acc += _step
                    if _pre or _post:
                        _pre_a = np.asarray(_pre[::-1], dtype=np.float64) \
                            .reshape(-1, 2)
                        _post_a = np.asarray(_post, dtype=np.float64) \
                            .reshape(-1, 2)
                        path = np.concatenate([_pre_a, path, _post_a], axis=0)
                        segs = np.diff(path, axis=0)
                        seg_len = np.hypot(segs[:, 0], segs[:, 1])
                        cum = np.concatenate([[0.0], np.cumsum(seg_len)])
                        arc_len = float(cum[-1])
                        tang = segs / np.maximum(seg_len, 1e-6)[:, None]
                except Exception:
                    path = np.asarray(path_pts, dtype=np.float64).reshape(-1, 2)
                    segs = np.diff(path, axis=0)
                    seg_len = np.hypot(segs[:, 0], segs[:, 1])
                    cum = np.concatenate([[0.0], np.cumsum(seg_len)])
                    arc_len = float(cum[-1])
                    tang = segs / np.maximum(seg_len, 1e-6)[:, None]
            fit_w = int(arc_len * (0.97 if _single_src else 0.94))
            fit_h = int(max(lh_src * 1.35, min(_rh * 1.05, lh_src * 5.0)))
            font = lines = sw = None
            _ms = min(int(max_font or 52), max(14, int(round(lh_src * 0.95))))
            while _ms >= 12:
                _f, _l, _s = self._wrap_and_fit(
                    draw, txt, fit_w, fit_h, style=style, max_size=_ms)
                if _l:
                    _bb = _f.getbbox("آیگچ", stroke_width=_s)
                    _lh_t = max(8, _bb[3] - _bb[1]) + 3
                    font, lines, sw = _f, _l, _s
                    _k_max = 4 if _single_src else 5
                    if len(_l) <= _k_max \
                            and _lh_t * len(_l) <= max(_rh * 1.35, lh_src * 1.6):
                        break
                _ms -= 2
            _k_max = 4 if _single_src else 5
            if font is None or not lines or len(lines) > _k_max:
                return False
            bb = font.getbbox("آیگچ", stroke_width=sw)
            glyph_h = max(8, bb[3] - bb[1])
            line_h = glyph_h + 3
            K = len(lines)
            _fs0 = int(getattr(font, "size", 12))
            if os.environ.get("MANGA_DEBUG_ROT"):
                print(f"    [dbg-arc-render] r{getattr(region, 'id', '?')} "
                      f"rows={K} arc_len={arc_len:.0f} lh_src={lh_src:.0f} "
                      f"font={getattr(font, 'size', '?')} sag={curve.get('sag')} "
                      f"d_ang={curve.get('d_ang')}")
            for i, line in enumerate(lines):
                if not line.strip():
                    continue
                off = ((K - 1) / 2.0 - i) * line_h
                row_path = np.empty_like(path)
                for j in range(len(path)):
                    tj = tang[min(j, len(tang) - 1)]
                    nx_, ny_ = tj[1], -tj[0]
                    row_path[j, 0] = path[j, 0] + nx_ * off
                    row_path[j, 1] = path[j, 1] + ny_ * off
                row_segs = np.diff(row_path, axis=0)
                row_len = np.hypot(row_segs[:, 0], row_segs[:, 1])
                row_cum = np.concatenate([[0.0], np.cumsum(row_len)])
                row_total = float(row_cum[-1])
                row_tang = row_segs / np.maximum(row_len, 1e-6)[:, None]
                _f = font
                _sw_r = sw
                words = [self._shape_farsi(wd) for wd in line.split()]
                words = [wd for wd in words if wd]
                if not words:
                    continue
                space_w = float(_f.getlength(" ") if hasattr(_f, "getlength")
                                else _f.getbbox(" ")[2])
                wwidths = [float(draw.textbbox((0, 0), wd, font=_f,
                                               stroke_width=_sw_r)[2])
                           for wd in words]
                total = sum(wwidths) + space_w * (len(words) - 1)
                _tries = 0
                while total > row_total * 0.97 and _fs0 - _tries > 9 and _tries < 8:
                    _tries += 1
                    _f = self._load_font(_fs0 - _tries, style=style)
                    _sw_r = self._stroke_width_for(_fs0 - _tries)
                    wwidths = [float(draw.textbbox((0, 0), wd, font=_f,
                                                   stroke_width=_sw_r)[2])
                               for wd in words]
                    space_w = float(_f.getlength(" ") if hasattr(_f, "getlength")
                                    else _f.getbbox(" ")[2])
                    total = sum(wwidths) + space_w * (len(words) - 1)
                if total > row_total * 1.25:
                    continue
                cursor = (row_total + total) / 2.0
                _place = []
                for wi, wd in enumerate(words):
                    wwd = wwidths[wi]
                    cursor -= wwd / 2.0
                    s = float(np.clip(cursor, 0.0, row_total))
                    k = int(np.searchsorted(row_cum, s, side="right")) - 1
                    k = int(np.clip(k, 0, len(row_tang) - 1))
                    t_seg = float((s - row_cum[k]) / max(1e-6, row_len[k]))
                    cx_ = row_path[k, 0] + row_tang[k, 0] * t_seg * row_len[k]
                    cy_ = row_path[k, 1] + row_tang[k, 1] * t_seg * row_len[k]
                    ang_w = self._normalize_angle_deg(float(np.degrees(
                        np.arctan2(row_tang[k, 1], row_tang[k, 0]))))
                    _wb = draw.textbbox((0, 0), wd, font=_f,
                                        stroke_width=_sw_r)
                    tw = int(_wb[2] - _wb[0]) + 2 * _sw_r + 8
                    th = int(_wb[3] - _wb[1]) + 2 * _sw_r + 8
                    tile = Image.new("RGBA", (max(8, tw), max(8, th)),
                                     (0, 0, 0, 0))
                    td = ImageDraw.Draw(tile)
                    td.text((-_wb[0] + _sw_r + 4, -_wb[1] + _sw_r + 4), wd,
                            font=_f,
                            fill=tuple(text_rgb)[:3] + (255,),
                            stroke_width=_sw_r,
                            stroke_fill=tuple(stroke_rgb)[:3] + (255,))
                    rot = tile.rotate(-ang_w, expand=True,
                                      resample=Image.BICUBIC)
                    _place.append((rot, cx_, cy_))
                    cursor -= (wwd / 2.0 + space_w)
                try:
                    _iw, _ih = pil_img.size
                    _xs0 = [cx_ - rot.size[0] / 2 for rot, cx_, cy_ in _place]
                    _xs1 = [cx_ + rot.size[0] / 2 for rot, cx_, cy_ in _place]
                    _ys0 = [cy_ - rot.size[1] / 2 for rot, cx_, cy_ in _place]
                    _ys1 = [cy_ + rot.size[1] / 2 for rot, cx_, cy_ in _place]
                    _dx = 0.0
                    if min(_xs0) < 0.0:
                        _dx = -min(_xs0)
                    elif max(_xs1) > float(_iw):
                        _dx = float(_iw) - max(_xs1)
                    _dy = 0.0
                    if min(_ys0) < 0.0:
                        _dy = -min(_ys0)
                    elif max(_ys1) > float(_ih):
                        _dy = float(_ih) - max(_ys1)
                    for rot, cx_, cy_ in _place:
                        rw_, rh_ = rot.size
                        pil_img.paste(
                            rot,
                            (int(cx_ - rw_ / 2 + _dx), int(cy_ - rh_ / 2 + _dy)),
                            rot)
                except Exception:
                    for rot, cx_, cy_ in _place:
                        rw_, rh_ = rot.size
                        pil_img.paste(rot, (int(cx_ - rw_ / 2),
                                            int(cy_ - rh_ / 2)), rot)
            return True
        except Exception:
            if os.environ.get("MANGA_DEBUG_ROT"):
                import traceback
                traceback.print_exc()
            return False
