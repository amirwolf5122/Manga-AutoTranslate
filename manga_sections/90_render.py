# BUILD-STRIP-START
class _MangaTranslatorBody_90:
# BUILD-STRIP-END
    @staticmethod
    def _fa_probe_text() -> str:
        if MangaTranslator._FA_PROBE_CACHE is not None:
            return MangaTranslator._FA_PROBE_CACHE
        letters = "ابپتثجچحخدذرزژسشصضطظعغفقکگلمنوهیآأإئءؤئةی"
        parts: List[str] = []
        for _L in letters:
            parts += [_L, _L + _L, "ب" + _L + "ب", "ب" + _L, _L + "ب"]
        sample = " ".join(parts) + " ۰۱۲۳۴۵۶۷۸۹ 0123456789 .,!?…:;()«»-"
        try:
            shaped = get_display(arabic_reshaper.reshape(sample))
        except Exception:
            shaped = sample
        txt = "".join(sorted({c for c in shaped
                              if not c.isspace() and c != "\u200c"}))
        txt += "\uFEF5\uFEF6\uFEF7\uFEF8\uFEFB\uFEFC"
        MangaTranslator._FA_PROBE_CACHE = txt
        return txt

    @staticmethod
    def _font_covers(path: str) -> bool:
        if not path or not os.path.isfile(path):
            return False
        key = os.path.abspath(path)
        cached = MangaTranslator._FONT_COVER_CACHE.get(key)
        if cached is not None:
            return cached
        ok = True
        try:
            f = ImageFont.truetype(path, 32)

            def _rb(ch: str) -> bytes:
                im = Image.new("L", (96, 96), 0)
                ImageDraw.Draw(im).text((24, 24), ch, font=f, fill=255)
                return im.tobytes()

            refs = {_rb("\uE0FA"), _rb("\uE0F9"), _rb("\uE0EF")}
            for _ch in MangaTranslator._fa_probe_text():
                b = _rb(_ch)
                if not any(b) or b in refs:
                    ok = False
                    break
        except Exception:
            ok = True
        MangaTranslator._FONT_COVER_CACHE[key] = ok
        return ok

    def _warn_font(self, key: str, msg: str) -> None:
        seen = getattr(self, "_font_warned", None)
        if seen is None:
            seen = set()
            self._font_warned = seen
        if key not in seen:
            seen.add(key)
            print(msg)

    def _cover_fallback_font(self, exclude: str) -> str:
        cands: List[str] = []
        d = os.path.dirname(os.path.abspath(exclude or self.font_path or ""))
        try:
            if os.path.isdir(d):
                cands += [os.path.join(d, f) for f in sorted(os.listdir(d))
                          if f.lower().endswith((".ttf", ".otf"))]
        except Exception:
            pass
        cands += [
            "/system/fonts/NotoNaskhArabic-Regular.ttf",
            "/system/fonts/NotoNaskhArabicUI-Regular.ttf",
            "/system/fonts/NotoSansArabic-Regular.ttf",
            "/system/fonts/NotoSansArabicUI-Regular.ttf",
            "/system/fonts/DroidSansArabic.ttf",
            "/system/fonts/NotoNaskhArabic-Bold.ttf",
        ]
        ex = os.path.abspath(exclude) if exclude else ""
        for c in cands:
            if os.path.isfile(c) and os.path.abspath(c) != ex and self._font_covers(c):
                return c
        return ""

    def _resolve_font_path(self, style: str = "") -> str:
        cache = getattr(self, "_resolved_style_fonts", None)
        if cache is None:
            cache = {}
            self._resolved_style_fonts = cache
        key = str(style or "")
        hit = cache.get(key)
        if hit is not None:
            return hit
        path = self.font_path
        if key:
            cand = (getattr(self, "font_by_style", None) or {}).get(key) or path
            if cand and os.path.isfile(cand):
                if self._font_covers(cand):
                    path = cand
                else:
                    self._warn_font(
                        "style:" + key,
                        f"[!] فونت لحن «{key}» ({os.path.basename(cand)}) گلیف‌های "
                        f"فارسی را کامل ندارد (به‌جای حرف مربع می‌افتاد) → فونت اصلی.")
        if not self._font_covers(path):
            alt = self._cover_fallback_font(path)
            if alt:
                self._warn_font(
                    "main:" + str(path),
                    f"[!] فونت اصلی ({os.path.basename(str(path))}) حروف فارسی را کامل "
                    f"ندارد → {os.path.basename(alt)}")
                path = alt
        cache[key] = path
        return path

    def _load_font(self, size: int, style: str = "") -> ImageFont.FreeTypeFont:
        path = self._resolve_font_path(style)
        fcache = getattr(MangaTranslator, "_FONT_OBJ_CACHE", None)
        if fcache is None:
            fcache = {}
            MangaTranslator._FONT_OBJ_CACHE = fcache
        ck = (os.path.abspath(str(path)), int(size))
        fobj = fcache.get(ck)
        if fobj is not None:
            return fobj
        fobj = ImageFont.truetype(path, int(size), layout_engine=ImageFont.Layout.BASIC)
        if len(fcache) < 512:
            fcache[ck] = fobj
        return fobj

    @staticmethod
    def _stroke_width_for(size: int) -> int:

        if size <= 14:
            return 1
        if size <= 22:
            return 2
        return max(2, size // 16)

    def _max_font_for_region(self, region: "TextRegion") -> int:

        polys = list(getattr(region, "ocr_polys", None) or []) or list(getattr(region, "boxes", None) or [])
        if not polys:
            return 48
        try:
            ang = float(getattr(region, "angle", 0.0) or 0.0)
        except (TypeError, ValueError):
            ang = 0.0
        a = np.deg2rad(ang)
        ca, sa = np.cos(-a), np.sin(-a)
        hs: List[float] = []
        for p in polys:
            try:
                pts = np.asarray(p, dtype=np.float32).reshape(-1, 2)
            except Exception:
                continue
            if pts.shape[0] < 2:
                continue
            rot = np.empty_like(pts)
            rot[:, 0] = pts[:, 0] * ca - pts[:, 1] * sa
            rot[:, 1] = pts[:, 0] * sa + pts[:, 1] * ca
            hs.append(float(rot[:, 1].max() - rot[:, 1].min()))
        if not hs:
            return 48
        h_line = float(np.median(hs))
        if h_line <= 2:
            return 48

        return int(np.clip(round(h_line * 1.2), 14, 52))

    @staticmethod
    def _level_dialogue(region):
        """One vertical stroke should never turn an entire speech bubble sideways."""
        if getattr(region, "kind", "dialogue") != "dialogue":
            return False
        if getattr(region, "det_class", "") == "text_bubble":
            return True
        angles = list(getattr(region, "line_angs", None) or [])
        return len(angles) >= 2 and sum(abs(a) < 6 for a in angles) > len(angles) / 2

    def _fit_dialogue(self, region, width, height, style, max_font):
        # Measure actual shaped ink including the stroke, not a generic sample
        # plus a second stroke allowance and an extra gap below the last row.
        segments = [s.split() for s in region.translated_text.splitlines() if s.strip()]
        if not segments:
            return None
        shaped = {}

        def layout(size):
            font = self._load_font(size, style=style)
            sw = self._stroke_width_for(size)
            rows = []

            def measure(text):
                if text not in shaped:
                    shaped[text] = self._shape_farsi(text)
                return shaped[text], font.getbbox(shaped[text], stroke_width=sw)

            for segment in segments:
                line = ""
                for word in segment:
                    candidate = (line + " " + word).strip()
                    _, bb = measure(candidate)
                    if bb[2] - bb[0] <= width:
                        line = candidate
                    else:
                        if not line:
                            return None
                        rows.append(measure(line))
                        line = word
                rows.append(measure(line))
            if any(bb[2] - bb[0] > width for _, bb in rows):
                return None
            top = min(bb[1] for _, bb in rows)
            bottom = max(bb[3] for _, bb in rows)
            step = bottom - top + max(2, round(size * .12))
            ink_h = (len(rows) - 1) * step + bottom - top
            if ink_h > height:
                return None
            start = (height - ink_h) // 2 - top
            return font, sw, [(s, (width - bb[2] - bb[0]) // 2, start + i * step)
                              for i, (s, bb) in enumerate(rows)]

        low, high = 10, min(52, max(20, max_font + (3 if max_font < 28 else 0)))
        best = None
        while low <= high:
            size = (low + high) // 2
            result = layout(size)
            if result is None:
                high = size - 1
            else:
                best = result
                low = size + 1
        return best

    def _wrap_and_fit(
        self, draw: ImageDraw.ImageDraw, text: str, max_w: int, max_h: int,
        style: str = "", max_size: int = 48,
    ) -> Tuple[ImageFont.FreeTypeFont, List[str], int]:

        words = text.split()
        if not words:
            words = [""]
        _segments = [s.strip() for s in str(text).split("\n")]
        _segments = [s for s in _segments if s] or [str(text).strip() or " "]

        _wrap_memo: dict = {}

        def _wrap_only(size: int):
            hit = _wrap_memo.get(size)
            if hit is not None:
                return hit
            font = self._load_font(size, style=style)
            sw = self._stroke_width_for(size)

            usable_w = max(8, max_w - 2 * sw)
            lines: List[str] = []
            for seg in _segments:
                seg_words = seg.split()
                if not seg_words:
                    lines.append("")
                    continue
                current = ""
                for word in seg_words:
                    candidate = f"{current} {word}".strip()
                    w = draw.textbbox(
                        (0, 0), self._shape_farsi(candidate), font=font, stroke_width=sw
                    )[2]
                    if w <= usable_w or not current:
                        current = candidate
                    else:
                        lines.append(current)
                        current = word
                if current:
                    lines.append(current)

            bb = font.getbbox("آیگچ", stroke_width=sw)
            glyph_h = bb[3] - bb[1]
            widest = max(
                (
                    draw.textbbox(
                        (0, 0), self._shape_farsi(l), font=font, stroke_width=sw
                    )[2]
                    for l in lines
                ),
                default=0,
            )
            res = (font, lines, sw, glyph_h, widest)
            _wrap_memo[size] = res
            return res

        def _fits(size: int, line_gap: int) -> bool:
            font, lines, sw, glyph_h, widest = _wrap_only(size)
            line_h = glyph_h + line_gap
            total_h = (line_h * len(lines) if lines else line_h) + 2 * sw
            return total_h <= max_h and widest <= max_w

        n_words = len(words)
        short_text = n_words <= 2 and sum(len(w) for w in words) <= 12
        min_size = 18 if short_text else 15
        max_size = max(min_size, min(52, int(max_size or 52)))

        for line_gap in (8, 5, 3, 2, 1):
            if _fits(max_size, line_gap):
                font, lines, sw, _, _ = _wrap_only(max_size)
                return font, lines, sw
            if not _fits(min_size, line_gap):
                continue
            lo, hi = min_size, max_size
            while lo < hi:
                mid = (lo + hi + 1) // 2
                if _fits(mid, line_gap):
                    lo = mid
                else:
                    hi = mid - 1
            font, lines, sw, _, _ = _wrap_only(lo)
            return font, lines, sw

        for size in range(min_size - 1, 9, -1):
            if _fits(size, 0):
                font, lines, sw, _, _ = _wrap_only(size)
                return font, lines, sw

        font, lines, sw, _, _ = _wrap_only(10)
        return font, lines, sw

    @staticmethod
    def _pick_text_and_stroke(
        cleaned: np.ndarray, original: np.ndarray, region: TextRegion
    ) -> Tuple[Tuple[int, int, int], Tuple[int, int, int]]:
        h_img, w_img = original.shape[:2]
        x, y, w, h = region.rect
        x0, y0 = max(0, x), max(0, y)
        x1, y1 = min(w_img, x + w), min(h_img, y + h)

        poly_mask = np.zeros((h_img, w_img), dtype=np.uint8)
        for poly in region.boxes:
            cv2.fillPoly(poly_mask, [poly], 255)

        local_mask = poly_mask[y0:y1, x0:x1]
        local_orig = original[y0:y1, x0:x1]
        local_clean = cleaned[y0:y1, x0:x1] if cleaned is not None else local_orig

        if local_orig.size == 0:
            return (15, 15, 15), (255, 255, 255)

        if local_clean.size > 0:
            bg_gray = float(np.median(cv2.cvtColor(local_clean, cv2.COLOR_BGR2GRAY)))
        else:
            bg_gray = 128.0

        orig_gray = cv2.cvtColor(local_orig, cv2.COLOR_BGR2GRAY).astype(np.float32)
        if bg_gray < 128:
            ink_m = (orig_gray > bg_gray + 20) & (local_mask > 0)
        else:
            ink_m = (orig_gray < bg_gray - 20) & (local_mask > 0)

        ink_pixels = local_orig[ink_m]

        if len(ink_pixels) >= 8:
            bgr = np.median(ink_pixels, axis=0)
            r, g, b = int(bgr[2]), int(bgr[1]), int(bgr[0])

            mx, mn = max(r, g, b), min(r, g, b)
            saturation = mx - mn
            lum = 0.299 * r + 0.587 * g + 0.114 * b

            if saturation < 25:
                if bg_gray >= 140:
                    text_rgb = (18, 18, 18)
                    stroke_rgb = (255, 255, 255)
                else:
                    text_rgb = (245, 245, 245)
                    stroke_rgb = (10, 10, 10)
            else:
                text_rgb = (r, g, b)
                if lum >= 140:
                    stroke_rgb = (20, 20, 20)
                else:
                    stroke_rgb = (255, 255, 255)
        else:
            if bg_gray >= 140:
                text_rgb, stroke_rgb = (18, 18, 18), (255, 255, 255)
            else:
                text_rgb, stroke_rgb = (245, 245, 245), (10, 10, 10)

        return text_rgb, stroke_rgb

    def _region_render_box(self, region: "TextRegion") -> Optional[Tuple[int, int, int, int]]:
        try:
            x, y, w, h = region.rect
        except Exception:
            return None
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
        return int(x), int(y), int(w), int(h)

    @staticmethod
    def _dup_line_key(s: str) -> str:
        t = str(s or "").strip()
        t = " ".join(t.split())
        while t and t[-1] in ".!?\u061f\u066f…،,;:\"'»»":
            t = t[:-1].rstrip()
        return t

    @staticmethod
    def _src_frag_continues(prev_src: str, next_src: str) -> bool:
        p = str(prev_src or "").strip()
        n = str(next_src or "").strip()
        if not p or not n:
            return False
        if p[-1] not in ".!?\u061f\u066f\u2026\u203c\u2047\u2049\"'\u201d":
            return True
        if n[0].islower() or n[0] in ",;:\u060c\u061b\u2013\u2014\u00b7\u2026-":
            return True
        pw = re.findall(r"\w+", p.lower())
        nw = re.findall(r"\w+", n.lower())
        if pw and nw:
            for k in (3, 2):
                if len(pw) >= k and len(nw) >= k and pw[-k:] == nw[:k]:
                    return True
            if len(pw[-1]) >= 3 and pw[-1] == nw[0]:
                return True
        return False

    @staticmethod
    def _merge_echo_duplicate_lines(_items: list) -> set:
        skip: set = set()
        try:
            items = [it for it in _items if it.get("r") is not None]
            n = len(items)
            if n < 2:
                return skip
            items = sorted(items, key=lambda it: (it["y"], it["x"]))

            parent = list(range(n))

            def _find(i):
                while parent[i] != i:
                    parent[i] = parent[parent[i]]
                    i = parent[i]
                return i

            for i in range(n):
                for j in range(i + 1, n):
                    a, b = items[i], items[j]
                    ah, bh = a["h"], b["h"]
                    gap = b["y"] - (a["y"] + a["h"])
                    if gap < -max(6, int(0.25 * min(ah, bh))) \
                            or gap > max(8, int(0.40 * min(ah, bh))):
                        continue
                    ov = min(a["x"] + a["w"], b["x"] + b["w"]) \
                        - max(a["x"], b["x"])
                    if ov < 0.55 * min(a["w"], b["w"]):
                        continue
                    ri, rj = _find(i), _find(j)
                    if ri != rj:
                        parent[rj] = ri

            groups: dict = {}
            for i in range(n):
                groups.setdefault(_find(i), []).append(i)

            for g in list(groups.values()):
                g.sort(key=lambda i: items[i]["y"])
                if len(g) < 2:
                    continue
                chain_ok = len(g) >= 3
                k = 0
                while k < len(g):
                    m = k + 1
                    while m < len(g):
                        a, b = items[g[k]], items[g[m]]
                        ra, rb = a["r"], b["r"]
                        ta = MangaTranslator._dup_line_key(
                            getattr(ra, "translated_text", ""))
                        tb = MangaTranslator._dup_line_key(
                            getattr(rb, "translated_text", ""))
                        sa = MangaTranslator._dup_line_key(
                            getattr(ra, "source_text", ""))
                        sb = MangaTranslator._dup_line_key(
                            getattr(rb, "source_text", ""))
                        sa_raw = str(getattr(ra, "source_text", "") or "").strip()
                        sb_raw = str(getattr(rb, "source_text", "") or "").strip()
                        if (ta and ta == tb and sa and sb and sa != sb
                                and (chain_ok or MangaTranslator.
                                     _src_frag_continues(sa_raw, sb_raw))):
                            ax1 = max(a["x"] + a["w"], b["x"] + b["w"])
                            ay1 = max(a["y"] + a["h"], b["y"] + b["h"])
                            a["x"] = min(a["x"], b["x"])
                            a["y"] = min(a["y"], b["y"])
                            a["w"] = ax1 - a["x"]
                            a["h"] = ay1 - a["y"]
                            skip.add(id(rb))
                            m += 1
                            continue
                        break
                    k = m if m > k + 1 else k + 1
            if skip:
                ids = sorted({getattr(it["r"], "id", "?")
                              for it in items if id(it["r"]) in skip})
                print("  [✓]ادغامِ اکویِ ترجمه: "
                      + ", ".join(str(i) for i in ids)
                      + " → یک‌بار رندر شد")
        except Exception as _e:
            print(f"  [!] ادغامِ اکو ناموفق ({_e})")
        return skip

    @staticmethod
    def _resolve_render_box_overlaps(items: list) -> None:
        n = len(items)
        if n < 2:
            return
        for _i in range(n):
            for _j in range(_i + 1, n):
                a, b = items[_i], items[_j]
                iw = min(a["x"] + a["w"], b["x"] + b["w"]) - max(a["x"], b["x"])
                ih = min(a["y"] + a["h"], b["y"] + b["h"]) - max(a["y"], b["y"])
                if iw <= 2 or ih <= 2:
                    continue
                ow_s = iw / max(1, min(a["w"], b["w"]))
                ow_l = iw / max(1, max(a["w"], b["w"]))
                oh_s = ih / max(1, min(a["h"], b["h"]))
                oh_l = ih / max(1, max(a["h"], b["h"]))
                if ow_s >= 0.82 and oh_s >= 0.82:
                    continue
                min_w = 40
                min_h = 20
                _do_h = (ow_s <= oh_s and ow_s >= 0.15
                         and oh_s >= 0.30 and oh_l >= 0.30)
                _do_v = (oh_s < ow_s and oh_s >= 0.15
                         and ow_s >= 0.30 and ow_l >= 0.30)
                if _do_h:
                    _lx = max(a["x"], b["x"])
                    _rx = min(a["x"] + a["w"], b["x"] + b["w"])
                    cut_lo = cut_hi = (_lx + _rx) // 2
                    if a["x"] <= b["x"]:
                        new_r = max(a["x"] + min_w, cut_hi)
                        if new_r < a["x"] + a["w"]:
                            a["w"] = new_r - a["x"]
                        new_l = min(b["x"] + b["w"] - min_w, cut_lo)
                        if new_l > b["x"]:
                            b["w"] = (b["x"] + b["w"]) - new_l
                            b["x"] = new_l
                    else:
                        new_r = max(b["x"] + min_w, cut_hi)
                        if new_r < b["x"] + b["w"]:
                            b["w"] = new_r - b["x"]
                        new_l = min(a["x"] + a["w"] - min_w, cut_lo)
                        if new_l > a["x"]:
                            a["w"] = (a["x"] + a["w"]) - new_l
                            a["x"] = new_l
                    continue
                if _do_v:
                    _ty = max(a["y"], b["y"])
                    _by = min(a["y"] + a["h"], b["y"] + b["h"])
                    cut_lo = cut_hi = (_ty + _by) // 2
                    if a["y"] <= b["y"]:
                        new_b = max(a["y"] + min_h, cut_hi)
                        if new_b < a["y"] + a["h"]:
                            a["h"] = new_b - a["y"]
                        new_t = min(b["y"] + b["h"] - min_h, cut_lo)
                        if new_t > b["y"]:
                            b["h"] = (b["y"] + b["h"]) - new_t
                            b["y"] = new_t
                    else:
                        new_b = max(b["y"] + min_h, cut_hi)
                        if new_b < b["y"] + b["h"]:
                            b["h"] = new_b - b["y"]
                        new_t = min(a["y"] + a["h"] - min_h, cut_lo)
                        if new_t > a["y"]:
                            a["h"] = (a["y"] + a["h"]) - new_t
                            a["y"] = new_t

    def render_translations(self, image: np.ndarray, regions: List[TextRegion],
                            original_image: np.ndarray) -> np.ndarray:
        pil_img = Image.fromarray(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
        draw = ImageDraw.Draw(pil_img)

        _rboxes: dict = {}
        _skip_echo: set = set()
        try:
            _items = []
            for region in regions:
                if not region.translated_text:
                    continue
                if self._is_json_garbage_text(region.translated_text):
                    continue
                _rb = self._region_render_box(region)
                if _rb is not None:
                    _items.append({"r": region, "x": _rb[0], "y": _rb[1],
                                   "w": _rb[2], "h": _rb[3]})
            try:
                _skip_echo = self._merge_echo_duplicate_lines(_items)
            except Exception:
                _skip_echo = set()
            self._resolve_render_box_overlaps(_items)
            for _it in _items:
                _rboxes[id(_it["r"])] = (_it["x"], _it["y"], _it["w"], _it["h"])
        except Exception:
            _rboxes = {}

        # A live reader may still have the previous review module loaded.
        # Optional diagnostics must never prevent delivery of the rendered page.
        _review_bounds = _overflow = None
        if os.environ.get("MANGA_LIVE_DIR"):
            try:
                from manga_sections.reader_review import review_bounds as _review_bounds, lettering_overflow as _overflow
            except ImportError:
                _review_bounds = None
        for region in regions:
            region._target_lang = getattr(self, "target_lang", "fa")
            if not region.translated_text:
                continue
            if id(region) in _skip_echo:
                continue
            if self._is_json_garbage_text(region.translated_text):
                print(f"  [!] رندرِ ناحیه {region.id} رد شد — پاسخِ JSONِ "
                      f"پخش‌نشده (برای پسگیری خالی شد)")
                region.translated_text = ""
                continue

            snapshot = None
            region._review_overflow = False
            if _review_bounds:
                try:
                    snapshot = _review_bounds(pil_img, _rboxes.get(id(region)))
                except Exception as exc:
                    print("[!] Layout review skipped:", type(exc).__name__)
            try:
                self._render_one_region(pil_img, draw, image, original_image,
                                        region,
                                        rbox=_rboxes.get(id(region)))
            except Exception as e:
                print(f"  [!] رندر ناحیه {region.id} خطا داد ({e}) → فال‌بک…")
                _done = False
                try:
                    import gc as _gc
                    _gc.collect()
                    try:
                        self._render_one_region(pil_img, draw, image, original_image, region,
                                                rbox=_rboxes.get(id(region)))
                    except Exception:
                        self._render_one_region(pil_img, draw, image, original_image, region)
                    _done = True
                    print(f"  [+] ناحیه {region.id} در تلاشِ دوم رندر شد.")
                except Exception:
                    pass
                if not _done and region._target_lang == "fa":
                    try:
                        self._render_one_region_fallback(
                            pil_img, draw, image, original_image, region)
                        _done = True
                        print(f"  [+] ناحیه {region.id} با رندرِ فال‌بک رندر شد.")
                    except Exception as _eb:
                        print(f"  [!] فال‌بکِ ناحیه {region.id} هم مرد ({_eb})")
                if not _done:
                    region._review_failed = True
                    try:
                        self._restore_region_pixels(
                            pil_img, image, original_image, region)
                        print(f"  [+] ناحیه {region.id} به پیکسلهایِ اصلی برگشت (حبابِ سیاه ساخته نشد).")
                    except Exception as _ec:
                        print(f"  [!] بازگردانیِ ناحیه {region.id} ناموفق ({_ec})")
                continue

            if snapshot is not None:
                try:
                    region._review_overflow = _overflow(pil_img, snapshot)
                except Exception as exc:
                    print("[!] Layout review skipped:", type(exc).__name__)

        return cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)

    def _render_one_region_fallback(self, pil_img, draw, image,
                                    original_image, region) -> None:
        txt = str(getattr(region, "translated_text", "") or "").strip()
        if not txt:
            return
        try:
            x, y, w, h = region.rect
            x, y, w, h = int(x), int(y), int(w), int(h)
        except Exception:
            return
        try:
            text_rgb, stroke_rgb = self._pick_text_and_stroke(
                image, original_image, region)
        except Exception:
            text_rgb, stroke_rgb = (255, 255, 255), (0, 0, 0)
        sw = 0
        try:
            font = self._load_font(
                max(14, min(52, max(14, h // 3))),
                (getattr(region, "bubble_style", None) or ""))
        except Exception:
            font = self._load_font(18)
        try:
            raw_lines = [s for s in txt.splitlines() if s.strip()] or [txt]
        except Exception:
            raw_lines = [txt]
        max_w = max(20, w - 8)
        lines = []
        for _ln in raw_lines:
            try:
                _sh = self._shape_farsi(_ln.strip())
            except Exception:
                _sh = _ln.strip()
            try:
                _lw = draw.textbbox((0, 0), _sh, font=font,
                                    stroke_width=sw)[2]
            except Exception:
                _lw = 0
            if _lw <= max_w or not _sh:
                lines.append(_sh)
                continue
            _cur = ""
            for _wd in _sh.split(" "):
                _cand = (_cur + " " + _wd).strip()
                try:
                    _cw = draw.textbbox((0, 0), _cand, font=font,
                                        stroke_width=sw)[2]
                except Exception:
                    _cw = 0
                if _cur and _cw > max_w:
                    lines.append(_cur)
                    _cur = _wd
                else:
                    _cur = _cand
            if _cur:
                lines.append(_cur)
        if not lines:
            lines = [txt]
        try:
            _lh = font.getbbox("آیگ", stroke_width=sw)[3] + 6
        except Exception:
            _lh = (getattr(font, "size", 16) or 16) + 8
        total_h = _lh * len(lines)
        try:
            _ang = MangaTranslator._normalize_angle_deg(
                float(getattr(region, "angle", 0.0) or 0.0))
        except Exception:
            _ang = 0.0
        if abs(_ang) >= 3.0:
            _tmp_w = max(24, max(
                (draw.textbbox((0, 0), _ln, font=font, stroke_width=sw)[2]
                 for _ln in lines), default=24) + 20)
            _tmp_h = max(24, total_h + 20)
            _tmp = Image.new("RGBA", (_tmp_w, _tmp_h), (0, 0, 0, 0))
            _td = ImageDraw.Draw(_tmp)
            _ty_l = 10
            for _ln in lines:
                _tw = _td.textbbox((0, 0), _ln, font=font, stroke_width=sw)[2]
                _tx_l = (_tmp_w - _tw) // 2
                _td.text((_tx_l, _ty_l), _ln, font=font,
                         fill=tuple(text_rgb)[:3] + (255,),
                         stroke_width=sw,
                         stroke_fill=tuple(stroke_rgb)[:3] + (255,))
                _ty_l += _lh
            _rot = _tmp.rotate(-_ang, expand=True, resample=Image.BICUBIC)
            _rw, _rh = _rot.size
            _sc = min(1.0, max(24, int(w * 1.04)) / max(1, _rw),
                      max(24, int(h * 1.04)) / max(1, _rh))
            if _sc < 0.99:
                _rot = _rot.resize(
                    (max(8, int(_rw * _sc)), max(8, int(_rh * _sc))),
                    Image.LANCZOS)
                _rw, _rh = _rot.size
            _px = max(0, x + (w - _rw) // 2)
            _py = max(0, y + (h - _rh) // 2)
            pil_img.paste(_rot, (_px, _py), _rot)
            return
        _ty = max(0, y + max(0, (h - total_h) // 2))
        for _ln in lines:
            try:
                _tw = draw.textbbox((0, 0), _ln, font=font,
                                    stroke_width=sw)[2]
            except Exception:
                _tw = 0
            _tx = max(0, x + max(0, (w - _tw) // 2))
            draw.text((_tx, _ty), _ln, font=font,
                      fill=tuple(text_rgb)[:3],
                      stroke_width=sw,
                      stroke_fill=tuple(stroke_rgb)[:3])
            _ty += _lh

    def _restore_region_pixels(self, pil_img, image, original_image,
                               region) -> None:
        try:
            x, y, w, h = region.rect
            x, y, w, h = int(x), int(y), int(w), int(h)
        except Exception:
            return
        H, W = original_image.shape[:2]
        x0, y0 = max(0, x), max(0, y)
        x1, y1 = min(W, x + w), min(H, y + h)
        if x1 - x0 < 2 or y1 - y0 < 2:
            return
        _crop = original_image[y0:y1, x0:x1]
        _rgb = cv2.cvtColor(_crop, cv2.COLOR_BGR2RGB)
        pil_img.paste(Image.fromarray(_rgb), (x0, y0))

    def _draw_debug_regions(self, image: np.ndarray,
                            regions: List[TextRegion],
                            det_quads: Optional[list] = None) -> np.ndarray:
      vis = image.copy()

      colors = {
        "dialogue": (0, 0, 255),
        "promo": (0, 165, 255),
        "sfx": (255, 255, 0),
        "junk": (128, 128, 128),
    }

      for r in regions:
        x, y, w, h = r.rect
        color = colors.get(r.kind, (0, 0, 255))

        cv2.rectangle(vis, (x, y), (x + w, y + h), color, 2)

        cx = x + w // 2
        cv2.circle(vis, (cx, y + h // 2), 3, (0, 255, 255), -1)

        label = f"[{r.id}] {r.kind[:3].upper()}"
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 1)
        cv2.rectangle(vis, (x, y - th - 6), (x + tw + 4, y), color, -1)
        cv2.putText(vis, label, (x + 2, y - 4),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1, cv2.LINE_AA)

        short = (r.source_text or "")[:28]
        if short:
            cv2.putText(vis, short, (x, y + h + 14),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 200, 0), 1, cv2.LINE_AA)
        try:
            _ct = f"({x},{y} {w}x{h})"
            (_cw, _ch), _ = cv2.getTextSize(_ct, cv2.FONT_HERSHEY_SIMPLEX,
                                            0.38, 1)
            _cy = y + h + 34
            cv2.rectangle(vis, (x, _cy), (x + _cw + 4, _cy + _ch + 6),
                          (30, 30, 30), -1)
            cv2.putText(vis, _ct, (x + 2, _cy + _ch + 2),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.38, (0, 255, 255),
                        1, cv2.LINE_AA)
        except Exception:
            pass

        ai = (r.translated_text or "").strip()
        if ai:

            ai_show = ai if all(ord(c) < 128 for c in ai[:20]) else f"AI[{r.id}] OK"
            cv2.putText(vis, ai_show[:32], (x, y + h + 28),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 128, 0), 1, cv2.LINE_AA)
            st = (getattr(r, "bubble_style", None) or "").strip()
            if st:
                cv2.putText(vis, st, (x + 2, y + 14),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 255, 255), 1, cv2.LINE_AA)

      try:
        _dq = list(det_quads) if det_quads is not None else []
        for _q in _dq:
          _pts = np.asarray(_q, dtype=np.int32).reshape(-1, 1, 2)
          cv2.polylines(vis, [_pts], True, (255, 0, 0), 2, cv2.LINE_AA)
      except Exception:
        pass

      _det_raw0 = None
      for _r0 in regions:
        _v0 = getattr(_r0, "det_raw", None)
        if _v0:
          _det_raw0 = _v0
          break
      if _det_raw0:
        try:
          _v_h, _v_w = vis.shape[:2]
          for _di, (_dbox, _dcls) in enumerate(_det_raw0):
            try:
              _dx1 = max(0, int(_dbox[0]))
              _dy1 = max(0, int(_dbox[1]))
              _dx2 = max(_dx1 + 1, min(int(_dbox[2]), _v_w - 1))
              _dy2 = max(_dy1 + 1, min(int(_dbox[3]), _v_h - 1))
              cv2.rectangle(vis, (_dx1, _dy1), (_dx2, _dy2),
                            (0, 255, 0), 3)
              cv2.putText(vis, f"D{_di:02d} {_dcls}".strip(),
                          (_dx1 + 4, min(_v_h - 2, _dy1 + 26)),
                          cv2.FONT_HERSHEY_SIMPLEX, 0.8,
                          (0, 255, 0), 2, cv2.LINE_AA)
            except Exception:
              continue
        except Exception:
          pass

      try:
        _ovl = {"size": [int(vis.shape[1]), int(vis.shape[0])],
                "det": [], "pdet": [], "rec": []}
        for _dbox, _dcls in (_det_raw0 or []):
          _ovl["det"].append([int(_dbox[0]), int(_dbox[1]),
                              int(_dbox[2]), int(_dbox[3]),
                              str(_dcls or "")])
        for _q in (list(det_quads) if det_quads is not None else []):
          _qq = np.asarray(_q, dtype=np.float32).reshape(-1, 2)
          _ovl["pdet"].append([[round(float(_x), 1), round(float(_y), 1)]
                               for _x, _y in _qq])
        def _pdet_iou(a2, b2) -> float:
            try:
                ax1, ay1 = float(a2[:, 0].min()), float(a2[:, 1].min())
                ax2, ay2 = float(a2[:, 0].max()), float(a2[:, 1].max())
                bx1, by1 = float(b2[:, 0].min()), float(b2[:, 1].min())
                bx2, by2 = float(b2[:, 0].max()), float(b2[:, 1].max())
                _iw = max(0.0, min(ax2, bx2) - max(ax1, bx1))
                _ih = max(0.0, min(ay2, by2) - max(ay1, by1))
                _inter = _iw * _ih
                _un = (ax2 - ax1) * (ay2 - ay1) \
                    + (bx2 - bx1) * (by2 - by1) - _inter
                return _inter / max(1e-6, _un)
            except Exception:
                return 0.0
        for _r in (regions or []):
            for _p in (getattr(_r, "ocr_polys", None) or []):
                try:
                    _qq2 = np.asarray(_p, dtype=np.float32).reshape(-1, 2)
                except Exception:
                    continue
                if _qq2.shape[0] < 3 or _qq2.size < 6:
                    continue
                _dup = False
                for _e in _ovl["pdet"]:
                    try:
                        _ee = np.asarray(_e, dtype=np.float32).reshape(-1, 2)
                        if _pdet_iou(_qq2, _ee) >= 0.55:
                            _dup = True
                            break
                    except Exception:
                        continue
                if _dup:
                    continue
                _ovl["pdet"].append(
                    [[round(float(_x), 1), round(float(_y), 1)]
                     for _x, _y in _qq2])
        for _r in (regions or []):
          try:
            _ovl["rec"].append([
              int(_r.rect[0]), int(_r.rect[1]),
              int(_r.rect[2]), int(_r.rect[3]),
              str(getattr(_r, "kind", "") or ""),
              (str(getattr(_r, "source_text", "") or ""))[:80],
              (str(getattr(_r, "translated_text", "") or ""))[:80]])
          except Exception:
            continue
        _vis2 = vis.view(_DebugPageVis)
        _vis2.ovl = _ovl
        _vis2.base = image
        return _vis2
      except Exception:
        return vis

    @staticmethod
    def _skew_from_quads(core_bgr: np.ndarray, quads, ox: int, oy: int, inset: int) -> float:

        try:
            g = cv2.cvtColor(core_bgr, cv2.COLOR_BGR2GRAY)
            med = float(np.median(g))
            ink = (g < max(60, med - 45)).astype(np.uint8) * 255
            h_c, w_c = ink.shape[:2]
            zone = np.zeros_like(ink)
            got = False
            for p in list(quads or []):
                pts = np.asarray(p, dtype=np.float32).reshape(-1, 2).copy()
                pts[:, 0] -= ox + inset
                pts[:, 1] -= oy + inset
                cv2.fillPoly(zone, [pts.astype(np.int32)], 255)
                got = True
            if not got:
                return 0.0
            zone = cv2.dilate(zone, np.ones((5, 5), np.uint8), iterations=1)
            ink = cv2.bitwise_and(ink, zone)
            ink = cv2.dilate(ink, np.ones((3, 3), np.uint8), iterations=1)
            n, lab, st, cents = cv2.connectedComponentsWithStats(ink, connectivity=8)
            pts_list = []
            for i in range(1, n):
                a = int(st[i, cv2.CC_STAT_AREA])
                if a < 60:
                    continue
                pts_list.append(cents[i])
            if len(pts_list) < 3:
                return 0.0
            data = np.asarray(pts_list, dtype=np.float32)
            _, eig, _ = cv2.PCACompute2(data, mean=None)
            v = eig[0]
            a = float(np.degrees(np.arctan2(float(v[1]), float(v[0]))))
            if a > 90:
                a -= 180.0
            elif a < -90:
                a += 180.0
            return a
        except Exception:
            return 0.0

    @staticmethod
    def _pdf_to_images(pdf_path: str, dest_dir: str) -> List[str]:
        import fitz
        os.makedirs(dest_dir, exist_ok=True)
        doc = fitz.open(pdf_path)
        zoom = 200 / 72
        matrix = fitz.Matrix(zoom, zoom)
        files = []
        for i, page in enumerate(doc):
            pix = page.get_pixmap(matrix=matrix)
            out_file = os.path.join(dest_dir, f"page_{i + 1:03d}.png")
            pix.save(out_file)
            files.append(out_file)
        doc.close()
        return files

    def _save_as_pdf(self, image_paths_in_order: List[str], out_path: str, strict=False) -> None:
        images = []
        for p in image_paths_in_order:
            if not os.path.isfile(p):
                print(f"    [!] صفحهٔ گمشده در PDF رد شد: {os.path.basename(p)}")
                continue
            try:
                im = Image.open(p).convert("RGB")
            except Exception as e:
                print(f"    [!] صفحهٔ خراب در PDF رد شد: "
                      f"{os.path.basename(p)} ({str(e)[:60]})")
                continue

            if im.size[0] < 8 or im.size[1] < 8:
                print(f"    [!] رد تصویر خیلی کوچک در PDF: {os.path.basename(p)} {im.size}")
                continue
            images.append(im)
        if strict and len(images) != len(image_paths_in_order):
            raise ValueError("صفحه‌ای خوانده نشد. خروجی قبلی حفظ شد.")
        if not images:
            raise ValueError("هیچ تصویری برای ساخت PDF وجود نداره.")
        os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)

        q = int(np.clip(int(getattr(self, "img_quality", 90) or 90), 40, 88))
        images[0].save(
            out_path,
            save_all=True,
            append_images=images[1:],
            resolution=150.0,
            quality=q,
            optimize=True,
        )

    def _finalize_output_images(self, files: List[str]) -> int:
        _t0 = time.time()
        n = 0
        for p in files:
            try:
                if not os.path.isfile(p):
                    continue
                img = MangaTranslator._imread_any(p)
                if img is None:
                    continue
                self._write_image(img, p, final=True)
                n += 1
            except Exception:
                pass
        if n:
            print(f"[*] فشرده‌سازی نهاییِ {n} صفحه "
                  f"({time.time() - _t0:.1f}s) — خروجی‌ها سبک شدند",
                  flush=True)
        return n

    @staticmethod
    def _save_as_zip(folder: str, out_path: str) -> None:
        os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)

        with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            for name in sorted(os.listdir(folder), key=MangaTranslator._natural_sort_key):
                zf.write(os.path.join(folder, name), arcname=name)

    def _save_as_psd(self, image_paths_in_order: List[str], out_path: str) -> None:

        try:
            from pytoshop.user.nested_layers import Image as PsdLayer
            from pytoshop.user.nested_layers import nested_layers_to_psd
            from pytoshop import enums as psd_enums
            from pytoshop.image_data import ImageData
        except ImportError:
            print("[*] نصب pytoshop برای خروجی PSD ...")
            subprocess.check_call(
                [sys.executable, "-m", "pip", "install", "-q", "pytoshop"],
            )
            from pytoshop.user.nested_layers import Image as PsdLayer
            from pytoshop.user.nested_layers import nested_layers_to_psd
            from pytoshop import enums as psd_enums
            from pytoshop.image_data import ImageData

        pages: List[np.ndarray] = []
        for p in image_paths_in_order:
            im = cv2.imread(p, cv2.IMREAD_UNCHANGED)
            if im is None:
                print(f"    [!] رد تصویر در PSD: {os.path.basename(p)}")
                continue
            if im.ndim == 2:
                im = cv2.cvtColor(im, cv2.COLOR_GRAY2BGR)
            elif im.shape[2] == 4:
                bgr = im[:, :, :3].astype(np.float32)
                a = im[:, :, 3:4].astype(np.float32) / 255.0
                im = (bgr * a + 255.0 * (1.0 - a)).astype(np.uint8)
            elif im.shape[2] > 4:
                im = im[:, :, :3]
            pages.append(im)
        if not pages:
            raise ValueError("هیچ تصویری برای ساخت PSD وجود ندارد.")

        max_h = max(im.shape[0] for im in pages)
        max_w = max(im.shape[1] for im in pages)
        use_psb = max_h > 30000 or max_w > 30000
        version = psd_enums.Version.version_2 if use_psb else psd_enums.Version.version_1

        def _place_on_canvas(bgr: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:

            h, w = bgr.shape[:2]
            canvas = np.zeros((max_h, max_w, 3), dtype=np.uint8)
            alpha = np.zeros((max_h, max_w), dtype=np.uint8)
            x0 = max(0, (max_w - w) // 2)
            canvas[:h, x0:x0 + w] = bgr
            alpha[:h, x0:x0 + w] = 255
            rgb = cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB)
            return rgb, alpha

        def _to_layer(name: str, bgr: np.ndarray) -> "PsdLayer":
            rgb, alpha = _place_on_canvas(bgr)
            return PsdLayer(
                name=name[:250],
                channels={
                    -1: np.ascontiguousarray(alpha),
                    0: np.ascontiguousarray(rgb[:, :, 0]),
                    1: np.ascontiguousarray(rgb[:, :, 1]),
                    2: np.ascontiguousarray(rgb[:, :, 2]),
                },
                opacity=255,
                visible=True,
            )

        layers = [_to_layer(f"page_{i + 1:03d}", im) for i, im in enumerate(pages)]
        layers = list(reversed(layers))

        print(
            f"[*] ساخت PSD: {len(pages)} لایه | بوم {max_w}×{max_h}"
            f"{' | PSB' if use_psb else ''} ..."
        )
        psd = nested_layers_to_psd(
            layers,
            color_mode=psd_enums.ColorMode.rgb,
            version=version,
            compression=psd_enums.Compression.raw,
        )

        preview_bgr = pages[0]
        preview_rgb, _ = _place_on_canvas(preview_bgr)
        comp = np.stack(
            [
                np.ascontiguousarray(preview_rgb[:, :, 0]),
                np.ascontiguousarray(preview_rgb[:, :, 1]),
                np.ascontiguousarray(preview_rgb[:, :, 2]),
            ],
            axis=0,
        )

        nch = int(getattr(psd, "num_channels", 3) or 3)
        if nch >= 4:
            alpha = np.zeros((max_h, max_w), dtype=np.uint8)
            h0, w0 = preview_bgr.shape[:2]
            x0 = max(0, (max_w - w0) // 2)
            alpha[:h0, x0:x0 + w0] = 255
            comp = np.concatenate([comp, alpha[None, ...]], axis=0)
        psd.image_data = ImageData(
            channels=comp,
            compression=psd_enums.Compression.raw,
        )

        os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
        with open(out_path, "wb") as f:
            psd.write(f)
        size_mb = os.path.getsize(out_path) / (1024 * 1024)
        print(f"  - PSD ذخیره شد ({size_mb:.1f} MB): {out_path}")
        print("  - پیش‌نمایش ترکیبی = صفحه ۱ (برای IrfanView/ویندوز)")

    def _write_image(self, image: np.ndarray, path: str,
                     final: bool = False,
                     quality: Optional[int] = None) -> None:
        ext = os.path.splitext(path)[1].lower()

        out_image = image
        try:
            _pp = os.environ.get("MANGA_PROBE_REPAIR", "")
            if _pp and getattr(self, "_probe_repair_pts", None):
                for (_px, _py) in self._probe_repair_pts:
                    print(f"  [PROBE] write @{_px},{_py} "
                          f"val={image[_py, _px]} shape={image.shape} "
                          f"path={os.path.basename(path)}", flush=True)
        except Exception:
            pass
        if os.environ.get("MANGA_DEBUG_LEFTOVER") == "1":
            try:
                cv2.imwrite("/tmp/ct38/write_input_debug.png", out_image)
            except Exception:
                pass
        if out_image is None or out_image.size == 0:
            raise ValueError(f"تصویر خالی برای ذخیره: {path}")
        if out_image.dtype != np.uint8:
            out_image = np.clip(out_image, 0, 255).astype(np.uint8)
        out_image = np.ascontiguousarray(out_image)

        if self.max_output_width and self.max_output_width > 0:
            target_w = int(self.max_output_width)
            if out_image.shape[1] != target_w:
                scale = target_w / float(out_image.shape[1])
                new_h = max(1, int(round(out_image.shape[0] * scale)))
                interp = cv2.INTER_AREA if scale < 1.0 else cv2.INTER_CUBIC
                out_image = cv2.resize(out_image, (target_w, new_h), interpolation=interp)
                out_image = np.ascontiguousarray(out_image)
        if os.environ.get("MANGA_DEBUG_LEFTOVER") == "1":
            import traceback as _tbw
            print(f"    [dbg-write] path={path} shape={out_image.shape} "
                  f"q={int(np.clip(int(self.img_quality), 40, 100))}")
            _tbw.print_stack(limit=6)

        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        _q_user = int(quality if quality is not None else self.img_quality)
        q = int(np.clip(_q_user, 40, 100))
        if quality is None and _q_user == 90:
            q = 85
        if not final and ext in (".jpg", ".jpeg", ".webp", ".png"):
            try:
                if ext == ".webp":
                    ok_w = cv2.imwrite(path, out_image, [int(cv2.IMWRITE_WEBP_QUALITY), q])
                elif ext in (".jpg", ".jpeg"):
                    ok_w = cv2.imwrite(path, out_image, [int(cv2.IMWRITE_JPEG_QUALITY), q])
                else:
                    ok_w = cv2.imwrite(path, out_image, [int(cv2.IMWRITE_PNG_COMPRESSION), 1])
                if ok_w:
                    return
            except Exception:
                pass
        rgb = cv2.cvtColor(out_image, cv2.COLOR_BGR2RGB)
        pil = Image.fromarray(rgb)

        if ext == ".webp":

            _m = 6 if final else 1
            pil.save(
                path, format="WEBP", quality=q, method=_m,
                exact=False,
            )
        elif ext in (".jpg", ".jpeg"):

            sub = 0 if q >= 90 else 2
            pil.save(
                path, format="JPEG", quality=q, optimize=True,
                progressive=True, subsampling=sub,
            )
        elif ext == ".png":

            pil.save(path, format="PNG", optimize=True, compress_level=9)
        else:
            cv2.imwrite(path, out_image)

        if final and ext in (".webp", ".jpg", ".jpeg"):
            try:
                if os.path.getsize(path) > 1310720:
                    q2 = max(72, q - 8)
                    tmp = path + ".tmp"
                    if ext == ".webp":
                        pil.save(tmp, format="WEBP", quality=q2,
                                 method=6, exact=False)
                    else:
                        pil.save(
                            tmp, format="JPEG", quality=q2, optimize=True,
                            progressive=True,
                            subsampling=(0 if q2 >= 90 else 2),
                        )
                    if (os.path.isfile(tmp)
                            and os.path.getsize(tmp) < os.path.getsize(path)):
                        os.replace(tmp, path)
                    elif os.path.isfile(tmp):
                        os.remove(tmp)
            except Exception:
                pass

    @staticmethod
    def _save_as_html(image_paths: List[str], out_path: str, title: str = "مانهوا ترجمه شده") -> None:
        os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)

        css = """
* { box-sizing: border-box; margin: 0; padding: 0; }
html, body { background: #0a0a0b; }
.strip {
  max-width: 900px;
  margin: 0 auto;
  background: #000;
}
.strip img {
  width: 100%;
  height: auto;
  display: block;
  vertical-align: top;
}
"""

        parts = [
            "<!DOCTYPE html>",
            '<html lang="fa" dir="rtl">',
            "<head>",
            '<meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            '<meta name="color-scheme" content="dark">',
            '<meta name="theme-color" content="#0a0a0b">',
            f"<title>{title}</title>",
            "<style>",
            css.strip(),
            "</style>",
            "</head>",
            "<body>",
            '<div class="strip">',
        ]

        for i, p in enumerate(image_paths, 1):
            with open(p, "rb") as f:
                data = f.read()
            ext = os.path.splitext(p)[1].lower().lstrip(".")
            mime = {
                "jpg": "image/jpeg",
                "jpeg": "image/jpeg",
                "png": "image/png",
                "webp": "image/webp",
            }.get(ext, "image/jpeg")
            b64 = base64.b64encode(data).decode("ascii")
            parts.append(
                f'<img src="data:{mime};base64,{b64}" alt="" '
                f'loading="{"eager" if i <= 2 else "lazy"}" decoding="async">'
            )

        parts.append("</div>")
        parts.append("</body></html>")

        with open(out_path, "w", encoding="utf-8") as f:
            f.write("\n".join(parts))

    @staticmethod
    def _cleanup_previous_artifacts(output_path: str, keep_outputs: bool = False) -> None:
        abs_out = os.path.abspath(output_path)
        parent = os.path.dirname(abs_out) or "."
        current_base = os.path.basename(abs_out)
        current_cache = MangaTranslator._cache_dir_for(abs_out)
        current_stem = os.path.splitext(current_base)[0]

        if not os.path.isdir(parent):
            return

        series_prefix = current_stem
        for marker in ("-chapter-", "_chapter_", "-ch-", "_ch-"):
            if marker in current_stem.lower():
                idx = current_stem.lower().index(marker)
                series_prefix = current_stem[:idx]
                break
        if len(series_prefix) < 3:
            series_prefix = current_stem[: max(4, len(current_stem) // 2)]

        removed = 0
        for name in os.listdir(parent):
            path = os.path.join(parent, name)

            if name.endswith(".cache") and os.path.isdir(path):
                if os.path.abspath(path) != os.path.abspath(current_cache):
                    print(f"[*] پاک کردن کش قدیمی: {name}")
                    shutil.rmtree(path, ignore_errors=True)
                    removed += 1
                continue

            if keep_outputs:
                continue

            low = name.lower()
            if not low.endswith((".pdf", ".html", ".zip", ".psd")):
                continue
            if os.path.abspath(path) == abs_out:
                continue
            if not os.path.isfile(path):
                continue

            stem = os.path.splitext(name)[0]
            if series_prefix and series_prefix.lower() in stem.lower():
                try:
                    print(f"[*] پاک کردن خروجی قدیمی: {name}")
                    os.remove(path)
                    removed += 1
                except OSError as e:
                    print(f"    [!] نتوانست پاک شود ({name}): {e}")

        if removed:
            print(f"[*] {removed} مورد قدیمی پاک شد.")
        else:
            print("[*] مورد قدیمی برای پاک کردن پیدا نشد.")

    @staticmethod
    def _extract_title_skips_from_path(path_or_url: str) -> List[str]:
        from urllib.parse import urlparse, unquote

        raw = path_or_url.strip()
        if MangaTranslator._is_url(raw):
            path = unquote(urlparse(raw).path)
        else:
            path = raw

        parts = [p for p in re.split(r"[/\\]+", path) if p]
        skip: List[str] = []
        noise = {
            "comics", "comic", "manga", "manhwa", "reader", "en", "chapter",
            "chapters", "series", "title", "www", "http", "https", "cdn",
            "asurascans", "asura", "mgeko", "webtoon", "page", "pages",
        }

        candidates = []
        for p in parts:
            pl = p.lower()
            if re.fullmatch(r"\d+", pl):
                continue
            if pl in noise:
                continue
            if pl.endswith((".jpg", ".png", ".webp", ".jpeg", ".html", ".pdf")):
                continue

            cleaned = re.sub(r"^[a-z]{0,4}\d+-", "", pl)
            cleaned = re.sub(r"-[a-f0-9]{6,}$", "", cleaned)
            if cleaned and cleaned not in noise:
                candidates.append(cleaned)
            if pl not in candidates and pl not in noise:
                candidates.append(pl)

        for c in candidates:

            compact = re.sub(r"[^a-z0-9]", "", c)
            if len(compact) >= 5:
                skip.append(compact)
            tokens = [t for t in re.split(r"[-_]+", c) if t and t not in noise and not t.isdigit()]
            if len(tokens) >= 2:

                for n in range(2, min(len(tokens), 4) + 1):
                    for i in range(0, len(tokens) - n + 1):
                        chunk = "".join(tokens[i:i + n])
                        if len(chunk) >= 5:
                            skip.append(chunk)

                full = "".join(tokens)
                if len(full) >= 5:
                    skip.append(full)

        seen = set()
        out = []
        for s in skip:
            if s not in seen:
                seen.add(s)
                out.append(s)
        return out
