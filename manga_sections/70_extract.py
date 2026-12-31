# BUILD-STRIP-START
class _MangaTranslatorBody_70:
# BUILD-STRIP-END
    @staticmethod
    def _normalize_angle_deg(a: float) -> float:
        try:
            v = float(a)
            if v != v or v in (float("inf"), float("-inf")):
                return 0.0
            v = ((v + 180.0) % 360.0) - 180.0
            if v <= -180.0:
                v += 360.0
            return v
        except Exception:
            return 0.0

    @staticmethod
    def _estimate_skew_angle(crop_bgr: np.ndarray) -> float:

        try:
            g = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2GRAY)
            med = float(np.median(g))
            ink = (g < max(60, med - 45)).astype(np.uint8) * 255
            ink = cv2.dilate(ink, np.ones((3, 3), np.uint8), iterations=2)
            n, lab, st, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
            crop_area = float(max(1, crop_bgr.shape[0] * crop_bgr.shape[1]))
            angs: List[float] = []
            for i in range(1, n):
                a = int(st[i, cv2.CC_STAT_AREA])
                bw = int(st[i, cv2.CC_STAT_WIDTH])
                bh = int(st[i, cv2.CC_STAT_HEIGHT])
                if a < 150 or max(bw, bh) < 40:
                    continue
                if a > 0.5 * crop_area:
                    continue
                x0, y0 = int(st[i, cv2.CC_STAT_LEFT]), int(st[i, cv2.CC_STAT_TOP])
                yy, xx = np.nonzero(lab[y0:y0 + bh, x0:x0 + bw] == i)
                pts = np.column_stack((xx + x0, yy + y0)).astype(np.float32)
                rect = cv2.minAreaRect(pts)
                rw_m, rh_m = float(rect[1][0]), float(rect[1][1])
                if max(rw_m, rh_m) < 1.8 * max(1.0, min(rw_m, rh_m)):
                    continue
                box = cv2.boxPoints(rect)
                best_a, best_len = 0.0, 0.0
                for k in range(4):
                    p0, p1 = box[k], box[(k + 1) % 4]
                    dx, dy = float(p1[0] - p0[0]), float(p1[1] - p0[1])
                    ln = float(np.hypot(dx, dy))
                    if ln > best_len:
                        best_len = ln
                        if dx < 0.0 or (dx == 0.0 and dy < 0.0):
                            dx, dy = -dx, -dy
                        best_a = float(np.degrees(np.arctan2(dy, dx)))
                if best_a > 90.0:
                    best_a -= 180.0
                elif best_a < -90.0:
                    best_a += 180.0
                angs.append(best_a)
            if not angs:
                return 0.0
            r2 = np.deg2rad(np.asarray(angs, dtype=np.float64) * 2.0)
            mean_2 = float(np.arctan2(np.median(np.sin(r2)), np.median(np.cos(r2))))
            return float(np.degrees(mean_2) * 0.5)
        except Exception:
            return 0.0

    @staticmethod
    def _orient_rec_quality(rr) -> float:
        try:
            if not rr:
                return 0.0
            txt, conf = str(rr[0]).strip(), float(rr[1])
        except Exception:
            return 0.0
        if not txt:
            return 0.0
        _lat = sum(1 for c in txt if c.isascii() and c.isalpha())
        _cjk = sum(1 for c in txt
                   if (0x3040 <= ord(c) <= 0x30FF)
                   or (0x3400 <= ord(c) <= 0x9FFF)
                   or (0xAC00 <= ord(c) <= 0xD7AF))
        return conf * 2.0 + max(_lat, _cjk) * 0.5

    @staticmethod
    def _dup_line_pair(t1, t2, bb1, bb2) -> bool:
        try:
            _s1 = re.sub(r"[\W_]+", "", str(t1 or "").lower())
            _s2 = re.sub(r"[\W_]+", "", str(t2 or "").lower())
            if not _s1 or len(_s1) < 3:
                return False
            if _s1 != _s2 and not (len(_s1) >= 6 and len(_s2) >= 6
                                    and sorted(_s1) == sorted(_s2)):
                return False
            y_ov = max(0.0, min(bb1[3], bb2[3]) - max(bb1[1], bb2[1]))
            h_min = max(1.0, min(bb1[3] - bb1[1], bb2[3] - bb2[1]))
            x_ov = max(0.0, min(bb1[2], bb2[2]) - max(bb1[0], bb2[0]))
            w_min = max(1.0, min(bb1[2] - bb1[0], bb2[2] - bb2[0]))
            x_gap = max(0.0, max(bb1[0], bb2[0]) - min(bb1[2], bb2[2]))
            return (y_ov / h_min) >= 0.55 and (x_ov / w_min) >= 0.25 \
                and x_gap <= 0.9 * w_min
        except Exception:
            return False

    @staticmethod
    def _orient_det_metrics(quads, crop_hw):
        try:
            h, w = crop_hw
            crop_area = max(1.0, float(h) * float(w))
            n = 0
            n_horiz = 0
            blob = 0.0
            for q in (quads or []):
                _q = np.asarray(q, dtype=np.float32).reshape(-1, 2)
                if _q.shape[0] < 4:
                    continue
                bw = float(_q[:, 0].max() - _q[:, 0].min())
                bh = float(_q[:, 1].max() - _q[:, 1].min())
                if bw < 6 or bh < 6:
                    continue
                n += 1
                if bw >= bh * 0.9:
                    n_horiz += 1
                blob = max(blob, (bw * bh) / crop_area)
            _pen = 1.0
            if n == 1 and blob > 0.55:
                _pen = 0.5
            elif blob > 0.72:
                _pen = 0.6
            return (float(n_horiz) * 2.0 + float(n)) * _pen
        except Exception:
            return 0.0

    def _orient_probe(self, crop0: np.ndarray):
        _fn_det = getattr(self.ocr, "det_only", None)
        _fn_rec = getattr(self.ocr, "rec_only", None)
        if not callable(_fn_det):
            return None
        ch0_, cw0_ = crop0.shape[:2]
        _m = max(ch0_, cw0_)
        if _m < 200:
            _sc = 2.4
        elif _m < 360:
            _sc = 1.8
        elif _m < 600:
            _sc = 1.35
        else:
            _sc = 1.0
        _crop = crop0 if _sc <= 1.01 else cv2.resize(
            crop0, None, fx=_sc, fy=_sc, interpolation=cv2.INTER_CUBIC)
        try:
            quads0 = _fn_det(_crop) or []
        except Exception:
            return None
        if not quads0:
            return None
        h, w = _crop.shape[:2]
        _vert_n = 0
        _n0 = 0
        for q in quads0:
            try:
                _q = np.asarray(q, dtype=np.float32).reshape(-1, 2)
                if _q.shape[0] < 4:
                    continue
                bw = float(_q[:, 0].max() - _q[:, 0].min())
                bh = float(_q[:, 1].max() - _q[:, 1].min())
                if bw < 6 or bh < 6:
                    continue
                _n0 += 1
                if bh > bw * 1.25:
                    _vert_n += 1
            except Exception:
                continue
        if _n0 == 0:
            return None
        _latin = _latin_lang(self)
        if not _latin and _vert_n >= max(2, int(0.55 * _n0)):
            return (0, 0.0)
        _crop180 = cv2.rotate(_crop, cv2.ROTATE_180)
        try:
            quads180 = _fn_det(_crop180) or []
        except Exception:
            quads180 = []
        d0 = MangaTranslator._orient_det_metrics(quads0, (h, w))
        d180 = MangaTranslator._orient_det_metrics(quads180, (h, w))
        _probe_deg = None
        if d180 > d0 * 1.30 + 1.0:
            _probe_deg = 180.0
        elif d0 > d180 * 1.30 + 1.0:
            _probe_deg = 0.0
        if _probe_deg is None and callable(_fn_rec):
            def _sample_score(crop, quads):
                boxes = []
                for q in (quads or []):
                    try:
                        _q = np.asarray(q, dtype=np.float32).reshape(-1, 2)
                        if _q.shape[0] < 4:
                            continue
                        boxes.append((float(_q[:, 0].min()),
                                      float(_q[:, 1].min()),
                                      float(_q[:, 0].max()),
                                      float(_q[:, 1].max())))
                    except Exception:
                        continue
                boxes.sort(key=lambda b: (b[2] - b[0]) * (b[3] - b[1]),
                           reverse=True)
                ch, cw = crop.shape[:2]
                usable = [b for b in boxes
                          if (b[2] - b[0]) >= (b[3] - b[1]) * 0.8
                          and (b[3] - b[1]) <= 0.55 * ch][:2]
                if not usable:
                    try:
                        _g = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
                        _med = float(np.median(_g))
                        if _med >= 120:
                            _ink = (_g < max(60.0, _med - 45.0))
                        elif _med <= 108:
                            _ink = (_g > min(200.0, _med + 45.0))
                        else:
                            return 0.0
                        _rows = _ink.mean(axis=1)
                        _on = _rows > 0.03
                        _bands = []
                        _st = None
                        _gap = 0
                        for _i, _v in enumerate(_on):
                            if _v:
                                if _st is None:
                                    _st = _i
                                _gap = 0
                            elif _st is not None:
                                _gap += 1
                                if _gap >= 4:
                                    _bands.append((_st, _i - _gap))
                                    _st = None
                        if _st is not None:
                            _bands.append((_st, len(_on) - 1))
                        _bands = [(_a, _b) for (_a, _b) in _bands
                                  if _b - _a >= 7]
                        if not _bands:
                            return 0.0
                        _cols = _ink[_bands[0][0]:_bands[0][1] + 1] \
                            .mean(axis=0)
                        _cx = np.flatnonzero(_cols > 0.02)
                        if len(_cx) < 6:
                            return 0.0
                        usable = [(
                            float(_cx[0]), float(_bands[0][0]),
                            float(_cx[-1]), float(_bands[0][1]))]
                    except Exception:
                        return 0.0
                _s = 0.0
                for (bx1, by1, bx2, by2) in usable:
                    _x1, _y1 = max(0, int(bx1) - 2), max(0, int(by1) - 2)
                    _x2 = min(cw, int(bx2) + 3)
                    _y2 = min(ch, int(by2) + 3)
                    if _x2 - _x1 < 8 or _y2 - _y1 < 8:
                        continue
                    strip = crop[_y1:_y2, _x1:_x2]
                    if strip.size == 0:
                        continue
                    if strip.shape[0] < 28 and strip.shape[1] >= strip.shape[0]:
                        strip = cv2.resize(strip, None, fx=2.0, fy=2.0,
                                           interpolation=cv2.INTER_CUBIC)
                    try:
                        _s += MangaTranslator._orient_rec_quality(
                            _fn_rec(strip, False))
                    except TypeError:
                        try:
                            _s += MangaTranslator._orient_rec_quality(
                                _fn_rec(strip))
                        except Exception:
                            pass
                    except Exception:
                        pass
                return _s
            s0 = _sample_score(_crop, quads0)
            s180 = _sample_score(_crop180, quads180)
            if s180 > s0 * 1.15 + 0.5 and s180 > s0 + 0.8:
                _probe_deg = 180.0
            elif s0 >= s180 and s0 > 0.0:
                _probe_deg = 0.0
        if _probe_deg == 180.0:
            return (cv2.ROTATE_180, 180.0)
        if _probe_deg == 0.0:
            if _latin and _vert_n >= max(2, int(0.6 * _n0)):
                try:
                    n90 = len(_fn_det(
                        cv2.rotate(_crop, cv2.ROTATE_90_CLOCKWISE)) or [])
                    n270 = len(_fn_det(
                        cv2.rotate(_crop,
                                   cv2.ROTATE_90_COUNTERCLOCKWISE)) or [])
                except Exception:
                    n90 = n270 = 0
                if max(n90, n270) >= 2 and max(n90, n270) > 1.5 * _n0:
                    if n90 >= n270:
                        return (cv2.ROTATE_90_CLOCKWISE, -90.0)
                    return (cv2.ROTATE_90_COUNTERCLOCKWISE, 90.0)
            return None
        return None

    _SYSTEM_KEYWORDS = (
        "system", "info", "information", "quest", "mission", "level", "status",
        "window", "menu", "alert", "notice", "warning", "shop", "store",
        "skill", "inventory", "reward", "daily", "weekly", "tutorial",
        "settings", "objective", "complete", "completed", "failed", "bonus",
        "achievement", "notification", "loading", "confirm", "cancel",
        "accept", "decline", "points", "exp", "time left", "countdown",
        "timer", "update", "guild", "dungeon", "penalty", "runaway",
        "システム", "情報", "インフォ", "クエスト", "ミッション", "レベル",
        "ステータス", "警告", "注意", "通知", "ショップ", "商店", "アイテム",
        "報酬", "デイリー", "ウィークリー", "達成", "実績", "完了", "失敗",
        "確認", "キャンセル", "設定", "スキル", "経験値", "所持", "メニュー",
        "討伐", "侵入", "準備",
        "시스템", "정보", "퀘스트", "미션", "레벨", "상태", "경고", "알림",
        "상점", "아이템", "보상", "일일", "주간", "업적", "완료", "실패",
        "확인", "취소", "설정", "스킬", "경험치", "메뉴", "공지",
        "系统", "信息", "任务", "等级", "状态", "警告", "提醒", "通知", "商店",
        "道具", "奖励", "日常", "每周", "成就", "完成", "失败", "确认", "取消",
        "设置", "技能", "经验", "公告", "菜单", "副本", "公会",
    )

    @staticmethod
    def _system_window_score(text: str, line_texts, line_polys, rect) -> int:
        try:
            t = str(text or "").strip()
            if not t:
                return 0
            lines = [str(l or "").strip() for l in (line_texts or [])
                     if str(l or "").strip()]
            if not lines:
                lines = [p for p in re.split(r"[\n]+", t) if p.strip()]
            n = len(lines)
            if n <= 0:
                return 0
            score = 0
            if re.search(r"[\[\u3010][^\]\u3011\n]{1,48}[\]\u3011]", t):
                score += 3
            kw = MangaTranslator._sys_keyword_hits(lines)
            if kw >= 1:
                score += 2
            if kw >= 3:
                score += 1
            colons = sum(l.count(":") + l.count("\uff1a") + l.count("\uff1d")
                         for l in lines)
            if colons >= 2:
                score += 2
            lens = [len(l) for l in lines]
            if n >= 3 and max(lens) - min(lens) <= max(6, int(0.35 * max(lens))):
                score += 2
            if line_polys and len(line_polys) >= 3:
                try:
                    tops, hts = [], []
                    for _p in line_polys:
                        _a = np.asarray(_p, dtype=np.float32).reshape(-1, 2)
                        tops.append(float(_a[:, 1].min()))
                        hts.append(max(1.0, float(_a[:, 1].max() - _a[:, 1].min())))
                    tops.sort()
                    gaps = [tops[i2 + 1] - tops[i2] for i2 in range(len(tops) - 1)]
                    hmed = float(np.median(hts))
                    if hmed > 1 and gaps and float(np.median(gaps)) >= hmed * 1.35:
                        score += 2
                except Exception:
                    pass
            if n >= 4 and max(lens) <= 42:
                score += 1
            if n >= 3 and not any(re.search(r"[\u3002\uff0e\uff01!?\u2026]$", l)
                                  for l in lines):
                score += 1
            try:
                w_ = int(rect[2]) - int(rect[0])
                h_ = int(rect[3]) - int(rect[1])
                if w_ > 0 and h_ > 0 and (w_ / float(h_)) >= 2.2 and n >= 3:
                    score += 1
            except Exception:
                pass
            return score
        except Exception:
            return 0

    @staticmethod
    def _sys_keyword_hits(lines) -> int:
        n = 0
        for l in (lines or []):
            ll = str(l or "").strip().lower()
            if not ll:
                continue
            for k in MangaTranslator._SYSTEM_KEYWORDS:
                try:
                    if k.isascii():
                        if re.search(r"(?<![a-z0-9])" + re.escape(k)
                                     + r"(?![a-z0-9])", ll):
                            n += 1
                            break
                    elif k in ll:
                        n += 1
                        break
                except Exception:
                    continue
        return n

    @staticmethod
    def _is_label_block(line_texts) -> bool:
        try:
            lines = [str(l or "").strip() for l in (line_texts or [])
                     if str(l or "").strip()]
            n = len(lines)
            if not (2 <= n <= 12):
                return False
            lens = [len(l) for l in lines]
            if max(lens) > 46 or (sum(lens) / float(n)) > 30.0:
                return False
            if any(re.search(r"[?!…\u3002\uff01\uff1f]$", l) for l in lines):
                return False
            colon_lines = sum(1 for l in lines if re.search(r"[:\uff1a\uff1d=]", l))
            has_bracket = any(
                re.search(r"[\[\u3010][^\]\u3011]{1,48}[\]\u3011]", l)
                for l in lines)
            if colon_lines >= 2 or has_bracket:
                return True
            if len(lines) >= 3 and all(len(l.split()) <= 4 for l in lines):
                kw = MangaTranslator._sys_keyword_hits(lines)
                if kw >= 1 and colon_lines >= 1:
                    return True
            return False
        except Exception:
            return False

    @staticmethod
    def _system_window_strong(text: str, line_texts) -> bool:
        try:
            t = str(text or "")
            if re.search(r"[\[\u3010][^\]\u3011\n]{1,48}[\]\u3011]", t):
                return True
            lines = [str(l or "").strip().lower() for l in (line_texts or [])
                     if str(l or "").strip()]
            if not lines:
                lines = [p.strip().lower() for p in re.split(r"[\n]+", t) if p.strip()]
            if MangaTranslator._sys_keyword_hits(lines) >= 1:
                return True
            colons = sum(l.count(":") + l.count("\uff1a") + l.count("\uff1d")
                         for l in lines)
            if colons >= 2:
                return True
            return False
        except Exception:
            return False

    @staticmethod
    def _cluster_ocr_lines(polys, texts, y_tol_factor: float = 0.65):
        try:
            items = []
            for _i, _p in enumerate(list(polys or [])):
                _t = str((list(texts or []) + [""] * (len(polys or []) ))[_i] or "").strip()
                if not _t:
                    continue
                _a = np.asarray(_p, dtype=np.float32).reshape(-1, 2)
                items.append([float(_a[:, 1].min()), float(_a[:, 1].max()),
                              float(_a[:, 0].min()), float(_a[:, 0].max()), _t])
            if not items:
                return []
            _hs = sorted(it[1] - it[0] for it in items)
            _hmed = max(1.0, float(np.median(_hs)))
            items.sort(key=lambda it: ((it[0] + it[1]) / 2.0, it[2]))
            lines: List[dict] = []
            for it in items:
                _cy = (it[0] + it[1]) / 2.0
                _hit = None
                for ln in lines:
                    _lcy = (ln["y0"] + ln["y1"]) / 2.0
                    if abs(_cy - _lcy) <= max(_hmed * y_tol_factor,
                                              (ln["y1"] - ln["y0"]) * 0.6):
                        _hit = ln
                        break
                if _hit is None:
                    lines.append({"y0": it[0], "y1": it[1], "x0": it[2],
                                  "x1": it[3], "words": [it]})
                else:
                    _hit["y0"] = min(_hit["y0"], it[0])
                    _hit["y1"] = max(_hit["y1"], it[1])
                    _hit["x0"] = min(_hit["x0"], it[2])
                    _hit["x1"] = max(_hit["x1"], it[3])
                    _hit["words"].append(it)
            out = []
            for ln in lines:
                ln["words"].sort(key=lambda w2: w2[2])
                _txt = " ".join(w2[4] for w2 in ln["words"]).strip()
                out.append((ln["x0"], ln["y0"], ln["x1"], ln["y1"], _txt))
            out.sort(key=lambda t2: t2[1])
            return out
        except Exception:
            return []

    def _ocr_pool_workers(self, n_tasks: int) -> int:
        try:
            if n_tasks is None or int(n_tasks) <= 1:
                return 1
            if not isinstance(getattr(self, "ocr", None), RapidOCRBackend):
                return 1
        except Exception:
            return 1
        try:
            w = int(os.environ.get("MANGA_OCR_WORKERS", "0") or 0)
        except Exception:
            w = 0
        if w <= 0:
            try:
                w = max(1, min(4, int(_physical_core_count()) // 2))
            except Exception:
                w = 1
        try:
            return max(1, min(int(w), int(n_tasks)))
        except Exception:
            return 1

    def _ocr_crop(self, image_bgr: np.ndarray, rect,
                  block_rects: Optional[List[Tuple[int, int, int, int]]] = None,
                  page_cache: Optional[dict] = None) \
            -> Tuple[str, List[np.ndarray]]:

        x1, y1, x2, y2 = [int(v) for v in rect]
        h, w = image_bgr.shape[:2]
        try:
            _ck = (x1, y1, x2, y2, w, h,
                      tuple(map(tuple, block_rects)) if block_rects else None)
            _cc = page_cache if page_cache is not None \
                else getattr(self, "_ocr_crop_cache", None)
            if _cc is not None and _ck in _cc:
                return _cc[_ck]
        except Exception:
            pass
        _rv = self._ocr_crop_run(image_bgr, rect, block_rects)
        try:
            if page_cache is not None:
                if len(page_cache) < 512:
                    page_cache[_ck] = _rv
            else:
                if getattr(self, "_ocr_crop_cache", None) is None:
                    self._ocr_crop_cache = {}
                if len(self._ocr_crop_cache) < 512:
                    self._ocr_crop_cache[_ck] = _rv
        except Exception:
            pass
        return _rv

    def _rec_fast_single_line(self, crop0: np.ndarray, base_scale: float,
                              ox: int, oy: int, block_rects, own_area: float,
                              det_rect=None):
        _rf = getattr(self.ocr, "rec_only", None)
        if not callable(_rf):
            return None
        ch, cw = crop0.shape[:2]
        if ch < 10 or cw < 20:
            return None
        try:
            g = cv2.cvtColor(crop0, cv2.COLOR_BGR2GRAY)
        except Exception:
            return None
        med = float(np.median(g))
        if med >= 120:
            ink = (g < max(60.0, med - 45.0))
        elif med <= 108:
            ink = (g > min(200.0, med + 45.0))
        else:
            return None
        rows = ink.mean(axis=1)
        on = rows > 0.03
        bands = []
        _s = None
        _gap = 0
        for _i, _v in enumerate(on):
            if _v:
                if _s is None:
                    _s = _i
                _gap = 0
            elif _s is not None:
                _gap += 1
                if _gap >= 3:
                    bands.append((_s, _i - _gap))
                    _s = None
        if _s is not None:
            bands.append((_s, len(on) - 1))
        bands = [(_a, _b) for (_a, _b) in bands if _b - _a >= 5]
        if len(bands) != 1:
            return None
        by1, by2 = bands[0]
        if by2 - by1 + 1 < 7:
            return None
        cols = ink[by1:by2 + 1].mean(axis=0)
        cx = np.flatnonzero(cols > 0.02)
        if len(cx) < 8:
            return None
        bx1, bx2 = int(cx[0]), int(cx[-1])
        if bx2 - bx1 + 1 < 16:
            return None
        if bx1 <= 1 or bx2 >= cw - 2:
            try:
                _bandcols = ink[by1:by2 + 1].mean(axis=0)
                _core = _bandcols[bx1:bx2 + 1]
                _core_med = float(np.median(_core[_core > 0.02])) \
                    if (_core > 0.02).any() else 0.0
                _bad = False
                if bx1 <= 1:
                    _ed = float(_bandcols[0:min(3, cw)].mean())
                    if _core_med > 0 and _ed > 0.55 * _core_med:
                        _bad = True
                if not _bad and bx2 >= cw - 2:
                    _ed = float(_bandcols[max(0, cw - 3):cw].mean())
                    if _core_med > 0 and _ed > 0.55 * _core_med:
                        _bad = True
                if _bad:
                    return None
            except Exception:
                return None
        _tot = float(ink.sum())
        if _tot <= 0 or float(ink[by1:by2 + 1].sum()) / _tot < 0.88:
            return None
        ry1, ry2 = max(0, by1 - 4), min(ch, by2 + 5)
        rx1, rx2 = max(0, bx1 - 6), min(cw, bx2 + 7)
        lc = crop0[ry1:ry2, rx1:rx2]
        if lc is None or lc.size == 0:
            return None
        if base_scale > 1.01:
            lc = cv2.resize(lc, None, fx=base_scale, fy=base_scale,
                            interpolation=cv2.INTER_CUBIC)
        rr = _rf(lc)
        if rr is None:
            return None
        txt = str(rr[0]).strip()
        cf = float(rr[1])
        if not txt:
            return None
        if _latin_lang(self):
            if cf < 0.85:
                return None
            _lt = sum(1 for _c in txt if _c.isascii() and _c.isalpha())
            if _lt < 2:
                return None
            if _lt * 2 < len(txt.replace(" ", "")):
                return None
        else:
            if cf < 0.80:
                return None
            _cs = sum(1 for _c in txt
                      if (0x3040 <= ord(_c) <= 0x30FF)
                      or (0x3400 <= ord(_c) <= 0x9FFF)
                      or (0xAC00 <= ord(_c) <= 0xD7AF))
            if _cs < 2:
                return None
            if _cs * 2 < len(txt.replace(" ", "")):
                return None
        _bb = (float(ox + rx1), float(oy + ry1),
               float(ox + rx2), float(oy + ry2))
        try:
            if _line_is_foreign(_bb, block_rects, max(1.0, float(own_area))):
                return None
        except Exception:
            return None
        try:
            _dx1 = float(det_rect[0]) if det_rect is not None \
                else float(ox)
            _dy1 = float(det_rect[1]) if det_rect is not None \
                else float(oy)
            _dx2 = float(det_rect[2]) if det_rect is not None \
                else float(ox + cw)
            _dy2 = float(det_rect[3]) if det_rect is not None \
                else float(oy + ch)
            _ba = max(1e-6, (_bb[2] - _bb[0]) * (_bb[3] - _bb[1]))
            _bin = max(0.0, min(_bb[2], _dx2) - max(_bb[0], _dx1)) \
                * max(0.0, min(_bb[3], _dy2) - max(_bb[1], _dy1))
            if _bin / _ba < 0.85:
                return None
            _bcx = (_bb[0] + _bb[2]) * 0.5
            _bcy = (_bb[1] + _bb[3]) * 0.5
            if not (_dx1 - 3.0 <= _bcx <= _dx2 + 3.0
                    and _dy1 - 3.0 <= _bcy <= _dy2 + 3.0):
                return None
        except Exception:
            return None
        _p = np.array(
            [[ox + bx1, oy + by1], [ox + bx2 + 1, oy + by1],
             [ox + bx2 + 1, oy + by2 + 1], [ox + bx1, oy + by2 + 1]],
            dtype=np.float32)
        if getattr(self, "debug", False):
            print(f"    [⚡] تک‌خطی بدونِ det: {txt[:44]!r} "
                  f"(conf={cf:.2f}, {bx2 - bx1 + 1}x{by2 - by1 + 1}px)")
        return (txt, [_p.astype(np.int32)], [0.0], [txt], [-1])

    _SWEEP_STATS = {"pages": 0, "hit": 0, "bubbles": 0, "ms": 0.0,
                    "bands": 0, "skipped": 0}

    @staticmethod
    def _sweep_env_float(name: str, default: float) -> float:
        try:
            _v = float(str(os.environ.get(name, "") or "").strip())
            if _v > 0.0:
                return _v
        except Exception:
            pass
        return float(default)

    @staticmethod
    def _sweep_bubble_ink(image, rect):
        
        try:
            rx1, ry1, rx2, ry2 = rect
            rh, rw = int(ry2 - ry1), int(rx2 - rx1)
            _inset = int(min(rh, rw) * 0.06)
            if min(rh, rw) >= 160 and rw > 2 * _inset + 20 \
                    and rh > 2 * _inset + 20:
                ox, oy = rx1 + _inset, ry1 + _inset
                core = image[oy:ry2 - _inset, ox:rx2 - _inset]
            else:
                ox, oy = rx1, ry1
                core = image[ry1:ry2, rx1:rx2]
            if core is None or core.size == 0:
                return None
            g = cv2.cvtColor(core, cv2.COLOR_BGR2GRAY)
            med = float(np.median(g))
            if med >= 120.0:
                ink = (g < max(60.0, med - 45.0))
            elif med <= 108.0:
                ink = (g > min(200.0, med + 45.0))
            else:
                return None
            rows = ink.mean(axis=1)
            border = rows > 0.60
            on = (rows > 0.02) & ~border
            bands = []
            _s = None
            _gap = 0
            for _i, _v in enumerate(on):
                if _v:
                    if _s is None:
                        _s = _i
                    _gap = 0
                elif _s is not None:
                    _gap += 1
                    if _gap >= 3:
                        bands.append((_s, _i - _gap))
                        _s = None
            if _s is not None:
                bands.append((_s, len(on) - 1))
            line_h = [float(b - a + 1) for a, b in bands if b - a >= 5]
            return ((int(ox), int(oy)), ink, border, line_h)
        except Exception:
            return None

    @staticmethod
    def _sweep_ink_coverage(ink, border, line_polys, origin) -> float:
        
        try:
            if ink is None:
                return -1.0
            rows = ink.mean(axis=1)
            on = np.flatnonzero((rows > 0.02) & ~border)
            if on.size < 2:
                return -1.0
            valid = ink & ~border[:, None]
            tot = int(valid.sum())
            if tot < 40:
                return -1.0
            ox, oy = float(origin[0]), float(origin[1])
            ih_i, iw_i = ink.shape[:2]
            cov2d = np.zeros((ih_i, iw_i), dtype=np.uint8)
            drew = False
            for poly in (line_polys or []):
                try:
                    p = np.asarray(poly, dtype=np.float32).reshape(-1, 2).copy()
                    p[:, 0] -= ox
                    p[:, 1] -= oy
                    if p.shape[0] >= 3:
                        cv2.fillPoly(cov2d, [np.rint(p).astype(np.int32)], 255)
                        drew = True
                except Exception:
                    continue
            if not drew:
                return 0.0
            cov2d = cv2.dilate(cov2d, np.ones((7, 7), np.uint8), iterations=1)
            _hit = int((valid & (cov2d > 0)).sum())
            if _hit <= 0:
                return 0.0
            return float(_hit) / float(tot)
        except Exception:
            return -1.0

    def _page_sweep_ocr(self, image: np.ndarray,
                        rects: List[Tuple[int, int, int, int]],
                        force: bool = False) -> dict:
        
        try:
            if getattr(self, "ocr", None) is None:
                return {}
            _n = int(len(rects or []))
            if _n < 2:
                return {}
            h, w = image.shape[:2]
            _min_conf = self._sweep_env_float(
                "MANGA_PAGE_SWEEP_MIN_CONF", 0.65)
            _min_cov = self._sweep_env_float(
                "MANGA_PAGE_SWEEP_MIN_COV", 0.68)
            _t0 = time.time()

            _hs = sorted(max(2, int(rects[k][3] - rects[k][1]))
                         for k in range(_n))
            _mh = float(np.median(_hs))

            def _clean(r):
                return (max(0, int(r[0])), max(0, int(r[1])),
                        min(w, int(r[2])), min(h, int(r[3])))

            rects = [_clean(r) for r in rects]

            if not force:
                if _n < 2:
                    MangaTranslator._SWEEP_STATS["skipped"] += 1
                    return {}
                if _n == 2 and h > 1600:
                    MangaTranslator._SWEEP_STATS["skipped"] += 1
                    return {}

            _ink_stats: dict = {}
            _lh_pool: List[float] = []
            for k in range(_n):
                try:
                    _st = MangaTranslator._sweep_bubble_ink(
                        image, rects[k])
                except Exception:
                    _st = None
                if _st is None:
                    continue
                _ink_stats[k] = _st
                _lh_pool.extend(_st[3])
            if len(_ink_stats) * 2 < _n:
                MangaTranslator._SWEEP_STATS["skipped"] += 1
                return {}
            _lh = float(np.median(_lh_pool)) if _lh_pool else 0.0
            if _lh <= 0.0:
                MangaTranslator._SWEEP_STATS["skipped"] += 1
                return {}

            order = sorted(range(_n), key=lambda k: (
                rects[k][1] + rects[k][3]) * 0.5)
            clusters: List[list] = []
            for k in order:
                r = rects[k]
                if clusters:
                    c = clusters[-1]
                    _gap = float(r[1] - c[3])
                    if _gap <= max(360.0, 1.4 * _mh):
                        c[0] = min(c[0], r[0])
                        c[1] = min(c[1], r[1])
                        c[2] = max(c[2], r[2])
                        c[3] = max(c[3], r[3])
                        c[4].append(k)
                        continue
                clusters.append([r[0], r[1], r[2], r[3], [k]])

            clusters = [c for c in clusters if len(c[4]) >= 2]
            if not clusters:
                MangaTranslator._SWEEP_STATS["skipped"] += 1
                return {}
            _n_clustered = sum(len(c[4]) for c in clusters)

            _OV = 120
            _chunk = 1120
            _MIN_EFF = self._sweep_env_float(
                "MANGA_PAGE_SWEEP_MIN_EFF", 14.0)
            if _lh * min(1.0, 960.0 / _chunk) < _MIN_EFF:
                _chunk = int(960.0 * _lh / _MIN_EFF)
                _chunk = max(720, min(1120, _chunk))
            _max_bands = max(2, int(np.floor(_n_clustered * 0.65))) if not force else max(4, int(np.ceil(_n * 1.2)))
            _est = sum(max(1, int(np.ceil(
                (max(0, c[3] - c[1]) + 80 + _OV) / _chunk)))
                for c in clusters)
            if _est > _max_bands:
                if self.debug:
                    print(f"    [🧹جارو] متنِ ریز/پراکنده (خطِ ~{_lh:.0f}px، "
                          f"~{_est} بندِ لازم > {_max_bands}) → نردبان")
                MangaTranslator._SWEEP_STATS["skipped"] += 1
                return {}

            bands: List[Tuple[int, int, int, int]] = []
            for c in clusters:
                _bx1 = max(0, c[0] - 40)
                _bx2 = min(w, c[2] + 40)
                _by1 = max(0, c[1] - 40)
                _by2 = min(h, c[3] + 40)
                _ch = _by2 - _by1
                if _ch <= _chunk:
                    bands.append((_bx1, _by1, _bx2, _by2))
                    continue
                _k = max(1, int(np.ceil((_ch + _OV) / _chunk)))
                _yy = _by1
                while True:
                    _fy1 = max(0, _yy - (_OV if _yy > _by1 else 0))
                    _fy2 = min(h, _yy + _chunk)
                    if _fy2 - _fy1 < 260 and bands and bands[-1][0] == _bx1:
                        _px1, _py1, _px2, _py2 = bands[-1]
                        bands[-1] = (_px1, _py1, _px2, max(_py2, _fy2))
                        break
                    bands.append((_bx1, _fy1, _bx2, _fy2))
                    if _fy2 >= _by2:
                        break
                    _yy = _fy2 - _OV
            if not force and bands:
                _multi_bands = []
                for _bx1, _by1, _bx2, _by2 in bands:
                    _cnt_b = sum(
                        1 for rx1, ry1, rx2, ry2 in rects
                        if rx2 > _bx1 and rx1 < _bx2 and ry2 > _by1 and ry1 < _by2
                    )
                    if _cnt_b >= 2:
                        _multi_bands.append((_bx1, _by1, _bx2, _by2))
                bands = _multi_bands
            if not bands:
                MangaTranslator._SWEEP_STATS["skipped"] += 1
                return {}

            all_lines: List[Tuple[np.ndarray, str, float]] = []

            def _poly_bb(p):
                _p = np.asarray(p, dtype=np.float32).reshape(-1, 2)
                return (float(_p[:, 0].min()), float(_p[:, 1].min()),
                        float(_p[:, 0].max()), float(_p[:, 1].max()))

            _bands_ok = [(_bx1, _by1, _bx2, _by2) for (_bx1, _by1, _bx2, _by2)
                         in bands
                         if _by2 - _by1 >= 24 and _bx2 - _bx1 >= 24]

            for (_bx1, _by1, _bx2, _by2) in _bands_ok:
                crop = image[_by1:_by2, _bx1:_bx2]
                if crop is None or crop.size == 0:
                    continue
                try:
                    res = self.ocr.ocr(crop)
                except Exception:
                    continue
                for _pg in (res or []):
                    for _ln in (_pg or []):
                        try:
                            if not (isinstance(_ln, (list, tuple))
                                    and len(_ln) >= 2):
                                continue
                            _pair = _ln[1]
                            if isinstance(_pair, (list, tuple)) \
                                    and len(_pair) >= 2:
                                _txt = str(_pair[0]).strip()
                                _cf = float(_pair[1])
                            else:
                                _txt, _cf = str(_pair).strip(), 1.0
                            if not _txt:
                                continue
                            _poly = np.asarray(
                                _ln[0], dtype=np.float32).reshape(-1, 2)
                            if _poly.shape[0] < 4:
                                continue
                            _poly[:, 0] += _bx1
                            _poly[:, 1] += _by1
                            all_lines.append((_poly, _txt, _cf))
                        except Exception:
                            continue
            if not all_lines:
                return {}

            _ded: List[Tuple[np.ndarray, str, float]] = []
            for _poly, _txt, _cf in all_lines:
                _bb = _poly_bb(_poly)
                _dup = False
                for _poly2, _txt2, _cf2 in _ded:
                    if _txt2 != _txt or abs(_cf2 - _cf) > 0.02:
                        continue
                    _b2 = _poly_bb(_poly2)
                    _ix = max(0.0, min(_bb[2], _b2[2]) - max(_bb[0], _b2[0]))
                    _iy = max(0.0, min(_bb[3], _b2[3]) - max(_bb[1], _b2[1]))
                    _inter = _ix * _iy
                    if _inter <= 0:
                        continue
                    _a1 = max(1e-6, (_bb[2] - _bb[0]) * (_bb[3] - _bb[1]))
                    _a2 = max(1e-6, (_b2[2] - _b2[0]) * (_b2[3] - _b2[1]))
                    if _inter / min(_a1, _a2) >= 0.50:
                        _dup = True
                        break
                if not _dup:
                    _ded.append((_poly, _txt, _cf))
            all_lines = _ded

            _rhas = None
            try:
                _rhas = source_has_letters(
                    " ".join(_t for _p, _t, _c in all_lines))
            except Exception:
                _rhas = None

            hits: dict = {}
            for k in range(_n):
                rx1, ry1, rx2, ry2 = rects[k]
                rw, rh = rx2 - rx1, ry2 - ry1
                if rw < 8 or rh < 8:
                    continue
                assigned: List[Tuple[np.ndarray, str, float]] = []
                for _poly, _txt, _cf in all_lines:
                    _bb = _poly_bb(_poly)
                    _ix = max(0.0, min(_bb[2], float(rx2)) - max(_bb[0], float(rx1)))
                    _iy = max(0.0, min(_bb[3], float(ry2)) - max(_bb[1], float(ry1)))
                    _own = (_ix * _iy) / max(
                        1e-6, (_bb[2] - _bb[0]) * (_bb[3] - _bb[1]))
                    if _own < 0.60:
                        continue
                    _cx = (_bb[0] + _bb[2]) * 0.5
                    _cy = (_bb[1] + _bb[3]) * 0.5
                    if not (rx1 - 2 <= _cx <= rx2 + 2
                            and ry1 - 2 <= _cy <= ry2 + 2):
                        continue
                    _foreign = False
                    for j in range(_n):
                        if j == k:
                            continue
                        qx1, qy1, qx2, qy2 = rects[j]
                        _jx = max(0.0, min(_bb[2], float(qx2)) - max(_bb[0], float(qx1)))
                        _jy = max(0.0, min(_bb[3], float(qy2)) - max(_bb[1], float(qy1)))
                        _jown = (_jx * _jy) / max(
                            1e-6, (_bb[2] - _bb[0]) * (_bb[3] - _bb[1]))
                        if _jown > _own + 0.04 and (
                                qx1 <= _cx <= qx2 and qy1 <= _cy <= qy2):
                            _foreign = True
                            break
                    if _foreign:
                        continue
                    assigned.append((_poly, _txt, _cf))
                if not assigned:
                    continue

                ok_lines: List[Tuple[np.ndarray, str, float]] = []
                for _poly, _txt, _cf in assigned:
                    if _cf < _min_conf:
                        continue
                    try:
                        _j = _latin_junk_line(_txt, _rhas) \
                            if _latin_lang(self) else False
                    except Exception:
                        _j = False
                    if _j:
                        continue
                    try:
                        if abs(MangaTranslator._poly_long_side_angle(
                                _poly)) > 12.0:
                            continue
                    except Exception:
                        continue
                    ok_lines.append((_poly, _txt, _cf))
                if not ok_lines:
                    continue

                _st = _ink_stats.get(k)
                if _st is None:
                    continue
                _origin, _ink, _border, _lhs = _st
                if len(ok_lines) + 1 < len(_lhs):
                    if self.debug:
                        try:
                            print(f"    [🧹جارو] حبابِ {k}: {len(ok_lines)} خطِ "
                                  f"OCR < ~{len(_lhs)} خطِ مرکب → نردبان")
                        except Exception:
                            pass
                    continue
                try:
                    _cov = MangaTranslator._sweep_ink_coverage(
                        _ink, _border,
                        [_p for _p, _t, _c in ok_lines], _origin)
                except Exception:
                    _cov = -1.0
                if _cov < _min_cov:
                    if self.debug:
                        try:
                            print(f"    [🧹جارو] حبابِ {k} پوششِ "
                                  f"{max(0.0, _cov):.0%} < "
                                  f"{_min_cov:.0%} → نردبان")
                        except Exception:
                            pass
                    continue

                _texts = [str(_t) for _p, _t, _c in ok_lines]
                _polys = [np.rint(_p).astype(np.int32)
                          for _p, _t, _c in ok_lines]
                _angs = [MangaTranslator._poly_long_side_angle(_p)
                         for _p, _t, _c in ok_lines]
                _joined = " ".join(_texts).strip()
                if not _joined or not source_has_letters(_joined):
                    continue
                if self._is_non_english_script(_joined):
                    continue
                hits[k] = (_joined, _polys, _angs, _texts,
                           [-1] * len(_texts))
                if self.debug:
                    try:
                        print(f"    [🧹جارو] حبابِ {k} پذیرفته شد "
                              f"({len(_texts)} خط، پوششِ "
                              f"{max(0.0, _cov):.0%}) «{_joined[:48]}»")
                    except Exception:
                        pass

            _ms = (time.time() - _t0) * 1000.0
            try:
                _SW = MangaTranslator._SWEEP_STATS
                _SW["pages"] += 1
                _SW["hit"] += len(hits)
                _SW["bubbles"] += _n
                _SW["ms"] += _ms
                _SW["bands"] += len(bands)
                if _SW["pages"] % 6 == 0:
                    print(f"[⚡] جاروی صفحه: {_SW['hit']}/"
                          f"{_SW['bubbles']} حباب درِ {_SW['pages']} صفحه "
                          f"({_SW['bands']} پاس) | میانگینِ "
                          f"{_SW['ms'] / max(1, _SW['pages']):.0f}ms")
            except Exception:
                pass
            if hits:
                print(f"[⚡] جاروی صفحه: {len(hits)}/{_n} حباب باِ "
                      f"{len(bands)} پاسِ OCR پوشیده شد "
                      f"({_ms:.0f}ms) — بقیه → نردبان")
            return hits
        except Exception as _se:
            try:
                print(f"[!] جاروی صفحه: {str(_se)[:120]} → نردبان")
            except Exception:
                pass
            return {}

    def _ocr_3stage_active(self) -> bool:
        _oc = getattr(self, "ocr", None)
        if _oc is None:
            return False
        if os.environ.get("MANGA_OCR_LEGACY", "").strip() == "1":
            return False
        return bool(
            getattr(_oc, "_mobile", None) is None
            and getattr(_oc, "_new_api", False)
            and callable(getattr(_oc, "det_only", None))
            and callable(getattr(_oc, "rec_batch", None))
        )

    def _ocr_crop_fast_3stage(
        self,
        image_bgr: np.ndarray,
        rect,
        block_rects: Optional[List[Tuple[int, int, int, int]]] = None,
    ):
        h_img, w_img = image_bgr.shape[:2]
        x1 = max(0, int(rect[0]))
        y1 = max(0, int(rect[1]))
        x2 = min(w_img, int(rect[2]))
        y2 = min(h_img, int(rect[3]))
        cw0, ch0 = x2 - x1, y2 - y1
        if cw0 < 8 or ch0 < 8:
            return "", [], [], [], []
        crop0 = image_bgr[y1:y2, x1:x2]
        if crop0 is None or crop0.size == 0:
            return "", [], [], [], []

        _own_area = max(1.0, float(cw0 * ch0))
        _latin = _latin_lang(self)
        _det_fn = self.ocr.det_only
        _rec_batch_fn = self.ocr.rec_batch
        _rec_one_fn = self.ocr.rec_only

        def _bb_of(poly):
            if poly is None:
                return None
            p = np.asarray(poly, dtype=np.float32).reshape(-1, 2)
            return (
                float(p[:, 0].min()),
                float(p[:, 1].min()),
                float(p[:, 0].max()),
                float(p[:, 1].max()),
            )

        def _ov_frac(a, b):
            ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
            iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
            inter = ix * iy
            if inter <= 0.0:
                return 0.0
            aa = max(1e-6, (a[2] - a[0]) * (a[3] - a[1]))
            ab = max(1e-6, (b[2] - b[0]) * (b[3] - b[1]))
            return inter / min(aa, ab)

        def _poly_ov_frac(qa, qb, bba, bbb):
            if _ov_frac(bba, bbb) <= 0.0:
                return 0.0
            try:
                pa = np.asarray(qa, dtype=np.float32).reshape(-1, 2)
                pb = np.asarray(qb, dtype=np.float32).reshape(-1, 2)
                aa = abs(float(cv2.contourArea(pa)))
                ab = abs(float(cv2.contourArea(pb)))
                if aa <= 1.0 or ab <= 1.0:
                    return _ov_frac(bba, bbb)
                inter_area, _ = cv2.intersectConvexConvex(pa, pb)
                return float(inter_area) / min(aa, ab)
            except Exception:
                return _ov_frac(bba, bbb)

        _lang_low = str(getattr(getattr(self, "ocr", None), "lang", "") or "").lower()
        _cjk_vert_lang = _lang_low in (
            "japan", "ja", "japanese", "ch", "zh", "chinese",
            "ch_sim", "zh_hans", "zh_hant", "zh-tw", "zh_tw",
        )
        _det_rot_ccw = False
        det_base = crop0
        if _cjk_vert_lang and ch0 >= 1.35 * cw0 and cw0 >= 24:
            det_base = cv2.rotate(crop0, cv2.ROTATE_90_COUNTERCLOCKWISE)
            _det_rot_ccw = True

        _db_h, _db_w = det_base.shape[:2]
        m = max(_db_h, _db_w)
        mn = min(_db_h, _db_w)
        if m < 120 or mn < 40:
            sc = 2.0
        else:
            sc = 1.0

        det_in = det_base if sc <= 1.01 else cv2.resize(
            det_base, None, fx=sc, fy=sc, interpolation=cv2.INTER_CUBIC
        )
        raw_quads = _det_fn(det_in, white_pad=8) or []
        if _det_rot_ccw and raw_quads:
            _n_h = sum(
                1 for _q in raw_quads
                if np.ptp(np.asarray(_q).reshape(-1, 2)[:, 0])
                >= 0.85 * np.ptp(np.asarray(_q).reshape(-1, 2)[:, 1])
            )
            if _n_h == 0:
                _det_rot_ccw = False
                det_base = crop0
                m = max(ch0, cw0); mn = min(ch0, cw0)
                sc = 2.0 if (m < 120 or mn < 40) else 1.0
                det_in = crop0 if sc <= 1.01 else cv2.resize(
                    crop0, None, fx=sc, fy=sc, interpolation=cv2.INTER_CUBIC
                )
                raw_quads = _det_fn(det_in, white_pad=8) or []

        quads_crop: List[np.ndarray] = []
        for _q in raw_quads:
            _qa = np.asarray(_q, dtype=np.float32).reshape(-1, 2)
            if sc > 1.01:
                _qa = _qa / sc
            if _det_rot_ccw:
                _bx = (cw0 - 1.0) - _qa[:, 1]
                _by = _qa[:, 0].copy()
                _qa = np.stack([_bx, _by], axis=1)
            quads_crop.append(_qa)

        _gray0 = None
        _med0 = None
        if not quads_crop:
            try:
                _gray0 = cv2.cvtColor(crop0, cv2.COLOR_BGR2GRAY)
                _med0 = float(np.median(_gray0))
            except Exception:
                _gray0 = None
                _med0 = 200.0
            if _gray0 is not None and _med0 < 115.0:
                _inv = cv2.cvtColor(cv2.bitwise_not(_gray0), cv2.COLOR_GRAY2BGR)
                _inv_in = _inv if sc <= 1.01 else cv2.resize(
                    _inv, None, fx=sc, fy=sc, interpolation=cv2.INTER_CUBIC
                )
                for _q in (_det_fn(_inv_in, white_pad=8) or []):
                    _qa = np.asarray(_q, dtype=np.float32).reshape(-1, 2)
                    if sc > 1.01:
                        _qa = _qa / sc
                    quads_crop.append(_qa)
            if not quads_crop and sc <= 1.05 and max(ch0, cw0) < 420:
                _up = cv2.resize(crop0, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)
                for _q in (_det_fn(_up, white_pad=8) or []):
                    quads_crop.append(np.asarray(_q, dtype=np.float32).reshape(-1, 2) / 2.0)
            if not quads_crop and ch0 > 1.35 * cw0 and cw0 >= 16:
                for _rk in (cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_90_COUNTERCLOCKWISE):
                    _rot = cv2.rotate(crop0, _rk)
                    _rq = _det_fn(_rot, white_pad=8) or []
                    if _rq:
                        for _q in _rq:
                            _pp = np.asarray(_q, dtype=np.float32).reshape(-1, 2)
                            if _rk == cv2.ROTATE_90_CLOCKWISE:
                                _bx = _pp[:, 1].copy()
                                _by = (ch0 - 1.0) - _pp[:, 0]
                            else:
                                _bx = (cw0 - 1.0) - _pp[:, 1]
                                _by = _pp[:, 0].copy()
                            quads_crop.append(np.stack([_bx, _by], axis=1))
                        break

        _uniq_quads: List[np.ndarray] = []
        _uniq_bbs: List[Tuple[float, float, float, float]] = []
        for _qc in quads_crop:
            _qc[:, 0] = np.clip(_qc[:, 0], 0.0, float(max(0, cw0 - 1)))
            _qc[:, 1] = np.clip(_qc[:, 1], 0.0, float(max(0, ch0 - 1)))
            if np.ptp(_qc[:, 0]) < 4.0 or np.ptp(_qc[:, 1]) < 4.0:
                continue
            _qp = _qc.copy()
            _qp[:, 0] += float(x1)
            _qp[:, 1] += float(y1)
            _bb = _bb_of(_qp)
            if _bb is None:
                continue
            if _line_is_foreign(_bb, block_rects, _own_area):
                continue
            _dup_q = False
            for _ui, _ub in enumerate(_uniq_bbs):
                if _poly_ov_frac(_qp, _uniq_quads[_ui], _bb, _ub) >= 0.45:
                    _ua_cur = (_bb[2] - _bb[0]) * (_bb[3] - _bb[1])
                    _ua_old = (_ub[2] - _ub[0]) * (_ub[3] - _ub[1])
                    if _ua_cur > _ua_old:
                        _uniq_quads[_ui] = _qp
                        _uniq_bbs[_ui] = _bb
                    _dup_q = True
                    break
            if not _dup_q:
                _uniq_quads.append(_qp)
                _uniq_bbs.append(_bb)

        if len(_uniq_quads) > 1:
            if _det_rot_ccw:
                _order_q = sorted(
                    range(len(_uniq_quads)),
                    key=lambda k: -((_uniq_bbs[k][0] + _uniq_bbs[k][2]) * 0.5),
                )
            else:
                _hs_q = [max(4.0, b[3] - b[1]) for b in _uniq_bbs]
                _row_h = max(8.0, float(np.median(_hs_q)) * 0.70)
                _order_q = sorted(
                    range(len(_uniq_quads)),
                    key=lambda k: (_uniq_bbs[k][1] // _row_h, _uniq_bbs[k][0]),
                )
            _uniq_quads = [_uniq_quads[k] for k in _order_q]
            _uniq_bbs = [_uniq_bbs[k] for k in _order_q]

        _crop_quads_fn = getattr(self.ocr, "crop_quads", None)
        _crop_local_quads = [
            _qp - np.array([float(x1), float(y1)], dtype=np.float32)
            for _qp in _uniq_quads
        ]
        if _det_rot_ccw and callable(_crop_quads_fn) and _crop_local_quads:
            _rot_qs = [
                np.stack([_qc[:, 1].copy(), (cw0 - 1.0) - _qc[:, 0]], axis=1)
                for _qc in _crop_local_quads
            ]
            _raw_strips = _crop_quads_fn(det_base, _rot_qs)
        else:
            _raw_strips = (
                _crop_quads_fn(crop0, _crop_local_quads)
                if callable(_crop_quads_fn) and _crop_local_quads
                else []
            )
        strips: List[np.ndarray] = []
        strip_meta: List[Tuple[int, float, bool]] = []
        for _qi, _qp in enumerate(_uniq_quads):
            _qc = _crop_local_quads[_qi]
            _ang = 0.0
            try:
                _ang = float(MangaTranslator._poly_long_side_angle(_qc))
            except Exception:
                _ang = 0.0
            _strip = _raw_strips[_qi] if _qi < len(_raw_strips) else None
            if _strip is None or getattr(_strip, "size", 0) == 0:
                _sx1 = max(0, int(np.floor(_qc[:, 0].min())) - 1)
                _sy1 = max(0, int(np.floor(_qc[:, 1].min())) - 1)
                _sx2 = min(cw0, int(np.ceil(_qc[:, 0].max())) + 2)
                _sy2 = min(ch0, int(np.ceil(_qc[:, 1].max())) + 2)
                if _sx2 - _sx1 >= 6 and _sy2 - _sy1 >= 6:
                    _strip = crop0[_sy1:_sy2, _sx1:_sx2]
            if _strip is None or _strip.size == 0:
                continue
            _sh, _sw = _strip.shape[:2]
            _was_vert = bool(
                _qc.shape[0] == 4
                and float(np.ptp(_qc[:, 1])) > 1.35 * float(np.ptp(_qc[:, 0]))
            )
            if _sh < 32 and _sw >= _sh:
                _ups = min(2.5, max(1.5, 36.0 / max(1.0, float(_sh))))
                _strip = cv2.resize(
                    _strip, None, fx=_ups, fy=_ups, interpolation=cv2.INTER_CUBIC
                )
            strips.append(_strip)
            strip_meta.append((_qi, _ang, _was_vert))

        merged: List[List] = []
        _rec_res = _rec_batch_fn(strips, use_cls=False) if strips else []
        for _si, (_qi, _ang, _was_vert) in enumerate(strip_meta):
            _rr = _rec_res[_si] if _si < len(_rec_res) else None
            _txt_s = str(_rr[0]).strip() if _rr else ""
            _conf_s = float(_rr[1]) if _rr else 0.0
            _strip = strips[_si]
            if (_rr is None or _conf_s < 0.68 or not _txt_s) and _strip.size > 0:
                _cands = []
                if _rr is not None and _txt_s:
                    _cands.append((_txt_s, _conf_s, _ang))
                if _was_vert:
                    _ccw = cv2.rotate(
                        cv2.rotate(_strip, cv2.ROTATE_90_COUNTERCLOCKWISE),
                        cv2.ROTATE_90_COUNTERCLOCKWISE,
                    )
                    _r_ccw = _rec_one_fn(_ccw, use_cls=False)
                    if _r_ccw:
                        _cands.append((str(_r_ccw[0]).strip(), float(_r_ccw[1]), _ang))
                else:
                    _r_cls = _rec_one_fn(_strip, use_cls=True)
                    if _r_cls:
                        _cands.append((str(_r_cls[0]).strip(), float(_r_cls[1]), _ang))
                if (not _cands or max(c[1] for c in _cands) < 0.65):
                    try:
                        _sg = cv2.cvtColor(_strip, cv2.COLOR_BGR2GRAY)
                        if float(np.median(_sg)) < 115.0:
                            _sinv = cv2.cvtColor(cv2.bitwise_not(_sg), cv2.COLOR_GRAY2BGR)
                            _r_inv = _rec_one_fn(_sinv, use_cls=True)
                            if _r_inv:
                                _cands.append((str(_r_inv[0]).strip(), float(_r_inv[1]), _ang))
                    except Exception:
                        pass
                if _cands:
                    _best_c = max(
                        _cands,
                        key=lambda c: c[1] + (0.05 if sum(ch.isalpha() for ch in c[0]) >= 2 else 0.0),
                    )
                    _txt_s, _conf_s, _ang = _best_c
            if not _txt_s or _conf_s < self.min_confidence:
                continue
            if self._is_non_english_script(_txt_s):
                continue
            _qp = _uniq_quads[_qi]
            _bb = _uniq_bbs[_qi]
            if any(MangaTranslator._dup_line_pair(_txt_s, m_[0], _bb, _bb_of(m_[2]))
                   for m_ in merged if m_[2] is not None):
                continue
            merged.append([_txt_s, _conf_s, _qp.astype(np.int32), float(_ang), -1])

        try:
            if _gray0 is None:
                _gray0 = cv2.cvtColor(crop0, cv2.COLOR_BGR2GRAY)
                _med0 = float(np.median(_gray0))
            if _med0 >= 120.0:
                _ink = (_gray0 < max(60.0, _med0 - 45.0))
            elif _med0 <= 108.0:
                _ink = (_gray0 > min(200.0, _med0 + 45.0))
            else:
                _ink = None
            if _ink is not None:
                _ink_u8 = _ink.astype(np.uint8)
                _ncc, _labcc, _stcc, _ = cv2.connectedComponentsWithStats(_ink_u8, connectivity=8)
                if _ncc > 1:
                    _bad_cc = np.zeros(_ncc, dtype=bool)
                    for _ci in range(1, _ncc):
                        _cx0 = int(_stcc[_ci, cv2.CC_STAT_LEFT])
                        _cy0 = int(_stcc[_ci, cv2.CC_STAT_TOP])
                        _ccw = int(_stcc[_ci, cv2.CC_STAT_WIDTH])
                        _cch = int(_stcc[_ci, cv2.CC_STAT_HEIGHT])
                        _cca = int(_stcc[_ci, cv2.CC_STAT_AREA])
                        if (_cx0 <= 1 or _cy0 <= 1 or _cx0 + _ccw >= cw0 - 1
                                or _cy0 + _cch >= ch0 - 1) and (_cca > 0.04 * cw0 * ch0 or _ccw > 0.65 * cw0 or _cch > 0.65 * ch0):
                            _bad_cc[_ci] = True
                    _ink = _ink.copy()
                    _ink[_bad_cc[_labcc]] = False
                _cov_m = np.zeros((ch0, cw0), dtype=np.uint8)
                for _m_item in merged:
                    _mp = np.asarray(_m_item[2], dtype=np.float32).reshape(-1, 2).copy()
                    _mp[:, 0] -= float(x1)
                    _mp[:, 1] -= float(y1)
                    cv2.fillPoly(_cov_m, [np.rint(_mp).astype(np.int32)], 255)
                if _cov_m.any():
                    _cov_m = cv2.dilate(_cov_m, np.ones((11, 11), np.uint8), iterations=1)
                _rem = _ink & (_cov_m == 0)
                _rem_sum = int(_rem.sum())
                _tot_ink = max(1, int(_ink.sum()))
                if _rem_sum >= 160 and (_rem_sum / float(_tot_ink)) >= 0.20:
                    _rem_rows = _rem.mean(axis=1)
                    _on = (_rem_rows > 0.03) & (_rem_rows < 0.65)
                    _bands = []
                    _bs = None
                    _gap = 0
                    for _ri, _rv in enumerate(_on):
                        if _rv:
                            if _bs is None:
                                _bs = _ri
                            _gap = 0
                        elif _bs is not None:
                            _gap += 1
                            if _gap >= 3:
                                _bands.append((_bs, _ri - _gap))
                                _bs = None
                    if _bs is not None:
                        _bands.append((_bs, len(_on) - 1))
                    _bands = [(_a, _b) for (_a, _b) in _bands if _b - _a >= 9]
                    if 1 <= len(_bands) <= 3:
                        _fb_strips = []
                        _fb_boxes = []
                        for _by1, _by2 in _bands:
                            _cols = _rem[_by1:_by2 + 1].mean(axis=0)
                            _cx = np.flatnonzero(_cols > 0.025)
                            if len(_cx) < 10:
                                continue
                            _bx1, _bx2 = int(_cx[0]), int(_cx[-1])
                            if _bx2 - _bx1 + 1 < 18:
                                continue
                            if int(_rem[_by1:_by2 + 1, _bx1:_bx2 + 1].sum()) < 100:
                                continue
                            _ry1, _ry2 = max(0, _by1 - 3), min(ch0, _by2 + 4)
                            _rx1, _rx2 = max(0, _bx1 - 4), min(cw0, _bx2 + 5)
                            _fb_bb = (float(x1 + _rx1), float(y1 + _ry1), float(x1 + _rx2), float(y1 + _ry2))
                            if any(_ov_frac(_fb_bb, _bb_of(m_[2])) >= 0.25 for m_ in merged if m_[2] is not None):
                                continue
                            _lc = crop0[_ry1:_ry2, _rx1:_rx2]
                            if _lc is None or _lc.size == 0:
                                continue
                            if _lc.shape[0] < 32 and _lc.shape[1] >= _lc.shape[0]:
                                _lc = cv2.resize(_lc, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)
                            _fb_strips.append(_lc)
                            _fb_boxes.append((_rx1, _ry1, _rx2, _ry2))
                        if _fb_strips:
                            _fb_res = _rec_batch_fn(_fb_strips, use_cls=False)
                            for (_rx1, _ry1, _rx2, _ry2), _fr in zip(_fb_boxes, _fb_res):
                                if _fr is None:
                                    continue
                                _ft, _fc = str(_fr[0]).strip(), float(_fr[1])
                                if not _ft or _fc < 0.72:
                                    continue
                                if self._is_non_english_script(_ft):
                                    continue
                                _lt = sum(1 for _c in _ft if _c.isascii() and _c.isalpha())
                                _cjk = sum(
                                    1 for _c in _ft
                                    if (0x3040 <= ord(_c) <= 0x30FF)
                                    or (0x3400 <= ord(_c) <= 0x9FFF)
                                    or (0xAC00 <= ord(_c) <= 0xD7AF)
                                )
                                if (_lt + _cjk) < 2:
                                    continue
                                _fp = np.array(
                                    [
                                        [x1 + _rx1, y1 + _ry1],
                                        [x1 + _rx2, y1 + _ry1],
                                        [x1 + _rx2, y1 + _ry2],
                                        [x1 + _rx1, y1 + _ry2],
                                    ],
                                    dtype=np.int32,
                                )
                                _fbb = _bb_of(_fp)
                                if _line_is_foreign(_fbb, block_rects, _own_area):
                                    continue
                                if any(
                                    _ov_frac(_fbb, _bb_of(m_[2])) >= 0.40
                                    or MangaTranslator._dup_line_pair(_ft, m_[0], _fbb, _bb_of(m_[2]))
                                    for m_ in merged if m_[2] is not None
                                ):
                                    continue
                                merged.append([_ft, _fc, _fp, 0.0, -1])
        except Exception:
            pass

        if not merged:
            return "", [], [], [], []

        try:
            _rhas = source_has_letters(" ".join(str(m_[0]) for m_ in merged))
        except Exception:
            _rhas = None
        _kept = []
        for _m in merged:
            _j = _latin_junk_line(_m[0], _rhas) if _latin else False
            if _j:
                if isinstance(_j, str):
                    _m[0] = _j
                else:
                    continue
            _kept.append(_m)
        merged = _kept
        if not merged:
            return "", [], [], [], []

        _hts = []
        for _m in merged:
            _mb = _bb_of(_m[2])
            if _mb is not None:
                _hts.append(_mb[3] - _mb[1])
        _row_h = max(8.0, (float(np.median(_hts)) if _hts else 8.0) * 0.45)

        def _line_sort_key(_m):
            _mb = _bb_of(_m[2])
            if _mb is None:
                return (0.0, 0.0)
            _cy = (_mb[1] + _mb[3]) * 0.5
            return (_cy // _row_h, _mb[0])

        merged.sort(key=_line_sort_key)
        try:
            _cg = MangaTranslator._column_line_groups(
                list(range(len(merged))),
                [_bb_of(_m[2]) for _m in merged],
                rtl=(getattr(self, "reading_order", "rtl") == "rtl"),
            )
        except Exception:
            _cg = None
        if _cg and len(_cg) > 1:
            _parts = []
            for _g3 in _cg:
                _gs = sorted(
                    _g3,
                    key=lambda _k: (
                        (_bb_of(merged[_k][2])[1] if merged[_k][2] is not None else 0.0),
                        (_bb_of(merged[_k][2])[0] if merged[_k][2] is not None else 0.0),
                    ),
                )
                _tg = " ".join(str(merged[_k][0] or "").strip() for _k in _gs).strip()
                if _tg:
                    _parts.append(_tg)
            _joined = "\n".join(_parts).strip()
        else:
            _joined = " ".join(str(_m[0] or "").strip() for _m in merged).strip()

        _polys = [np.asarray(_m[2], dtype=np.int32) for _m in merged if _m[2] is not None]
        _angs = [float(_m[3]) for _m in merged if _m[2] is not None]
        _texts = [str(_m[0] or "") for _m in merged if _m[2] is not None]
        _blks = [int(_m[4]) for _m in merged if _m[2] is not None]
        return (_joined, _polys, _angs, _texts, _blks)

    @staticmethod
    def _split_merged_lines(crop, quad):
        x, y, w, h = cv2.boundingRect(np.asarray(quad, np.float32))
        if h < 32 or w < h or w > 6 * h:
            return [quad]
        x, y = max(x, 0), max(y, 0)
        block = crop[y:y + h, x:x + w]
        if not block.size:
            return [quad]
        gray = cv2.cvtColor(block, cv2.COLOR_BGR2GRAY)
        if np.count_nonzero(gray > 220) < gray.size * 0.65:
            return [quad]
        ink = gray < 155
        rows = np.flatnonzero(ink.sum(axis=1) >= max(2, w * 0.018))
        if not len(rows):
            return [quad]
        bands = np.split(rows, np.flatnonzero(np.diff(rows) >= 5) + 1)
        if not 2 <= len(bands) <= 6:
            return [quad]
        heights = [int(b[-1] - b[0] + 1) for b in bands]
        if min(heights) < 10 or max(heights) > 1.7 * min(heights):
            return [quad]
        result = []
        for band, height in zip(bands, heights):
            top, bottom = int(band[0]), int(band[-1])
            cols = np.flatnonzero(ink[top:bottom + 1].any(axis=0))
            if len(cols) < height or cols[-1] - cols[0] < 1.4 * height:
                return [quad]
            left = x + max(0, int(cols[0]) - 4)
            right = x + min(gray.shape[1] - 1, int(cols[-1]) + 4)
            top = y + max(0, top - 3)
            bottom = y + min(gray.shape[0] - 1, bottom + 3)
            result.append(np.array([[left, top], [right, top],
                                    [right, bottom], [left, bottom]], np.float32))
        return result

    def _extract_page_3stage_batched(
        self,
        image_bgr: np.ndarray,
        cand: list,
        block_all: list,
        page_cache: Optional[dict] = None,
    ) -> list:
        h_img, w_img = image_bgr.shape[:2]
        n = len(cand)
        results: list = [("", [], [], [], [])] * n
        _latin = _latin_lang(self)
        _det_fn = self.ocr.det_only
        _rec_batch_fn = self.ocr.rec_batch
        _rec_one_fn = self.ocr.rec_only
        _crop_quads_fn = getattr(self.ocr, "crop_quads", None)

        def _bb_of(poly):
            if poly is None:
                return None
            p = np.asarray(poly, dtype=np.float32).reshape(-1, 2)
            return (
                float(p[:, 0].min()),
                float(p[:, 1].min()),
                float(p[:, 0].max()),
                float(p[:, 1].max()),
            )

        def _ov_frac(a, b):
            ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
            iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
            inter = ix * iy
            if inter <= 0.0:
                return 0.0
            aa = max(1e-6, (a[2] - a[0]) * (a[3] - a[1]))
            ab = max(1e-6, (b[2] - b[0]) * (b[3] - b[1]))
            return inter / min(aa, ab)

        def _poly_ov_frac(qa, qb, bba, bbb):
            if _ov_frac(bba, bbb) <= 0.0:
                return 0.0
            try:
                pa = np.asarray(qa, dtype=np.float32).reshape(-1, 2)
                pb = np.asarray(qb, dtype=np.float32).reshape(-1, 2)
                aa = abs(float(cv2.contourArea(pa)))
                ab = abs(float(cv2.contourArea(pb)))
                if aa <= 1.0 or ab <= 1.0:
                    return _ov_frac(bba, bbb)
                inter_area, _ = cv2.intersectConvexConvex(pa, pb)
                return float(inter_area) / min(aa, ab)
            except Exception:
                return _ov_frac(bba, bbb)

        todo = []
        crops_info = [None] * n
        for k, _t in enumerate(cand):
            x1 = max(0, int(_t[2]))
            y1 = max(0, int(_t[3]))
            x2 = min(w_img, int(_t[4]))
            y2 = min(h_img, int(_t[5]))
            _own = (x1, y1, x2, y2)
            _blk = [_r for _r in block_all if _r != _own]
            if page_cache is not None:
                try:
                    _ck = (x1, y1, x2, y2, w_img, h_img,
                           tuple(map(tuple, _blk)) if _blk else None)
                    if _ck in page_cache:
                        results[k] = page_cache[_ck]
                        continue
                except Exception:
                    _ck = None
            else:
                _ck = None
            cw0, ch0 = x2 - x1, y2 - y1
            if cw0 < 8 or ch0 < 8:
                continue
            crop0 = image_bgr[y1:y2, x1:x2]
            if crop0 is None or crop0.size == 0:
                continue
            crops_info[k] = (x1, y1, x2, y2, cw0, ch0, crop0, _blk, _ck)
            todo.append(k)

        if not todo:
            return results

        _lang_low = str(getattr(getattr(self, "ocr", None), "lang", "") or "").lower()
        _cjk_vert_lang = _lang_low in (
            "japan", "ja", "japanese", "ch", "zh", "chinese",
            "ch_sim", "zh_hans", "zh_hant", "zh-tw", "zh_tw",
        )
        GUT = 24
        MAX_S = 960
        packable = []
        indiv = []
        rot_ccw_k = {}
        det_imgs_k = {}
        for k in todo:
            x1, y1, x2, y2, cw0, ch0, crop0, _blk, _ck = crops_info[k]
            if _cjk_vert_lang and ch0 >= 1.35 * cw0 and cw0 >= 24:
                _dimg = cv2.rotate(crop0, cv2.ROTATE_90_COUNTERCLOCKWISE)
                rot_ccw_k[k] = True
            else:
                _dimg = crop0
                rot_ccw_k[k] = False
            det_imgs_k[k] = _dimg
            _dh, _dw = _dimg.shape[:2]
            if 40 <= _dw <= MAX_S - 2 * GUT and 40 <= _dh <= MAX_S - 2 * GUT:
                packable.append((_dh, _dw, k))
            else:
                indiv.append(k)

        packable.sort(key=lambda item: (-item[0], -item[1]))
        sheets = []
        cur_rows = []
        cur_y = GUT
        cur_sw = 0
        row_items = []
        row_x = GUT
        row_h = 0

        for ch0, cw0, k in packable:
            if row_items and row_x + cw0 + GUT > MAX_S:
                if cur_rows and cur_y + row_h + GUT > MAX_S:
                    sheets.append((cur_rows, cur_sw, cur_y))
                    cur_rows = []
                    cur_y = GUT
                    cur_sw = 0
                cur_rows.append((cur_y, row_h, row_items))
                cur_y += row_h + GUT
                cur_sw = max(cur_sw, row_x)
                row_items = []
                row_x = GUT
                row_h = 0
            row_items.append((row_x, k))
            row_x += cw0 + GUT
            row_h = max(row_h, ch0)
        if row_items:
            if cur_rows and cur_y + row_h + GUT > MAX_S:
                sheets.append((cur_rows, cur_sw, cur_y))
                cur_rows = []
                cur_y = GUT
                cur_sw = 0
            cur_rows.append((cur_y, row_h, row_items))
            cur_y += row_h + GUT
            cur_sw = max(cur_sw, row_x)
        if cur_rows:
            sheets.append((cur_rows, cur_sw, cur_y))

        raw_quads_by_k = [[] for _ in range(n)]
        rot_quads_by_k = {}
        for s_rows, sw, sh in sheets:
            canvas = np.full((max(32, sh), max(32, sw), 3), 255, dtype=np.uint8)
            placements = []
            for ry, rh, r_items in s_rows:
                for rx, k in r_items:
                    _dimg = det_imgs_k[k]
                    _dh, _dw = _dimg.shape[:2]
                    canvas[ry:ry + _dh, rx:rx + _dw] = _dimg
                    placements.append((k, rx, ry, rx + _dw, ry + _dh))
            s_quads = _det_fn(canvas, white_pad=0) or []
            for q in s_quads:
                qa = np.asarray(q, dtype=np.float32).reshape(-1, 2)
                cx = float(qa[:, 0].mean())
                cy = float(qa[:, 1].mean())
                for k, px1, py1, px2, py2 in placements:
                    if px1 - 4.0 <= cx <= px2 + 4.0 and py1 - 4.0 <= cy <= py2 + 4.0:
                        ql = qa.copy()
                        ql[:, 0] = np.clip(ql[:, 0] - float(px1), 0.0, float(px2 - px1 - 1))
                        ql[:, 1] = np.clip(ql[:, 1] - float(py1), 0.0, float(py2 - py1 - 1))
                        if rot_ccw_k.get(k):
                            rot_quads_by_k.setdefault(k, []).append(ql)
                        else:
                            raw_quads_by_k[k].append(ql)
                        break

        for k, rqs in list(rot_quads_by_k.items()):
            _n_h = sum(1 for _q in rqs if np.ptp(_q[:, 0]) >= 0.85 * np.ptp(_q[:, 1]))
            if _n_h == 0:
                rot_ccw_k[k] = False
                indiv.append(k)
                rot_quads_by_k.pop(k, None)
            else:
                _, _, _, _, cw0, ch0, _, _, _ = crops_info[k]
                for _q in rqs:
                    _bx = (cw0 - 1.0) - _q[:, 1]
                    _by = _q[:, 0].copy()
                    raw_quads_by_k[k].append(np.stack([_bx, _by], axis=1))

        gray_cache = {}
        for k in todo:
            if k not in indiv and raw_quads_by_k[k]:
                continue
            x1, y1, x2, y2, cw0, ch0, crop0, _blk, _ck = crops_info[k]
            _use_rot = bool(rot_ccw_k.get(k))
            _dimg = det_imgs_k[k] if _use_rot else crop0
            _dh, _dw = _dimg.shape[:2]
            m = max(_dh, _dw)
            mn = min(_dh, _dw)
            sc = 2.0 if (m < 120 or mn < 40) else 1.0
            det_in = _dimg if sc <= 1.01 else cv2.resize(
                _dimg, None, fx=sc, fy=sc, interpolation=cv2.INTER_CUBIC
            )
            rqs = _det_fn(det_in, white_pad=8) or []
            if _use_rot and rqs:
                _n_h = sum(
                    1 for _q in rqs
                    if np.ptp(np.asarray(_q).reshape(-1, 2)[:, 0])
                    >= 0.85 * np.ptp(np.asarray(_q).reshape(-1, 2)[:, 1])
                )
                if _n_h == 0:
                    _use_rot = False
                    rot_ccw_k[k] = False
                    m = max(ch0, cw0); mn = min(ch0, cw0)
                    sc = 2.0 if (m < 120 or mn < 40) else 1.0
                    det_in = crop0 if sc <= 1.01 else cv2.resize(
                        crop0, None, fx=sc, fy=sc, interpolation=cv2.INTER_CUBIC
                    )
                    rqs = _det_fn(det_in, white_pad=8) or []
            for _q in rqs:
                _qa = np.asarray(_q, dtype=np.float32).reshape(-1, 2)
                if sc > 1.01:
                    _qa = _qa / sc
                if _use_rot:
                    rot_quads_by_k.setdefault(k, []).append(_qa.copy())
                    _bx = (cw0 - 1.0) - _qa[:, 1]
                    _by = _qa[:, 0].copy()
                    _qa = np.stack([_bx, _by], axis=1)
                raw_quads_by_k[k].append(_qa)
            if not raw_quads_by_k[k]:
                try:
                    _g0 = cv2.cvtColor(crop0, cv2.COLOR_BGR2GRAY)
                    _m0 = float(np.median(_g0))
                    gray_cache[k] = (_g0, _m0)
                except Exception:
                    _g0, _m0 = None, 200.0
                if _g0 is not None and _m0 < 115.0:
                    _inv = cv2.cvtColor(cv2.bitwise_not(_g0), cv2.COLOR_GRAY2BGR)
                    _inv_in = _inv if sc <= 1.01 else cv2.resize(
                        _inv, None, fx=sc, fy=sc, interpolation=cv2.INTER_CUBIC
                    )
                    for _q in (_det_fn(_inv_in, white_pad=8) or []):
                        _qa = np.asarray(_q, dtype=np.float32).reshape(-1, 2)
                        if sc > 1.01:
                            _qa = _qa / sc
                        raw_quads_by_k[k].append(_qa)
                if not raw_quads_by_k[k] and sc <= 1.05 and max(ch0, cw0) < 420:
                    _up = cv2.resize(crop0, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)
                    for _q in (_det_fn(_up, white_pad=8) or []):
                        raw_quads_by_k[k].append(np.asarray(_q, dtype=np.float32).reshape(-1, 2) / 2.0)
                if not raw_quads_by_k[k] and ch0 > 1.35 * cw0 and cw0 >= 16:
                    for _rk in (cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_90_COUNTERCLOCKWISE):
                        _rot = cv2.rotate(crop0, _rk)
                        _rq = _det_fn(_rot, white_pad=8) or []
                        if _rq:
                            for _q in _rq:
                                _pp = np.asarray(_q, dtype=np.float32).reshape(-1, 2)
                                if _rk == cv2.ROTATE_90_CLOCKWISE:
                                    _bx = _pp[:, 1].copy()
                                    _by = (ch0 - 1.0) - _pp[:, 0]
                                else:
                                    _bx = (cw0 - 1.0) - _pp[:, 1]
                                    _by = _pp[:, 0].copy()
                                raw_quads_by_k[k].append(np.stack([_bx, _by], axis=1))
                            break

        uniq_quads_by_k = [[] for _ in range(n)]
        uniq_bbs_by_k = [[] for _ in range(n)]
        all_strips: List[np.ndarray] = []
        strip_meta: List[Tuple[int, int, float, bool]] = []

        for k in todo:
            x1, y1, x2, y2, cw0, ch0, crop0, _blk, _ck = crops_info[k]
            _own_area = max(1.0, float(cw0 * ch0))
            _uqs: List[np.ndarray] = []
            _ubs: List[Tuple[float, float, float, float]] = []
            quads = raw_quads_by_k[k]
            if _latin and cand[k][1].get("class_name") == "text_bubble":


                if quads and 80 <= ch0 <= 420 and cw0 <= 420 and self.two_pass_ocr:
                    top = min(q[:, 1].min() for q in quads)
                    bottom = max(q[:, 1].max() for q in quads)
                    if top > 0.43 * ch0 or bottom < 0.57 * ch0:
                        gray = cv2.cvtColor(crop0, cv2.COLOR_BGR2GRAY)
                        missing = gray[:int(top)] if top > 0.43 * ch0 else gray[int(bottom):]
                        if np.mean(missing > 180) > 0.65 and np.mean(missing < 100) >= 0.03:
                            for q in _det_fn(crop0, white_pad=8) or []:
                                q = np.asarray(q, np.float32).reshape(-1, 2)
                                if not top <= q[:, 1].mean() <= bottom:
                                    quads.append(q)
                quads = [line for q in quads for line in self._split_merged_lines(crop0, q)]
            for _qc in quads:
                _qc[:, 0] = np.clip(_qc[:, 0], 0.0, float(max(0, cw0 - 1)))
                _qc[:, 1] = np.clip(_qc[:, 1], 0.0, float(max(0, ch0 - 1)))
                if np.ptp(_qc[:, 0]) < 4.0 or np.ptp(_qc[:, 1]) < 4.0:
                    continue
                _qp = _qc.copy()
                _qp[:, 0] += float(x1)
                _qp[:, 1] += float(y1)
                _bb = _bb_of(_qp)
                if _bb is None:
                    continue
                if _line_is_foreign(_bb, _blk, _own_area):
                    continue
                _dup_q = False
                for _ui, _ub in enumerate(_ubs):
                    overlap = _poly_ov_frac(_qp, _uqs[_ui], _bb, _ub)
                    if overlap >= 0.45:


                        if _latin and overlap < 0.70:
                            dy = abs((_bb[1] + _bb[3]) - (_ub[1] + _ub[3])) / 2
                            if dy > 0.55 * min(_bb[3] - _bb[1], _ub[3] - _ub[1]):
                                continue
                        if (_bb[2] - _bb[0]) * (_bb[3] - _bb[1]) > (_ub[2] - _ub[0]) * (_ub[3] - _ub[1]):
                            _uqs[_ui] = _qp
                            _ubs[_ui] = _bb
                        _dup_q = True
                        break
                if not _dup_q:
                    _uqs.append(_qp)
                    _ubs.append(_bb)
            if len(_uqs) > 1:
                if rot_ccw_k.get(k):
                    _ord_q = sorted(
                        range(len(_uqs)),
                        key=lambda idx: -((_ubs[idx][0] + _ubs[idx][2]) * 0.5),
                    )
                else:
                    _hs_q = [max(4.0, b[3] - b[1]) for b in _ubs]
                    _rh_q = max(8.0, float(np.median(_hs_q)) * 0.45)
                    _ord_q = sorted(
                        range(len(_uqs)),
                        key=lambda idx: (((_ubs[idx][1] + _ubs[idx][3]) * 0.5) // _rh_q, _ubs[idx][0]),
                    )
                _uqs = [_uqs[idx] for idx in _ord_q]
                _ubs = [_ubs[idx] for idx in _ord_q]
            uniq_quads_by_k[k] = _uqs
            uniq_bbs_by_k[k] = _ubs
            if not _uqs:
                continue
            _local_qs = [
                _qp - np.array([float(x1), float(y1)], dtype=np.float32)
                for _qp in _uqs
            ]
            if rot_ccw_k.get(k):
                _rot_im = det_imgs_k[k]
                _rot_qs = []
                for _qc in _local_qs:
                    _rx = _qc[:, 1].copy()
                    _ry = (cw0 - 1.0) - _qc[:, 0]
                    _rot_qs.append(np.stack([_rx, _ry], axis=1))
                _r_strips = _crop_quads_fn(_rot_im, _rot_qs) if callable(_crop_quads_fn) else []
            else:
                _r_strips = _crop_quads_fn(crop0, _local_qs) if callable(_crop_quads_fn) else []
            for _qi, _qc in enumerate(_local_qs):
                _ang = 0.0
                try:
                    _ang = float(MangaTranslator._poly_long_side_angle(_qc))
                except Exception:
                    _ang = 0.0
                _st = _r_strips[_qi] if _qi < len(_r_strips) else None
                if _st is None or getattr(_st, "size", 0) == 0:
                    _sx1 = max(0, int(np.floor(_qc[:, 0].min())) - 1)
                    _sy1 = max(0, int(np.floor(_qc[:, 1].min())) - 1)
                    _sx2 = min(cw0, int(np.ceil(_qc[:, 0].max())) + 2)
                    _sy2 = min(ch0, int(np.ceil(_qc[:, 1].max())) + 2)
                    if _sx2 - _sx1 >= 6 and _sy2 - _sy1 >= 6:
                        _st = crop0[_sy1:_sy2, _sx1:_sx2]
                if _st is None or _st.size == 0:
                    continue
                _sh, _sw = _st.shape[:2]
                _was_vert = bool(
                    _qc.shape[0] == 4
                    and float(np.ptp(_qc[:, 1])) > 1.35 * float(np.ptp(_qc[:, 0]))
                )
                if _sh < 32 and _sw >= _sh:
                    _ups = min(2.5, max(1.5, 36.0 / max(1.0, float(_sh))))
                    _st = cv2.resize(_st, None, fx=_ups, fy=_ups, interpolation=cv2.INTER_CUBIC)
                all_strips.append(_st)
                strip_meta.append((k, _qi, _ang, _was_vert))

        _rec_res = _rec_batch_fn(all_strips, use_cls=False) if all_strips else []
        merged_by_k = [[] for _ in range(n)]
        for _si, (k, _qi, _ang, _was_vert) in enumerate(strip_meta):
            _rr = _rec_res[_si] if _si < len(_rec_res) else None
            _txt_s = str(_rr[0]).strip() if _rr else ""
            _conf_s = float(_rr[1]) if _rr else 0.0
            _st = all_strips[_si]
            if (_rr is None or _conf_s < 0.68 or not _txt_s) and _st.size > 0:
                _cands = []
                if _rr is not None and _txt_s:
                    _cands.append((_txt_s, _conf_s, _ang))
                if _was_vert:
                    _ccw = cv2.rotate(
                        cv2.rotate(_st, cv2.ROTATE_90_COUNTERCLOCKWISE),
                        cv2.ROTATE_90_COUNTERCLOCKWISE,
                    )
                    _r_ccw = _rec_one_fn(_ccw, use_cls=False)
                    if _r_ccw:
                        _cands.append((str(_r_ccw[0]).strip(), float(_r_ccw[1]), _ang))
                else:
                    _r_cls = _rec_one_fn(_st, use_cls=True)
                    if _r_cls:
                        _cands.append((str(_r_cls[0]).strip(), float(_r_cls[1]), _ang))
                if not _cands or max(c[1] for c in _cands) < 0.65:
                    try:
                        _sg = cv2.cvtColor(_st, cv2.COLOR_BGR2GRAY)
                        if float(np.median(_sg)) < 115.0:
                            _sinv = cv2.cvtColor(cv2.bitwise_not(_sg), cv2.COLOR_GRAY2BGR)
                            _r_inv = _rec_one_fn(_sinv, use_cls=True)
                            if _r_inv:
                                _cands.append((str(_r_inv[0]).strip(), float(_r_inv[1]), _ang))
                    except Exception:
                        pass
                if _cands:
                    _best_c = max(
                        _cands,
                        key=lambda c: c[1] + (0.05 if sum(ch.isalpha() for ch in c[0]) >= 2 else 0.0),
                    )
                    _txt_s, _conf_s, _ang = _best_c
            if not _txt_s or _conf_s < self.min_confidence:
                continue
            if self._is_non_english_script(_txt_s):
                continue
            _qp = uniq_quads_by_k[k][_qi]
            _bb = uniq_bbs_by_k[k][_qi]
            if any(MangaTranslator._dup_line_pair(_txt_s, m_[0], _bb, _bb_of(m_[2]))
                   for m_ in merged_by_k[k] if m_[2] is not None):
                continue
            merged_by_k[k].append([_txt_s, _conf_s, _qp.astype(np.int32), float(_ang), -1])

        for k in todo:
            x1, y1, x2, y2, cw0, ch0, crop0, _blk, _ck = crops_info[k]
            _own_area = max(1.0, float(cw0 * ch0))
            merged = merged_by_k[k]
            try:
                if k in gray_cache:
                    _gray0, _med0 = gray_cache[k]
                else:
                    _gray0 = cv2.cvtColor(crop0, cv2.COLOR_BGR2GRAY)
                    _med0 = float(np.median(_gray0))
                if _med0 >= 120.0:
                    _ink = (_gray0 < max(60.0, _med0 - 45.0))
                elif _med0 <= 108.0:
                    _ink = (_gray0 > min(200.0, _med0 + 45.0))
                else:
                    _ink = None
                if _ink is not None:
                    _ink_u8 = _ink.astype(np.uint8)
                    _ncc, _labcc, _stcc, _ = cv2.connectedComponentsWithStats(_ink_u8, connectivity=8)
                    _light_balloon = (_latin and _med0 >= 235 and
                                      cand[k][1].get("class_name") == "text_bubble")
                    if _ncc > 1:
                        cx, cy, widths, heights, areas = _stcc.T
                        edge = ((cx <= 1) | (cy <= 1) | (cx + widths >= cw0 - 1)
                                | (cy + heights >= ch0 - 1))
                        wide, tall = widths > 0.65 * cw0, heights > 0.65 * ch0
                        if _light_balloon:


                            bad = edge | (wide & tall) | (areas < 4)
                        else:
                            bad = edge & ((areas > 0.04 * cw0 * ch0) | wide | tall)
                        _ink &= ~bad[_labcc]
                    _cov_m = np.zeros((ch0, cw0), dtype=np.uint8)
                    for _m_item in merged:
                        _mp = np.asarray(_m_item[2], dtype=np.float32).reshape(-1, 2).copy()
                        _mp[:, 0] -= float(x1)
                        _mp[:, 1] -= float(y1)
                        cv2.fillPoly(_cov_m, [np.rint(_mp).astype(np.int32)], 255)
                    if _cov_m.any():
                        _cov_m = cv2.dilate(_cov_m, np.ones((11, 11), np.uint8), iterations=1)
                    _rem = _ink & (_cov_m == 0)
                    _rem_sum = int(_rem.sum())
                    _tot_ink = max(1, int(_ink.sum()))
                    fraction = 0.045 if _light_balloon else 0.20
                    if _rem_sum >= 100 and _rem_sum >= _tot_ink * fraction:
                        _rem_rows = _rem.mean(axis=1)
                        rows = np.flatnonzero((_rem_rows > 0.03) & (_rem_rows < 0.65))
                        _bands = [(int(b[0]), int(b[-1])) for b in
                                  np.split(rows, np.flatnonzero(np.diff(rows) > 3) + 1)
                                  if len(b) and b[-1] - b[0] >= 9]
                        if 1 <= len(_bands) <= (10 if _light_balloon else 3):
                            _fb_strips = []
                            _fb_boxes = []
                            for _by1, _by2 in _bands:
                                _cols = _rem[_by1:_by2 + 1].mean(axis=0)
                                _cx = np.flatnonzero(_cols > 0.025)
                                if len(_cx) < 10:
                                    continue
                                _bx1, _bx2 = int(_cx[0]), int(_cx[-1])
                                if _bx2 - _bx1 + 1 < 18:
                                    continue
                                if int(_rem[_by1:_by2 + 1, _bx1:_bx2 + 1].sum()) < 100:
                                    continue
                                _ry1, _ry2 = max(0, _by1 - 3), min(ch0, _by2 + 4)
                                _rx1, _rx2 = max(0, _bx1 - 4), min(cw0, _bx2 + 5)
                                _fb_bb = (float(x1 + _rx1), float(y1 + _ry1), float(x1 + _rx2), float(y1 + _ry2))
                                if any(_ov_frac(_fb_bb, _bb_of(m_[2])) >= 0.25 for m_ in merged if m_[2] is not None):
                                    continue
                                _lc = crop0[_ry1:_ry2, _rx1:_rx2]
                                if _lc is None or _lc.size == 0:
                                    continue
                                if _lc.shape[0] < 32 and _lc.shape[1] >= _lc.shape[0]:
                                    _lc = cv2.resize(_lc, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)
                                _fb_strips.append(_lc)
                                _fb_boxes.append((_rx1, _ry1, _rx2, _ry2))
                            if _fb_strips:
                                _fb_res = _rec_batch_fn(_fb_strips, use_cls=False)
                                for (_rx1, _ry1, _rx2, _ry2), _fr in zip(_fb_boxes, _fb_res):
                                    if _fr is None:
                                        continue
                                    _ft, _fc = str(_fr[0]).strip(), float(_fr[1])
                                    if not _ft or _fc < 0.72:
                                        continue
                                    if self._is_non_english_script(_ft):
                                        continue
                                    _lt = sum(1 for _c in _ft if _c.isascii() and _c.isalpha())
                                    _cjk = sum(
                                        1 for _c in _ft
                                        if (0x3040 <= ord(_c) <= 0x30FF)
                                        or (0x3400 <= ord(_c) <= 0x9FFF)
                                        or (0xAC00 <= ord(_c) <= 0xD7AF)
                                    )
                                    if (_lt + _cjk) < 2:
                                        continue
                                    _fp = np.array(
                                        [
                                            [x1 + _rx1, y1 + _ry1],
                                            [x1 + _rx2, y1 + _ry1],
                                            [x1 + _rx2, y1 + _ry2],
                                            [x1 + _rx1, y1 + _ry2],
                                        ],
                                        dtype=np.int32,
                                    )
                                    _fbb = _bb_of(_fp)
                                    if _line_is_foreign(_fbb, _blk, _own_area):
                                        continue
                                    if any(
                                        _ov_frac(_fbb, _bb_of(m_[2])) >= 0.40
                                        or MangaTranslator._dup_line_pair(_ft, m_[0], _fbb, _bb_of(m_[2]))
                                        for m_ in merged if m_[2] is not None
                                    ):
                                        continue
                                    merged.append([_ft, _fc, _fp, 0.0, -1])
            except Exception:
                pass

            if not merged:
                continue
            try:
                _rhas = source_has_letters(" ".join(str(m_[0]) for m_ in merged))
            except Exception:
                _rhas = None
            _kept = []
            for _m in merged:
                _j = _latin_junk_line(_m[0], _rhas) if _latin else False
                if _j:
                    if isinstance(_j, str):
                        _m[0] = _j
                    else:
                        continue
                _kept.append(_m)
            merged = _kept
            if not merged:
                continue


            if len(merged) >= 3 and cand[k][1].get("class_name") == "text_bubble":
                inside, corner = [], []
                for item in merged:
                    ax, ay, bx, by = map(int, _bb_of(item[2]))
                    patch = image_bgr[ay:by, ax:bx]
                    if (min(ax - x1, x2 - bx) <= 3 and min(ay - y1, y2 - by) <= 3
                            and patch.size and np.mean(patch[:, :, 1] > 235) < 0.45):
                        corner.append(item)
                    else:
                        inside.append(item)
                if corner and len(inside) >= 2 and np.mean(crop0[:, :, 1] > 235) > 0.65:
                    merged = inside
            cand[k][1]["_rec_score"] = float(np.mean([m_[1] for m_ in merged]))
            _hts = []
            for _m in merged:
                _mb = _bb_of(_m[2])
                if _mb is not None:
                    _hts.append(_mb[3] - _mb[1])
            _row_h = max(8.0, (float(np.median(_hts)) if _hts else 8.0) * 0.45)

            _bbs_m = [_bb_of(_m[2]) for _m in merged]
            _vert_cnt = sum(
                1 for _mb in _bbs_m
                if _mb is not None and (_mb[3] - _mb[1]) >= (_mb[2] - _mb[0]) * 1.35
            )
            if _vert_cnt >= max(2, int(len([b for b in _bbs_m if b is not None]) * 0.6)):
                # Vertical manga columns (Japanese/Chinese): read right-to-left column by column, top-to-bottom within each column.
                _ws = [(_mb[2] - _mb[0]) for _mb in _bbs_m if _mb is not None]
                _col_w = max(10.0, (float(np.median(_ws)) if _ws else 12.0) * 0.65)
                merged.sort(key=lambda _m: (
                    -((((_bb_of(_m[2])[0] + _bb_of(_m[2])[2]) * 0.5) // _col_w) if _bb_of(_m[2]) is not None else 0.0),
                    (_bb_of(_m[2])[1] if _bb_of(_m[2]) is not None else 0.0),
                ))
                _cg = None
            else:
                def _line_sort_key(_m):
                    _mb = _bb_of(_m[2])
                    if _mb is None:
                        return (0.0, 0.0)
                    return (((_mb[1] + _mb[3]) * 0.5) // _row_h, _mb[0])

                merged.sort(key=_line_sort_key)
                try:
                    _cg = MangaTranslator._column_line_groups(
                        list(range(len(merged))),
                        _bbs_m,
                        rtl=(getattr(self, "reading_order", "rtl") == "rtl"),
                    )
                except Exception:
                    _cg = None
            if _cg and len(_cg) > 1:
                _parts = []
                for _g3 in _cg:
                    _gs = sorted(
                        _g3,
                        key=lambda _idx: (
                            (_bb_of(merged[_idx][2])[1] if merged[_idx][2] is not None else 0.0),
                            (_bb_of(merged[_idx][2])[0] if merged[_idx][2] is not None else 0.0),
                        ),
                    )
                    _tg = " ".join(str(merged[_idx][0] or "").strip() for _idx in _gs).strip()
                    if _tg:
                        _parts.append(_tg)
                _joined = "\n".join(_parts).strip()
            else:
                _joined = " ".join(str(_m[0] or "").strip() for _m in merged).strip()
            _res_k = (
                _joined,
                [np.asarray(_m[2], dtype=np.int32) for _m in merged if _m[2] is not None],
                [float(_m[3]) for _m in merged if _m[2] is not None],
                [str(_m[0] or "") for _m in merged if _m[2] is not None],
                [int(_m[4]) for _m in merged if _m[2] is not None],
            )
            results[k] = _res_k
            if page_cache is not None and _ck is not None and len(page_cache) < 512:
                page_cache[_ck] = _res_k

        return results

    def _ocr_crop_run(self, image_bgr: np.ndarray, rect,
                      block_rects: Optional[List[Tuple[int, int, int, int]]] = None) \
            -> Tuple[str, List[np.ndarray]]:
        if self._ocr_3stage_active():
            return self._ocr_crop_fast_3stage(image_bgr, rect, block_rects)
        x1, y1, x2, y2 = [int(v) for v in rect]
        h, w = image_bgr.shape[:2]
        pad = 8
        x1, y1 = max(0, x1 - pad), max(0, y1 - pad)
        x2, y2 = min(w, x2 + pad), min(h, y2 + pad)
        if x2 - x1 < 8 or y2 - y1 < 8:
            return "", [], [], []
        crop0 = image_bgr[y1:y2, x1:x2]
        ch0, cw0 = crop0.shape[:2]
        if os.environ.get("MANGA_DBG_CROP"):
            print(f"    [DBG-CROP] rect={tuple(int(v) for v in rect)} "
                  f"crop=({x1},{y1},{x2},{y2}) {cw0}x{ch0} "
                  f"blocks={block_rects}", flush=True)

        try:
            _sk = self._estimate_skew_angle(crop0)
        except Exception:
            _sk = 0.0
        _tilted0 = abs(_sk) >= 8.0
        if _tilted0:
            pad2 = min(120, int(abs(np.sin(np.radians(_sk))) * max(x2 - x1, y2 - y1)) + 16)
            nx1, ny1 = max(0, int(rect[0]) - pad2), max(0, int(rect[1]) - pad2)
            nx2, ny2 = min(w, int(rect[2]) + pad2), min(h, int(rect[3]) + pad2)
            if (nx2 - nx1) > (x2 - x1) or (ny2 - ny1) > (y2 - y1):
                x1, y1, x2, y2 = nx1, ny1, nx2, ny2
                crop0 = image_bgr[y1:y2, x1:x2]
                ch0, cw0 = crop0.shape[:2]

        _pre_rot = None
        try:
            _probe = self._orient_probe(crop0)
        except Exception:
            _probe = None
        if _probe is not None and _probe[0] != 0:
            _pre_rot = (_probe[0], float(_probe[1]))
            crop0 = cv2.rotate(crop0, _probe[0])
            ch0, cw0 = crop0.shape[:2]
            if self.debug:
                print(f"    [🧭جهت] چرخشِ پیش از OCR از خودِ عکس: "
                      f"{_probe[1]:+.0f}°", flush=True)
        _o_ch0, _o_cw0 = ch0, cw0
        if _pre_rot is not None:
            _o_ch0, _o_cw0 = (cw0, ch0) if _pre_rot[0] != cv2.ROTATE_180 \
                else (ch0, cw0)

        def _run(crop_bgr, scale: float, apply_offset: bool = True,
                 ang_corr: float = 0.0, origin=None):
            if scale > 1.01:
                crop_bgr = cv2.resize(
                    crop_bgr, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC
                )
            try:
                _oc = self.ocr
                if _on_android() and getattr(_oc, "_mobile", None) \
                        is not None:
                    results = _oc.ocr(crop_bgr, crop_mode=True)
                else:
                    results = _oc.ocr(crop_bgr)
            except Exception as _e:
                if getattr(self, "debug", False):
                    print(f"    [!] OCRِ برش خطا داد: {str(_e)[:140]}")
                return "", [], 0.0, []
            if not results or not results[0]:
                return "", [], 0.0, []
            if os.environ.get("MANGA_DBG_CROP"):
                print(f"    [DBG-OCR] raw-lines={[(str(l[1][0])[:28], round(float(l[1][1]), 2)) for l in results[0] if isinstance(l, (list, tuple)) and len(l) >= 2 and isinstance(l[1], (list, tuple))]}", flush=True)
            lines, polys, confs, entries = [], [], [], []
            for line in results[0]:
                try:
                    if not (isinstance(line, (list, tuple)) and len(line) >= 2):
                        continue
                    pair = line[1]
                    eng_ang = 0.0
                    if isinstance(pair, (list, tuple)):
                        text = str(pair[0]).strip()
                        conf = float(pair[1]) if len(pair) > 1 else 1.0
                        if len(pair) > 2:
                            try:
                                eng_ang = MangaTranslator._normalize_angle_deg(float(pair[2]))
                            except (TypeError, ValueError):
                                eng_ang = 0.0
                    else:
                        text, conf = str(pair).strip(), 1.0
                    if not text or conf < self.min_confidence:
                        continue
                    if self._is_non_english_script(text):
                        continue
                    lines.append(text)
                    confs.append(conf)
                    box0 = line[0] if len(line) >= 1 else None
                    _blk_id = -1
                    if isinstance(pair, (list, tuple)) and len(pair) > 3:
                        try:
                            _blk_id = int(pair[3])
                        except (TypeError, ValueError):
                            _blk_id = -1

                    entry_poly = None
                    if box0 is not None and isinstance(box0, (list, tuple, np.ndarray)) and len(box0) >= 3:
                        poly = np.array(line[0], dtype=np.float32).reshape(-1, 2)
                        if poly.min() >= -8 and poly.max() < 100000:
                            if scale > 1.01:
                                poly = poly / scale
                            if apply_offset:
                                _ox, _oy = origin if origin is not None else (x1, y1)
                                poly = poly + np.array([_ox, _oy], dtype=np.float32)
                            polys.append(poly.astype(np.int32))
                            entry_poly = poly.astype(np.float32)
                    entries.append((text, conf, entry_poly,
                                    MangaTranslator._normalize_angle_deg(
                                        float(eng_ang) + float(ang_corr)),
                                    int(_blk_id)))
                except Exception:
                    continue
            if apply_offset and entries:
                try:
                    _fn_rec_r = getattr(self.ocr, "rec_only", None)
                    if callable(_fn_rec_r):
                        _im_h, _im_w = image_bgr.shape[:2]
                        for _ri, _re_ in enumerate(entries):
                            try:
                                if _re_[1] >= 0.85 or _re_[2] is None:
                                    continue
                                _rp = np.asarray(_re_[2], np.float32) \
                                    .reshape(-1, 2)
                                _rx1 = max(0, int(_rp[:, 0].min()) - 3)
                                _ry1 = max(0, int(_rp[:, 1].min()) - 3)
                                _rx2 = min(_im_w, int(_rp[:, 0].max()) + 4)
                                _ry2 = min(_im_h, int(_rp[:, 1].max()) + 4)
                                if _rx2 - _rx1 < 8 or _ry2 - _ry1 < 8:
                                    continue
                                _rstrip = image_bgr[_ry1:_ry2, _rx1:_rx2]
                                if _rstrip.size == 0:
                                    continue
                                if _rstrip.shape[0] < 28 \
                                        and _rstrip.shape[1] >= _rstrip.shape[0]:
                                    _rstrip = cv2.resize(
                                        _rstrip, None, fx=2.0, fy=2.0,
                                        interpolation=cv2.INTER_CUBIC)
                                _pick = None
                                for _uc in (False, True):
                                    try:
                                        _rr2 = _fn_rec_r(_rstrip, _uc)
                                    except TypeError:
                                        try:
                                            _rr2 = _fn_rec_r(_rstrip)
                                        except Exception:
                                            _rr2 = None
                                    except Exception:
                                        _rr2 = None
                                    if _rr2 is None:
                                        continue
                                    _q2 = MangaTranslator \
                                        ._orient_rec_quality(_rr2)
                                    if _pick is None or _q2 > _pick[2]:
                                        _pick = (_rr2[0], float(_rr2[1]),
                                                 _q2)
                                if _pick is not None and _pick[0] \
                                        and _pick[1] > float(_re_[1]) + 0.04:
                                    entries[_ri] = (
                                        str(_pick[0]), _pick[1]) \
                                        + tuple(_re_[2:])
                            except Exception:
                                continue
                except Exception:
                    pass
            joined = " ".join(lines).strip()
            avg_conf = float(np.mean(confs)) if confs else 0.0
            return joined, polys, avg_conf, entries

        _sc_cjk = not _latin_lang(self)

        def _score(txt: str, conf: float) -> float:
            if not txt:
                return -1.0
            latin = sum(1 for c in txt if c.isascii() and c.isalpha())
            if _sc_cjk:
                _cjk = sum(
                    1 for c in txt
                    if (0x3040 <= ord(c) <= 0x30FF)
                    or (0x3400 <= ord(c) <= 0x9FFF)
                    or (0xAC00 <= ord(c) <= 0xD7AF))
                return (max(latin, _cjk) * 2.0 + conf * 3.0
                        + min(len(txt), 24) * 0.15)

            return latin * 2.0 + conf * 3.0 + min(len(txt), 24) * 0.15

        candidates = []

        m = max(ch0, cw0)
        if m < 200:
            base_scale = 2.4
        elif m < 360:
            base_scale = 1.8
        elif m < 600:
            base_scale = 1.35
        else:
            base_scale = 1.0
        try:
            _plong = float(max(h, w))
            if _plong >= 2200.0:
                _over = _plong / 1600.0
                base_scale = max(1.0, base_scale / _over)
        except Exception:
            pass

        inset = min(max(0, pad - 2), int(min(ch0, cw0) * 0.04)) if not _tilted0 else 0
        if (inset > 0 and min(ch0, cw0) >= 160
                and int(rect[0]) > 4 and int(rect[1]) > 4
                and int(rect[2]) < w - 4 and int(rect[3]) < h - 4
                and ch0 > 2 * inset + 20 and cw0 > 2 * inset + 20):
            core = crop0[inset:ch0 - inset, inset:cw0 - inset]
        else:
            inset = 0
            core = crop0

        if not _tilted0 and _pre_rot is None \
                and not os.environ.get("MANGA_REC_FAST_OFF"):
            try:
                _fast = self._rec_fast_single_line(
                    crop0, base_scale, x1, y1, block_rects,
                    (x2 - x1) * (y2 - y1), det_rect=rect)
                if _fast is not None:
                    return _fast
            except Exception:
                pass

        # Generate the expensive fallback crops only when the raw pass needs them.
        variants = [("raw", base_scale)]
        _gc = _median = None
        _clahe_skip = False
        try:
            _gc = cv2.cvtColor(core, cv2.COLOR_BGR2GRAY)
            _p10, _median, _p90 = np.percentile(_gc, [10, 50, 90])
            _clahe_skip = (_p90 - _p10) >= 120.0
            if _median < 110.0:
                variants.append(("inv", min(base_scale + 0.4, 2.6)))
        except Exception:
            pass
        if not _clahe_skip:
            variants.append(("clahe", base_scale))
        variants.append(("otsu", min(base_scale + 0.25, 2.2)))

        def _variant(name):
            if name == "raw":
                return core
            if name == "inv":
                return cv2.cvtColor(cv2.bitwise_not(_gc), cv2.COLOR_GRAY2BGR)
            if name == "clahe":
                lab = cv2.cvtColor(core, cv2.COLOR_BGR2LAB)
                l, a, b = cv2.split(lab)
                l2 = cv2.createCLAHE(2.5, (8, 8)).apply(l)
                return cv2.cvtColor(cv2.merge((l2, a, b)), cv2.COLOR_LAB2BGR)
            g = _gc if _gc is not None else cv2.cvtColor(core, cv2.COLOR_BGR2GRAY)
            _, bw = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            if float(np.mean(bw)) < 127:
                bw = cv2.bitwise_not(bw)
            return cv2.cvtColor(bw, cv2.COLOR_GRAY2BGR)

        def _bb_of(poly):
            if poly is None:
                return None
            p = np.asarray(poly, dtype=np.float32).reshape(-1, 2)
            return (float(p[:, 0].min()), float(p[:, 1].min()),
                    float(p[:, 0].max()), float(p[:, 1].max()))

        def _overlap_frac(a, b):
            ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
            iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
            inter = ix * iy
            if inter <= 0:
                return 0.0
            aa = max(1e-6, (a[2] - a[0]) * (a[3] - a[1]))
            ab = max(1e-6, (b[2] - b[0]) * (b[3] - b[1]))
            return inter / min(aa, ab)

        merged: List[List] = []
        best = ("", [], -1.0, [], [], [])
        best_vi = 0
        _v0_conf = -1.0
        _v0_entries_n = 0
        _v0_latin_n = 0
        inset_used = inset if core is not crop0 else 0
        early_stop = False

        _ink_rows = None
        _ink_cols = None
        try:
            _g2 = _gc if _gc is not None else cv2.cvtColor(core, cv2.COLOR_BGR2GRAY)
            _med2 = float(_median if _median is not None else np.median(_g2))
            if _med2 < 110.0:
                _ink2 = (_g2 > min(200.0, _med2 + 45.0))
            else:
                _ink2 = (_g2 < max(60.0, _med2 - 45.0))
            _rowink = _ink2.mean(axis=1)
            _rows = np.flatnonzero((_rowink > 0.02) & (_rowink <= 0.60))
            if len(_rows) >= 4:
                _ink_rows = (int(_rows[0]), int(_rows[-1]))
            _colink = _ink2.mean(axis=0)
            _cols = np.flatnonzero((_colink > 0.02) & (_colink <= 0.60))
            if len(_cols) >= 4:
                _ink_cols = (int(_cols[0]), int(_cols[-1]))
        except Exception:
            _ink_rows = None
            _ink_cols = None

        _vi = -1
        for name, sc in variants:
            _vi += 1
            if _vi >= 1 and name in ("clahe", "otsu"):
                try:
                    _streak = int(getattr(self, "_raw_win_streak", 0) or 0)
                except Exception:
                    _streak = 0
                if (_streak >= 6 and _v0_conf >= 0.70
                        and _v0_entries_n >= 1 and _v0_latin_n >= 3):
                    if os.environ.get("MANGA_DBG"):
                        print(f"    [DBG] skip variant={name} "
                              f"(raw streak={_streak}, "
                              f"v0conf={_v0_conf:.2f})", flush=True)
                    continue
            try:
                crop_v = _variant(name)
            except Exception:
                continue
            txt, polys, conf, entries = _run(crop_v, sc)
            if _vi == 0:
                _v0_conf = float(conf or 0.0)
                _v0_entries_n = len(entries or [])
                _v0_latin_n = len(re.sub(r"[^A-Za-z]", "", txt or ""))
            if inset_used and entries:
                polys = [p + inset_used for p in polys]
                for e in entries:
                    if e[2] is not None:
                        e[2][:, 0] += inset_used
                        e[2][:, 1] += inset_used
            _own = max(1.0, float((x2 - x1) * (y2 - y1)))
            if entries:
                try:
                    _rhas3 = source_has_letters(
                        " ".join(str(_e[0]) for _e in entries))
                except Exception:
                    _rhas3 = None
                _keep = []
                _fix = False
                for _e in entries:
                    _bb = _bb_of(_e[2]) if _e[2] is not None else None
                    if _bb is not None and _line_is_foreign(
                            _bb, block_rects, _own):
                        if self.debug:
                            print(f"    [🔍مالکیت] خطِ ناحیهٔ مجاور حذف شد: "
                                  f"{str(_e[0])[:36]!r}")
                        continue
                    _j = _latin_junk_line(_e[0], _rhas3) \
                        if _latin_lang(self) else False
                    if _j:
                        if isinstance(_j, str):
                            _e = (_j,) + tuple(_e[1:])
                            _fix = True
                        else:
                            if self.debug:
                                print(f"    [🔍مالکیت] خطِ آشغالِ لاتین حذف شد: "
                                      f"{str(_e[0])[:36]!r}")
                            continue
                    _keep.append(_e)
                if _fix or len(_keep) != len(entries):
                    entries = _keep
                    txt = " ".join(e[0] for e in entries).strip()
                    polys = [np.asarray(e[2], dtype=np.int32)
                             for e in entries if e[2] is not None]
                    conf = (float(np.mean([e[1] for e in entries]))
                            if entries else 0.0)
            _poly_angs = [float(e[3]) if len(e) > 3 else 0.0
                          for e in entries if e[2] is not None]
            for e in entries:
                text, e_conf, e_poly = e[0], e[1], e[2]
                e_ang = float(e[3]) if len(e) > 3 else 0.0
                bb = _bb_of(e_poly)
                hit = None
                if bb is not None:
                    for m_item in merged:
                        mb = _bb_of(m_item[2])
                        if mb is None:
                            continue
                        if _overlap_frac(bb, mb) > 0.35:
                            hit = m_item
                            break
                        if MangaTranslator._dup_line_pair(
                                text, m_item[0], bb, mb):
                            hit = m_item
                            break
                if hit is None:
                    merged.append([text, e_conf, e_poly, e_ang,
                                   (e[4] if len(e) > 4 else -1)])
                elif e_conf > hit[1]:
                    hit[0], hit[1], hit[3] = text, e_conf, e_ang
                    if len(hit) > 4:
                        hit[4] = (e[4] if len(e) > 4 else -1)

            scv = _score(txt, conf)
            if scv > best[2]:
                best = (txt, polys, scv, _poly_angs,
                        [e[0] for e in entries if e[2] is not None],
                        [(e[4] if len(e) > 4 else -1)
                         for e in entries if e[2] is not None])
                best_vi = _vi

            _latin_n = len(re.sub(r"[^A-Za-z]", "", txt or ""))
            if os.environ.get("MANGA_DBG") and _vi == 0:
                print(f"    [DBG] vi0 name={name} conf={conf:.3f} "
                      f"latin={_latin_n} entries={len(entries)} "
                      f"tilt={_tilted0} ink={_ink_rows}", flush=True)
            _any_poly_tilt = False
            try:
                for _e_t in entries:
                    if _e_t[2] is not None and abs(MangaTranslator._poly_long_side_angle(_e_t[2])) >= 10.0:
                        _any_poly_tilt = True
                        break
            except Exception:
                _any_poly_tilt = False
            if (((_vi == 0 and conf >= 0.84) or (_vi >= 1 and conf >= 0.86)) \
                    and not _any_poly_tilt and entries \
                    and (not _tilted0 or (_vi == 0 and conf >= 0.90)) \
                    and (_latin_n >= 4
                         or sum(1 for _ch in (txt or "")
                                if 0x3040 <= ord(_ch) <= 0x30FF
                                or 0x3400 <= ord(_ch) <= 0x9FFF
                                or 0xAC00 <= ord(_ch) <= 0xD7AF) >= 2)):
                if os.environ.get("MANGA_DBG"):
                    print(f"    [DBG] gate-pass vi={_vi} conf={conf:.2f} "
                          f"latin={_latin_n} entries={len(entries)} "
                          f"ink={_ink_rows}", flush=True)
                _cover_ok = True
                if (_ink_rows is not None or _ink_cols is not None) and merged:
                    _ys = [_bb_of(m[2]) for m in merged
                              if m[2] is not None]
                    _ys = [b for b in _ys if b is not None]
                    if _ys:
                        if _ink_rows is not None:
                            _fy0 = min(b[1] for b in _ys)
                            _fy1 = max(b[3] for b in _ys)
                            _span = max(1.0, float(_ink_rows[1] - _ink_rows[0]))
                            if (_fy1 - _fy0) / _span < 0.60:
                                _cover_ok = False
                        if _cover_ok and _ink_cols is not None:
                            _fx0 = min(b[0] for b in _ys)
                            _fx1 = max(b[2] for b in _ys)
                            _xspan = max(1.0, float(_ink_cols[1] - _ink_cols[0]))
                            if (_fx1 - _fx0) / _xspan < 0.60:
                                _cover_ok = False
                if _cover_ok:
                    early_stop = True
                    break

            if ((not _tilted0)
                    and ((conf >= 0.86 and _latin_n >= 8)
                         or (conf >= 0.78 and _latin_n >= 20))):
                early_stop = True
                break

            if (not _tilted0) and conf >= 0.80:
                _cjk = 0
                for _ch in (txt or ""):
                    _o = ord(_ch)
                    if (0x3040 <= _o <= 0x30FF or 0x3400 <= _o <= 0x9FFF
                            or 0xAC00 <= _o <= 0xD7AF):
                        _cjk += 1
                if _cjk >= 3:
                    early_stop = True
                    break

        try:
            if merged and not _tilted0:
                _mx, _mn = max(ch0, cw0), min(ch0, cw0)
                if _mx >= 260 and _mx / max(1, _mn) >= 1.5:
                    _bxs = [_bb_of(m[2]) for m in merged
                               if m[2] is not None]
                    _bxs = [b for b in _bxs if b is not None]
                    if 2 <= len(_bxs) <= 30:
                        _dims = [max(2.0, min(b[2] - b[0], b[3] - b[1]))
                                    for b in _bxs]
                        _med = float(np.median(_dims))
                        _vert = sum(
                            1 for b in _bxs
                            if (b[3] - b[1]) > (b[2] - b[0])
                        ) > len(_bxs) / 2
                        _sb = sorted(_bxs, key=(
                            (lambda b: b[0]) if _vert
                            else (lambda b: b[1])))
                        _maxgap = 0.0
                        for _i in range(len(_sb) - 1):
                            _g = (
                                (_sb[_i + 1][0] - _sb[_i][2])
                                if _vert else
                                (_sb[_i + 1][1] - _sb[_i][3]))
                            if _g > _maxgap:
                                _maxgap = _g
                        if _maxgap > 2.0 * _med:
                            _halves = []
                            if ch0 >= cw0:
                                _oh = max(60, int(ch0 * 0.58))
                                if 60 <= _oh < ch0:
                                    _halves = [
                                        ("half-top", crop0[0:_oh], 0, 0),
                                        ("half-bot", crop0[ch0 - _oh:],
                                         0, ch0 - _oh)]
                            else:
                                _ow = max(60, int(cw0 * 0.58))
                                if 60 <= _ow < cw0:
                                    _halves = [
                                        ("half-left", crop0[:, 0:_ow],
                                         0, 0),
                                        ("half-right",
                                         crop0[:, cw0 - _ow:],
                                         cw0 - _ow, 0)]
                            if _halves and self.debug:
                                print(f"    [🔍شکاف] شکافِ خط {_maxgap:.0f}px "
                                      f"(میانه {_med:.0f}px) → OCRِ نیمهها")
                            for _hn, _hc, _hox, _hoy in _halves:
                                try:
                                    _t2, _p2, _c2, _e2 = _run(
                                        _hc, base_scale,
                                        origin=(x1 + _hox, y1 + _hoy))
                                except Exception:
                                    continue
                                for _e3 in (_e2 or []):
                                    _bb2 = (_bb_of(_e3[2])
                                            if _e3[2] is not None else None)
                                    if _bb2 is None:
                                        continue
                                    if _line_is_foreign(
                                            _bb2, block_rects, _own):
                                        continue
                                    try:
                                        _rhas = source_has_letters(
                                            " ".join(
                                                [str(_m2[0]) for _m2 in merged]
                                                + [str(_e5[0]) for _e5 in (_e2 or [])]))
                                    except Exception:
                                        _rhas = None
                                    _j2 = _latin_junk_line(_e3[0], _rhas) \
                                        if _latin_lang(self) else False
                                    if _j2:
                                        if isinstance(_j2, str):
                                            _e3 = (_j2,) + tuple(_e3[1:])
                                        else:
                                            continue
                                    _hit2 = None
                                    for _m in merged:
                                        _bm = _bb_of(_m[2])
                                        if _bm is not None and \
                                                _overlap_frac(_bb2, _bm) > 0.35:
                                            _hit2 = _m
                                            break
                                    if _hit2 is None:
                                        _gbx = _bb_of(_e3[2])
                                        if _gbx is not None:
                                            _gix2 = max(0.0, min(_gbx[2], float(x2)) - max(_gbx[0], float(x1)))
                                            _giy2 = max(0.0, min(_gbx[3], float(y2)) - max(_gbx[1], float(y1)))
                                            _gq2 = max(1e-6, (_gbx[2] - _gbx[0]) * (_gbx[3] - _gbx[1]))
                                            if (_gix2 * _giy2) / _gq2 < 0.85:
                                                continue
                                        merged.append(
                                            [_e3[0], float(_e3[1]), _e3[2],
                                             float(_e3[3]) if len(_e3) > 3 else 0.0,
                                             (int(_e3[4]) if len(_e3) > 4 else -1)])
                                        if self.debug:
                                            print(f"    [🔍شکاف] خطِ بازیابی‌شده از "
                                                  f"{_hn}: {str(_e3[0])[:36]!r}")
        except Exception:
            pass

        if merged:
            _allow_en, _allow_ko, _allow_ja, _allow_zh = self._ocr_lang_flags()
            if _allow_ja and len(merged) > 1:
                _hts0 = []
                for m_item in merged:
                    mb = _bb_of(m_item[2])
                    if mb is not None:
                        _hts0.append(mb[3] - mb[1])
                _hmax0 = max(_hts0) if _hts0 else 0.0
                if _hmax0 > 0:
                    _kana_re = re.compile(r"^[\u3040-\u30FFー・]+$")
                    _kept = [
                        m for m in merged
                        if not (
                            _kana_re.match((m[0] or "").replace(" ", "").replace("　", ""))
                            and _bb_of(m[2]) is not None
                            and (_bb_of(m[2])[3] - _bb_of(m[2])[1]) < _hmax0 * 0.62
                        )
                    ]
                    if _kept:
                        merged = _kept
            hts = []
            for m_item in merged:
                mb = _bb_of(m_item[2])
                if mb is not None:
                    hts.append(mb[3] - mb[1])
            row_h = max(8.0, (float(np.median(hts)) if hts else 8.0) * 0.75)
            merged.sort(key=lambda m_item: (
                ((_bb_of(m_item[2])[1] if m_item[2] is not None else 0.0) // row_h),
                (_bb_of(m_item[2])[0] if m_item[2] is not None else 0.0),
            ))
            try:
                _cg = MangaTranslator._column_line_groups(
                    list(range(len(merged))),
                    [_bb_of(m_item[2]) for m_item in merged],
                    rtl=(getattr(self, "reading_order", "rtl") == "rtl"))
            except Exception:
                _cg = None
            if _cg and len(_cg) > 1:
                _parts = []
                for _g3 in _cg:
                    _gs = sorted(_g3, key=lambda _k: (
                        (_bb_of(merged[_k][2])[1]
                         if merged[_k][2] is not None else 0.0),
                        (_bb_of(merged[_k][2])[0]
                         if merged[_k][2] is not None else 0.0)))
                    _tg = " ".join(
                        str(merged[_k][0] or "").strip() for _k in _gs
                    ).strip()
                    if _tg:
                        _parts.append(_tg)
                u_txt = "\n".join(_parts)
            else:
                u_txt = " ".join(m_item[0] for m_item in merged).strip()
            u_txt = u_txt.strip()
            u_conf = float(np.mean([m_item[1] for m_item in merged])) if merged else 0.0
            u_polys = [
                np.rint(np.asarray(m_item[2], dtype=np.float32)).astype(np.int32)
                for m_item in merged if m_item[2] is not None
            ]
            u_angs = [float(m_item[3]) if len(m_item) > 3 else 0.0
                      for m_item in merged if m_item[2] is not None]
            u_texts = [str(m_item[0] or "") for m_item in merged if m_item[2] is not None]
            u_blks = [int(m_item[4]) if len(m_item) > 4 else -1
                      for m_item in merged if m_item[2] is not None]
            scv = _score(u_txt, u_conf)
            if scv >= best[2]:
                best = (u_txt, u_polys, scv, u_angs, u_texts, u_blks)

        if os.environ.get("MANGA_EDGE_EXTEND") in ("1", "on", "true", "yes") \
                and merged and not _tilted0 and not _pre_rot:
            try:
                    _dbg = bool(os.environ.get("MANGA_R90_DBG"))
                    _edge = 3 + int(inset_used or 0)
                    for _side in (0, 1):
                        if _side == 0:
                            _clip = [m for m in merged if m[2] is not None
                                       and _bb_of(m[2])[0] <= x1 + _edge]
                        else:
                            _clip = [m for m in merged if m[2] is not None
                                       and _bb_of(m[2])[2] >= x2 - _edge]
                        if not _clip:
                            continue
                        _ext = min(110, int((x2 - x1) * 0.35))
                        if _ext < 12:
                            continue
                        if _side == 0:
                            _nb = max(0, x1 - _ext)
                            if block_rects:
                                for (_bx1, _by1, _bx2, _by2) in block_rects:
                                    try:
                                        if (_bx1 < x1 and _bx2 > _nb
                                                and _by1 < y2 and _by2 > y1):
                                            _nb = max(_nb,
                                                        min(x1 - 2, _bx2 + 6))
                                    except Exception:
                                        continue
                            if _nb >= x1 - 4:
                                continue
                            _crop = image_bgr[y1:y2, _nb:x2]
                            _org = (_nb, y1)
                        else:
                            _nb = min(w, x2 + _ext)
                            if block_rects:
                                for (_bx1, _by1, _bx2, _by2) in block_rects:
                                    try:
                                        if (_bx2 > x2 and _bx1 < _nb
                                                and _by1 < y2 and _by2 > y1):
                                            _nb = min(_nb,
                                                        max(x2 + 2, _bx1 - 6))
                                    except Exception:
                                        continue
                            if _nb <= x2 + 4:
                                continue
                            _crop = image_bgr[y1:y2, x1:_nb]
                            _org = (x1, y1)
                        if _crop.size == 0 or _crop.shape[0] < 12 \
                                or _crop.shape[1] < 12:
                            continue
                        _ylo = min(_bb_of(m[2])[1] for m in _clip) - 10
                        _yhi = max(_bb_of(m[2])[3] for m in _clip) + 10
                        if _dbg:
                            print(f"    [r90] crop=({x1},{y1},{x2},{y2}) side="
                                  f"{'L' if _side == 0 else 'R'} → تاِ {_nb} | "
                                  f"بریده: {[m[0] for m in _clip]}", flush=True)
                        _txtE, _polE, _confE, _entE = _run(
                            _crop, base_scale, apply_offset=True, origin=_org)
                        for _e6 in (_entE or []):
                            _tE = str(_e6[0] or "").strip()
                            _pE = _e6[2] if len(_e6) > 2 else None
                            if not _tE or _pE is None:
                                continue
                            _bE = _bb_of(_pE)
                            if _bE is None or (_bE[3] - _bE[1]) < 8:
                                continue
                            if _line_is_foreign(_bE, block_rects, _own):
                                continue
                            try:
                                _rhasE = source_has_letters(
                                    " ".join(
                                        [str(_m2[0]) for _m2 in merged]
                                        + [_tE]))
                            except Exception:
                                _rhasE = None
                            _jE = _latin_junk_line(_tE, _rhasE) \
                                if _latin_lang(self) else False
                            if _jE:
                                if isinstance(_jE, str):
                                    _tE = _jE
                                else:
                                    continue
                            _oyE = min(_yhi, _bE[3]) - max(_ylo, _bE[1])
                            if _oyE <= 0.3 * max(1.0, _bE[3] - _bE[1]):
                                continue
                            if _side == 0 and _bE[0] >= x1 - 2:
                                continue
                            if _side == 1 and _bE[2] <= x2 + 2:
                                continue
                            _hitE = None
                            for _m3 in merged:
                                _bM = _bb_of(_m3[2]) if _m3[2] is not None else None
                                if _bM is not None and _overlap_frac(_bE, _bM) > 0.40:
                                    _hitE = _m3
                                    break
                            if _hitE is None:
                                _gix = max(0.0, min(_bE[2], float(x2)) - max(_bE[0], float(x1)))
                                _giy = max(0.0, min(_bE[3], float(y2)) - max(_bE[1], float(y1)))
                                _gq = max(1e-6, (_bE[2] - _bE[0]) * (_bE[3] - _bE[1]))
                                if (_gix * _giy) / _gq < 0.85:
                                    if _dbg:
                                        print(f"    [r90]   x «{_tE}» بیرون از مرز detector", flush=True)
                                    continue
                                merged.append([_tE, float(_e6[1]), _pE,
                                               float(_e6[3]) if len(_e6) > 3 else 0.0,
                                               (int(_e6[4]) if len(_e6) > 4 else -1)])
                                if _dbg:
                                    print(f"    [r90]   + «{_tE}» "
                                          f"x[{_bE[0]:.0f}-{_bE[2]:.0f}] "
                                          f"y[{_bE[1]:.0f}-{_bE[3]:.0f}]", flush=True)
                            elif _hitE in _clip and (
                                    len(_tE) >= len(_hitE[0] or "")):
                                if _dbg:
                                    print(f"    [r90]   ~ «{_hitE[0]}» → «{_tE}»",
                                          flush=True)
                                _hitE[0] = _tE
                                _hitE[1] = float(_e6[1])
                                _hitE[2] = _pE
                                if len(_e6) > 3:
                                    _hitE[3] = float(_e6[3])
                                if len(_hitE) > 4 and len(_e6) > 4:
                                    _hitE[4] = int(_e6[4])
                            elif _dbg and _hitE is not None:
                                print(f"    [r90]   . نگهِ «{_hitE[0]}» "
                                      f"(جدید: «{_tE}»)", flush=True)
            except Exception:
                pass



        if _pre_rot is not None:
            _rotk, _pre_deg = _pre_rot
            if merged:
                for _m_pr in merged:
                    try:
                        _pp_pr = np.asarray(_m_pr[2], np.float32).reshape(-1, 2)
                        _pp_pr[:, 0] -= x1
                        _pp_pr[:, 1] -= y1
                        if _rotk == cv2.ROTATE_90_CLOCKWISE:
                            _bx_pr = _pp_pr[:, 1].copy()
                            _by_pr = (_o_ch0 - 1.0) - _pp_pr[:, 0]
                        elif _rotk == cv2.ROTATE_90_COUNTERCLOCKWISE:
                            _bx_pr = (_o_cw0 - 1.0) - _pp_pr[:, 1]
                            _by_pr = _pp_pr[:, 0].copy()
                        else:
                            _bx_pr = (_o_cw0 - 1.0) - _pp_pr[:, 0]
                            _by_pr = (_o_ch0 - 1.0) - _pp_pr[:, 1]
                        _m_pr[2] = np.rint(np.stack(
                            [_bx_pr + x1, _by_pr + y1], 1)).astype(np.int32)
                        if len(_m_pr) > 3:
                            _m_pr[3] = MangaTranslator._normalize_angle_deg(
                                float(_m_pr[3]) + _pre_deg)
                    except Exception:
                        continue
            _bp_pr = list(best[1] or [])
            if _bp_pr:
                _ba_pr = list(best[4] or [])
                _bn_pr = list(best[3] or [])
                _bk_pr = list(best[5] or [])
                if not (len(_ba_pr) == len(_bn_pr) == len(_bk_pr)
                        == len(_bp_pr)):
                    _ba_pr = [best[0] or ""] * len(_bp_pr)
                    _bn_pr = [0.0] * len(_bp_pr)
                    _bk_pr = [-1] * len(_bp_pr)
                _outp = []
                for _pi, _pp2 in enumerate(_bp_pr):
                    try:
                        _pp_pr = np.asarray(_pp2, np.float32).reshape(-1, 2)
                        _pp_pr[:, 0] -= x1
                        _pp_pr[:, 1] -= y1
                        if _rotk == cv2.ROTATE_90_CLOCKWISE:
                            _bx_pr = _pp_pr[:, 1].copy()
                            _by_pr = (_o_ch0 - 1.0) - _pp_pr[:, 0]
                        elif _rotk == cv2.ROTATE_90_COUNTERCLOCKWISE:
                            _bx_pr = (_o_cw0 - 1.0) - _pp_pr[:, 1]
                            _by_pr = _pp_pr[:, 0].copy()
                        else:
                            _bx_pr = (_o_cw0 - 1.0) - _pp_pr[:, 0]
                            _by_pr = (_o_ch0 - 1.0) - _pp_pr[:, 1]
                        _outp.append(np.rint(np.stack(
                            [_bx_pr + x1, _by_pr + y1], 1)).astype(np.int32))
                        _bn_pr[_pi] = MangaTranslator._normalize_angle_deg(
                            float(_bn_pr[_pi]) + _pre_deg)
                    except Exception:
                        _outp.append(_pp2)
                best = (best[0], _outp, best[2], _bn_pr, _ba_pr, _bk_pr)

        try:
            if merged and not _tilted0:
                _bx1o, _by1o = float(rect[0]), float(rect[1])
                _bx2o, _by2o = float(rect[2]), float(rect[3])
                _keepF1 = []
                for _mF1 in merged:
                    _bF1 = _bb_of(_mF1[2]) if _mF1[2] is not None else None
                    if _bF1 is None:
                        _keepF1.append(_mF1)
                        continue
                    _ixF1 = max(0.0, min(_bF1[2], _bx2o) - max(_bF1[0], _bx1o))
                    _iyF1 = max(0.0, min(_bF1[3], _by2o) - max(_bF1[1], _by1o))
                    _qaF1 = max(1e-6, (_bF1[2] - _bF1[0]) * (_bF1[3] - _bF1[1]))
                    if (_ixF1 * _iyF1) / _qaF1 >= 0.85:
                        _keepF1.append(_mF1)
                    elif self.debug:
                        try:
                            print(f"    [🚧مرز] خطِ بیرون از detector حذف شد: "
                                  f"{str(_mF1[0])[:40]!r}", flush=True)
                        except Exception:
                            pass
                if len(_keepF1) != len(merged):
                    merged = _keepF1
        except Exception:
            pass

        best_txt = best[0] or ""
        latin_n = len(re.sub(r"[^A-Za-z]", "", best_txt))
        best_conf = 0.0
        try:
            if merged:
                best_conf = float(np.mean([float(m[1]) for m in merged]))
        except Exception:
            best_conf = 0.0

        skew = self._skew_from_quads(core, best[1], x1, y1, inset_used)
        if skew == 0.0:
            skew = _sk if _sk != 0.0 else self._estimate_skew_angle(core)
        if (not early_stop) and skew != 0.0 and 4.0 <= abs(skew) <= 90.0 and (latin_n < 3 or abs(skew) >= 5.0):
            try:
                hc, wc = core.shape[:2]
                M = cv2.getRotationMatrix2D((wc / 2.0, hc / 2.0), skew, 1.0)
                nw = int(round(wc * abs(np.cos(np.radians(skew))) +
                               hc * abs(np.sin(np.radians(skew))))) + 4
                nh = int(round(wc * abs(np.sin(np.radians(skew))) +
                               hc * abs(np.cos(np.radians(skew))))) + 4
                M[0, 2] += nw / 2.0 - wc / 2.0
                M[1, 2] += nh / 2.0 - hc / 2.0
                desk = cv2.warpAffine(
                    core, M, (nw, nh),
                    flags=cv2.INTER_CUBIC,
                    borderMode=cv2.BORDER_CONSTANT,
                    borderValue=(255, 255, 255),
                )
                txt, polys, conf, _entries = _run(desk, base_scale,
                                                  apply_offset=False,
                                                  ang_corr=float(skew))
                _desk_is_180 = False
                _sc_desk = _score(txt, conf) if (txt and polys) else -1.0
                _ld_desk = len(re.sub(r"[^A-Za-z]", "", txt or ""))
                if conf < 0.96 or _ld_desk < 10:
                    try:
                        desk180 = cv2.rotate(desk, cv2.ROTATE_180)
                        _ang180 = MangaTranslator._normalize_angle_deg(float(skew) + 180.0)
                        t180, p180, c180, e180 = _run(desk180, base_scale,
                                                      apply_offset=False,
                                                      ang_corr=_ang180)
                        _sc_180 = _score(t180, c180) if (t180 and p180) else -1.0
                        _ld_180 = len(re.sub(r"[^A-Za-z]", "", t180 or ""))
                        if _sc_180 > _sc_desk + 0.8 and c180 >= 0.68 and (_ld_180 > _ld_desk or c180 > conf + 0.08):
                            _desk_is_180 = True
                            txt, polys, conf, _entries = t180, p180, c180, e180
                    except Exception:
                        pass
                if txt and polys:
                    M_inv = cv2.getRotationMatrix2D((wc / 2.0, hc / 2.0), -skew, 1.0)
                    M_inv[0, 2] += wc / 2.0 - nw / 2.0
                    M_inv[1, 2] += hc / 2.0 - nh / 2.0
                    off = np.array([x1, y1], dtype=np.float32)
                    back_polys = []
                    _res_angs = []
                    for p in polys:
                        pp = p.astype(np.float32).reshape(-1, 2)
                        try:
                            _ra_d = MangaTranslator._poly_long_side_angle(pp)
                            if abs(_ra_d) > 25.0:
                                _ra_d = 0.0
                        except Exception:
                            _ra_d = 0.0
                        _res_angs.append(_ra_d)
                        if _desk_is_180:
                            pp = np.stack([(nw - 1.0) - pp[:, 0],
                                           (nh - 1.0) - pp[:, 1]], axis=1)
                        ones = np.hstack([pp, np.ones((pp.shape[0], 1), dtype=np.float32)])
                        backp = (M_inv @ ones.T).T + off[None, :]
                        back_polys.append(np.rint(backp).astype(np.int32))
                    if inset_used:
                        for pp in back_polys:
                            pp[:, 0] += inset_used
                            pp[:, 1] += inset_used
                    scv = _score(txt, conf)
                    latin_d = len(re.sub(r"[^A-Za-z]", "", txt or ""))
                    if scv > best[2] and latin_d >= latin_n:
                        _base_ang = MangaTranslator._normalize_angle_deg(
                            float(skew) + (180.0 if _desk_is_180 else 0.0))
                        _desk_angs = [
                            MangaTranslator._normalize_angle_deg(_base_ang + _ra_d)
                            for _ra_d in _res_angs
                        ]
                        _desk_texts = [str(e[0] or "") for e in _entries
                                       if e[2] is not None]
                        _desk_blks = [(int(e[4]) if len(e) > 4 else -1)
                                      for e in _entries if e[2] is not None]
                        best = (txt, back_polys, scv, _desk_angs, _desk_texts,
                                _desk_blks)
                        best_vi = -1
                        best_conf = float(conf)
                        latin_n = latin_d
            except Exception:
                pass

        try:
            _latin_b = len(re.sub(r"[^A-Za-z]", "", best[0] or ""))
            _tall = False
            if merged:
                _hb = []
                for m_item in merged:
                    mb = _bb_of(m_item[2])
                    if mb is not None:
                        _hb.append((mb[3] - mb[1], mb[2] - mb[0]))
                if _hb:
                    _mh = float(np.median([b[0] for b in _hb]))
                    _mw = float(np.median([b[1] for b in _hb]))
                    _tall = _mh > max(1.3 * _mw, 1.15 * cw0)
            _cjk_b = sum(
                1 for _ch in (best[0] or "")
                if 0x3040 <= ord(_ch) <= 0x30FF
                or 0x3400 <= ord(_ch) <= 0x9FFF
                or 0xAC00 <= ord(_ch) <= 0xD7AF)
            _conf_floor = 0.78 if _latin_b >= 8 else 0.88
            _weak = (not best[0]) or (_latin_b < 4 and _cjk_b < 2) or (best_conf < _conf_floor)
            _orig_h = int(rect[3]) - int(rect[1])
            _orig_w = int(rect[2]) - int(rect[0])
            _tall_conf = 0.82 if _latin_b >= 8 else 0.90
            _need_rot = (not early_stop) and (_weak or _tall or (_orig_h >= 1.2 * max(1, _orig_w) and best_conf < _tall_conf))
            if _need_rot and _cjk_b >= 2 and best_conf >= 0.78:
                _need_rot = False
            _rot_tries = []
            if _need_rot and min(ch0, cw0) >= 20:
                _all_rots = (
                    (cv2.ROTATE_90_CLOCKWISE, -90.0),
                    (cv2.ROTATE_90_COUNTERCLOCKWISE, 90.0),
                    (cv2.ROTATE_180, 180.0),
                )
                _pred = None
                try:
                    _pred = self._orient_probe(crop0)
                except Exception:
                    _pred = None
                if _pred is not None:
                    if _pred[0] == 0:
                        _rot_tries = []
                        if self.debug:
                            print("    [🧭جهت] متن از خودِ عکس عمودی است؛ "
                                  "بدونِ چرخش", flush=True)
                    else:
                        _rot_tries = [_pred] + [
                            t for t in _all_rots if t != _pred]
                        if self.debug:
                            print(f"    [🧭جهت] تشخیص از عکس: "
                                  f"{_pred[1]:+.0f}° اول", flush=True)
                elif _orig_h > 1.15 * max(1, _orig_w):
                    _rot_tries = list(_all_rots)
                else:
                    _rot_tries = [
                        (cv2.ROTATE_180, 180.0),
                        (cv2.ROTATE_90_CLOCKWISE, -90.0),
                        (cv2.ROTATE_90_COUNTERCLOCKWISE, 90.0),
                    ]
            if _rot_tries:
                for _rotk, _ang_c in _rot_tries:
                    try:
                        _rot_img = cv2.rotate(crop0, _rotk)
                        _rt, _rp, _rc, _re = _run(
                            _rot_img, base_scale, apply_offset=False,
                            ang_corr=_ang_c)
                        if not _re:
                            continue
                        _keep2 = []
                        try:
                            _rhas2 = source_has_letters(
                                " ".join(str(_e[0])
                                          for _e in (_re or [])))
                        except Exception:
                            _rhas2 = None
                        for _e4 in (_re or []):
                            if _e4[2] is None:
                                continue
                            _j3 = _latin_junk_line(_e4[0], _rhas2) \
                                if _latin_lang(self) else False
                            if _j3:
                                if isinstance(_j3, str):
                                    _e4 = (_j3,) + tuple(_e4[1:])
                                else:
                                    continue
                            _keep2.append(_e4)
                        if not _keep2:
                            continue
                        _horiz_ok = 0
                        for _e4 in _keep2:
                            _pp = np.asarray(_e4[2], np.float32).reshape(-1, 2)
                            _pw_r = float(_pp[:, 0].max() - _pp[:, 0].min())
                            _ph_r = float(_pp[:, 1].max() - _pp[:, 1].min())
                            if _pw_r >= _ph_r * 0.90:
                                _horiz_ok += 1
                        if _horiz_ok == 0:
                            continue
                        _back = []
                        _bangs = []
                        for _e4 in _keep2:
                            _pp = np.asarray(_e4[2], np.float32).reshape(-1, 2)
                            try:
                                _res_a = MangaTranslator._poly_long_side_angle(_pp)
                                if abs(_res_a) > 25.0:
                                    _res_a = 0.0
                            except Exception:
                                _res_a = 0.0
                            _bangs.append(MangaTranslator._normalize_angle_deg(
                                _ang_c + _res_a))
                            if _rotk == cv2.ROTATE_90_CLOCKWISE:
                                _bx = _pp[:, 1].copy()
                                _by = (ch0 - 1.0) - _pp[:, 0]
                            elif _rotk == cv2.ROTATE_90_COUNTERCLOCKWISE:
                                _bx = (cw0 - 1.0) - _pp[:, 1]
                                _by = _pp[:, 0].copy()
                            else:
                                _bx = (cw0 - 1.0) - _pp[:, 0]
                                _by = (ch0 - 1.0) - _pp[:, 1]
                            _bp2 = np.stack(
                                [_bx + x1, _by + y1], axis=1)
                            if inset_used:
                                _bp2 += float(inset_used)
                            _back.append(np.rint(_bp2).astype(np.int32))
                        _btxt = " ".join(str(e[0]) for e in _keep2).strip()
                        _bconf = float(np.mean([e[1] for e in _keep2]))
                        _scv = _score(_btxt, _bconf)
                        _bl = len(re.sub(r"[^A-Za-z]", "", _btxt))
                        _margin = 1.0 if _rotk == cv2.ROTATE_180 else 0.0
                        if _scv > best[2] + _margin and (_bl >= _latin_b or _bconf > best_conf + 0.10):
                            best = (_btxt, _back, _scv, _bangs,
                                    [str(e[0]) for e in _keep2],
                                    [(int(e[4]) if len(e) > 4 else -1)
                                     for e in _keep2])
                            best_vi = -1
                            best_conf = _bconf
                            _latin_b = _bl
                            if self.debug:
                                print(f"    [🔍چرخش] نجاتِ {_ang_c:+.0f}°: "
                                      f"{_btxt[:60]!r}")
                            if _bconf >= 0.85 and _bl >= 4:
                                break
                    except Exception:
                        continue
        except Exception:
            pass

        try:
            _bx1f, _by1f = float(rect[0]), float(rect[1])
            _bx2f, _by2f = float(rect[2]), float(rect[3])
            _bp = list(best[1] or [])
            if _bp:
                _ba_f = list(best[4] or [])
                _bn_f = list(best[3] or [])
                _bk_f = list(best[5] or [])
                if len(_ba_f) != len(_bp):
                    _ba_f = [best[0] or ""] * len(_bp)
                    _bn_f = [0.0] * len(_bp)
                    _bk_f = [-1] * len(_bp)
                _keepB = []
                for _iF, _pF in enumerate(_bp):
                    try:
                        _ppF = np.asarray(_pF, dtype=np.float32).reshape(-1, 2)
                        _qx1F = float(_ppF[:, 0].min())
                        _qy1F = float(_ppF[:, 1].min())
                        _qx2F = float(_ppF[:, 0].max())
                        _qy2F = float(_ppF[:, 1].max())
                        _qaF = max(1e-6, (_qx2F - _qx1F) * (_qy2F - _qy1F))
                        _ixF = max(0.0, min(_qx2F, _bx2f) - max(_qx1F, _bx1f))
                        _iyF = max(0.0, min(_qy2F, _by2f) - max(_qy1F, _by1f))
                        if (_ixF * _iyF) / _qaF < 0.35:
                            continue
                        _cxF = (_qx1F + _qx2F) * 0.5
                        _cyF = (_qy1F + _qy2F) * 0.5
                        if not (_bx1f - 4.0 <= _cxF <= _bx2f + 4.0
                                and _by1f - 4.0 <= _cyF <= _by2f + 4.0):
                            continue
                        _keepB.append(_iF)
                    except Exception:
                        _keepB.append(_iF)
                if 0 < len(_keepB) < len(_bp):
                    _nbest = (
                        " ".join(str(_ba_f[_j] or "").strip()
                                 for _j in _keepB).strip(),
                        [_bp[_j] for _j in _keepB],
                        best[2],
                        [_bn_f[_j] for _j in _keepB],
                        [_ba_f[_j] for _j in _keepB],
                        [_bk_f[_j] for _j in _keepB],
                    )
                    if self.debug:
                        try:
                            print(f"    [🚧مرز] {len(_bp) - len(_keepB)} خطِ "
                                  f"بیرون از detector از نتیجهٔ نهایی حذف شد",
                                  flush=True)
                        except Exception:
                            pass
                    best = _nbest
        except Exception:
            pass

        try:
            if best_vi == 0 and best[0]:
                self._raw_win_streak = int(
                    getattr(self, "_raw_win_streak", 0) or 0) + 1
            else:
                self._raw_win_streak = 0
        except Exception:
            pass

        return (best[0], best[1], (best[3] if len(best) > 3 else []),
                (best[4] if len(best) > 4 else []),
                (best[5] if len(best) > 5 else []))

    @staticmethod
    def _drop_contained_boxes(boxes: List[dict], contain_thresh: float = 0.72) -> List[dict]:

        if len(boxes) < 2:
            return boxes

        def _area(r):
            return max(0, int(r[2]) - int(r[0])) * max(0, int(r[3]) - int(r[1]))

        def _iou(a, b):
            ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
            iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
            inter = ix * iy
            if inter <= 0:
                return 0.0
            ua = _area(a) + _area(b) - inter
            return inter / float(ua) if ua > 0 else 0.0

        def _contain(big, small):
            ix = max(0, min(big[2], small[2]) - max(big[0], small[0]))
            iy = max(0, min(big[3], small[3]) - max(big[1], small[1]))
            a_s = _area(small)
            return (ix * iy) / a_s if a_s > 0 else 0.0

        n_all = len(boxes)
        is_group = [False] * n_all
        if n_all >= 3:
            for i in range(n_all):
                members = [j for j in range(n_all) if j != i
                           and _contain(boxes[i]["rect"], boxes[j]["rect"]) >= 0.82]
                disjoint: List[int] = []
                for j in members:
                    if all(_iou(boxes[j]["rect"], boxes[k]["rect"]) < 0.10
                           for k in disjoint):
                        disjoint.append(j)
                if len(disjoint) >= 2:
                    is_group[i] = True
        boxes = [b for i, b in enumerate(boxes) if not is_group[i]]

        priority = {"text_bubble": 2, "text_free": 1, "bubble": 0}
        boxes = sorted(
            boxes,
            key=lambda x: (priority.get(x.get("class_name", ""), 0),
                           float(x.get("confidence", 0.0)),
                           _area(x["rect"])),
            reverse=True,
        )
        kept: List[dict] = []
        for b in boxes:
            rb = b["rect"]
            ab = _area(rb)
            if ab < 1:
                continue
            dup = False
            for k in kept:
                rk = k["rect"]

                ix = max(0, min(rb[2], rk[2]) - max(rb[0], rk[0]))
                iy = max(0, min(rb[3], rk[3]) - max(rb[1], rk[1]))
                inter = ix * iy
                smaller = min(ab, _area(rk))
                if smaller > 0 and inter / smaller >= contain_thresh:
                    dup = True
                    break

                if _iou(rb, rk) >= 0.45:
                    dup = True
                    break
            if not dup:
                kept.append(b)
        return kept

    @staticmethod
    def _split_adjacent_balloons(image_bgr: np.ndarray, rect,
                                 min_area_frac: float = 0.16) -> List[list]:

        try:
            x1, y1, x2, y2 = [int(v) for v in rect[:4]]
            h_img, w_img = image_bgr.shape[:2]
            x1, y1 = max(0, x1), max(0, y1)
            x2, y2 = min(w_img, x2), min(h_img, y2)
            full = [x1, y1, x2, y2]
            if x2 - x1 < 48 or y2 - y1 < 48:
                return [full]
            crop = image_bgr[y1:y2, x1:x2]
            gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
            _, bw = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            if float(np.mean(bw)) < 127:
                bw = 255 - bw
            k = min(9, max(3, min(bw.shape) // 80))
            bw = cv2.morphologyEx(bw, cv2.MORPH_CLOSE, np.ones((k, k), np.uint8))
            n, _lab, st, _ = cv2.connectedComponentsWithStats(bw, connectivity=8)
            box_area = float((x2 - x1) * (y2 - y1))
            comps: List[list] = []
            for i in range(1, n):
                area = float(st[i, cv2.CC_STAT_AREA])
                cw_, ch_ = int(st[i, cv2.CC_STAT_WIDTH]), int(st[i, cv2.CC_STAT_HEIGHT])
                if area >= box_area * min_area_frac and cw_ >= 32 and ch_ >= 32:
                    comps.append([int(st[i, cv2.CC_STAT_LEFT]), int(st[i, cv2.CC_STAT_TOP]),
                                  cw_, ch_, area])
            if len(comps) < 2:
                return [full]
            comps.sort(key=lambda c: -c[4])
            comps = comps[:4]
            if sum(c[4] for c in comps) < box_area * 0.50:
                return [full]
            subs: List[list] = []
            for cx, cy, cw_, ch_, _a in comps:
                sx1, sy1 = max(x1, x1 + cx), max(y1, y1 + cy)
                sx2, sy2 = min(x2, x1 + cx + cw_), min(y2, y1 + cy + ch_)
                if sx2 - sx1 >= 28 and sy2 - sy1 >= 28:
                    subs.append([sx1, sy1, sx2, sy2])
            if len(subs) < 2:
                return [full]
            ded = MangaTranslator._drop_contained_boxes(
                [{"rect": r} for r in subs], contain_thresh=0.85)
            subs = [d["rect"] for d in ded]
            return subs if len(subs) >= 2 else [full]
        except Exception:
            try:
                return [[int(v) for v in rect[:4]]]
            except Exception:
                return [rect]

    def _ocr_guard_line_boxes(self, crop: np.ndarray):
        try:
            if self._ocr_3stage_active():
                boxes = self.ocr.det_only(crop, white_pad=8) or []
            else:
                try:
                    _res = self.ocr.ocr(crop, crop_mode=True)
                except TypeError:
                    _res = self.ocr.ocr(crop)
                boxes = []
                for _pg in (_res or []):
                    for _it in (_pg or []):
                        try:
                            boxes.append(np.asarray(
                                _it[0], dtype=np.float32).reshape(-1, 2))
                        except Exception:
                            continue
        except Exception:
            return []
        out = []
        for _p in (boxes or []):
            try:
                _pp = np.asarray(_p, dtype=np.float32).reshape(-1, 2)
                if _pp.shape[0] < 4:
                    continue
                _w = float(_pp[:, 0].max() - _pp[:, 0].min())
                _h = float(_pp[:, 1].max() - _pp[:, 1].min())
                if _w >= 12.0 and _h >= 6.0:
                    out.append((float(_pp[:, 0].min()),
                                float(_pp[:, 1].min()),
                                float(_pp[:, 0].max()),
                                float(_pp[:, 1].max()), _h))
            except Exception:
                continue
        return out

    def _split_cuts_text(self, image: np.ndarray, full_rect, parts) -> bool:
        try:
            _ocr = getattr(self, "ocr", None)
            if _ocr is None:
                return False
            x1, y1, x2, y2 = [int(v) for v in full_rect[:4]]
            _pad = 0 if self._ocr_3stage_active() else 6
            _cx1 = max(0, x1 - _pad)
            _cy1 = max(0, y1 - _pad)
            _cx2 = min(int(image.shape[1]), x2 + _pad)
            _cy2 = min(int(image.shape[0]), y2 + _pad)
            if _cx2 - _cx1 < 24 or _cy2 - _cy1 < 24:
                return False
            crop = image[_cy1:_cy2, _cx1:_cx2]
            if crop is None or crop.size == 0:
                return False
            lines = self._ocr_guard_line_boxes(crop)
            if not lines:
                return False
            _bx0, _by0 = float(x1 - _cx1), float(y1 - _cy1)
            _bx1, _by1 = float(x2 - _cx1), float(y2 - _cy1)
            _good = []
            for _L in lines:
                _lx0, _ly0, _lx1, _ly1, _lh = _L
                _mxc = (_lx0 + _lx1) * 0.5
                _myc = (_ly0 + _ly1) * 0.5
                if _bx0 - 2 <= _mxc <= _bx1 + 2 and _by0 - 2 <= _myc <= _by1 + 2:
                    _good.append(_L)
            if not _good:
                return False
            _parts = sorted(
                [[int(v) for v in p[:4]] for p in parts],
                key=lambda p: (p[0], p[1]))
            for _a, _b in zip(_parts, _parts[1:]):
                _ovx = min(_a[2], _b[2]) - max(_a[0], _b[0])
                _ovy = min(_a[3], _b[3]) - max(_a[1], _b[1])
                _wa = max(1, _a[2] - _a[0])
                _ha = max(1, _a[3] - _a[1])
                _side = (_ovy >= 0.5 * min(_ha, max(1, _b[3] - _b[1])))
                _stack = (_ovx >= 0.5 * min(_wa, max(1, _b[2] - _b[0])))
                if not _side and not _stack:
                    continue
                if _side:
                    _lo = max(_a[0], _b[0])
                    _hi = min(_a[2], _b[2])
                    if _hi <= _lo:
                        _lo, _hi = min(_a[2], _b[2]), max(_a[0], _b[0])
                    for _lx0, _ly0, _lx1, _ly1, _lh in _good:
                        _tol = min(24.0, max(4.0, 0.12 * max(1.0, _lh)))
                        if (_lo - _lx0) >= _tol and (_lx1 - _hi) >= _tol:
                            return True
                if _stack:
                    _lo = max(_a[1], _b[1])
                    _hi = min(_a[3], _b[3])
                    if _hi <= _lo:
                        _lo, _hi = min(_a[3], _b[3]), max(_a[1], _b[1])
                    for _lx0, _ly0, _lx1, _ly1, _lh in _good:
                        _tol = min(24.0, max(4.0, 0.12 * max(1.0, _lh)))
                        if (_lo - _ly0) >= _tol and (_ly1 - _hi) >= _tol:
                            return True
            return False
        except Exception:
            return False

    @staticmethod
    def _merge_overlapping_regions(regions: List[TextRegion],
                                   iou_thresh: float = 0.35,
                                   contain_thresh: float = 0.65) -> List[TextRegion]:

        if len(regions) < 2:
            return regions

        def _line_min_dims(r):
            out = []
            for p in (getattr(r, "ocr_polys", None) or []):
                try:
                    pp = np.asarray(p, dtype=np.float32).reshape(-1, 2)
                    w = float(pp[:, 0].max() - pp[:, 0].min())
                    h = float(pp[:, 1].max() - pp[:, 1].min())
                    d = min(w, h)
                    if d > 2.0:
                        out.append(d)
                except Exception:
                    continue
            return out

        def _incoherent_lines(a, b):
            ha = _line_min_dims(a)
            hb = _line_min_dims(b)
            if len(ha) < 2 or len(hb) < 2:
                return False
            ma, mb = float(np.median(ha)), float(np.median(hb))
            if ma <= 0 or mb <= 0:
                return False
            return (max(ma, mb) / min(ma, mb)) >= 1.35

        def rect_xyxy(r: TextRegion):
            x, y, w, h = r.rect
            return [x, y, x + w, y + h]

        def area(xyxy):
            return max(0, xyxy[2] - xyxy[0]) * max(0, xyxy[3] - xyxy[1])

        def iou(a, b):
            ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
            iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
            inter = ix * iy
            if inter <= 0:
                return 0.0
            ua = area(a) + area(b) - inter
            return inter / float(ua) if ua > 0 else 0.0

        def contain_ratio(inner, outer):
            ix = max(0, min(inner[2], outer[2]) - max(inner[0], outer[0]))
            iy = max(0, min(inner[3], outer[3]) - max(inner[1], outer[1]))
            inter = ix * iy
            ai = area(inner)
            return inter / float(ai) if ai > 0 else 0.0

        def _det_box(r):
            try:
                bs = getattr(r, "boxes", None) or []
                if not bs:
                    return None
                p = np.asarray(bs[0], dtype=np.float32).reshape(-1, 2)
                if p.size < 8:
                    return None
                return [float(p[:, 0].min()), float(p[:, 1].min()),
                        float(p[:, 0].max()), float(p[:, 1].max())]
            except Exception:
                return None

        ordered = sorted(
            regions,
            key=lambda r: (len((r.source_text or "").strip()), r.rect[2] * r.rect[3]),
            reverse=True,
        )
        used = [False] * len(ordered)
        merged: List[TextRegion] = []
        n_merged = 0
        for i, a in enumerate(ordered):
            if used[i]:
                continue
            cur = a
            used[i] = True
            ca = rect_xyxy(cur)
            _cur_det = [d for d in [_det_box(cur)] if d]
            changed = True
            while changed:
                changed = False
                for j, b in enumerate(ordered):
                    if used[j]:
                        continue
                    cb = rect_xyxy(b)
                    _db = _det_box(b)
                    if _cur_det and _db:
                        if not any(
                                iou(cd, _db) >= iou_thresh
                                or contain_ratio(_db, cd) >= contain_thresh
                                or contain_ratio(cd, _db) >= contain_thresh
                                for cd in _cur_det):
                            continue
                    ov = iou(ca, cb)
                    cont_ab = contain_ratio(cb, ca)
                    cont_ba = contain_ratio(ca, cb)
                    if ov < iou_thresh and cont_ab < contain_thresh and cont_ba < contain_thresh:
                        continue

                    nx0 = min(ca[0], cb[0]); ny0 = min(ca[1], cb[1])
                    nx1 = max(ca[2], cb[2]); ny1 = max(ca[3], cb[3])
                    ta = (cur.source_text or "").strip()
                    tb = (b.source_text or "").strip()
                    if not ta:
                        joined = tb
                    elif not tb:
                        joined = ta
                    elif tb.lower() in ta.lower():
                        joined = ta
                    elif ta.lower() in tb.lower():
                        joined = tb
                    elif _incoherent_lines(cur, b):
                        continue
                    else:

                        if ca[1] <= cb[1]:
                            joined = (ta + " " + tb).strip()
                        else:
                            joined = (tb + " " + ta).strip()
                        joined = re.sub(r"\s{2,}", " ", joined)
                    _aa = float(cur.angle or 0.0)
                    _ba = float(b.angle or 0.0)
                    if abs(_aa) < 3.0:
                        _ang = _ba
                    elif abs(_ba) < 3.0:
                        _ang = _aa
                    elif (_aa > 0.0) == (_ba > 0.0):
                        _ang = (_aa + _ba) / 2.0
                    else:
                        _ang = _aa if abs(_aa) >= abs(_ba) else _ba
                    cur = TextRegion(
                        id=cur.id,
                        boxes=list(cur.boxes or []) + list(b.boxes or []),
                        source_text=joined,
                        rect=(nx0, ny0, nx1 - nx0, ny1 - ny0),
                        angle=_ang,
                        kind=cur.kind if cur.kind == "dialogue" else b.kind,
                        ocr_polys=list(getattr(cur, "ocr_polys", None) or [])
                        + list(getattr(b, "ocr_polys", None) or []),
                    )
                    ca = [nx0, ny0, nx1, ny1]
                    if _db is not None:
                        _cur_det.append(_db)
                    used[j] = True
                    n_merged += 1
                    changed = True
            merged.append(cur)
        return merged

    @staticmethod
    def _poly_long_side_angle(pts, allow_steep: bool = False) -> float:
        try:
            pts = np.asarray(pts, dtype=np.float32).reshape(-1, 2)
        except Exception:
            return 0.0
        if pts.shape[0] < 2:
            return 0.0
        try:
            box = cv2.boxPoints(cv2.minAreaRect(pts.astype(np.float32)))
        except Exception:
            return 0.0
        best_a, best_len = 0.0, 0.0
        short_len = float("inf")
        for k in range(4):
            p0, p1 = box[k], box[(k + 1) % 4]
            dx, dy = float(p1[0] - p0[0]), float(p1[1] - p0[1])
            ln = float(np.hypot(dx, dy))
            if ln > 0.0 and ln < short_len:
                short_len = ln
            if ln > best_len:
                best_len = ln
                if dx < 0.0 or (dx == 0.0 and dy < 0.0):
                    dx, dy = -dx, -dy
                best_a = float(np.degrees(np.arctan2(dy, dx)))
        if best_a > 90.0:
            best_a -= 180.0
        elif best_a < -90.0:
            best_a += 180.0
        if abs(best_a) > 45.0:
            if allow_steep or (short_len < float("inf") and best_len >= 1.75 * max(1.0, short_len)):
                return best_a
            return 0.0
        return best_a

    @staticmethod
    def _ocr_poly_mask(shape_hw, polys, off_x: float = 0.0,
                       off_y: float = 0.0) -> Optional[np.ndarray]:
        try:
            m = np.zeros((int(shape_hw[0]), int(shape_hw[1])), np.uint8)
            drew = 0
            for p in polys or []:
                try:
                    pp = np.asarray(p, dtype=np.float32).reshape(-1, 2)
                    pp = pp - np.array([off_x, off_y], np.float32)
                    cv2.fillPoly(m, [np.round(pp).astype(np.int32)], 255)
                    drew += 1
                except Exception:
                    continue
            if not drew:
                return None
            m = cv2.dilate(m, np.ones((3, 3), np.uint8), iterations=3)
            if int((m > 0).sum()) < 60:
                return None
            return m
        except Exception:
            return None

    @staticmethod
    def _ink_slant_angle(crop_bgr, poly_mask=None) -> float:
        return MangaTranslator._ink_slant_measure(crop_bgr, poly_mask)[0]

    @staticmethod
    def _ink_slant_support(crop_bgr, angle_deg: float,
                           poly_mask=None) -> Optional[float]:
        try:
            if crop_bgr is None or getattr(crop_bgr, "size", 0) == 0:
                return None
            h_c, w_c = crop_bgr.shape[:2]
            if w_c < 40 or h_c < 14:
                return None
            g = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2GRAY)
            med = float(np.median(g))
            _dark = (g < max(60.0, med - 45.0))
            _bright = (g > min(195.0, max(med + 45.0, 150.0)))
            if poly_mask is not None:
                _keep = (poly_mask > 0)
                _dark = _dark & _keep
                _bright = _bright & _keep
            _fd = float(_dark.mean())
            _fb = float(_bright.mean())
            _cands = []
            if 0.010 <= _fd <= 0.45:
                _cands.append(_dark)
            if 0.010 <= _fb <= 0.45:
                _cands.append(_bright)
            if not _cands:
                if 0.45 < _fd <= 0.60:
                    _cands.append(_dark)
                elif 0.010 <= _fb <= 0.60:
                    _cands.append(_bright)
                else:
                    return None
            _cands.sort(key=lambda _b: float(_b.mean()))

            def _sup(ink: np.ndarray) -> Optional[float]:
                try:
                    ys_, xs_ = np.nonzero(ink)
                    if len(ys_) < 60:
                        return None
                    ys_f = ys_.astype(np.float64)
                    xs_f = xs_.astype(np.float64)

                    def _score(theta_deg: float) -> float:
                        r = np.radians(theta_deg)
                        rows = ys_f * float(np.cos(r)) - xs_f * float(np.sin(r))
                        idx = (rows - rows.min()).astype(np.int32)
                        hist = np.bincount(idx)
                        hf = hist.astype(np.float64)
                        return float(np.dot(hf, hf))

                    s0 = max(1.0, _score(0.0))
                    sa = _score(float(angle_deg))
                    return sa / s0
                except Exception:
                    return None

            for _ink_b in _cands:
                _r = _sup(_ink_b)
                if _r is not None:
                    return _r
            return None
        except Exception:
            return None

    def _ink_slant_measure(crop_bgr, poly_mask=None) -> Tuple[float, bool]:
        try:
            if crop_bgr is None or getattr(crop_bgr, "size", 0) == 0:
                return 0.0, False
            h_c, w_c = crop_bgr.shape[:2]
            if w_c < 40 or h_c < 14:
                return 0.0, False
            g = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2GRAY)
            med = float(np.median(g))
            _dark = (g < max(60.0, med - 45.0))
            _bright = (g > min(195.0, max(med + 45.0, 150.0)))
            if poly_mask is not None:
                _keep = (poly_mask > 0)
                _dark = _dark & _keep
                _bright = _bright & _keep
            _fd = float(_dark.mean())
            _fb = float(_bright.mean())
            _cands = []
            if 0.010 <= _fd <= 0.45:
                _cands.append(_dark.astype(np.uint8))
            if 0.010 <= _fb <= 0.45:
                _cands.append(_bright.astype(np.uint8))
            if not _cands:
                if 0.45 < _fd <= 0.60:
                    _cands.append(_dark.astype(np.uint8))
                elif 0.010 <= _fb <= 0.60:
                    _cands.append(_bright.astype(np.uint8))
                else:
                    return 0.0, False
            _cands.sort(key=lambda _b: float(_b.mean()))
            for _ink_b in _cands:
                _res = MangaTranslator._ink_slant_core(_ink_b, h_c, w_c)
                if _res is not None:
                    return _res
            return 0.0, False
        except Exception:
            return 0.0, False

    @staticmethod
    def _ink_slant_core(ink, h_c: int, w_c: int) -> Optional[Tuple[float, bool]]:
        try:
            if float(ink.mean()) < 0.010 or float(ink.mean()) > 0.60:
                return None
            n, lab, st, _cents = cv2.connectedComponentsWithStats(ink, connectivity=8)
            crop_area = float(max(1.0, h_c * w_c))
            # Filter component stats once, then map labels to pixels in one pass.
            x, y, w, h, area = st.T
            edge_x = (x <= 0).astype(np.int32) + (x + w >= w_c)
            edge_y = (y <= 0).astype(np.int32) + (y + h >= h_c)
            touches = edge_x + edge_y
            aspect = np.maximum(w, h) / np.maximum(1, np.minimum(w, h))
            span = np.where(edge_x > 0, h / float(h_c), w / float(w_c))
            keep = ((area >= 12) & (area <= 0.08 * crop_area)
                    & (area >= 0.25 * w * h)
                    & ((touches == 0) | ((touches == 1)
                       & (span <= 0.45) & (aspect <= 1.9))))
            keep[0] = False
            clean = keep[lab]
            if float(clean.mean()) < 0.008:
                return None
            ys_, xs_ = np.nonzero(clean)
            if len(ys_) < 60:
                return None
            ys_f = ys_.astype(np.float64)
            xs_f = xs_.astype(np.float64)

            def _score(theta_deg: float) -> float:
                r = np.radians(theta_deg)
                rows = ys_f * float(np.cos(r)) - xs_f * float(np.sin(r))
                idx = (rows - rows.min()).astype(np.int32)
                hist = np.bincount(idx)
                hf = hist.astype(np.float64)
                return float(np.dot(hf, hf))

            best_t, best_s = 0.0, -1.0
            for td in range(-85, 91, 5):
                s_ = _score(float(td))
                if s_ > best_s:
                    best_s, best_t = s_, float(td)
            for td in np.arange(best_t - 4.0, best_t + 4.1, 1.0):
                s_ = _score(float(td))
                if s_ > best_s:
                    best_s, best_t = s_, float(td)
            a = float(best_t)
            if a > 90.0:
                a -= 180.0
            elif a < -90.0:
                a += 180.0
            _min_ratio = 1.22 if abs(a) > 45.0 else 1.12
            try:
                if best_s < _min_ratio * max(1.0, _score(0.0)):
                    return (0.0, True)
            except Exception:
                pass
            if abs(a) < 5.0:
                return (0.0, True)
            return (a, True)
        except Exception:
            return None

    @staticmethod
    def _polys_vertical(polys) -> bool:
        tall = wide = 0
        for p in list(polys or []):
            try:
                pp = np.asarray(p, dtype=np.float32).reshape(-1, 2)
            except Exception:
                continue
            if pp.shape[0] < 3:
                continue
            pw_ = float(pp[:, 0].max() - pp[:, 0].min())
            ph_ = float(pp[:, 1].max() - pp[:, 1].min())
            if ph_ >= 1.3 * pw_ and ph_ >= 18.0:
                tall += 1
            elif pw_ >= 1.3 * ph_ and pw_ >= 18.0:
                wide += 1
        return tall > wide

    @staticmethod
    def _ink_bitmap_polar(crop_bgr, poly_mask=None):
        try:
            if crop_bgr is None or getattr(crop_bgr, "size", 0) == 0:
                return None
            h_c, w_c = crop_bgr.shape[:2]
            g = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2GRAY)
            med = float(np.median(g))
            _dark = (g < max(60.0, med - 45.0))
            _bright = (g > min(195.0, max(med + 45.0, 150.0)))
            if poly_mask is not None:
                _keep = (poly_mask > 0)
                _dark = _dark & _keep
                _bright = _bright & _keep
            _cands = []
            _fd = float(_dark.mean())
            _fb = float(_bright.mean())
            if 0.010 <= _fd <= 0.45:
                _cands.append(_dark)
            if 0.010 <= _fb <= 0.45:
                _cands.append(_bright)
            if not _cands:
                if 0.45 < _fd <= 0.60:
                    _cands.append(_dark)
                elif 0.010 <= _fb <= 0.60:
                    _cands.append(_bright)
                else:
                    return None
            _cands.sort(key=lambda _b: float(_b.mean()))
            for _ink in _cands:
                n_, lab_, st_, _c = cv2.connectedComponentsWithStats(
                    _ink.astype(np.uint8), connectivity=8)
                clean = np.zeros(_ink.shape, np.uint8)
                for i in range(1, n_):
                    a_ = int(st_[i, cv2.CC_STAT_AREA])
                    if a_ < 12:
                        continue
                    x_c = int(st_[i, cv2.CC_STAT_LEFT])
                    y_c = int(st_[i, cv2.CC_STAT_TOP])
                    bw_ = int(st_[i, cv2.CC_STAT_WIDTH])
                    bh_ = int(st_[i, cv2.CC_STAT_HEIGHT])
                    touches = ((x_c <= 0) + (y_c <= 0)
                               + (x_c + bw_ >= w_c) + (y_c + bh_ >= h_c))
                    if touches >= 2:
                        continue
                    clean[lab_ == i] = 1
                if int(clean.sum()) >= 80:
                    return clean
            return None
        except Exception:
            return None

    @staticmethod
    def _curve_path_from_ink(original_image, region):
        try:
            polys_raw = list(getattr(region, "ocr_polys", None) or [])
            if not polys_raw or original_image is None:
                return None
            polys = []
            for p in polys_raw:
                try:
                    pp = np.asarray(p, dtype=np.float32).reshape(-1, 2)
                except Exception:
                    continue
                if pp.shape[0] >= 3:
                    polys.append(pp)
            if not polys:
                return None
            try:
                _lines = MangaTranslator._group_polys_to_lines(polys_raw)
            except Exception:
                _lines = []
            if _lines and len(_lines) != 1:
                return None
            try:
                if MangaTranslator._polys_vertical(polys_raw):
                    return None
            except Exception:
                pass
            _pts_all = np.concatenate(polys, axis=0)
            _cx0 = float(_pts_all[:, 0].min()) - 4.0
            _cy0 = float(_pts_all[:, 1].min()) - 4.0
            _cx1 = float(_pts_all[:, 0].max()) + 4.0
            _cy1 = float(_pts_all[:, 1].max()) + 4.0
            _ix0 = max(0, int(_cx0))
            _iy0 = max(0, int(_cy0))
            _ix1 = min(int(original_image.shape[1]), int(np.ceil(_cx1)))
            _iy1 = min(int(original_image.shape[0]), int(np.ceil(_cy1)))
            if _ix1 - _ix0 < 64 or _iy1 - _iy0 < 12:
                return None
            _mask = MangaTranslator._ocr_poly_mask(
                (_iy1 - _iy0, _ix1 - _ix0), polys_raw, _ix0, _iy0)
            ink = MangaTranslator._ink_bitmap_polar(
                original_image[_iy0:_iy1, _ix0:_ix1], _mask)
            if ink is None:
                return None
            ys_, xs_ = np.nonzero(ink)
            if len(ys_) < 80:
                return None
            pts = np.stack([xs_, ys_], 1).astype(np.float64)
            cen = pts.mean(axis=0)
            c = pts - cen
            cov = np.cov(c.T)
            ev_, evec = np.linalg.eigh(cov)
            main = evec[:, int(np.argmax(ev_))]
            ang = float(np.degrees(np.arctan2(main[1], main[0])))
            if ang > 90.0:
                ang -= 180.0
            if ang < -90.0:
                ang += 180.0
            if abs(ang) > 60.0:
                return None
            ca, sa = float(np.cos(np.radians(-ang))), float(np.sin(np.radians(-ang)))
            rx = c[:, 0] * ca - c[:, 1] * sa
            ry = c[:, 0] * sa + c[:, 1] * ca
            x0, x1 = float(rx.min()), float(rx.max())
            span = x1 - x0
            if span < 64.0:
                return None
            nb = int(np.clip(round(span / 3.0), 10, 64))
            cols = []
            chs = []
            for i in range(nb):
                lo = x0 + span * i / nb
                hi = x0 + span * (i + 1) / nb
                sel = (rx >= lo) & (rx < hi)
                if sel.sum() >= 4:
                    _yy = ry[sel]
                    cols.append(((lo + hi) / 2.0, float(_yy.mean())))
                    chs.append(float(_yy.max() - _yy.min()))
            if len(cols) < 8 or not chs:
                return None
            cxs = np.array([p[0] for p in cols])
            cys = np.array([p[1] for p in cols])
            try:
                _rs = ink.sum(axis=1)
                _bands = []
                _inr = False
                _bs = 0
                for _yy in range(ink.shape[0]):
                    if _rs[_yy] > 0:
                        if not _inr:
                            _inr = True
                            _bs = _yy
                    else:
                        if _inr:
                            _inr = False
                            _bands.append((_bs, _yy))
                if _inr:
                    _bands.append((_bs, ink.shape[0]))
                if len(_bands) >= 2:
                    _bh = [b - a for (a, b) in _bands]
                    _bg = [_bands[k + 1][0] - _bands[k][1]
                           for k in range(len(_bands) - 1)]
                    if _bh and _bg and max(_bg) >= 0.20 * max(_bh):
                        return None
            except Exception:
                pass
            _cha = np.asarray(chs, dtype=np.float64)
            _med_ch = float(np.median(_cha))
            if _med_ch <= 0.0:
                return None
            if _med_ch > 0.70 * float(_iy1 - _iy0):
                return None
            _full = _cha >= 0.60 * _med_ch
            if int(_full.sum()) < 8:
                return None
            _fch = _cha[_full]
            if float(_fch.std()) > 0.28 * float(np.median(_fch)):
                return None
            cxs = cxs[_full]
            cys = cys[_full]
            _n_ch = len(chs)
            _edge = max(2, int(round(_n_ch * 0.20)))
            _pool = chs[:_edge] + chs[-_edge:] \
                + [float(np.percentile(chs, 25))]
            ch_med = float(np.median(chs))
            row_h = float(np.clip(np.median(_pool), 7.0, ch_med))
            lh = ch_med
            if lh < 8.0:
                return None
            if len(cys) >= 5:
                _sm = cys.copy()
                for i in range(len(cys)):
                    lo_i = max(0, i - 1)
                    hi_i = min(len(cys), i + 2)
                    _sm[i] = float(np.median(cys[lo_i:hi_i]))
                cys = _sm
            A = np.stack([cxs ** 2, cxs, np.ones_like(cxs)], 1)
            coef, *_ = np.linalg.lstsq(A, cys, rcond=None)
            qa, qb, qc = [float(k) for k in coef]
            chord = cys[0] + (cys[-1] - cys[0]) * (cxs - cxs[0]) / max(1e-9, cxs[-1] - cxs[0])
            fit = qa * cxs ** 2 + qb * cxs + qc
            sag = float(np.max(np.abs(fit - chord)))
            d_ang = float(np.degrees(np.arctan(2.0 * qa * cxs[-1] + qb))
                          - np.degrees(np.arctan(2.0 * qa * cxs[0] + qb)))
            if sag < max(3.5, 0.12 * row_h):
                return None
            if abs(d_ang) < 12.0 or abs(d_ang) > 75.0:
                return None
            fit_at_ink = qa * rx ** 2 + qb * rx + qc
            resid = ry - fit_at_ink
            resid_std = float(np.std(resid))
            frac_near = float(np.mean(np.abs(resid) <= 0.70 * lh))
            if resid_std > 0.55 * lh or frac_near < 0.82:
                return None
            try:
                for q in polys:
                    _ql = np.asarray(q, dtype=np.float64) \
                        - np.array([_ix0, _iy0], np.float64)
                    _qr = (_ql[:, 0] - cen[0]) * ca \
                        - (_ql[:, 1] - cen[1]) * sa
                    _p_span = float(_qr.max() - _qr.min())
                    if _p_span < 0.55 * span:
                        continue
                    _t_l = float(np.degrees(np.arctan(
                        2.0 * qa * float(_qr.min()) + qb)))
                    _t_r = float(np.degrees(np.arctan(
                        2.0 * qa * float(_qr.max()) + qb)))
                    if abs(_t_r - _t_l) > 60.0:
                        return None
            except Exception:
                pass
            for q in polys:
                try:
                    _pa = float(MangaTranslator._poly_long_side_angle(q))
                    _ql = np.asarray(q, dtype=np.float64) \
                        - np.array([_ix0, _iy0], np.float64)
                    _qr = (_ql[:, 0] - cen[0]) * ca \
                        - (_ql[:, 1] - cen[1]) * sa
                    _p_span = float(_qr.max() - _qr.min())
                    if _p_span >= 0.55 * span:
                        if abs(_pa - ang) > 16.0:
                            return None
                        continue
                    _p_cx = float((_ql[:, 0].min() + _ql[:, 0].max()) / 2.0)
                    _p_cy = float((_ql[:, 1].min() + _ql[:, 1].max()) / 2.0)
                    _prx = (_p_cx - cen[0]) * ca - (_p_cy - cen[1]) * sa
                    _tan = float(np.degrees(np.arctan(2.0 * qa * _prx + qb)))
                    if abs(_tan) > 60.0:
                        return None
                    if abs(_pa - ang - _tan) > 16.0:
                        return None
                except Exception:
                    continue
            n_s = 24
            ts = np.linspace(cxs[0], cxs[-1], n_s)
            fy = qa * ts ** 2 + qb * ts + qc
            ca2, sa2 = float(np.cos(np.radians(ang))), float(np.sin(np.radians(ang)))
            px = ts * ca2 - fy * sa2 + cen[0] + float(_ix0)
            py = ts * sa2 + fy * ca2 + cen[1] + float(_iy0)
            path = np.stack([px, py], 1)
            if float(np.hypot(*(path[-1] - path[0]))) < 0.5 * span:
                return None
            return {
                "path": [[round(float(p[0]), 2), round(float(p[1]), 2)]
                         for p in path],
                "lh": round(row_h, 2),
                "lh_band": round(lh, 2),
                "sag": round(sag, 2),
                "d_ang": round(d_ang, 2),
                "angle": round(ang, 2),
                "arc_len": round(float(np.sum(
                    np.hypot(np.diff(path[:, 0]), np.diff(path[:, 1])))), 2),
            }
        except Exception:
            return None

    @staticmethod
    def _polys_dense(polys) -> bool:
        tall = wide = 0
        _pl: List[np.ndarray] = []
        for p in list(polys or []):
            try:
                pp = np.asarray(p, dtype=np.float32).reshape(-1, 2)
            except Exception:
                continue
            if pp.shape[0] < 3:
                continue
            _pl.append(pp)
            pw_ = float(pp[:, 0].max() - pp[:, 0].min())
            ph_ = float(pp[:, 1].max() - pp[:, 1].min())
            if ph_ >= 1.3 * pw_ and ph_ >= 18.0:
                tall += 1
            elif pw_ >= 1.3 * ph_ and pw_ >= 18.0:
                wide += 1
        if tall > 0 or wide < 2 or len(_pl) < 2:
            return False
        try:
            _all = np.concatenate(_pl, axis=0)
            _ua = max(1.0, float(_all[:, 0].max() - _all[:, 0].min())
                      * float(_all[:, 1].max() - _all[:, 1].min()))
            _sa = 0.0
            for _q in _pl:
                _sa += 0.5 * abs(float(np.dot(
                    _q[:, 0], np.roll(_q[:, 1], -1))
                    - np.dot(_q[:, 1], np.roll(_q[:, 0], -1))))
            return (_sa / _ua) >= 0.34
        except Exception:
            return False

    @staticmethod
    def _text_block_box(polys, rect, vert: bool):
        try:
            _pl = []
            for p in list(polys or []):
                try:
                    pp = np.asarray(p, dtype=np.float32).reshape(-1, 2)
                except Exception:
                    continue
                if pp.shape[0] >= 3:
                    _pl.append(pp)
            if not _pl:
                return None
            _all = np.concatenate(_pl, axis=0)
            ux0 = float(_all[:, 0].min())
            ux1 = float(_all[:, 0].max())
            uy0 = float(_all[:, 1].min())
            uy1 = float(_all[:, 1].max())
            _ws = [float(p[:, 0].max() - p[:, 0].min()) for p in _pl]
            _hs = [float(p[:, 1].max() - p[:, 1].min()) for p in _pl]
            if vert:
                _mw = float(np.median(_ws)) if _ws else 30.0
                pad_x = max(8.0, 0.75 * _mw)
                pad_y = max(4.0, 0.35 * _mw)
            else:
                _mh = float(np.median(_hs)) if _hs else 20.0
                pad_y = max(6.0, 0.55 * _mh)
                pad_x = max(4.0, 0.35 * _mh)
            ux0 -= pad_x
            ux1 += pad_x
            uy0 -= pad_y
            uy1 += pad_y
            if rect:
                rx, ry, rw, rh = [float(v) for v in rect]
                if not vert:
                    _capw = 0.18 * max(4.0, rw)
                    _caph = 0.30 * max(4.0, rh)
                    _near_t = 0.0 <= uy0 - ry <= _caph
                    _near_b = 0.0 <= (ry + rh) - uy1 <= _caph
                    _near_l = 0.0 <= ux0 - rx <= _capw
                    _near_r = 0.0 <= (rx + rw) - ux1 <= _capw
                    if _near_t and _near_b:
                        uy0, uy1 = ry, ry + rh
                    if _near_l and _near_r:
                        ux0, ux1 = rx, rx + rw
                else:
                    _safe_x0 = rx + 0.07 * max(4.0, rw)
                    _safe_x1 = rx + rw - 0.07 * max(4.0, rw)
                    if _safe_x1 - _safe_x0 >= 24.0:
                        ux0 = min(ux0, _safe_x0)
                        ux1 = max(ux1, _safe_x1)
                ux0 = max(ux0, rx)
                uy0 = max(uy0, ry)
                ux1 = min(ux1, rx + max(4.0, rw))
                uy1 = min(uy1, ry + max(4.0, rh))
            bx0, by0 = int(np.floor(ux0)), int(np.floor(uy0))
            bx1, by1 = int(np.ceil(ux1)), int(np.ceil(uy1))
            if bx1 - bx0 >= 8 and by1 - by0 >= 8:
                return (bx0, by0, bx1 - bx0, by1 - by0)
        except Exception:
            return None
        return None

    @staticmethod
    def _estimate_angle_from_polys(polys) -> float:
        angs: List[float] = []
        for p in list(polys or []):
            angs.append(MangaTranslator._poly_long_side_angle(p))
        if not angs:
            return 0.0
        return float(np.median(angs))

    @staticmethod
    def _group_line_indices_paragraph(boxes, h_med: float):
        n = len(boxes)
        parent = list(range(n))

        def _find(a):
            while parent[a] != a:
                parent[a] = parent[parent[a]]
                a = parent[a]
            return a

        for _i in range(n):
            for _j in range(_i + 1, n):
                a, b = boxes[_i], boxes[_j]
                aw = max(1.0, a[2] - a[0])
                bw = max(1.0, b[2] - b[0])
                ix = min(a[2], b[2]) - max(a[0], b[0])
                if ix <= 0.25 * min(aw, bw):
                    continue
                iy_gap = max(a[1], b[1]) - min(a[3], b[3])
                if iy_gap <= 0.9 * h_med:
                    ra, rb = _find(_i), _find(_j)
                    if ra != rb:
                        parent[rb] = ra
        groups = {}
        for _i in range(n):
            groups.setdefault(_find(_i), []).append(_i)
        return list(groups.values())

    @staticmethod
    def _split_region_paragraphs(regions: List["TextRegion"]) -> List["TextRegion"]:
        out: List[TextRegion] = []
        for r in regions:
            try:
                if getattr(r, "sys_span", None) or getattr(r, "sys_split", False):
                    out.append(r)
                    continue
                if str(getattr(r, "kind", "dialogue")) not in ("dialogue",):
                    out.append(r)
                    continue
                polys = [p for p in (getattr(r, "ocr_polys", None) or [])
                         if p is not None]
                texts = list(getattr(r, "line_texts", None) or [])
                if len(polys) < 2 or len(texts) != len(polys):
                    out.append(r)
                    continue
                if MangaTranslator._polys_vertical(polys):
                    out.append(r)
                    continue
                boxes = []
                for p in polys:
                    pp = np.asarray(p, dtype=np.float32).reshape(-1, 2)
                    boxes.append((float(pp[:, 0].min()), float(pp[:, 1].min()),
                                  float(pp[:, 0].max()), float(pp[:, 1].max())))
                hs = [max(1.0, b[3] - b[1]) for b in boxes]
                h_med = float(np.median(hs))
                idxs = list(range(len(boxes)))
                idxs.sort(key=lambda k: ((boxes[k][1] + boxes[k][3]) / 2.0,
                                        boxes[k][0]))
                groups = MangaTranslator._group_line_indices_paragraph(
                    [boxes[k] for k in idxs], h_med)
                if len(groups) < 2:
                    out.append(r)
                    continue
                if not any(len(g) >= 2 for g in groups):
                    out.append(r)
                    continue
                made = 0
                new_regs: List[TextRegion] = []
                for g in groups:
                    gpos = sorted(g)
                    g_txt = " ".join(str(texts[idxs[k]] or "").strip()
                                      for k in gpos).strip()
                    if not g_txt or not source_has_letters(g_txt):
                        continue
                    g_polys = [np.asarray(polys[idxs[k]], dtype=np.int32)
                               for k in gpos]
                    pts = np.concatenate(
                        [np.asarray(p, dtype=np.float32).reshape(-1, 2)
                         for p in g_polys])
                    gx0 = int(pts[:, 0].min()) - 4
                    gy0 = int(pts[:, 1].min()) - 3
                    gx1 = int(pts[:, 0].max()) + 4
                    gy1 = int(pts[:, 1].max()) + 3
                    if gx1 - gx0 < 12 or gy1 - gy0 < 8:
                        continue
                    gpoly = np.array([[gx0, gy0], [gx1, gy0],
                                      [gx1, gy1], [gx0, gy1]], dtype=np.int32)
                    gang = MangaTranslator._estimate_angle_from_polys(g_polys)
                    nr = TextRegion(
                        id=len(out) + len(new_regs),
                        boxes=[gpoly],
                        source_text=g_txt,
                        rect=(gx0, gy0, gx1 - gx0, gy1 - gy0),
                        angle=gang,
                        kind=getattr(r, "kind", "dialogue"),
                        ocr_polys=g_polys,
                        det_class=str(getattr(r, "det_class", "") or ""),
                    )
                    nr.angle_src = "para"
                    if getattr(r, "style_locked", False):
                        nr.bubble_style = getattr(r, "bubble_style", "")
                        nr.style_locked = True
                    new_regs.append(nr)
                    made += 1
                if made >= 2:
                    out.extend(new_regs)
                else:
                    out.append(r)
            except Exception:
                out.append(r)
        return out

    def _split_mixed_column_regions(self, regions: List["TextRegion"]) -> List["TextRegion"]:
        out: List["TextRegion"] = []
        for r in regions:
            try:
                if getattr(r, "sys_span", None) or getattr(r, "sys_split", False):
                    out.append(r)
                    continue
                if abs(float(getattr(r, "angle", 0.0) or 0.0)) >= 8.0:
                    out.append(r)
                    continue
                if getattr(r, "kind", "dialogue") in (
                        "system", "promo", "junk", "sfx", "free_text"):
                    out.append(r)
                    continue
                polys = [p for p in (r.ocr_polys or [])
                         if p is not None and len(np.asarray(p).reshape(-1, 2)) >= 3]
                txt = (r.source_text or "").strip()
                if len(polys) < 4 or "\n" not in txt:
                    out.append(r)
                    continue
                parts = [p.strip() for p in txt.split("\n") if p.strip()]
                if len(parts) < 2:
                    out.append(r)
                    continue
                bbs = []
                for p in polys:
                    pp = np.asarray(p, dtype=np.float32).reshape(-1, 2)
                    bbs.append((float(pp[:, 0].min()), float(pp[:, 1].min()),
                                float(pp[:, 0].max()), float(pp[:, 1].max())))
                groups = MangaTranslator._column_line_groups(
                    list(range(len(polys))), bbs,
                    rtl=(getattr(self, "reading_order", "rtl") == "rtl"))
                if not groups or len(groups) < 2 or len(groups) != len(parts):
                    out.append(r)
                    continue
                med_h = float(np.median([bbs[i][3] - bbs[i][1]
                                         for i in range(len(polys))]))
                spans = sorted(
                    [(min(bbs[i][0] for i in g), max(bbs[i][2] for i in g))
                     for g in groups], key=lambda s: s[0])
                _ok = True
                for _a in range(len(spans) - 1):
                    if spans[_a][1] - spans[_a + 1][0] > max(10.0, 0.45 * med_h):
                        _ok = False
                        break
                if not _ok:
                    out.append(r)
                    continue
                if self.debug:
                    try:
                        print("    [*]ناحیهٔ چندستونی → "
                              f"{len(groups)} ناحیهٔ جدا: "
                              + " | ".join(p[:30] for p in parts))
                    except Exception:
                        pass
                for gi, g in enumerate(groups):
                    xs0 = int(min(bbs[i][0] for i in g)) - 3
                    ys0 = int(min(bbs[i][1] for i in g)) - 3
                    xs1 = int(max(bbs[i][2] for i in g)) + 3
                    ys1 = int(max(bbs[i][3] for i in g)) + 3
                    nx0, ny0 = max(0, xs0), max(0, ys0)
                    out.append(TextRegion(
                        id=-1,
                        boxes=[np.array([[nx0, ny0], [max(nx0 + 1, xs1), ny0],
                                         [max(nx0 + 1, xs1), max(ny0 + 1, ys1)],
                                         [nx0, max(ny0 + 1, ys1)]],
                                        dtype=np.int32)],
                        source_text=parts[gi],
                        rect=(nx0, ny0, max(1, xs1 - nx0), max(1, ys1 - ny0)),
                        angle=float(getattr(r, "angle", 0.0) or 0.0),
                        kind=getattr(r, "kind", "dialogue"),
                        bubble_style=getattr(r, "bubble_style", "normal"),
                        det_class=getattr(r, "det_class", "") or "",
                        ocr_polys=[np.asarray(polys[i], dtype=np.int32)
                                   for i in g],
                    ))
            except Exception:
                out.append(r)
        return out

    def _extract_regions_from_bubbles(self, image: np.ndarray,
                                       page_cache: Optional[dict] = None,
                                       pre_boxes: Optional[list] = None
                                       ) -> Tuple[List[TextRegion], list]:

        if self.det is None:
            return [], []
        boxes = list(pre_boxes) if pre_boxes is not None else self.det.detect(image)
        if not boxes:
            return [], []
        n0 = len(boxes)
        _raw_det_dbg = []
        if self.debug:
            try:
                _raw_det_dbg = [
                    ([int(v) for v in _b["rect"][:4]],
                     str(_b.get("class_name") or ""))
                    for _b in boxes]
            except Exception:
                _raw_det_dbg = []
        boxes = self._drop_contained_boxes(boxes, contain_thresh=0.72)
        if len(boxes) < n0 and self.debug:
            print(f"    [*] {n0 - len(boxes)} باکس تودرتو/تکراری حذف شد (از {n0})")

        expanded: List[dict] = []
        split_groups: List[Tuple[List[int], list]] = []
        for b in boxes:
            try:
                parts = MangaTranslator._split_adjacent_balloons(image, b["rect"])
            except Exception:
                parts = [b["rect"]]
            if len(parts) > 1:
                try:
                    if self._split_cuts_text(image, b["rect"], parts):
                        print(f"    [*] برشِ باکس {b['rect']} به {len(parts)} "
                              f"حباب لغو شد — خطِ متن از مرز میگذشت (باکس کامل حفظ شد)")
                        parts = [[int(v) for v in b["rect"][:4]]]
                except Exception:
                    pass
            if len(parts) > 1:
                print(f"    [*] باکس {b['rect']} شامل {len(parts)} حباب چسبیده → جدا شدند")
                idxs: List[int] = []
                for p in parts:
                    idxs.append(len(expanded))
                    nb = dict(b)
                    nb["rect"] = p
                    expanded.append(nb)
                split_groups.append((idxs, [int(v) for v in b["rect"][:4]]))
            else:
                expanded.append(b)
        boxes = expanded
        try:
            page_boxes = [
                (int(b["rect"][0]), int(b["rect"][1]),
                 int(b["rect"][2]), int(b["rect"][3]),
                 str(b.get("class_name") or ""))
                for b in boxes
            ]
        except Exception:
            page_boxes = []

        regions: List[TextRegion] = []
        h, w = image.shape[:2]
        page_area = float(max(1, min(h, RTDetrV2ONNXDetector.TILE_HEIGHT) * w))
        cand: List[Tuple[int, dict, int, int, int, int, int, int]] = []
        _banner_skip_n = 0
        for i, b in enumerate(boxes):
            x1, y1, x2, y2 = b["rect"]
            x1, y1 = max(0, int(x1)), max(0, int(y1))
            x2, y2 = min(w, int(x2)), min(h, int(y2))
            bw, bh = x2 - x1, y2 - y1
            if bw < 12 or bh < 12:
                if self.debug:
                    print(f"    [*] باکسِ ریزِ detector حذف شد: ({x1},{y1},{bw}x{bh})")
                continue

            if bw * bh < page_area * 0.0008 and max(bw, bh) < 50:
                if self.debug:
                    print(f"    [*] باکسِ خیلی کوچک حذف شد: ({x1},{y1},{bw}x{bh})")
                continue
            _bc = str(b.get("class_name") or "")
            if _bc == "text_free":
                _tall_strip = (float(h) / max(1.0, float(w))) > 2.0
                _at_top = (y1 <= max(24, int(0.02 * h)))
                _at_bot = _tall_strip and (
                    y2 >= h - max(120, int(0.03 * h)))
                _thin = (bh <= 140)
                _centered = abs((x1 + x2) / 2.0 - w / 2.0) <= 0.18 * w
                if (_at_top or _at_bot) and _thin and _centered:
                    _banner_flag = True
                    _banner_skip_n += 1
                    try:
                        b["banner"] = True
                    except Exception:
                        pass
            cand.append((i, b, x1, y1, x2, y2, bw, bh))
        if _banner_skip_n:
            try:
                print(f"[*] {_banner_skip_n} بنرِ لبهٔ صفحه → OCR میشود؛ "
                      f"فقط متنِ اعتبار (واترمارک) دست‌نخورده میماند")
            except Exception:
                pass
        ocr_results: List[Tuple[str, List[np.ndarray], List[float]]] = [
            ("", [], [], [], [])] * len(cand)
        _sweep_hits: dict = {}
        _sw_mode = str(os.environ.get("MANGA_PAGE_SWEEP", "") or
                       "").strip().lower()
        _mobile = getattr(self.ocr, "_mobile", None)
        if cand and getattr(_mobile, "mlkit", None) is not None:
            _start = time.perf_counter()
            try:
                _sweep_hits = _mlkit_read(_mobile.mlkit, image,
                    [t[2:6] for t in cand], _mobile.mlkit_script)
                print(f"[OCR] ML Kit {_mobile.mlkit_script}: {len(_sweep_hits)}/{len(cand)} "
                      f"({time.perf_counter()-_start:.2f}s), fallback={len(cand)-len(_sweep_hits)}")
            except Exception as exc:
                _mobile.mlkit = None
                print("[OCR] ML Kit unavailable, using full OCR:", type(exc).__name__)
        elif cand and _sw_mode in ("1", "on", "true", "yes", "force"):
            try:
                _sweep_hits = self._page_sweep_ocr(
                    image, [(t[2], t[3], t[4], t[5]) for t in cand],
                    force=_sw_mode == "force") or {}
            except Exception:
                _sweep_hits = {}
        if cand:
            _all_rects = [(t[2], t[3], t[4], t[5]) for t in cand]
            _block_all = list(_all_rects)
            try:
                for _b0 in boxes:
                    _br = [int(v) for v in _b0["rect"][:4]]
                    _brt = (_br[0], _br[1], _br[2], _br[3])
                    if _brt not in _block_all:
                        _block_all.append(_brt)
            except Exception:
                _block_all = list(_all_rects)

            def _ocr_one(k: int):
                _sw = _sweep_hits.get(k)
                if _sw is not None:
                    return _sw
                _t = cand[k]
                _own = (_t[2], _t[3], _t[4], _t[5])
                _blk = [_r for _r in _block_all if _r != _own]
                return self._ocr_crop(
                    image, [_t[2], _t[3], _t[4], _t[5]],
                    block_rects=_blk, page_cache=page_cache)

            _img_par = bool(getattr(self, "_ocr_img_parallel", False))
            n_workers = 1 if _img_par else max(
                1, min(int(getattr(self, "max_workers", 3) or 1), len(cand)))
            _ocr_ts = isinstance(self.ocr, RapidOCRBackend)
            _native_on = (_ocr_ts and getattr(
                self.__dict__.get("_ocr_main"), "_mobile", None) is not None)
            _dev_gpu = (self._ocr_gpu_active()
                        and str(getattr(self, "device_pref", "auto") or "auto")
                        != "cpu")
            _split_engs: list = []
            _batch_page = self._ocr_3stage_active() and not _sweep_hits and (
                len(cand) >= 2 or (not _dev_gpu and not _on_android()))
            if (not _batch_page and not _img_par and _ocr_ts and len(cand) >= 2
                    and n_workers >= 2 and not _native_on):
                _pool: list = []
                _main = self.__dict__.get("_ocr_main")
                if isinstance(_main, RapidOCRBackend):
                    _pool.append(_main)
                if _dev_gpu:
                    for _k in ("_ocr_helper", "_ocr_gpu2"):
                        _e = self.__dict__.get(_k)
                        if isinstance(_e, RapidOCRBackend) \
                                and id(_e) not in [id(x) for x in _pool]:
                            _ep = str(getattr(
                                _e, "_ocr_ep_active", "") or "").strip()
                            if _ep and not _ep.lower().startswith("cpu"):
                                _pool.append(_e)
                    if len(_pool) < 2:
                        try:
                            _e = self._ensure_ocr_gpu2()
                            if _e is not None \
                                    and id(_e) not in [id(x) for x in _pool]:
                                _pool.append(_e)
                        except Exception:
                            pass
                    if len(_pool) == 2 and len(cand) >= 3:
                        try:
                            _e = self._ensure_ocr_gpu3()
                            if _e is not None \
                                    and id(_e) not in [id(x) for x in _pool]:
                                _pool.append(_e)
                        except Exception:
                            pass
                else:
                    for _k in ("_ocr_cpu2", "_ocr_cpu3"):
                        _e = self.__dict__.get(_k)
                        if isinstance(_e, RapidOCRBackend) \
                                and id(_e) not in [id(x) for x in _pool]:
                            _pool.append(_e)
                    if len(_pool) < 2:
                        try:
                            _e = self._ensure_ocr_cpu2()
                            if _e is not None \
                                    and id(_e) not in [id(x) for x in _pool]:
                                _pool.append(_e)
                        except Exception:
                            pass
                    if len(_pool) == 2 and len(cand) >= 3:
                        try:
                            _e = self._ensure_ocr_cpu3()
                            if _e is not None \
                                    and id(_e) not in [id(x) for x in _pool]:
                                _pool.append(_e)
                        except Exception:
                            pass
                _split_engs = _pool[:3]
            if _batch_page:
                ocr_results = self._extract_page_3stage_batched(
                    image, cand, _block_all, page_cache=page_cache)
            elif len(_split_engs) >= 2:
                _order = sorted(range(len(cand)),
                                key=lambda k: (cand[k][3], cand[k][2]))
                _ne = min(len(_split_engs), len(cand))
                _engs = _split_engs[:_ne]
                _chunks: list = [[] for _ in range(_ne)]
                _ci = 0
                for _k in _order:
                    _chunks[_ci].append(_k)
                    _ci = (_ci + 1) % _ne
                _seg_errs: list = []

                def _seg_run(engine, ks) -> None:
                    self._ocr_tls.engine = engine
                    for _k in ks:
                        try:
                            ocr_results[_k] = _ocr_one(_k)
                        except Exception as _se:
                            _seg_errs.append(_se)
                            return

                if self.debug and not getattr(self, "_seg_note", False):
                    self._seg_note = True
                    print(f"    [*] استخراجِ درون‌صفحه: {len(cand)} ناحیه روی "
                          f"{_ne} سشنِ "
                          f"{'GPU' if _dev_gpu else 'CPU'} همزمان")
                _seg_ths = [
                    threading.Thread(
                        target=_seg_run, args=(_engs[i], _chunks[i]),
                        daemon=True, name=f"ocr-seg-{i}")
                    for i in range(_ne)]
                for _t in _seg_ths:
                    _t.start()
                for _t in _seg_ths:
                    _t.join()
                if _seg_errs:
                    raise _seg_errs[0]
            elif n_workers > 1 and _ocr_ts and (_dev_gpu or _native_on):
                if self.debug and not getattr(self, "_par_note", False):
                    self._par_note = True
                    print(f"    [*] استخراجِ موازی: {len(cand)} ناحیه × "
                          f"{n_workers} کارگر (cpu={os.cpu_count()})")
                with ThreadPoolExecutor(max_workers=n_workers) as ex:
                    ocr_results = list(ex.map(_ocr_one, range(len(cand))))
            else:
                ocr_results = [_ocr_one(k) for k in range(len(cand))]

        for _k in range(len(cand)):
            _t = cand[_k]
            ocr_results[_k] = _clamp_lines_to_det(
                ocr_results[_k], (_t[2], _t[3], _t[4], _t[5]),
                [r for r in _block_all
                 if r != (_t[2], _t[3], _t[4], _t[5])])

        if split_groups:
            for idxs, full_rect in split_groups:
                try:
                    any_text = any(
                        str(ocr_results[j][0] or "").strip()
                        for j in idxs if 0 <= j < len(ocr_results)
                    )
                except Exception:
                    any_text = True
                if any_text:
                    continue
                full_txt, full_polys, full_angs, _full_lts, _full_blks = \
                    _clamp_lines_to_det(
                        self._ocr_crop(
                            image, full_rect,
                            block_rects=[(cand[j][2], cand[j][3], cand[j][4],
                                          cand[j][5])
                                         for j in range(len(cand))
                                         if j not in idxs],
                            page_cache=page_cache),
                        full_rect,
                        [(cand[j][2], cand[j][3], cand[j][4], cand[j][5])
                         for j in range(len(cand)) if j not in idxs])
                if not str(full_txt or "").strip():
                    continue
                if self.debug:
                    print(f"    [*] اجزای شکسته خالی بودند → OCR باکس کامل {full_rect}")
                fx1, fy1, fx2, fy2 = full_rect
                cand.append((len(cand), {
                    "class_name": "text_bubble", "confidence": 0.40,
                    "rect": full_rect, "shape_type": "round", "mask_poly": None,
                }, fx1, fy1, fx2, fy2, fx2 - fx1, fy2 - fy1))
                ocr_results.append((full_txt, full_polys, full_angs,
                                    _full_lts, _full_blks))

        if cand and not self._ocr_3stage_active():
            for _k in range(len(cand)):
                try:
                    if str(ocr_results[_k][0] or "").strip():
                        continue
                    _tk = cand[_k]
                    _blk = [(_all_rects[j] if j < len(_all_rects)
                             else (cand[j][2], cand[j][3],
                                   cand[j][4], cand[j][5]))
                            for j in range(len(cand)) if j != _k]
                    _hits = self._rec_rescue_missed_quads(
                        image, (_tk[2], _tk[3], _tk[4], _tk[5]),
                        _blk, ocr_results[_k][1] or [])
                    if not _hits:
                        continue
                    _txt, _polys, _angs, _lts, _blks = ocr_results[_k]
                    _kept_hits = []
                    for _ht, _hp, _hc in _hits:
                        try:
                            _hpp = np.asarray(_hp, dtype=np.float32).reshape(-1, 2)
                            _hx1 = float(_hpp[:, 0].min()); _hy1 = float(_hpp[:, 1].min())
                            _hx2 = float(_hpp[:, 0].max()); _hy2 = float(_hpp[:, 1].max())
                            _ha = max(1e-6, (_hx2 - _hx1) * (_hy2 - _hy1))
                            _hix = max(0.0, min(_hx2, float(_tk[4])) - max(_hx1, float(_tk[2])))
                            _hiy = max(0.0, min(_hy2, float(_tk[5])) - max(_hy1, float(_tk[3])))
                            if (_hix * _hiy) / _ha < 0.85:
                                continue
                        except Exception:
                            continue
                        _kept_hits.append((_ht, _hp, _hc))
                    _hits = _kept_hits
                    for _ht, _hp, _hc in _hits:
                        _polys = list(_polys or []) + [_hp]
                        _lts = list(_lts or []) + [_ht]
                        _blks = list(_blks or []) + [-1]
                        _angs = list(_angs or []) + [
                            float(MangaTranslator._poly_long_side_angle(_hp))]
                    _nt = " ".join(str(_t or "").strip()
                                   for _t in _lts if str(_t or "").strip())
                    ocr_results[_k] = _clamp_lines_to_det(
                        (_nt, _polys, _angs, _lts, _blks),
                        (_tk[2], _tk[3], _tk[4], _tk[5]), _blk)
                    print(f"    [✓] نجاتِ rec: ناحیهٔ {_tk[0]} — "
                          f"{len(_hits)} کوار دوباره خوانده شد "
                          f"→ «{_nt[:60]}»")
                except Exception:
                    continue

        for (i, b, x1, y1, x2, y2, bw, bh), (text, line_polys, line_angs,
                                             line_texts, line_blks) in zip(
                cand, ocr_results):
            if not text:
                continue

            if self._is_non_english_script(text):
                continue

            try:
                _sys_score = MangaTranslator._system_window_score(
                    text, line_texts, line_polys, (x1, y1, x2, y2))
                _sys_strong = MangaTranslator._system_window_strong(
                    text, line_texts)
            except Exception:
                _sys_score, _sys_strong = 0, False
            _lbl_block = MangaTranslator._is_label_block(line_texts or [])
            _sys_ok = _sys_strong and (
                _sys_score >= 5
                or (len(line_polys) <= 1
                    and len(str(text or '').strip()) <= 28)
                or _lbl_block)
            _sys_can_split = (
                _sys_ok
                and len(line_polys) >= 2
                and len(line_texts or []) == len(line_polys)
                and (_lbl_block or _sys_score >= 6))
            if os.environ.get("MANGA_SYS_DEBUG"):
                try:
                    print(f"    [SYSDBG] text={str(text)[:60]!r} score={_sys_score} "
                          f"strong={_sys_strong} nlp={len(line_polys)} "
                          f"nlt={len(line_texts or [])} lbl={_lbl_block} "
                          f"ok={_sys_ok} cansplit={_sys_can_split}")
                except Exception:
                    pass
            if _sys_can_split:
                _lines = MangaTranslator._cluster_ocr_lines(
                    line_polys, line_texts or [])
                _made = 0
                for (_qx1, _qy1, _qx2, _qy2, _lt) in _lines:
                    _lt = _lt.strip()
                    if not _lt:
                        continue
                    _lx1 = int(max(0, np.floor(_qx1)) - 4)
                    _ly1 = int(max(0, np.floor(_qy1)) - 3)
                    _lx2 = int(min(w - 1, np.ceil(_qx2)) + 4)
                    _ly2 = int(min(h - 1, np.ceil(_qy2)) + 3)
                    if _lx2 - _lx1 < 12 or _ly2 - _ly1 < 8:
                        continue
                    _lpoly = np.array(
                        [[_lx1, _ly1], [_lx2, _ly1], [_lx2, _ly2], [_lx1, _ly2]],
                        dtype=np.int32)
                    _sr = TextRegion(
                        id=len(regions),
                        boxes=[_lpoly],
                        source_text=_lt,
                        rect=(_lx1, _ly1, _lx2 - _lx1, _ly2 - _ly1),
                        angle=0.0,
                        kind="dialogue",
                        bubble_style="system",
                        ocr_polys=[_lpoly],
                        det_class=b.get("class_name", "") or "",
                    )
                    _sr.style_locked = True
                    _sr.sys_split = True
                    _sr.cover_rect = (x1, y1, x2, y2)
                    regions.append(_sr)
                    _made += 1
                if _made:
                    if self.debug:
                        print(f"    [*] پنجرهٔ سیستم → {_made} خط جداگانه")
                    continue

            kind = self._classify_text(text)
            if (kind == "dialogue" and b.get("class_name") == "text_free"
                    and re.fullmatch(r"(?:sniff+le|sniff|cough|gasp|sigh|huff|thud|whoosh|splash)[.!…]*",
                                     text.strip(), re.I)):
                kind = "sfx"

            if b.get("banner"):
                if MangaTranslator._is_watermark_text(text):
                    kind = "promo"
                elif not MangaTranslator._banner_text_is_real(text):
                    if self.debug:
                        print(f"    [*] بنرِ اعتبارِ ناشناخته رد شد: "
                              f"«{str(text)[:48]}»")
                    continue

            if kind == "dialogue":
                if MangaTranslator._is_watermark_text(text):
                    _scrub = MangaTranslator._strip_watermark_tokens(text)
                    if _scrub and self._classify_text(_scrub) == "dialogue":
                        text = _scrub
                    else:
                        kind = "promo"

            if kind == "junk":
                if not MangaTranslator._is_watermark_text(text):
                    latin = re.sub(r"[^A-Za-z]", "", text)
                    if len(latin) >= 3 and any(c in "AEIOUaeiou" for c in latin):
                        kind = "dialogue"
            poly = np.array([[x1, y1], [x2, y1], [x2, y2], [x1, y2]], dtype=np.int32)
            eng_angs = []
            for _a in (line_angs or []):
                try:
                    _af = MangaTranslator._normalize_angle_deg(float(_a))
                except (TypeError, ValueError):
                    continue
                if abs(_af) >= 1.0:
                    eng_angs.append(_af)
            _is_vert = self._polys_vertical(line_polys)
            _has_cjk = any(
                (0x3040 <= ord(_ch) <= 0x30FF)
                or (0x3400 <= ord(_ch) <= 0x9FFF)
                or (0xAC00 <= ord(_ch) <= 0xD7AF)
                for _ch in (text or ""))
            ang_src = "ink"
            _eng_med = 0.0
            if eng_angs:
                _r2e = np.deg2rad(np.asarray(eng_angs, dtype=np.float64))
                _eng_med = MangaTranslator._normalize_angle_deg(float(
                    np.degrees(np.arctan2(np.median(np.sin(_r2e)), np.median(np.cos(_r2e))))))
            poly_ang = self._estimate_angle_from_polys(line_polys)
            if _is_vert and _has_cjk:
                ang_ = 0.0
                ang_src = "cjk_horiz"
            elif eng_angs and abs(_eng_med) >= 44.0:
                ang_ = _eng_med
                ang_src = "rot"
            elif abs(poly_ang) >= 3.0:
                ang_ = poly_ang
                ang_src = "poly"
            elif eng_angs:
                ang_ = _eng_med
                ang_src = "engine"
            else:
                ang_ = poly_ang
            if abs(ang_) < 5.0:
                try:
                    if _is_vert:
                        _tx1, _ty1 = float(x1), float(y1)
                        _tx2, _ty2 = float(x2), float(y2)
                    else:
                        _tx1 = _ty1 = None
                        if line_polys:
                            try:
                                _pts_all = np.concatenate(
                                    [np.asarray(p).reshape(-1, 2) for p in line_polys])
                                _tx1, _ty1 = float(_pts_all[:, 0].min()), float(_pts_all[:, 1].min())
                                _tx2, _ty2 = float(_pts_all[:, 0].max()), float(_pts_all[:, 1].max())
                            except Exception:
                                _tx1 = _ty1 = None
                        if _tx1 is None:
                            _tx1, _ty1, _tx2, _ty2 = float(x1), float(y1), float(x2), float(y2)
                    _iy1, _iy2 = max(0, int(_ty1)), min(image.shape[0], int(_ty2) + 1)
                    _ix1, _ix2 = max(0, int(_tx1)), min(image.shape[1], int(_tx2) + 1)
                    if _ix2 - _ix1 >= 40 and _iy2 - _iy1 >= 14:
                        _lmk = MangaTranslator._ocr_poly_mask(
                            (_iy2 - _iy1, _ix2 - _ix1), line_polys,
                            _ix1, _iy1)
                        a_ink2 = MangaTranslator._ink_slant_angle(
                            image[_iy1:_iy2, _ix1:_ix2], _lmk)
                        _thr_ink = 7.0 if _is_vert else 5.0
                        _steep_evi = bool(_is_vert)
                        if not _steep_evi:
                            try:
                                for _q in (line_polys or []):
                                    _qq = np.asarray(_q, dtype=np.float32).reshape(-1, 2)
                                    _qw_ = float(_qq[:, 0].max() - _qq[:, 0].min())
                                    _qh_ = float(_qq[:, 1].max() - _qq[:, 1].min())
                                    if _qh_ >= 1.1 * _qw_:
                                        _steep_evi = True
                                        break
                            except Exception:
                                pass
                        if (_is_vert and _has_cjk) and abs(a_ink2) > 45.0:
                            a_ink2 = 0.0
                        if abs(a_ink2) > 60.0 and not _steep_evi:
                            a_ink2 = 0.0
                        if abs(a_ink2) >= _thr_ink and abs(a_ink2) > abs(ang_) + 1.0:
                            ang_ = a_ink2
                            ang_src = "ink"
                except Exception:
                    pass
            rx1, ry1, rw_, rh_ = x1, y1, bw, bh
            if line_polys and abs(ang_) >= 8.0:
                try:
                    _rx_pts = []
                    for _p in line_polys:
                        try:
                            _pp = np.asarray(_p,
                                                dtype=np.float32).reshape(-1, 2)
                            _qx1 = float(_pp[:, 0].min())
                            _qy1 = float(_pp[:, 1].min())
                            _qx2 = float(_pp[:, 0].max())
                            _qy2 = float(_pp[:, 1].max())
                            _qa = max(1.0, (_qx2 - _qx1) * (_qy2 - _qy1))
                            _ix = max(0.0, min(_qx2, float(x2))
                                         - max(_qx1, float(x1)))
                            _iy = max(0.0, min(_qy2, float(y2))
                                         - max(_qy1, float(y1)))
                            if (_ix * _iy) / _qa >= 0.60:
                                _rx_pts.append(_pp)
                        except Exception:
                            _rx_pts.append(
                                np.asarray(_p).reshape(-1, 2))
                    if not _rx_pts:
                        _rx_pts = [np.asarray(p).reshape(-1, 2)
                                      for p in line_polys]
                    pts = np.concatenate(_rx_pts)
                    px1, py1 = int(pts[:, 0].min()), int(pts[:, 1].min())
                    px2, py2 = int(pts[:, 0].max()) + 1, int(pts[:, 1].max()) + 1
                    rx1, ry1 = min(rx1, px1), min(ry1, py1)
                    rw_ = max(x1 + bw, px2) - rx1
                    rh_ = max(y1 + bh, py2) - ry1
                except Exception:
                    rx1, ry1, rw_, rh_ = x1, y1, bw, bh
            regions.append(TextRegion(
                id=i,
                boxes=[poly],
                source_text=text,
                rect=(rx1, ry1, rw_, rh_),
                angle=ang_,
                kind=kind,
                ocr_polys=line_polys,
                det_class=b.get("class_name", "") or "",
            ))
            regions[-1].angle_src = ang_src
            if "_rec_score" in b:
                regions[-1].ocr_score = b["_rec_score"]
            try:
                regions[-1].line_texts = list(line_texts or [])
                regions[-1].line_angs = list(line_angs or [])
            except Exception:
                pass
            if _raw_det_dbg:
                regions[-1].det_raw = _raw_det_dbg
            if _sys_ok:
                regions[-1].bubble_style = "system"
                regions[-1].style_locked = True
                if self.debug:
                    print(f"    [*] برچسب/پنجرهٔ سیستم (تک‌قطعه) → فونت سیستم")

        try:
            _sreg = [r for r in regions if getattr(r, "sys_split", False)]
            if len(_sreg) > 1:
                def _riou(_a, _b):
                    ax, ay, aw, ah = _a.rect
                    bx, by, bw2, bh2 = _b.rect
                    ix = max(0, min(ax + aw, bx + bw2) - max(ax, bx))
                    iy = max(0, min(ay + ah, by + bh2) - max(ay, by))
                    inter = ix * iy
                    if inter <= 0:
                        return 0.0
                    return inter / float(min(aw * ah, bw2 * bh2) or 1)
                _keep = []
                for _r in sorted(_sreg, key=lambda r: -(len(r.source_text or "")
                                                        * 1000 + r.rect[2] * r.rect[3])):
                    if any(_riou(_r, _k) >= 0.45 for _k in _keep):
                        continue
                    _keep.append(_r)
                if len(_keep) < len(_sreg):
                    _drop_ids = {id(r) for r in _sreg if r not in _keep}
                    regions = [r for r in regions if id(r) not in _drop_ids]
                    if self.debug:
                        print(f"    [*] {len(_drop_ids)} خط تکراری پنجرهٔ سیستم حذف شد")
        except Exception:
            pass

        try:
            _sys_groups: Dict[Tuple[int, int], List[TextRegion]] = {}
            for _r in regions:
                if not getattr(_r, "sys_split", False):
                    continue
                _cr = getattr(_r, "cover_rect", None)
                _key = (int(_cr[0]), int(_cr[1])) if _cr else (
                    int(_r.rect[0]), int(_r.rect[1]))
                _sys_groups.setdefault(_key, []).append(_r)
            for _grp in _sys_groups.values():
                if not _grp:
                    continue
                _cr = getattr(_grp[0], "cover_rect", None)
                if _cr:
                    _pw = max(1, int(_cr[2]) - int(_cr[0]))
                    _inset = max(6, int(0.03 * _pw))
                    _sx0 = min(int(_cr[0]) + _inset,
                               min(int(r_.rect[0]) for r_ in _grp))
                    _sx1 = max(int(_cr[2]) - _inset,
                               max(int(r_.rect[0] + r_.rect[2]) for r_ in _grp))
                else:
                    _sx0 = min(int(r_.rect[0]) for r_ in _grp)
                    _sx1 = max(int(r_.rect[0] + r_.rect[2]) for r_ in _grp)
                for r_ in _grp:
                    r_.sys_span = (max(0, _sx0), _sx1)
        except Exception:
            pass

        before = len(regions)
        try:
            regions = MangaTranslator._split_region_paragraphs(regions)
            if self.debug and len(regions) != before:
                print(f"    [🛟چسبیده] {before} → {len(regions)} ناحیه — "
                      f"حباب‌های چسبیدهٔ قاطی‌شده جدا شدند")
        except Exception:
            pass
        regions = self._split_mixed_column_regions(regions)
        regions = self._merge_overlapping_regions(regions, iou_thresh=0.35, contain_thresh=0.65)
        try:
            regions = MangaTranslator._dedup_duplicate_text_regions(regions)
        except Exception:
            pass
        if _raw_det_dbg:
            try:
                _raw_seen: set = set()
                _raw_uniq: list = []
                for _rb, _rc in _raw_det_dbg:
                    _rk = (tuple(int(v) for v in _rb[:4]), str(_rc or ""))
                    if _rk in _raw_seen:
                        continue
                    _raw_seen.add(_rk)
                    _raw_uniq.append(([int(v) for v in _rb[:4]],
                                      str(_rc or "")))
                _raw_det_dbg = _raw_uniq or _raw_det_dbg
            except Exception:
                pass
            for r in regions:
                try:
                    r.det_raw = _raw_det_dbg
                except Exception:
                    pass
        if self.debug:
            print(f"    [*] RT-DETR: {n0} خام → {before} OCR → {len(regions)} نهایی")

        return regions, page_boxes

    @staticmethod
    def _dedup_duplicate_text_regions(
            regions: List["TextRegion"]) -> List["TextRegion"]:
        if not regions or len(regions) < 2:
            return regions

        def _norm(t) -> str:
            try:
                return re.sub(r"[\W_]+", "", str(t or "").lower())
            except Exception:
                return str(t or "").lower()

        def _sim(a: str, b: str) -> float:
            if a == b:
                return 1.0
            try:
                import difflib as _dl
                return _dl.SequenceMatcher(None, a, b).ratio()
            except Exception:
                return 0.0

        def _fuzzy_sub(short: str, long: str) -> float:
            if not short or not long:
                return 0.0
            if len(short) > len(long):
                short, long = long, short
            ls = len(short)
            if ls < 5:
                return 0.0
            try:
                import difflib as _dl
                best = 0.0
                step = max(1, ls // 3)
                for st in range(0, max(1, len(long) - ls + 1), step):
                    win = long[st:st + ls]
                    r = _dl.SequenceMatcher(None, short, win).ratio()
                    if r > best:
                        best = r
                    if best >= 0.97:
                        break
                if best < 0.97 and len(long) > ls:
                    for pref in (long[:ls], long[-ls:]):
                        r = _dl.SequenceMatcher(None, short, pref).ratio()
                        if r > best:
                            best = r
                return best
            except Exception:
                return 0.0

        def _xyxy(r):
            try:
                x, y, w, h = [float(v) for v in r.rect]
                return (x, y, x + w, y + h)
            except Exception:
                return (0.0, 0.0, 0.0, 0.0)

        def _inter(a, b):
            ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
            iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
            return max(0.0, ix) * max(0.0, iy)

        def _area(a):
            return max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])

        def _ink_xyxy(r):
            try:
                polys = getattr(r, "ocr_polys", None) or []
                if not polys:
                    return None
                xs = []
                ys = []
                for p in polys:
                    arr = np.asarray(p, dtype=np.float32).reshape(-1, 2)
                    if arr.size == 0:
                        continue
                    xs.append(float(arr[:, 0].min()))
                    xs.append(float(arr[:, 0].max()))
                    ys.append(float(arr[:, 1].min()))
                    ys.append(float(arr[:, 1].max()))
                if not xs or not ys:
                    return None
                return (min(xs), min(ys), max(xs), max(ys))
            except Exception:
                return None

        def _axis_near(ba, bb):
            try:
                ix = max(0.0, min(ba[2], bb[2]) - max(ba[0], bb[0]))
                iy = max(0.0, min(ba[3], bb[3]) - max(ba[1], bb[1]))
                wa = max(1.0, ba[2] - ba[0])
                wb = max(1.0, bb[2] - bb[0])
                ha = max(1.0, ba[3] - ba[1])
                hb = max(1.0, bb[3] - bb[1])
                h_ov = ix / min(wa, wb)
                v_ov = iy / min(ha, hb)
                v_gap = max(0.0, max(ba[1], bb[1]) - min(ba[3], bb[3]))
                h_gap = max(0.0, max(ba[0], bb[0]) - min(ba[2], bb[2]))
                stacked = h_ov >= 0.55 and v_gap <= max(8.0, 0.30 * min(ha, hb))
                sided = v_ov >= 0.55 and h_gap <= max(8.0, 0.30 * min(wa, wb))
                return stacked or sided
            except Exception:
                return False

        infos = []
        for r in regions:
            try:
                n = _norm(getattr(r, "source_text", ""))
            except Exception:
                n = ""
            if not n:
                continue
            try:
                npol = len(getattr(r, "ocr_polys", None) or [])
            except Exception:
                npol = 0
            infos.append((r, n, _xyxy(r), _area(_xyxy(r)), npol, _ink_xyxy(r)))
        if len(infos) < 2:
            return regions

        drop_ids: set = set()
        n_eq = n_sub = n_frag = 0
        for i in range(len(infos)):
            ra, na, ba, aa, pa, ia = infos[i]
            if id(ra) in drop_ids:
                continue
            for j in range(i + 1, len(infos)):
                rb, nb, bb, ab, pb, ib = infos[j]
                if id(rb) in drop_ids:
                    continue
                if getattr(rb, "kind", "") != getattr(ra, "kind", ""):
                    continue
                try:
                    if getattr(ra, "sys_split", False) \
                            and getattr(rb, "sys_split", False) \
                            and getattr(ra, "cover_rect", None) is not None \
                            and getattr(ra, "cover_rect", None) \
                            == getattr(rb, "cover_rect", None):
                        continue
                except Exception:
                    pass
                inter = _inter(ba, bb)
                if inter <= 0.0:
                    continue
                amin = min(aa, ab) or 1.0
                ov_min = inter / amin
                cont_ba = inter / (ab or 1.0)
                cont_ab = inter / (aa or 1.0)
                _ink_ov = None
                if ia is not None and ib is not None:
                    _i_min = min(_area(ia), _area(ib)) or 1.0
                    _ink_ov = _inter(ia, ib) / _i_min
                _kill = None
                _exact_txt = (na == nb) or (
                    len(na) >= 6 and len(nb) >= 6
                    and sorted(na) == sorted(nb))
                _same_txt = _exact_txt
                if not _same_txt and len(na) >= 6 and len(nb) >= 6:
                    _same_txt = _sim(na, nb) >= 0.62
                if _same_txt:
                    _eq_geom_ok = (
                        (_ink_ov >= 0.15)
                        if (not _exact_txt and _ink_ov is not None)
                        else (ov_min >= 0.18 or max(cont_ba, cont_ab) >= 0.45)
                    )
                    if _eq_geom_ok:
                        _kill = ra if (pa, aa) <= (pb, ab) else rb
                        n_eq += 1
                elif nb in na and cont_ba >= 0.60:
                    _kill = rb
                    n_sub += 1
                elif na in nb and cont_ab >= 0.60:
                    _kill = ra
                    n_sub += 1
                if _kill is None and min(len(na), len(nb)) >= 5 \
                        and abs(len(na) - len(nb)) >= 2:
                    if _ink_ov is not None:
                        _frag_geom_ok = _ink_ov >= 0.15
                        _frag_thr = 0.74
                    else:
                        _frag_geom_ok = ov_min >= 0.18
                        _frag_thr = 0.85
                    if _frag_geom_ok:
                        short_i, long_i = (i, j) if len(na) <= len(nb) else (j, i)
                        ns = infos[short_i][1]
                        nl = infos[long_i][1]
                        if len(ns) >= 5 and len(nl) >= 8 \
                                and _fuzzy_sub(ns, nl) >= _frag_thr:
                            _kill = infos[short_i][0]
                            n_frag += 1
                if _kill is not None:
                    drop_ids.add(id(_kill))
        if not drop_ids:
            return regions
        out = [r for r in regions if id(r) not in drop_ids]
        try:
            print(f"    [*] {len(drop_ids)} ناحیهٔ هممتنِ همپوشان حذف شد "
                  f"(ضدِ رندرِ دوباره — {n_eq} یکسان / {n_sub} بخشی / "
                  f"{n_frag} قطعه)", flush=True)
        except Exception:
            pass
        return out

    def _rescue_orphan_lines(self, image: np.ndarray,
                             regions: List["TextRegion"],
                             page_cache: Optional[dict] = None) -> List["TextRegion"]:
        if os.environ.get("MANGA_ORPHAN_RESCUE", "0") != "1":
            return regions
        try:
            h_img, w_img = image.shape[:2]
        except Exception:
            return regions
        if self.ocr is None:
            return regions
        parents = [r for r in regions
                   if (getattr(r, "source_text", "") or "").strip()
                   and getattr(r, "kind", "") == "dialogue"]
        if not parents:
            return regions
        try:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        except Exception:
            return regions
        covered = []
        for r in regions:
            try:
                rx, ry, rw_, rh_ = [int(v) for v in r.rect]
                covered.append((rx - 12, ry - 12, rx + rw_ + 12, ry + rh_ + 12))
            except Exception:
                continue
        _next_id = 900000
        try:
            _next_id = 900000 + max(
                (int(getattr(r, "id", 0) or 0) for r in regions), default=0)
        except Exception:
            pass
        rescued: List[TextRegion] = []
        _seen_bands: List[Tuple[int, int, int, int]] = []
        _orphan_budget = max(12, 2 * len(parents))
        for r in parents:
            try:
                x, y, rw_, rh_ = [int(v) for v in r.rect]
            except Exception:
                continue
            _lhs = []
            for _p in (getattr(r, "ocr_polys", None) or []):
                try:
                    _pp = np.asarray(_p, dtype=np.float32).reshape(-1, 2)
                    _lhs.append(float(_pp[:, 1].max() - _pp[:, 1].min()))
                except Exception:
                    continue
            lh = float(np.median(_lhs)) if _lhs else float(rh_)
            lh = float(np.clip(lh, 12.0, 140.0))
            gap = max(4, int(round(lh * 0.12)))
            reach = int(round(lh * 2.2))
            for _b0, _b1 in ((y + rh_ + gap, y + rh_ + gap + reach),
                             (y - gap - reach, y - gap)):
                _b0 = max(0, int(_b0))
                _b1 = min(h_img, int(_b1))
                if _b1 - _b0 < int(lh * 0.6):
                    continue
                _x0 = max(0, x - int(rw_ * 0.25))
                _x1 = min(w_img, x + rw_ + int(rw_ * 0.25))
                if _x1 - _x0 < 40:
                    continue
                band = gray[_b0:_b1, _x0:_x1]
                if band.size == 0:
                    continue
                med = float(np.median(band))
                if med >= 128.0:
                    ink = (band < med - 60.0)
                else:
                    ink = (band > med + 60.0)
                _dens = float(ink.mean())
                if _dens < 0.004 or _dens > 0.55:
                    continue
                _rows = ink.sum(axis=1).astype(np.float32)
                _row_thr = max(12.0, 0.08 * (_x1 - _x0))
                _runs: List[Tuple[int, int]] = []
                _in_run = False
                _rs = 0
                for _i in range(len(_rows)):
                    if _rows[_i] >= _row_thr:
                        if not _in_run:
                            _rs = _i
                            _in_run = True
                    else:
                        if _in_run:
                            _runs.append((_rs, _i))
                            _in_run = False
                if _in_run:
                    _runs.append((_rs, len(_rows)))
                for (_r0, _r1) in _runs:
                    _rhh = _r1 - _r0
                    if _rhh < 8 or _rhh > max(30, int(lh * 2.5)):
                        continue
                    _soft_thr = _row_thr * 0.30
                    _ext_max = max(4, int(lh * 0.5))
                    _e0 = 0
                    while (_r0 - _e0 - 1 >= 0 and _e0 < _ext_max
                           and _rows[_r0 - _e0 - 1] >= _soft_thr):
                        _e0 += 1
                    _e1 = 0
                    while (_r1 + _e1 < len(_rows) and _e1 < _ext_max
                           and _rows[_r1 + _e1] >= _soft_thr):
                        _e1 += 1
                    _r0 -= _e0
                    _r1 += _e1
                    _rhh = _r1 - _r0
                    if _rhh > max(30, int(lh * 2.8)):
                        continue
                    _sub = ink[_r0:_r1, :]
                    if float(_sub.mean()) > 0.55:
                        continue
                    try:
                        _nlab, _labs, _stat, _cent = \
                            cv2.connectedComponentsWithStats(
                                _sub.astype(np.uint8), connectivity=8)
                        _letters = 0
                        _bots: List[int] = []
                        for _li in range(1, _nlab):
                            _sx, _sy, _sw, _sh, _sa = \
                                _stat[_li]
                            if _sa < 8:
                                continue
                            if not (3 <= _sh <= max(12.0, lh * 1.6)):
                                continue
                            if _sw <= max(14.0, lh * 1.2):
                                _letters += 1
                                _bots.append(int(_sy + _sh))
                            elif _sw <= max(30.0, lh * 3.5):
                                _letters += 2
                                _bots.append(int(_sy + _sh))
                        if _letters < 5:
                            continue
                        if len(_bots) >= 5:
                            _bstd = float(np.std(_bots))
                            if _bstd > max(6.0, 0.45 * lh):
                                continue
                    except Exception:
                        pass
                    try:
                        _ys, _xs = np.nonzero(_sub)
                    except Exception:
                        continue
                    _ix0, _ix1 = int(_xs.min()), int(_xs.max())
                    if (_ix1 - _ix0) < 30:
                        continue
                    gx0 = max(0, _x0 + _ix0)
                    gy0 = max(0, _b0 + _r0 - 3)
                    gx1 = min(w_img, _x0 + _ix1 + 1)
                    gy1 = min(h_img, _b0 + _r1 + 3)
                    if gx1 - gx0 < 30 or gy1 - gy0 < 8:
                        continue
                    _clipped_edge = (_r0 <= 0 or _r1 >= len(_rows))
                    if not _clipped_edge \
                            and (gy1 - gy0) < max(12, int(round(lh * 0.45))):
                        continue
                    if (gy1 - gy0) < 12:
                        continue
                    _ga = float(max(1, (gx1 - gx0) * (gy1 - gy0)))
                    if any(not (gx1 < c[0] or gx0 > c[2]
                                or gy1 < c[1] or gy0 > c[3])
                           and (min(gx1, c[2]) - max(gx0, c[0]))
                               * (min(gy1, c[3]) - max(gy0, c[1]))
                               >= 0.70 * _ga
                           for c in covered):
                        continue
                    _in_coverF5 = False
                    for _rc in covered:
                        _rix = max(0.0, min(gx1, _rc[2]) - max(gx0, _rc[0]))
                        _riy = max(0.0, min(gy1, _rc[3]) - max(gy0, _rc[1]))
                        if (_rix * _riy) / _ga >= 0.70:
                            _in_coverF5 = True
                            break
                    if _in_coverF5:
                        continue
                    if any(not (gx1 < s[0] or gx0 > s[2]
                                or gy1 < s[1] or gy0 > s[3])
                           and (min(gx1, s[2]) - max(gx0, s[0]))
                               * (min(gy1, s[3]) - max(gy0, s[1]))
                               >= 0.70 * _ga
                           for s in _seen_bands):
                        continue
                    _seen_bands.append((gx0, gy0, gx1, gy1))
                    try:
                        _inkys, _inkxs = np.nonzero(
                            ink[_r0:_r1, :])
                        if _inkys.size >= 12:
                            _gx = _inkxs.astype(np.int32) + _x0
                            _gy = _inkys.astype(np.int32) + _b0
                            _inany = np.zeros(
                                _gx.shape, bool)
                            for _rp in regions:
                                for _rpoly in (
                                        getattr(_rp, "ocr_polys", None)
                                        or []):
                                    try:
                                        _pp3 = np.asarray(
                                            _rpoly,
                                            np.float32).reshape(-1, 2)
                                        _bxa = int(_pp3[:, 0].min())
                                        _bya = int(_pp3[:, 1].min())
                                        _bxb = int(
                                            _pp3[:, 0].max()) + 1
                                        _byb = int(
                                            _pp3[:, 1].max()) + 1
                                        _selb = (
                                            (_gx >= _bxa)
                                            & (_gx < _bxb)
                                            & (_gy >= _bya)
                                            & (_gy < _byb))
                                        if not _selb.any():
                                            continue
                                        _bw = max(
                                            1, _bxb - _bxa)
                                        _bh = max(
                                            1, _byb - _bya)
                                        _pm = np.zeros(
                                            (_bh, _bw), np.uint8)
                                        cv2.fillPoly(
                                            _pm,
                                            [np.rint(
                                                _pp3
                                                - [_bxa,
                                                   _bya]).astype(
                                                np.int32)], 255)
                                        _inany[_selb] |= (
                                            _pm[
                                                _gy[_selb]
                                                - _bya,
                                                _gx[_selb]
                                                - _bxa] > 0)
                                    except Exception:
                                        continue
                                if float(
                                        _inany.mean()) >= 0.55:
                                    break
                            if float(_inany.mean()) >= 0.55:
                                continue
                    except Exception:
                        pass
                    if _orphan_budget <= 0:
                        continue
                    try:
                        _oc = self._ocr_crop(
                            image, (max(0, gx0 - 6), max(0, gy0 - 6),
                                    min(w_img, gx1 + 6), min(h_img, gy1 + 6)),
                            page_cache=page_cache)
                        _orphan_budget -= 1
                        _txt = (_oc[0] or "").strip()
                        _polys = list(_oc[1] or []) if len(_oc) > 1 else []
                    except Exception:
                        _txt, _polys = "", []
                    _lt = sum(1 for _c in _txt
                              if _c.isascii() and _c.isalpha())
                    if not _txt or _lt < 6 \
                            or _lt * 2 < len(_txt.replace(" ", "")):
                        continue
                    try:
                        _ta = 0.0
                        _ca = 0.0
                        for _p2 in _polys:
                            try:
                                _pp2 = np.asarray(
                                    _p2, np.float32).reshape(-1, 2)
                                _pbx0 = float(_pp2[:, 0].min())
                                _pby0 = float(_pp2[:, 1].min())
                                _pbx1 = float(_pp2[:, 0].max())
                                _pby1 = float(_pp2[:, 1].max())
                                _pba = max(1.0, (_pbx1 - _pbx0)
                                           * (_pby1 - _pby0))
                                _pin = 0.0
                                for _c in covered:
                                    _ix = max(
                                        0.0, min(_pbx1, _c[2])
                                        - max(_pbx0, _c[0]))
                                    _iy = max(
                                        0.0, min(_pby1, _c[3])
                                        - max(_pby0, _c[1]))
                                    _pin = max(_pin, (_ix * _iy)
                                               / _pba)
                                _ta += _pba
                                _ca += _pba * min(1.0, _pin)
                            except Exception:
                                continue
                        if _ta > 0.0 and \
                                _ca / _ta >= 0.55:
                            if self.debug:
                                print(f"    [🔍یتیم] یتیمِ بازخوانیِ "
                                      f"متنِ پوشیدهشده رد شد: "
                                      f"{_txt[:44]!r}", flush=True)
                            continue
                    except Exception:
                        pass
                    _boxes = []
                    _polys_ok: List[np.ndarray] = []
                    for _p in (_polys or []):
                        try:
                            _pp = np.asarray(_p, dtype=np.float32).reshape(-1, 2)
                            if (_pp[:, 1].max() - _pp[:, 1].min()) >= 3.0 \
                                    or (_pp[:, 0].max() - _pp[:, 0].min()) >= 3.0:
                                _polys_ok.append(_p)
                                _boxes.append(_pp.astype(np.int32))
                        except Exception:
                            continue
                    _polys = _polys_ok
                    try:
                        if _polys:
                            _pb_all = np.concatenate([
                                np.asarray(_p, dtype=np.float32).reshape(-1, 2)
                                for _p in _polys])
                            _px0 = int(_pb_all[:, 0].min()) - 2
                            _py0 = int(_pb_all[:, 1].min()) - 2
                            _px1 = int(_pb_all[:, 0].max()) + 3
                            _py1 = int(_pb_all[:, 1].max()) + 3
                            if (_px1 - _px0) >= 12 and (_py1 - _py0) >= 8 \
                                    and (_px1 - _px0) * (_py1 - _py0) \
                                    < (gx1 - gx0) * (gy1 - gy0) * 0.9:
                                gx0, gy0 = max(0, _px0), max(0, _py0)
                                gx1 = min(w_img, _px1)
                                gy1 = min(h_img, _py1)
                    except Exception:
                        pass
                    nr = TextRegion(
                        id=_next_id, boxes=_boxes or [np.array(
                            [[gx0, gy0], [gx1, gy0], [gx1, gy1], [gx0, gy1]],
                            dtype=np.int32)],
                        source_text=_txt,
                        rect=(gx0, gy0, gx1 - gx0, gy1 - gy0),
                        kind="dialogue",
                        bubble_style=str(getattr(r, "bubble_style", "normal")
                                         or "normal"),
                        det_class=str(getattr(r, "det_class", "") or ""),
                        ocr_polys=_polys)
                    _next_id += 1
                    rescued.append(nr)
                    covered.append((gx0 - 12, gy0 - 12, gx1 + 12, gy1 + 12))
                    if self.debug:
                        print(f"    [+] نجاتِ خطِ یتیم زیر/بالای "
                              f"({x},{y},{x + rw_},{y + rh_}): {_txt[:56]!r}")
        if rescued:
            regions = list(regions) + rescued
            print(f"    [+] {len(rescued)} خطِ یتیم (همسایهٔ نواحیِ متن) "
                  f"نجات یافت → ترجمه و پاکسازی میشوند")
        return regions

    def _verify_angle_signs(self, image: np.ndarray,
                            regions: List["TextRegion"]) -> None:
        for r in regions:
            ang = MangaTranslator._normalize_angle_deg(
                float(getattr(r, "angle", 0.0) or 0.0))
            r.angle = ang
            _src = str(getattr(r, "angle_src", "") or "")
            if abs(ang) >= 60.0:
                _px_x = getattr(r, "ocr_polys", None) or []
                _txt_x = str(getattr(r, "source_text", "") or "")
                _cjk_x = any(
                    (0x3040 <= ord(_c) <= 0x30FF)
                    or (0x3400 <= ord(_c) <= 0x9FFF)
                    or (0xAC00 <= ord(_c) <= 0xD7AF)
                    for _c in _txt_x)
                _horiz = 0
                _tot = 0
                for _q in _px_x:
                    try:
                        _pp = np.asarray(_q, np.float32).reshape(-1, 2)
                        _pw = float(_pp[:, 0].max() - _pp[:, 0].min())
                        _ph = float(_pp[:, 1].max() - _pp[:, 1].min())
                        if _pw + _ph > 4:
                            _tot += 1
                            if _pw >= _ph * 0.9:
                                _horiz += 1
                    except Exception:
                        continue
                if _tot >= 1 and _horiz >= _tot and not _cjk_x:
                    print(f"    [!] وتوی چرخشِ عمودیِ کاذب [{r.id}]: "
                          f"{ang:+.1f}° → 0.0° (خطوطِ OCR افقیاند)")
                    r.angle = 0.0
                    r.angle_flat_veto = True
                    continue
            if _src == "rot" or abs(ang) >= 85.0:
                continue
            if abs(ang) < 6.0:
                _px = getattr(r, "ocr_polys", None) or []
                _is_vert = self._polys_vertical(_px)
                _txt_v = str(getattr(r, "source_text", "") or "")
                _has_cjk_v = any(
                    (0x3040 <= ord(_c) <= 0x30FF)
                    or (0x3400 <= ord(_c) <= 0x9FFF)
                    or (0xAC00 <= ord(_c) <= 0xD7AF)
                    for _c in _txt_v)
                if _px and not _is_vert and abs(ang) < 3.0:
                    if all(abs(MangaTranslator._poly_long_side_angle(_q)) < 3.0
                           for _q in _px):
                        continue
                try:
                    _vx1 = _vy1 = None
                    if _px and not _is_vert:
                        try:
                            _vp = np.concatenate(
                                [np.asarray(p).reshape(-1, 2) for p in _px])
                            _vx1, _vy1 = float(_vp[:, 0].min()), float(_vp[:, 1].min())
                            _vx2, _vy2 = float(_vp[:, 0].max()), float(_vp[:, 1].max())
                        except Exception:
                            _vx1 = _vy1 = None
                    if _vx1 is None:
                        _vx, _vy, _vw, _vh = [int(v) for v in r.rect]
                        _vx1, _vy1 = float(_vx), float(_vy)
                        _vx2, _vy2 = float(_vx + _vw), float(_vy + _vh)
                    _uy1 = max(0, int(_vy1))
                    _ux1 = max(0, int(_vx1))
                    _ux2 = min(int(image.shape[1]), int(_vx2) + 1)
                    _uy2 = min(int(image.shape[0]), int(_vy2) + 1)
                    if _ux2 - _ux1 >= 40 and _uy2 - _uy1 >= 14:
                        _umk = MangaTranslator._ocr_poly_mask(
                            (_uy2 - _uy1, _ux2 - _ux1), _px,
                            _ux1, _uy1)
                        _ai = MangaTranslator._ink_slant_angle(
                            image[_uy1:_uy2, _ux1:_ux2], _umk)
                        if _ai > 90.0:
                            _ai -= 180.0
                        elif _ai < -90.0:
                            _ai += 180.0
                        if (_is_vert and _has_cjk_v) and abs(_ai) > 45.0:
                            _ai = 0.0
                        _jump_veto_ai = None
                        if not _is_vert and abs(_ai - ang) > 40.0:
                            # Never flip a clearly horizontal multi-line bubble to near-vertical (±60°..90°)
                            if _px and abs(_ai) >= 60.0 and abs(ang) < 10.0:
                                _ai = 0.0
                            else:
                                _jump_veto_ai = _ai
                        if abs(_ai) >= (7.0 if _is_vert else 6.0):
                            _keep_poly = False
                            try:
                                if not _is_vert and _jump_veto_ai:
                                    _sup_j = MangaTranslator._ink_slant_support(
                                        image[_uy1:_uy2, _ux1:_ux2],
                                        _jump_veto_ai, _umk)
                                    if _sup_j is None or _sup_j < 1.30:
                                        _keep_poly = True
                            except Exception:
                                pass
                            try:
                                if not _is_vert and _px:
                                    _pangs = []
                                    for _q in _px:
                                        try:
                                            _va = float(
                                                MangaTranslator._poly_long_side_angle(_q))
                                        except Exception:
                                            _va = 0.0
                                        if abs(_va) >= 3.0:
                                            _pangs.append(_va)
                                    if (_pangs
                                            and len(_pangs) >= max(1, len(_px) - 1)
                                            and abs(_ai) <= 45.0
                                            and float(np.median(_pangs)) * _ai < 0.0):
                                        _sup_ai = MangaTranslator._ink_slant_support(
                                            image[_uy1:_uy2, _ux1:_ux2], _ai, _umk)
                                        if _sup_ai is None or _sup_ai < 1.10:
                                            _keep_poly = True
                            except Exception:
                                _keep_poly = False
                            if _keep_poly:
                                print(f"    [!] وتوی بازیابیِ کجی [{r.id}]: "
                                      f"{ang:+.1f}° ماند — پالیهایِ OCR زاویهٔ "
                                      f"{_ai:+.1f}° را تایید نمیکنند")
                            else:
                                print(f"    [!] بازیابی کجی [{r.id}]: {ang:+.1f}° → "
                                      f"{_ai:+.1f}° (جوهر؛ موتور از دست داده بود)")
                                r.angle = _ai
                except Exception:
                    pass
                continue
            if abs(ang) > 45.0:
                continue
            if str(getattr(r, "angle_src", "") or "") == "poly" \
                    and (getattr(r, "ocr_polys", None) or []):
                try:
                    _p0 = np.asarray(r.ocr_polys[0], dtype=np.float32).reshape(-1, 2)
                    _mr0 = cv2.minAreaRect(_p0)
                    _lmax, _lmin = max(_mr0[1][0], _mr0[1][1]), min(_mr0[1][0], _mr0[1][1])
                    if _lmax >= 2.0 * max(1.0, _lmin):
                        continue
                except Exception:
                    pass
            try:
                x1 = y1 = None
                polys = list(getattr(r, "ocr_polys", None) or [])
                if polys:
                    try:
                        _pa = np.concatenate(
                            [np.asarray(p).reshape(-1, 2) for p in polys])
                        x1, y1 = float(_pa[:, 0].min()), float(_pa[:, 1].min())
                        x2, y2 = float(_pa[:, 0].max()), float(_pa[:, 1].max())
                    except Exception:
                        x1 = y1 = None
                if x1 is None:
                    x, y, w_, h_ = [int(v) for v in r.rect]
                    x1, y1 = max(0, x), max(0, y)
                    x2 = min(int(image.shape[1]), x + max(8, w_))
                    y2 = min(int(image.shape[0]), y + max(8, h_))
                x1, y1 = max(0, int(x1)), max(0, int(y1))
                x2 = min(int(image.shape[1]), int(x2) + 1)
                y2 = min(int(image.shape[0]), int(y2) + 1)
                if x2 - x1 < 40 or y2 - y1 < 14:
                    continue
                _vmk = MangaTranslator._ocr_poly_mask(
                    (y2 - y1, x2 - x1), polys, x1, y1)
                _a_ink, _a_ok = MangaTranslator._ink_slant_measure(
                    image[y1:y2, x1:x2], _vmk)
                if os.environ.get("MANGA_DBG_VERIFY"):
                    print(f"    [dbg-verify] {r.id} ang={ang:+.1f} "
                          f"bbox=({x1},{y1},{x2},{y2}) ok={_a_ok} a={_a_ink:+.1f}")
                if not _a_ok:
                    continue
                if abs(_a_ink) >= 6.0 and (_a_ink > 0.0) != (ang > 0.0):
                    if abs(abs(_a_ink) - abs(ang)) > 15.0:
                        print(f"    [!] وتوی کجیِ ناسازگار [{r.id}]: "
                              f"{ang:+.1f}° ← جوهر {_a_ink:+.1f}° "
                              "(پرشِ فاحش) → 0.0°")
                        r.angle = 0.0
                        r.angle_flat_veto = True
                    else:
                        print(f"    [!] اصلاح علامتِ چرخش [{r.id}]: {ang:+.1f}° → "
                              f"{_a_ink:+.1f}° (راستی‌آزمایی جوهر)")
                        r.angle = _a_ink
                elif abs(_a_ink) < 6.0:
                    _sup = MangaTranslator._ink_slant_support(
                        image[y1:y2, x1:x2], ang, _vmk)
                    if _sup is not None and _sup >= 1.10:
                        if os.environ.get("MANGA_DBG_VERIFY"):
                            print(f"    [dbg-verify] {r.id} ang={ang:+.1f}° "
                                  f"تأییدِ جوهر (پشتیبانی={_sup:.2f}) — "
                                  f"وتو نشد")
                        continue
                    print(f"    [!] حذف کجیِ کاذب [{r.id}]: {ang:+.1f}° → 0.0° "
                          f"(جوهرِ واقعیِ خط مسطح است)")
                    r.angle = 0.0
                    r.angle_flat_veto = True
            except Exception:
                continue

    def _discover_free_text_regions(self, image: np.ndarray,
                                   regions: List["TextRegion"],
                                   relaxed: bool = False) -> List["TextRegion"]:
        try:
            h_img, w_img = image.shape[:2]
        except Exception:
            return []
        if self.ocr is None:
            return []
        try:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        except Exception:
            return []
        _covered: List[Tuple[int, int, int, int]] = []
        for r in regions:
            try:
                rx, ry, rw_, rh_ = [int(v) for v in r.rect]
                _pad_cov = 10 if not relaxed else 4
                _covered.append((rx - _pad_cov, ry - _pad_cov,
                                rx + rw_ + _pad_cov, ry + rh_ + _pad_cov))
            except Exception:
                continue
        try:
            med = float(np.median(gray))
            if med >= 128.0:
                ink = (gray < med - 60.0).astype(np.uint8)
            else:
                ink = (gray > med + 60.0).astype(np.uint8)
        except Exception:
            return []
        try:
            ink = cv2.morphologyEx(
                ink, cv2.MORPH_CLOSE,
                cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3)))
        except Exception:
            pass
        try:
            _nlab, _labs, _stat, _cent = cv2.connectedComponentsWithStats(
                ink, connectivity=8)
        except Exception:
            return []
        _cands: List[Tuple[int, int, int, int, float]] = []
        for _li in range(1, _nlab):
            _sx, _sy, _sw, _sh, _sa = _stat[_li]
            if _sa < 140 or _sw < 14 or _sh < 6:
                continue
            if _sw > w_img * 0.9 or _sh > h_img * 0.9:
                continue
            _bx0, _by0 = int(_sx), int(_sy)
            _bx1, _by1 = int(_sx + _sw), int(_sy + _sh)
            _ga = float(max(1, _sw * _sh))
            _inside = False
            for _c in _covered:
                _ix = max(0, min(_bx1, _c[2]) - max(_bx0, _c[0]))
                _iy = max(0, min(_by1, _c[3]) - max(_by0, _c[1]))
                if (_ix * _iy) / _ga >= 0.35:
                    _inside = True
                    break
            if _inside:
                continue
            _dens = _sa / _ga
            if _dens < 0.12:
                continue
            _cands.append((_bx0, _by0, _bx1, _by1, _dens))
        if not _cands:
            return []
        _cands.sort(key=lambda _b: (_b[1], _b[0]))
        _merged_bands: List[List[int]] = []
        for _b in _cands:
            _placed = False
            for _m in _merged_bands:
                if (_b[0] - 40 < _m[2] and _m[0] - 40 < _b[2]
                        and _b[1] - 26 < _m[3] and _m[1] - 26 < _b[3]):
                    _m[0] = min(_m[0], _b[0]); _m[1] = min(_m[1], _b[1])
                    _m[2] = max(_m[2], _b[2]); _m[3] = max(_m[3], _b[3])
                    _placed = True
                    break
            if not _placed:
                _merged_bands.append([_b[0], _b[1], _b[2], _b[3]])
        out: List[TextRegion] = []
        _budget = 12
        for _mb in _merged_bands:
            if _budget <= 0:
                break
            _gx0, _gy0 = max(0, _mb[0] - 6), max(0, _mb[1] - 6)
            _gx1 = min(w_img, _mb[2] + 6)
            _gy1 = min(h_img, _mb[3] + 6)
            if _gx1 - _gx0 < 24 or _gy1 - _gy0 < 10:
                continue
            try:
                _oc = self._ocr_crop(image, (_gx0, _gy0, _gx1, _gy1))
            except Exception:
                continue
            _txt = str(_oc[0] or "").strip() if _oc else ""
            if not _txt or not source_has_letters(_txt):
                continue
            _polys = list(_oc[1] or []) if _oc and len(_oc) > 1 else []
            _inany = 0.0
            try:
                _ptsF = None
                for _p in _polys:
                    _pp = np.asarray(_p, dtype=np.float32).reshape(-1, 2)
                    if _ptsF is None:
                        _ptsF = _pp
                    else:
                        _ptsF = np.vstack([_ptsF, _pp])
                if _ptsF is not None:
                    _px0 = float(_ptsF[:, 0].min()); _py0 = float(_ptsF[:, 1].min())
                    _px1 = float(_ptsF[:, 0].max()); _py1 = float(_ptsF[:, 1].max())
                    _pa = max(1e-6, (_px1 - _px0) * (_py1 - _py0))
                    for _c in _covered:
                        _ix = max(0.0, min(_px1, _c[2]) - max(_px0, _c[0]))
                        _iy = max(0.0, min(_py1, _c[3]) - max(_py0, _c[1]))
                        _inany = max(_inany, (_ix * _iy) / _pa)
            except Exception:
                _inany = 0.9
            if _inany >= 0.55:
                continue
            _kind = self._classify_text(_txt)
            if _kind == "dialogue":
                _kind = "sfx"
            _boxes = [np.asarray(_p, dtype=np.int32) for _p in _polys] or [
                np.array([[_gx0, _gy0], [_gx1, _gy0],
                          [_gx1, _gy1], [_gx0, _gy1]], dtype=np.int32)]
            out.append(TextRegion(
                id=900100 + len(out),
                boxes=_boxes,
                source_text=_txt,
                rect=(_gx0, _gy0, _gx1 - _gx0, _gy1 - _gy0),
                kind=_kind,
                det_class="text_free",
                ocr_polys=_polys))
            _budget -= 1
        if out and self.debug:
            try:
                print(f"    [SFX] کشفِ متنِ آزاد: {len(out)} ناحیه بیرون از حبابها")
            except Exception:
                pass
        return out

    @staticmethod
    def _is_free_sound_effect(region, image=None):
        """Use script, repetition and visual scale. Leave ordinary dialogue alone."""
        import unicodedata
        if region.kind != "dialogue":
            return False
        raw = unicodedata.normalize("NFKC", region.source_text or "").strip()
        style = getattr(region, "bubble_style", "")
        detached = getattr(region, "det_class", "") == "text_free"
        width = image.shape[1] if image is not None else 0
        x, y, w, h = region.rect
        # A painted scream may be detected as a bubble. Require the drawn
        # lettering to cover a substantial fraction of the panel as well.
        giant = width and w >= .46*width and h >= .22*width
        if not (detached or style == "free_text" or giant):
            return False
        if not raw or len(raw) > 48 or any(c.isdigit() or c in "?。؟" for c in raw):
            return False
        # Keep normal words, sentences, counters and short natural reduplications.
        words = re.findall(r"[^\W\d_]+", raw.casefold())
        if not words or (len(words) > 1 and len(set(words)) > 1
                         and any(len(w) > 1 for w in words)):
            return False
        text = "".join(words)
        if len(text) > 24 or len(text) < 3:
            return False
        stylized = (abs(float(getattr(region, "angle", 0) or 0)) >= 15
                    or "!" in raw or raw.isupper())
        # Small OCR strings on large, irregular artwork (including CJK
        # misread by the Latin recognizer). Do not use capitalization alone.
        if (width and style == "free_text" and len(words) == 1 and len(text) <= 5
                and w >= .24*width and h >= .16*width and w/len(text) >= .31*h
                and not any(c in "!.…" for c in raw)):
            roi = image[max(0,y):y+h:3, max(0,x):x+w:3]
            if roi.size and np.mean(np.min(roi, axis=2) < 225) > .36:
                return True
        if re.search(r"(.)\1{3,}", text):
            return True
        if len(text) <= 9 and re.search(r"(.)\1{2,}", text):
            return stylized or len(set(text)) <= 2
        if re.fullmatch(r"(.{1,4})\1{2,}", text):
            return True
        kana = all("゠" <= c <= "ヿ" for c in text)
        if re.fullmatch(r"(.{2,4})\1", text):
            return kana or (stylized and (giant or "!" in raw or not text.isascii()))
        return kana and len(text) <= 6 and "ー" in text and stylized

    def _discover_sfx_regions(self, image: np.ndarray,
                              regions: List["TextRegion"]) -> List["TextRegion"]:
        try:
            out = self._discover_free_text_regions(image, regions,
                                                   relaxed=True)
        except Exception:
            return []
        return self._merge_sfx_fragments(image, out)

    def _merge_sfx_fragments(self, image: np.ndarray,
                             regions: List["TextRegion"]) -> List["TextRegion"]:
        if not regions:
            return regions
        try:
            h, w = image.shape[:2]
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            med = cv2.medianBlur(gray, 31)
            ink = (np.abs(gray.astype(np.int16) - med.astype(np.int16))
                   > 52).astype(np.uint8) * 255
        except Exception:
            ink = None
        try:
            rs = sorted(regions, key=lambda r: (r.rect[1], r.rect[0]))
            merged: List["TextRegion"] = []
            for r in rs:
                placed = False
                try:
                    x, y, w_, h_ = [int(v) for v in r.rect]
                except Exception:
                    merged.append(r)
                    continue
                for m in merged:
                    try:
                        mx, my, mw, mh = [int(v) for v in m.rect]
                    except Exception:
                        continue
                    if (x - 70 < mx + mw and mx - 70 < x + w_
                            and y - 70 < my + mh and my - 70 < y + h_):
                        nx0, ny0 = min(mx, x), min(my, y)
                        nx1, ny1 = max(mx + mw, x + w_), max(my + mh, y + h_)
                        m.rect = (nx0, ny0, nx1 - nx0, ny1 - ny0)
                        try:
                            m.boxes = list(m.boxes or []) + list(r.boxes or [])
                            m.ocr_polys = (list(m.ocr_polys or [])
                                           + list(r.ocr_polys or []))
                        except Exception:
                            pass
                        try:
                            _t1 = (m.source_text or "").strip()
                            _t2 = (r.source_text or "").strip()
                            if _t2 and _t2 not in _t1:
                                m.source_text = (_t1 + " " + _t2).strip()
                        except Exception:
                            pass
                        placed = True
                        break
                if not placed:
                    merged.append(r)
            if ink is not None:
                for m in merged:
                    try:
                        mx, my, mw, mh = [int(v) for v in m.rect]
                        for _ in range(3):
                            ex0, ey0 = max(0, mx - 80), max(0, my - 80)
                            ex1 = min(w, mx + mw + 80)
                            ey1 = min(h, my + mh + 80)
                            sub = ink[ey0:ey1, ex0:ex1]
                            ys, xs = np.nonzero(sub)
                            if len(xs) < 20:
                                break
                            nx0, ny0 = ex0 + int(xs.min()), ey0 + int(ys.min())
                            nx1 = ex0 + int(xs.max()) + 1
                            ny1 = ey0 + int(ys.max()) + 1
                            if (nx0 == mx and ny0 == my
                                    and nx1 == mx + mw and ny1 == my + mh):
                                break
                            mx, my, mw, mh = nx0, ny0, nx1 - nx0, ny1 - ny0
                        m.rect = (mx, my, mw, mh)
                    except Exception:
                        pass
            return merged
        except Exception:
            return regions

    def _dbg_collect_det_quads(self, image: np.ndarray,
                               regions: List[TextRegion],
                               bubbles: list) -> list:

        _fn = getattr(self.ocr, "det_only", None)
        if not callable(_fn):
            return []
        _bubbles = list(bubbles or [])
        if not _bubbles:
            return []
        try:
            _h, _w = image.shape[:2]
        except Exception:
            return []
        _quads: List[np.ndarray] = []
        _t = time.time()

        def _dbg_one_bubble(_b) -> List[np.ndarray]:
            _out: List[np.ndarray] = []
            try:
                _bx1, _by1, _bx2, _by2 = [int(v) for v in _b[:4]]
                _pad = 8
                _x1 = max(0, _bx1 - _pad)
                _y1 = max(0, _by1 - _pad)
                _x2 = min(_w, _bx2 + _pad)
                _y2 = min(_h, _by2 + _pad)
                if _x2 - _x1 < 8 or _y2 - _y1 < 8:
                    return _out
                _crop = image[_y1:_y2, _x1:_x2]
                if _crop is None or _crop.size == 0:
                    return _out
                _m = max(_crop.shape[:2])
                if _m < 200:
                    _sc = 2.4
                elif _m < 360:
                    _sc = 1.8
                elif _m < 600:
                    _sc = 1.35
                else:
                    _sc = 1.0
                _passes = [(_crop, 1.0)]
                if _sc > 1.01:
                    _passes.append(
                        (cv2.resize(_crop, None, fx=_sc, fy=_sc,
                                    interpolation=cv2.INTER_CUBIC), _sc))
                for _cimg, _cs in _passes:
                    for _q in (_fn(_cimg) or []):
                        try:
                            _qf = np.asarray(
                                _q, dtype=np.float32).reshape(-1, 2).copy()
                            if _cs > 1.01:
                                _qf = _qf / _cs
                            _qf[:, 0] += _x1
                            _qf[:, 1] += _y1
                        except Exception:
                            continue
                        try:
                            _qx1 = float(np.min(_qf[:, 0]))
                            _qy1 = float(np.min(_qf[:, 1]))
                            _qx2 = float(np.max(_qf[:, 0]))
                            _qy2 = float(np.max(_qf[:, 1]))
                            _qa = max(1e-6, (_qx2 - _qx1) * (_qy2 - _qy1))
                            _ix = max(0.0, min(_qx2, float(_bx2))
                                      - max(_qx1, float(_bx1)))
                            _iy = max(0.0, min(_qy2, float(_by2))
                                      - max(_qy1, float(_by1)))
                            if (_ix * _iy) / _qa < 0.5:
                                continue
                            _cx = float(np.mean(_qf[:, 0]))
                            _cy = float(np.mean(_qf[:, 1]))
                            if not (float(_bx1) <= _cx <= float(_bx2)
                                    and float(_by1) <= _cy <= float(_by2)):
                                continue
                            _qf[:, 0] = np.clip(
                                _qf[:, 0], float(_bx1), float(_bx2))
                            _qf[:, 1] = np.clip(
                                _qf[:, 1], float(_by1), float(_by2))
                        except Exception:
                            continue
                        _out.append(_qf)
            except Exception:
                pass
            return _out

        try:
            _nw = max(1, min(4, int(getattr(self, "max_workers", 2) or 2),
                             len(_bubbles)))
            if _nw > 1:
                with ThreadPoolExecutor(max_workers=_nw) as _ex:
                    _per = list(_ex.map(_dbg_one_bubble, _bubbles))
                for _lst in _per:
                    _quads.extend(_lst)
            else:
                for _b in _bubbles:
                    _quads.extend(_dbg_one_bubble(_b))
        except Exception:
            for _b in _bubbles:
                _quads.extend(_dbg_one_bubble(_b))
        try:
            _keep: List[np.ndarray] = []
            _bb = []
            for _q in _quads:
                _bx1_ = float(np.min(_q[:, 0])); _by1_ = float(np.min(_q[:, 1]))
                _bx2_ = float(np.max(_q[:, 0])); _by2_ = float(np.max(_q[:, 1]))
                _dup = False
                for _kb in _bb:
                    _ix = max(0.0, min(_bx2_, _kb[2]) - max(_bx1_, _kb[0]))
                    _iy = max(0.0, min(_by2_, _kb[3]) - max(_by1_, _kb[1]))
                    _inter = _ix * _iy
                    if _inter <= 0:
                        continue
                    _aq = max(1e-6, (_bx2_ - _bx1_) * (_by2_ - _by1_))
                    _bq = max(1e-6, (_kb[2] - _kb[0]) * (_kb[3] - _kb[1]))
                    _iov = _inter / min(_aq, _bq)
                    if _iov >= 0.6:
                        _dup = True
                        break
                if not _dup:
                    _keep.append(_q)
                    _bb.append((_bx1_, _by1_, _bx2_, _by2_))
            _quads = _keep
        except Exception:
            pass
        try:
            _cov = []
            for _r in (regions or []):
                try:
                    _rx, _ry, _rw, _rh = [int(v) for v in _r.rect]
                    _cov.append((_rx, _ry,
                                    _rx + _rw, _ry + _rh))
                except Exception:
                    pass
                for _p in (getattr(_r, "ocr_polys", None) or []):
                    try:
                        _pp = np.asarray(_p, dtype=np.float32).reshape(-1, 2)
                        _cov.append((float(np.min(_pp[:, 0])),
                                        float(np.min(_pp[:, 1])),
                                        float(np.max(_pp[:, 0])),
                                        float(np.max(_pp[:, 1]))))
                    except Exception:
                        continue
            _miss = []
            for _q in _quads:
                try:
                    _qx1_ = float(np.min(_q[:, 0])); _qy1_ = float(np.min(_q[:, 1]))
                    _qx2_ = float(np.max(_q[:, 0])); _qy2_ = float(np.max(_q[:, 1]))
                except Exception:
                    continue
                _hit = False
                for _cb in _cov:
                    _ix = max(0.0, min(_qx2_, _cb[2]) - max(_qx1_, _cb[0]))
                    _iy = max(0.0, min(_qy2_, _cb[3]) - max(_qy1_, _cb[1]))
                    if _ix * _iy <= 0:
                        continue
                    _aq = max(1e-6, (_qx2_ - _qx1_) * (_qy2_ - _qy1_))
                    if (_ix * _iy) / _aq >= 0.35:
                        _hit = True
                        break
                if not _hit:
                    _miss.append((int(_qx1_), int(_qy1_),
                                     int(_qx2_ - _qx1_), int(_qy2_ - _qy1_)))
            if _quads or _miss:
                _ms = ""
                if _miss:
                    _ms = (" | " + str(len(_miss)) + " خط: det دید ولی "
                              "rec/فیلتر نگرفت → " +
                              ", ".join(f"({a},{b} {c}x{d})"
                                        for a, b, c, d in _miss[:8]))
                print(f"    [🔍det] دیباگِ det (آبی): {len(_quads)} جعبهٔ خام"
                      f" در {time.time() - _t:.1f}s{_ms}")
        except Exception:
            pass
        return _quads

    def _rec_rescue_missed_quads(self, image: np.ndarray, rect,
                                 block_rects, cur_polys):
        out: List[Tuple[str, np.ndarray, float]] = []
        try:
            _fn_det = getattr(self.ocr, "det_only", None)
            _fn_rec = getattr(self.ocr, "rec_only", None)
            if not callable(_fn_det) or not callable(_fn_rec):
                return out
            h_img, w_img = image.shape[:2]
            x1, y1, x2, y2 = [int(v) for v in rect[:4]]
            _pad = 8
            _cx1 = max(0, x1 - _pad)
            _cy1 = max(0, y1 - _pad)
            _cx2 = min(w_img, x2 + _pad)
            _cy2 = min(h_img, y2 + _pad)
            if _cx2 - _cx1 < 12 or _cy2 - _cy1 < 12:
                return out
            crop = image[_cy1:_cy2, _cx1:_cx2]
            quads = _fn_det(crop) or []
            if not quads:
                return out
            _own = max(1.0, float((x2 - x1) * (y2 - y1)))
            _cov = []
            for _p in (cur_polys or []):
                try:
                    _pp = np.asarray(_p, dtype=np.float32).reshape(-1, 2)
                    _cov.append((float(_pp[:, 0].min()), float(_pp[:, 1].min()),
                                 float(_pp[:, 0].max()), float(_pp[:, 1].max())))
                except Exception:
                    continue
            for _q in quads:
                try:
                    _qf = np.asarray(_q, dtype=np.float32).reshape(-1, 2).copy()
                    _qf[:, 0] += _cx1
                    _qf[:, 1] += _cy1
                    _qx1 = float(np.min(_qf[:, 0])); _qy1 = float(np.min(_qf[:, 1]))
                    _qx2 = float(np.max(_qf[:, 0])); _qy2 = float(np.max(_qf[:, 1]))
                    _qa = max(1e-6, (_qx2 - _qx1) * (_qy2 - _qy1))
                    _ix = max(0.0, min(_qx2, float(x2)) - max(_qx1, float(x1)))
                    _iy = max(0.0, min(_qy2, float(y2)) - max(_qy1, float(y1)))
                    if (_ix * _iy) / _qa < 0.85:
                        continue
                    _foreign = False
                    for _r in (block_rects or []):
                        try:
                            _ox1, _oy1, _ox2, _oy2 = [float(v) for v in _r[:4]]
                            _oa = max(1.0, (_ox2 - _ox1) * (_oy2 - _oy1))
                            if _oa >= _own:
                                continue
                            _jx = max(0.0, min(_qx2, _ox2) - max(_qx1, _ox1))
                            _jy = max(0.0, min(_qy2, _oy2) - max(_qy1, _oy1))
                            if (_jx * _jy) / _qa >= 0.6:
                                _foreign = True
                                break
                        except Exception:
                            continue
                    if _foreign:
                        continue
                    _hit = False
                    for _cb in _cov:
                        _hx = max(0.0, min(_qx2, _cb[2]) - max(_qx1, _cb[0]))
                        _hy = max(0.0, min(_qy2, _cb[3]) - max(_qy1, _cb[1]))
                        if (_hx * _hy) / _qa >= 0.4:
                            _hit = True
                            break
                    if _hit:
                        continue
                    _pts = _qf.astype(np.float32)
                    _rect = cv2.minAreaRect(_pts)
                    (_rc, _rs, _ra) = _rect
                    if _ra < -45.0:
                        _ra += 90.0
                    elif _ra > 45.0:
                        _ra -= 90.0
                    _rw = max(8.0, _rs[0] if abs(_ra) < 45.0 else _rs[1])
                    _rh = max(8.0, _rs[1] if abs(_ra) < 45.0 else _rs[0])
                except Exception:
                    continue
                try:
                    _poly4 = MangaTranslator._order_quad_pts(_qf)
                    if _poly4 is None:
                        continue
                    _M = cv2.getPerspectiveTransform(
                        _poly4,
                        np.array([[0, 0], [_rw - 1, 0],
                                  [_rw - 1, _rh - 1], [0, _rh - 1]],
                                 dtype=np.float32))
                    strip = cv2.warpPerspective(
                        image, _M, (int(_rw), int(_rh)),
                        flags=cv2.INTER_CUBIC, borderValue=(255, 255, 255))
                    best = None
                    _tries = [strip]
                    if _rh < 56 and _rw >= _rh:
                        _tries.append(cv2.resize(
                            strip, None, fx=2.0, fy=2.0,
                            interpolation=cv2.INTER_CUBIC))
                    if _rh > 1.35 * _rw:
                        _tries = [
                            cv2.rotate(strip, cv2.ROTATE_90_CLOCKWISE),
                            cv2.rotate(strip, cv2.ROTATE_90_COUNTERCLOCKWISE),
                            strip,
                        ]
                    for _st in _tries:
                        _rr = _fn_rec(_st)
                        if _rr is None:
                            continue
                        _t, _s = _rr
                        if not _t or _s < 0.5:
                            continue
                        if best is None or _s > best[1]:
                            best = (_t, _s)
                        if _s >= 0.8:
                            break
                    if best is None:
                        continue
                    _t, _s = best
                    if self._is_non_english_script(_t):
                        continue
                    if _latin_lang(self) and _latin_junk_line(_t, True):
                        continue
                    if not _t.strip():
                        continue
                    out.append((_t.strip(), _poly4.astype(np.int32), float(_s)))
                except Exception:
                    continue
            return out
        except Exception:
            return out

    @staticmethod
    def _order_quad_pts(pts):
        try:
            p = np.asarray(pts, dtype=np.float32).reshape(-1, 2)
            if p.shape[0] != 4:
                return None
            _s = p.sum(axis=1)
            tl = p[int(np.argmin(_s))]
            br = p[int(np.argmax(_s))]
            _d = p[:, 1] - p[:, 0]
            tr = p[int(np.argmin(_d))]
            bl = p[int(np.argmax(_d))]
            return np.array([tl, tr, br, bl], dtype=np.float32)
        except Exception:
            return None

    def _rescue_missed_det_lines(self, image: np.ndarray,
                                 regions: List["TextRegion"],
                                 page_boxes: list) -> List["TextRegion"]:
        if os.environ.get("MANGA_DET_RESCUE", "1") == "0":
            return regions
        _det_fn = getattr(self.ocr, "det_only", None)
        _rec_fn = getattr(self.ocr, "rec_only", None)
        if not callable(_det_fn) or not callable(_rec_fn):
            return regions
        if not regions:
            return regions
        try:
            h_img, w_img = image.shape[:2]
        except Exception:
            return regions
        _boxes = []
        for _b in (page_boxes or []):
            try:
                _bx1, _by1, _bx2, _by2 = float(_b[0]), float(_b[1]), \
                    float(_b[2]), float(_b[3])
                if _bx2 - _bx1 >= 16 and _by2 - _by1 >= 16:
                    _boxes.append((_bx1, _by1, _bx2, _by2))
            except Exception:
                continue
        _other_polys: List[List[np.ndarray]] = []
        for _rg2 in regions:
            try:
                _pl2 = [np.asarray(_p, dtype=np.float32).reshape(-1, 2)
                        for _p in (getattr(_rg2, "ocr_polys", None) or [])
                        if np.asarray(_p).size >= 6]
                _other_polys.append(_pl2)
            except Exception:
                _other_polys.append([])
        _n_rescued = 0
        for _rg in regions:
            try:
                if getattr(_rg, "no_touch", False):
                    continue
                _txt0 = str(getattr(_rg, "source_text", "") or "").strip()
                if not _txt0:
                    continue
                _polys = [np.asarray(_p, dtype=np.float32).reshape(-1, 2)
                          for _p in (getattr(_rg, "ocr_polys", None) or [])
                          if np.asarray(_p).size >= 6]
                if not _polys:
                    continue
                rx, ry, rw, rh = [float(v) for v in _rg.rect[:4]]
                _box = None
                _best_io = -1.0
                for (_bx1, _by1, _bx2, _by2) in _boxes:
                    _ix = max(0.0, min(rx + rw, _bx2) - max(rx, _bx1))
                    _iy = max(0.0, min(ry + rh, _by2) - max(ry, _by1))
                    _io = (_ix * _iy) / max(1e-6, rw * rh)
                    if _io > _best_io:
                        _best_io = _io
                        _box = (_bx1, _by1, _bx2, _by2)
                if _box is None or _best_io < 0.55:
                    _box = (rx, ry, rx + rw, ry + rh)
                _bx1, _by1, _bx2, _by2 = _box
                _pad = 8
                _cx1 = max(0, int(_bx1) - _pad)
                _cy1 = max(0, int(_by1) - _pad)
                _cx2 = min(w_img, int(_bx2) + _pad)
                _cy2 = min(h_img, int(_by2) + _pad)
                if _cx2 - _cx1 < 24 or _cy2 - _cy1 < 24:
                    continue
                _crop = image[_cy1:_cy2, _cx1:_cx2]
                if _crop is None or _crop.size == 0:
                    continue
                try:
                    _skip_det = False
                    _g = cv2.cvtColor(_crop, cv2.COLOR_BGR2GRAY)
                    _inset = 4
                    _off_x, _off_y = _cx1, _cy1
                    if (_g.shape[0] > 2 * _inset + 8
                            and _g.shape[1] > 2 * _inset + 8):
                        _gc = _g[_inset:_g.shape[0] - _inset,
                                 _inset:_g.shape[1] - _inset]
                        _off_x, _off_y = _cx1 + _inset, _cy1 + _inset
                    else:
                        _gc = _g
                    _hist = np.bincount(_gc.ravel() // 16, minlength=16)
                    _b = int(np.argmax(_hist))
                    _bg = float(_b * 16 + 8)
                    _ink = ((np.abs(_gc.astype(np.int32)
                                    - int(round(_bg))) > 34)
                            .astype(np.uint8))
                    if int(_ink.sum()) >= 40:
                        _n2, _lab2, _st2, _ = cv2.connectedComponentsWithStats(
                            _ink, connectivity=8)
                        _border_bad = np.zeros(_n2, bool)
                        _border_bad[0] = True
                        _chh, _cww = _ink.shape
                        for _ci in range(1, _n2):
                            _cx0 = _st2[_ci, cv2.CC_STAT_LEFT]
                            _cy0 = _st2[_ci, cv2.CC_STAT_TOP]
                            _cw2 = _st2[_ci, cv2.CC_STAT_WIDTH]
                            _ch2 = _st2[_ci, cv2.CC_STAT_HEIGHT]
                            if (_cx0 <= 0 or _cy0 <= 0
                                    or _cx0 + _cw2 >= _cww
                                    or _cy0 + _ch2 >= _chh
                                    or _st2[_ci, cv2.CC_STAT_AREA] > 0.3 * _chh * _cww):
                                _border_bad[_ci] = True
                        _ink = _ink.copy()
                        _ink[_border_bad[_lab2]] = 0
                    if int(_ink.sum()) >= 40:
                        _pm = np.zeros(_gc.shape, np.uint8)
                        for _p2 in _polys:
                            _pp2 = np.asarray(_p2, dtype=np.float32) \
                                .reshape(-1, 2).copy()
                            _pp2[:, 0] -= _off_x
                            _pp2[:, 1] -= _off_y
                            cv2.fillPoly(_pm, [np.round(_pp2)
                                               .astype(np.int32)], 255)
                        _cov = float((_ink & (_pm > 0)).sum()) \
                            / float(_ink.sum())
                        if _cov >= 0.88:
                            _ys_i = np.flatnonzero(_ink.any(axis=1))
                            _ys_p = np.flatnonzero((_pm > 0).any(axis=1))
                            if len(_ys_i) and len(_ys_p):
                                if (_ys_p[0] <= _ys_i[0] + 10
                                        and _ys_p[-1] >= _ys_i[-1] - 10):
                                    _skip_det = True
                    else:
                        _skip_det = False
                    if _skip_det:
                        continue
                except Exception:
                    pass
                _quads = []
                for _cimg, _cs in ((_crop, 1.0),):
                    for _q in (_det_fn(_cimg) or []):
                        try:
                            _qf = np.asarray(_q, dtype=np.float32) \
                                .reshape(-1, 2).copy()
                            if _cs > 1.01:
                                _qf = _qf / _cs
                            _qf[:, 0] += _cx1
                            _qf[:, 1] += _cy1
                            _quads.append(_qf)
                        except Exception:
                            continue
                if not _quads and max(_crop.shape[:2]) < 420:
                    try:
                        _sc = 2.0
                        _up = cv2.resize(_crop, None, fx=_sc, fy=_sc,
                                         interpolation=cv2.INTER_CUBIC)
                        for _q in (_det_fn(_up) or []):
                            try:
                                _qf = np.asarray(_q, dtype=np.float32) \
                                    .reshape(-1, 2).copy() / _sc
                                _qf[:, 0] += _cx1
                                _qf[:, 1] += _cy1
                                _quads.append(_qf)
                            except Exception:
                                continue
                    except Exception:
                        pass
                if not _quads:
                    continue
                _adds = []
                _rg_idx = -1
                try:
                    _rg_idx = regions.index(_rg)
                except Exception:
                    _rg_idx = -1
                for _qf in _quads:
                    try:
                        _qx1 = float(_qf[:, 0].min())
                        _qy1 = float(_qf[:, 1].min())
                        _qx2 = float(_qf[:, 0].max())
                        _qy2 = float(_qf[:, 1].max())
                        _qa = max(1e-6, (_qx2 - _qx1) * (_qy2 - _qy1))
                        _ix = max(0.0, min(_qx2, _bx2) - max(_qx1, _bx1))
                        _iy = max(0.0, min(_qy2, _by2) - max(_qy1, _by1))
                        if (_ix * _iy) / _qa < 0.55:
                            continue
                        _qcx = float(_qf[:, 0].mean())
                        _qcy = float(_qf[:, 1].mean())
                        if not (_bx1 - 2.0 <= _qcx <= _bx2 + 2.0
                                and _by1 - 2.0 <= _qcy <= _by2 + 2.0):
                            continue
                        _foreign = False
                        for (_ox1, _oy1, _ox2, _oy2) in _boxes:
                            if (_ox1, _oy1, _ox2, _oy2) == _box:
                                continue
                            if (_ox1 + 3.0) <= _qcx <= (_ox2 - 3.0) \
                                    and (_oy1 + 3.0) <= _qcy <= (_oy2 - 3.0):
                                _ix2 = max(0.0, min(_qx2, _ox2)
                                           - max(_qx1, _ox1))
                                _iy2 = max(0.0, min(_qy2, _oy2)
                                           - max(_qy1, _oy1))
                                if (_ix2 * _iy2) / _qa > \
                                        (_ix * _iy) / _qa + 0.10:
                                    _foreign = True
                                    break
                        if _foreign:
                            continue
                        _rix = max(0.0, min(_qx2, rx + rw)
                                   - max(_qx1, rx))
                        _riy = max(0.0, min(_qy2, ry + rh)
                                   - max(_qy1, ry))
                        if (_rix * _riy) / _qa < 0.30:
                            continue
                        _covered = False
                        for _pp in _polys:
                            try:
                                _px1 = float(_pp[:, 0].min())
                                _py1 = float(_pp[:, 1].min())
                                _px2 = float(_pp[:, 0].max())
                                _py2 = float(_pp[:, 1].max())
                                _ix3 = max(0.0, min(_qx2, _px2 + 3.0)
                                           - max(_qx1, _px1 - 3.0))
                                _iy3 = max(0.0, min(_qy2, _py2 + 3.0)
                                           - max(_qy1, _py1 - 3.0))
                                if (_ix3 * _iy3) / _qa >= 0.45:
                                    _covered = True
                                    break
                            except Exception:
                                continue
                        if _covered:
                            continue
                        for _ad in _adds:
                            try:
                                _ax1 = float(_ad[1][:, 0].min())
                                _ay1 = float(_ad[1][:, 1].min())
                                _ax2 = float(_ad[1][:, 0].max())
                                _ay2 = float(_ad[1][:, 1].max())
                                _ix4 = max(0.0, min(_qx2, _ax2)
                                           - max(_qx1, _ax1))
                                _iy4 = max(0.0, min(_qy2, _ay2)
                                           - max(_qy1, _ay1))
                                if (_ix4 * _iy4) / _qa >= 0.45:
                                    _covered = True
                                    break
                            except Exception:
                                continue
                        if _covered:
                            continue
                        for _oi, _opl in enumerate(_other_polys):
                            if _oi == _rg_idx:
                                continue
                            _cov2 = False
                            for _pp2 in _opl:
                                try:
                                    _px1b = float(_pp2[:, 0].min())
                                    _py1b = float(_pp2[:, 1].min())
                                    _px2b = float(_pp2[:, 0].max())
                                    _py2b = float(_pp2[:, 1].max())
                                    _ix5 = max(0.0, min(_qx2, _px2b + 3.0)
                                               - max(_qx1, _px1b - 3.0))
                                    _iy5 = max(0.0, min(_qy2, _py2b + 3.0)
                                               - max(_qy1, _py1b - 3.0))
                                    if (_ix5 * _iy5) / _qa >= 0.45:
                                        _cov2 = True
                                        break
                                except Exception:
                                    continue
                            if _cov2:
                                _covered = True
                                break
                        if _covered:
                            continue
                        _lx1 = max(0, int(_qx1) - 4)
                        _ly1 = max(0, int(_qy1) - 3)
                        _lx2 = min(w_img, int(_qx2) + 5)
                        _ly2 = min(h_img, int(_qy2) + 4)
                        if _lx2 - _lx1 < 10 or _ly2 - _ly1 < 7:
                            continue
                        _lc = image[_ly1:_ly2, _lx1:_lx2]
                        if _lc is None or _lc.size == 0:
                            continue
                        _rr = None
                        try:
                            _ch_, _cw_ = _lc.shape[:2]
                            if _ch_ > 1.35 * _cw_ and _cw_ >= 10:
                                _rr = _rec_fn(cv2.rotate(
                                    _lc, cv2.ROTATE_90_CLOCKWISE))
                                _rr2 = _rec_fn(cv2.rotate(
                                    _lc, cv2.ROTATE_90_COUNTERCLOCKWISE))
                                if not _rr or (
                                        _rr2 and float(_rr2[1]) >
                                        float(_rr[1])):
                                    _rr = _rr2
                            elif _ch_ < 56 and _cw_ >= _ch_:
                                _rr = _rec_fn(cv2.resize(
                                    _lc, None, fx=2.0, fy=2.0,
                                    interpolation=cv2.INTER_CUBIC))
                        except Exception:
                            _rr = None
                        if not _rr:
                            _rr = _rec_fn(_lc)
                        if not _rr:
                            continue
                        _rt = str(_rr[0]).strip()
                        _rc = float(_rr[1]) if len(_rr) > 1 else 0.0
                        if not _rt:
                            continue
                        _vis_n = len(re.sub(r"\s+", "", _rt))
                        _conf_min = 0.40 if _vis_n <= 6 else 0.55
                        if _rc < _conf_min:
                            continue
                        try:
                            if bool(self._is_non_english_script(_rt)):
                                continue
                            _ne_short = False
                        except Exception:
                            _ne_short = False
                        try:
                            if not _ne_short and _latin_lang(self) \
                                    and _latin_junk_line(_rt, True):
                                continue
                        except Exception:
                            pass
                        _lt_n = sum(1 for _c in _rt
                                    if _c.isascii() and _c.isalpha())
                        _cjk_n = sum(
                            1 for _c in _rt
                            if (0x3040 <= ord(_c) <= 0x30FF)
                            or (0x3400 <= ord(_c) <= 0x9FFF)
                            or (0xAC00 <= ord(_c) <= 0xD7AF))
                        if (_lt_n + _cjk_n) < 2:
                            continue
                        _lpoly = np.array(
                            [[_lx1, _ly1], [_lx2, _ly1],
                             [_lx2, _ly2], [_lx1, _ly2]],
                            dtype=np.int32)
                        _adds.append((_rt, _lpoly.astype(np.float32)))
                    except Exception:
                        continue
                if not _adds:
                    continue
                try:
                    _vert = self._polys_vertical(
                        [p.astype(np.int32) for p in _polys])
                except Exception:
                    _vert = False
                _top = []
                _bot = []
                for (_rt, _lp) in _adds:
                    _qcy = float(_lp[:, 1].mean())
                    _qcx = float(_lp[:, 0].mean())
                    if _vert:
                        _ref = min(float(p[:, 0].mean()) for p in _polys)
                        if _qcx < _ref:
                            _top.append((_rt, _lp))
                        else:
                            _bot.append((_rt, _lp))
                    else:
                        _ref = min(float(p[:, 1].mean()) for p in _polys)
                        if _qcy < _ref:
                            _top.append((_rt, _lp))
                        else:
                            _bot.append((_rt, _lp))
                _new_polys = list(getattr(_rg, "ocr_polys", None) or [])
                _pre_txt = " ".join(_t for (_t, _p) in _top).strip()
                _post_txt = " ".join(_t for (_t, _p) in _bot).strip()
                _new_txt = " ".join(
                    _p2 for _p2 in (_pre_txt, _txt0, _post_txt)
                    if _p2).strip()
                for (_rt, _lp) in (_top + _bot):
                    _new_polys.append(_lp.astype(np.int32))
                _rg.source_text = re.sub(r"\s{2,}", " ", _new_txt)
                _rg.ocr_polys = _new_polys
                try:
                    _nx0 = min(rx, min(float(p[:, 0].min())
                                       for p in _new_polys))
                    _ny0 = min(ry, min(float(p[:, 1].min())
                                       for p in _new_polys))
                    _nx1 = max(rx + rw, max(float(p[:, 0].max())
                                            for p in _new_polys) + 1)
                    _ny1 = max(ry + rh, max(float(p[:, 1].max())
                                            for p in _new_polys) + 1)
                    _rg.rect = (int(_nx0), int(_ny0),
                                int(_nx1 - _nx0), int(_ny1 - _ny0))
                except Exception:
                    pass
                _n_rescued += len(_adds)
                try:
                    print(f"    [✓] نجاتِ خطِ جامانده: «{_new_txt[:60]}» "
                          f"→ ناحیهٔ {_rg.id}", flush=True)
                except Exception:
                    pass
            except Exception:
                continue
        if _n_rescued:
            try:
                print(f"[*] {_n_rescued} خطِ جاماندهٔ paddle det به نواحی "
                      f"برگشت (قرارداد: هر خطِ det حساب شود)", flush=True)
            except Exception:
                pass
        return regions

    @staticmethod
    def _panel_line_quads(image, regions):
        """Recover aligned light lettering adjacent to a detected HUD heading."""
        height, width = image.shape[:2]
        seen = []
        for r in regions:
            if r.kind != "dialogue" or getattr(r, "no_touch", False):
                continue
            x, y, w, h = map(int, r.rect)
            if w < 100 or w < 3 * h or h < 12 or w > 1600:
                continue
            if any(a <= x + w // 2 < b and c <= y + h // 2 < d for a, b, c, d in seen):
                continue
            patch = image[max(0, y) : y + h : 3, max(0, x) : x + w : 3]
            if (
                not patch.size
                or (np.ptp(patch, axis=2) > 55).mean() < 0.48
                or (patch.min(axis=2) > 190).mean() < 0.04
            ):
                continue
            # Search a limited strip next to an existing anchor, never the entire page.
            l, t = max(0, x - w // 10), max(0, y - min(900, w))
            right, bottom = min(width, x + w + w // 8), min(height, y + h + min(900, w))
            tile = image[t:bottom, l:right]
            white = cv2.inRange(tile, (190, 190, 190), (255, 255, 255))
            _, _, stats, _ = cv2.connectedComponentsWithStats(white)
            glyphs = [
                (a, b, c, d)
                for a, b, c, d, n in stats[1:].tolist()
                if 9 <= d <= min(100, h * 1.4) and 2 <= c <= d * 1.3 and n >= 0.12 * c * d
            ]
            rows = []
            for a, b, c, d in sorted(glyphs, key=lambda g: g[1] + g[3] / 2):
                if not rows or abs(b + d / 2 - rows[-1][0]) > 0.28 * d:
                    rows.append((b + d / 2, []))
                rows[-1][1].append((a, b, c, d))
            candidates = []
            for cy, chars in rows:
                if len(chars) < 4:
                    continue
                chars.sort()
                mh = float(np.median([g[3] for g in chars]))
                if sum(0.78 * mh <= g[3] <= 1.24 * mh for g in chars) < 0.75 * len(chars):
                    continue
                if any(v[0] - u[0] - u[2] > 1.25 * mh for u, v in zip(chars, chars[1:])):
                    continue
                # Exclude a separate triangular list marker from the OCR/erase area.
                a, b, c, d = chars[0]
                bullet = False
                if c >= 0.70 * d and chars[1][0] - a - c > 0.18 * d:
                    cols = (white[b : b + d, a : a + c] > 0).sum(axis=0)
                    if cols[: c // 3].mean() > 2 * cols[-(c // 3) :].mean():
                        bullet = True
                        chars = chars[1:]
                x0 = chars[0][0]
                x1 = chars[-1][0] + chars[-1][2]
                y0 = min(g[1] for g in chars)
                y1 = max(g[1] + g[3] for g in chars)
                if x1 - x0 < 2 * mh or (np.ptp(tile[y0:y1:2, x0:x1:2], axis=2) > 45).mean() < 0.28:
                    continue
                candidates.append((l + x0, t + y0, l + x1, t + y1, mh, bullet))
            for a, b, c, d, mh, bullet in candidates:
                peers = [
                    row
                    for row in candidates
                    if abs(row[0] - a) < 2 * mh
                    and abs(row[1] - b) < 5 * mh
                    and 0.72 * mh <= row[4] <= 1.34 * mh
                ]
                if len(peers) < 3:
                    continue
                left, end = max(0, a - 2), min(width, c + int(0.32 * mh))
                yield np.array(
                    [[left, b - 1], [end, b - 1], [end, d + 1], [left, d + 1]], np.float32
                ), bullet
            if candidates:
                seen.append((l, right, t, bottom))

    def _page_det_gap_pass(self, image: np.ndarray,
                           regions: List[TextRegion],
                           page_boxes: list) -> List[TextRegion]:
        _mode = os.environ.get("MANGA_PAGE_DET_RESCUE", "auto").strip().lower()
        original_regions = regions
        panel_only = _mode == "auto" and (
            _on_android() or self._ocr_gpu_active() or
            any(r.kind == "dialogue" and source_has_letters(r.source_text) for r in regions))
        if _mode not in ("auto", "1", "on", "true", "yes", "force", "all"):
            return []
        _fn_det = getattr(self.ocr, "det_only", None)
        _fn_rec = getattr(self.ocr, "rec_only", None)
        if not callable(_fn_det) or not callable(_fn_rec):
            return []
        h_img, w_img = image.shape[:2]
        _t0 = time.time()
        _blocks: List[Tuple[float, float, float, float]] = []
        if _mode == "auto":
            regions = [r for r in regions if r.kind != "junk"]
        for _rg in regions:
            try:
                _rx, _ry, _rw2, _rh2 = [float(v) for v in _rg.rect[:4]]
                _blocks.append((_rx, _ry, _rx + _rw2, _ry + _rh2))
            except Exception:
                continue

        _polys: List[np.ndarray] = []
        for _rg in regions:
            try:
                _polys.extend(
                    np.asarray(_p, dtype=np.float32).reshape(-1, 2)
                    for _p in (getattr(_rg, "ocr_polys", None) or [])
                    if np.asarray(_p).size >= 6)
            except Exception:
                continue

        def _covered(qx1, qy1, qx2, qy2, qa) -> bool:
            for _r in _blocks:
                try:
                    _ix = max(0.0, min(qx2, _r[2]) - max(qx1, _r[0]))
                    _iy = max(0.0, min(qy2, _r[3]) - max(qy1, _r[1]))
                    if (_ix * _iy) / qa >= 0.55:
                        return True
                except Exception:
                    continue
            for _p in _polys:
                try:
                    _px1 = float(_p[:, 0].min()) - 3.0
                    _py1 = float(_p[:, 1].min()) - 3.0
                    _px2 = float(_p[:, 0].max()) + 3.0
                    _py2 = float(_p[:, 1].max()) + 3.0
                    _ix = max(0.0, min(qx2, _px2) - max(qx1, _px1))
                    _iy = max(0.0, min(qy2, _py2) - max(qy1, _py1))
                    if (_ix * _iy) / qa >= 0.45:
                        return True
                except Exception:
                    continue
            return False

        bands: List[Tuple[int, int]] = []
        if panel_only:
            bands = []
        elif h_img <= 1400:
            bands.append((0, h_img))
        else:
            _chunk = 1120 if (h_img <= 6400
                              or _mode in ("auto", "force", "all")) else 2240
            _ov = 160
            _yy = 0
            while True:
                _y2 = min(h_img, _yy + _chunk)
                bands.append((_yy, _y2))
                if _y2 >= h_img:
                    break
                _yy = _y2 - _ov

        panel_rows = list(self._panel_line_quads(image, regions)) if panel_only else []
        # A coarse detector box can enclose several list rows even if OCR read
        # just one. Rebuild such a block only when every row is recovered.
        starts = {id(q) for q, bullet in panel_rows if bullet}
        rebuild = []
        retry = set()
        for reg in regions if panel_rows else ():
            if reg.kind != "dialogue" or getattr(reg, "no_touch", False):
                continue
            x, y, w, h = reg.rect
            inside = [
                q
                for q, _ in panel_rows
                if x <= q[:, 0].mean() <= x + w and y <= q[:, 1].mean() <= y + h
            ]
            if not inside:
                continue
            if len(inside) > 1 and any(id(q) in starts for q in inside):
                rebuild.append(reg)
                retry.update(map(id, inside))
        recovered = set()
        quads = [q for q, _ in panel_rows]
        _gap_skip_n = 0
        for _by1, _by2 in bands:
            _raise_if_stop()
            try:
                _band = image[_by1:_by2]
                if not RTDetrV2ONNXDetector._tile_has_content(_band):
                    continue
                if _mode not in ("force", "all"):
                    _ba = float(max(1, (_by2 - _by1) * w_img))
                    _bcov = 0.0
                    for _r in _blocks:
                        try:
                            _ix = max(0.0, min(float(_by2), _r[3])
                                      - max(float(_by1), _r[1]))
                            if _ix <= 0.0:
                                continue
                            _iy = (min(float(w_img), _r[2])
                                   - max(0.0, _r[0]))
                            _bcov += max(0.0, _ix * min(float(w_img), _iy))
                        except Exception:
                            continue
                    if _ba > 0 and _bcov / _ba >= 0.78:
                        _gap_skip_n += 1
                        continue
                for _q in (_fn_det(_band) or []):
                    try:
                        _qf = np.asarray(_q, dtype=np.float32) \
                            .reshape(-1, 2).copy()
                        _qf[:, 1] += _by1
                        quads.append(_qf)
                    except Exception:
                        continue
            except Exception:
                continue
        if _gap_skip_n and self.debug:
            print(f"    [👁] detِ صفحه: {_gap_skip_n} بندِ پوشیده → رد شد")
        if not quads:
            return []

        out: List[TextRegion] = []
        for _qf in quads:
            try:
                _qx1 = float(_qf[:, 0].min())
                _qy1 = float(_qf[:, 1].min())
                _qx2 = float(_qf[:, 0].max())
                _qy2 = float(_qf[:, 1].max())
                if _qx2 - _qx1 < 10 or _qy2 - _qy1 < 8:
                    continue
                _qa = max(1e-6, (_qx2 - _qx1) * (_qy2 - _qy1))
                if id(_qf) not in retry and _covered(_qx1, _qy1, _qx2, _qy2, _qa):
                    continue
                _lx1 = max(0, int(_qx1) - 3)
                _ly1 = max(0, int(_qy1) - 3)
                _lx2 = min(w_img, int(_qx2) + 4)
                _ly2 = min(h_img, int(_qy2) + 4)
                if _lx2 - _lx1 < 10 or _ly2 - _ly1 < 8:
                    continue
                _lc = image[_ly1:_ly2, _lx1:_lx2]
                if _lc is None or _lc.size == 0:
                    continue
                _tries = [_lc]
                if panel_only and _lc.shape[1] > 1.6*_lc.shape[0]:
                    _tries.insert(0, cv2.resize(_lc, None, fx=1.6, fy=1, interpolation=cv2.INTER_CUBIC))
                try:
                    _ch_, _cw_ = _lc.shape[:2]
                    if _ch_ > 1.35 * _cw_ and _cw_ >= 10:
                        _tries = [
                            cv2.rotate(_lc, cv2.ROTATE_90_CLOCKWISE),
                            cv2.rotate(_lc, cv2.ROTATE_90_COUNTERCLOCKWISE),
                        ]
                    elif _ch_ < 56 and _cw_ >= _ch_:
                        _tries.append(cv2.resize(
                            _lc, None, fx=2.0, fy=2.0,
                            interpolation=cv2.INTER_CUBIC))
                except Exception:
                    pass
                best = None
                for _st in _tries:
                    try:
                        _rr = _fn_rec(_st)
                    except Exception:
                        _rr = None
                    if not _rr:
                        continue
                    if len(_rr) < 2 or not _rr[0] or float(_rr[1]) < 0.45:
                        continue
                    if best is None or float(_rr[1]) > best[1]:
                        best = (str(_rr[0]).strip(), float(_rr[1]))
                    if best[1] >= 0.8:
                        break
                if best is None:
                    continue
                _rt, _rc = best
                if not _rt:
                    continue
                _vis = re.sub(r"\s+", "", _rt)
                _conf_min = 0.40 if len(_vis) <= 6 else 0.55
                if _rc < (.76 if panel_only else _conf_min):
                    continue
                try:
                    if bool(self._is_non_english_script(_rt)):
                        continue
                except Exception:
                    pass
                try:
                    if _latin_lang(self) and _latin_junk_line(_rt, True):
                        continue
                except Exception:
                    pass
                _lt_n = sum(1 for _c in _rt
                            if _c.isascii() and _c.isalpha())
                _cjk_n = sum(
                    1 for _c in _rt
                    if (0x3040 <= ord(_c) <= 0x30FF)
                    or (0x3400 <= ord(_c) <= 0x9FFF)
                    or (0xAC00 <= ord(_c) <= 0xD7AF))
                if (_lt_n + _cjk_n) < 2:
                    continue
                _poly = np.array(
                    [[_lx1, _ly1], [_lx2, _ly1],
                     [_lx2, _ly2], [_lx1, _ly2]],
                    dtype=np.int32)
                _dup = False
                for _pr in out:
                    try:
                        if _pr.source_text == _rt:
                            _ax1, _ay1, _aw, _ah = [float(v)
                                                     for v in _pr.rect[:4]]
                            _ax2, _ay2 = _ax1 + _aw, _ay1 + _ah
                            _ix = max(0.0, min(_lx2, _ax2)
                                      - max(_lx1, _ax1))
                            _iy = max(0.0, min(_ly2, _ay2)
                                      - max(_ly1, _ay1))
                            if (_ix * _iy) / _qa >= 0.45:
                                _dup = True
                                break
                    except Exception:
                        continue
                if _dup:
                    continue
                _kind = "dialogue"
                try:
                    _kind = self._classify_text(_rt)
                except Exception:
                    _kind = "dialogue"
                try:
                    if _kind == "dialogue" \
                            and MangaTranslator._is_watermark_text(_rt):
                        _scrub = MangaTranslator._strip_watermark_tokens(_rt)
                        if _scrub and self._classify_text(_scrub) == "dialogue":
                            _rt = _scrub
                        else:
                            _kind = "promo"
                except Exception:
                    pass
                _reg = TextRegion(
                    id=-1,
                    boxes=[_poly],
                    source_text=_rt,
                    rect=(int(_lx1), int(_ly1),
                          int(_lx2 - _lx1), int(_ly2 - _ly1)),
                    kind=_kind,
                    ocr_polys=[_qf.astype(np.int32)],
                    det_class="text_free",
                )
                _reg.ocr_score = float(_rc)
                if panel_only:
                    if _kind != "dialogue":
                        continue
                    recovered.add(id(_qf))
                    _reg.bubble_style = "system"
                    _reg.panel_start = id(_qf) in starts
                    _reg.panel_light = True
                    _reg.panel_retry = id(_qf) in retry
                out.append(_reg)
            except Exception:
                continue
        if rebuild:
            if retry <= recovered:
                replaced = {id(r) for r in rebuild}
                original_regions[:] = [r for r in original_regions if id(r) not in replaced]
            else:
                out = [r for r in out if not getattr(r, "panel_retry", False)]
        if out and panel_only:
            # Keep wrapped lines in one translation unit, with separate erase polygons.
            grouped = []
            for row in out:
                last = grouped[-1] if grouped else None
                if last and last.panel_start and not row.panel_start:
                    ax, ay, aw, ah = last.rect
                    bx, by, bw, bh = row.rect
                    if (
                        -0.15 * bh <= by - ay - ah <= 0.55 * bh
                        and ax - 2 * bh <= bx <= ax + bh // 3
                        and ah < 5 * bh
                    ):
                        last.source_text += " " + row.source_text
                        last.boxes.extend(row.boxes)
                        last.ocr_polys.extend(row.ocr_polys)
                        last.rect = (
                            min(ax, bx),
                            ay,
                            max(ax + aw, bx + bw) - min(ax, bx),
                            by + bh - ay,
                        )
                        continue
                grouped.append(row)
            out = grouped
        if out:
            try:
                print(
                    f"    [👁] detِ صفحه: {len(quads)} خط دیده شد، "
                    f"{len(out)} خطِ بیرونِ حباب‌ها برگشت "
                    f"({time.time() - _t0:.1f}s)",
                    flush=True,
                )
            except Exception:
                pass
        return out

    def _isolated_arc(self, image):
        rec = getattr(self.ocr, "rec_only", None)
        if not callable(rec) or np.mean(image[::6, ::6, 1] < 242) > .05:
            return None
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        n, _, stats, _ = cv2.connectedComponentsWithStats(cv2.inRange(gray, 0, 185))
        if not 7 <= n <= 70:
            return None
        x, y, w, h, _ = stats[1:].T
        mh = float(np.median(h))
        if mh < 10 or min(h) < .45 * mh or max(h) > 2 * mh or max(w) > 2.5 * mh:
            return None


        u, v = x + w / 2, y + h / 2
        cx, cy, _ = np.linalg.lstsq(
            np.column_stack([2*u, 2*v, np.ones_like(u)]), u*u + v*v, rcond=None)[0]
        radii = np.hypot(u-cx, v-cy)
        radius = np.median(radii)
        if not (3 * mh < radius < 45 * mh and np.max(abs(radii-radius)) < .22 * mh):
            return None
        sign = 1 if np.mean(v) > cy else -1
        angles = np.arctan2(u-cx, sign*(v-cy))
        if max(abs(angles)) > 1.25 or np.ptp(angles) < .45:
            return None
        start = min(angles - w/(2*radius)) - .25*mh/radius
        stop = max(angles + w/(2*radius)) + .25*mh/radius
        theta = np.linspace(start, stop, max(2, round(radius*(stop-start))))
        radial = radius + sign*np.linspace(-.75*mh, .75*mh, round(1.5*mh))[:, None]
        strip = cv2.remap(image, (cx + radial*np.sin(theta)).astype(np.float32),
                          (cy + sign*radial*np.cos(theta)).astype(np.float32),
                          cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        try:
            result = rec(strip)
        except JobCancelled:
            raise
        except Exception:
            return None
        if not result or not result[0] or float(result[1]) < .88:
            return None
        x0, y0, x1, y1 = map(int, (min(x), min(y), max(x+w), max(y+h)))
        poly = np.array([[x0,y0],[x1,y0],[x1,y1],[x0,y1]], np.int32)
        return TextRegion(id=0, boxes=[poly], source_text=str(result[0]).strip(),
                          rect=(x0, y0, x1-x0, y1-y0), kind="dialogue",
                          ocr_polys=[poly], det_class="text_free")

    def _retry_outline_ocr(self, image, region):
        """Reread a short tilted caption only when a bright outline encloses ink."""
        rec = getattr(self.ocr, "rec_only", None)
        x, y, w, h = map(int, region.rect)
        if not callable(rec) or min(x, y) < 0 or not (30 <= h < w <= 520):
            return
        crop = image[y:y+h, x:x+w]
        if crop.shape[:2] != (h, w):
            return
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        if np.mean(gray < 110) < .4 or np.mean(gray > 215) < .14:
            return
        core = self._cc_polys_mask(h, w, region.ocr_polys, x, y, grow=2)
        if self._cc_outlined_words(gray, core, (0, 0, w, h)) is None:
            return
        contours, _ = cv2.findContours(cv2.inRange(gray, 190, 255),
                                       cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        inside = cv2.drawContours(np.zeros_like(gray), contours, -1, 255, -1)
        page = crop.copy()
        page[inside == 0] = 255
        angle = float(region.angle)
        # Look for a real valley between two rows after deskewing. A single
        # detected polygon can otherwise return only the second line.
        best = None
        for deg in (angle, angle - 3, angle + 3):
            mat = cv2.getRotationMatrix2D((w/2, h/2), deg, 1)
            flat = cv2.warpAffine(page, mat, (w, h), borderValue=(255, 255, 255))
            ink = np.count_nonzero(flat[:, :, 1] < 110, axis=1)
            cut = h//3 + int(ink[h//3:2*h//3].argmin())
            peak = min(ink[:cut].max(), ink[cut:].max())
            if peak > .1*w and ink[cut] <= .05*peak:
                value = float(ink[cut]) / peak
                if best is None or value < best[0]:
                    best = value, flat, cut
            if deg == angle:
                single = flat
        if best is None and getattr(region, "ocr_score", 1.) >= .80:
            return
        if best is None:
            chunks = [single]
        else:
            _, flat, cut = best
            # Leave a white margin at the split for the recognizer.
            chunks = [cv2.copyMakeBorder(part, 4, 4, 0, 0, cv2.BORDER_CONSTANT,
                                         value=(255, 255, 255))
                      for part in np.split(flat, [cut])]
        words = [rec(part) for part in chunks]
        if any(not item or item[1] < .80 or not source_has_letters(item[0]) for item in words):
            return
        lines = [str(item[0]).strip() for item in words]
        def norm(s):
            return re.sub('[^a-z]', '', s.lower())
        original = norm(region.source_text)
        if len(original) < 2 or original not in [norm(line) for line in lines]:
            return
        if any(score < .86 and (len(words) == 1 or norm(line) != original)
               for line, score in words):
            return
        region.source_text = ' '.join(lines)
        region.ocr_score = min(float(item[1]) for item in words)
        region.line_texts = lines

    @staticmethod
    def _filter_bubble_rims(regions):
        """Reject narrow edge strips sharing a row with a multi-line Latin bubble."""
        def bubble(r):
            return r.kind == "dialogue" and getattr(r, "det_class", "") == "text_bubble"

        def edge(box, rows):
            x, y, w, h = box
            if h < 1.5 * w or len(rows) < 2:
                return False
            left = min(a for a, b, c, d in rows)
            right = max(a + c for a, b, c, d in rows)
            if w > .12 * (right - left) or min(x-left, right-x-w) > .12 * (right-left):
                return False
            for a, b, c, d in rows:
                gap = max(a-x-w, x-a-c)
                if (0 <= gap <= 3*d and .50*d <= h <= 2.6*d
                        and min(y+h, b+d) - max(y, b) >= .25 * min(h, d)):
                    return True
            return False

        def corner(box, rows):
            # A tiny curved fragment in a corner can decode as an entire
            # word. Compare it to the real lines, including diagonal rims.
            if len(rows) < 2:
                return False
            x, y, w, h = box
            left = min(a for a, b, c, d in rows)
            right = max(a+c for a, b, c, d in rows)
            top = min(b for a, b, c, d in rows)
            bottom = max(b+d for a, b, c, d in rows)
            scale = float(np.median([d for a, b, c, d in rows]))
            return (max(w, h) <= .85*scale and w <= .13*(right-left)
                    and min(abs(x-left), abs(x+w-right)) < .88*scale
                    and min(abs(y-top), abs(y+h-bottom)) < .95*scale
                    and all(min(x+w, a+c) <= max(x, a) or min(y+h, b+d) <= max(y, b)
                            for a, b, c, d in rows))

        groups, singles = [], []
        for r in regions:
            if not bubble(r):
                continue
            polys = getattr(r, "ocr_polys", None) or []
            rects = [cv2.boundingRect(np.int32(q)) for q in polys]
            rows = [box for box in rects if box[2] >= 1.25 * box[3]]
            if len(rects) == 1 and len(r.source_text) <= 9 and (
                    abs(r.angle or 0) >= 40 or getattr(r, "angle_src", "") == "para"):
                singles.append((r, rects[0]))
            if len(rows) < 2:
                continue
            groups.append((r, rows))
            lines = getattr(r, "line_texts", None) or []
            if len(lines) != len(rects) or " ".join(lines) != r.source_text:
                continue
            angles = getattr(r, "line_angs", None) or []
            keep = []
            for i, text in enumerate(lines):
                rotated = len(angles) == len(lines) and abs(angles[i]) >= 75
                if (len(text.strip()) <= 9 and
                        (text.strip().isdigit() or len(angles) == len(lines) and abs(angles[i]) > 25)
                        and corner(rects[i], [a for a in rows if a != rects[i]])):
                    continue
                if not ((rotated or text.strip() in ("1", "|")) and edge(rects[i], rows)):
                    keep.append(i)
            if len(keep) == len(lines):
                continue
            for key in ("line_texts", "ocr_polys", "line_angs"):
                values = getattr(r, key, None)
                if values is not None and len(values) == len(lines):
                    setattr(r, key, [values[i] for i in keep])
            r.source_text = " ".join(r.line_texts)
            r.angle = 0.0
        drop = set()
        for r, box in singles:
            x, y, w, h = r.rect
            for parent, rows in groups:
                a, b, c, d = parent.rect
                if (corner(box, rows) or (x < a+c and x+w > a and y < b+d and y+h > b
                                          and edge(box, rows))):
                    drop.add(id(r))
                    break
        return [r for r in regions if id(r) not in drop]

    @staticmethod
    def _separate_ruby(region):
        # Keep ruby masks for cleaning, but send the base characters only once.
        lines = getattr(region, "line_texts", None) or []
        if (len(lines) < 2 or len(lines) != len(region.ocr_polys)
                or " ".join(lines) != region.source_text):
            return
        boxes = [cv2.boundingRect(np.int32(q)) for q in region.ocr_polys]
        ruby = []
        for i, (x, y, w, h) in enumerate(boxes):
            for j, (a, b, c, d) in enumerate(boxes):
                if (d < 2*c or w > .62*c or h > .81*d or not re.search("[一-鿿]", lines[j])
                        or not a+.70*c <= x <= a+1.16*c
                        or min(y+h,b+d)-max(y,b) < .80*h):
                    continue
                if re.fullmatch("[ぁ-ゖァ-ヺー]+", lines[i]) or (w < .3*c and h < .5*c):
                    ruby.append(i)
                    break
        if ruby:
            region.source_text = " ".join(t for i,t in enumerate(lines) if i not in ruby)

    @staticmethod
    def _join_japanese_tails(regions):
        # A detached last kana can sort after completely unrelated bubbles.
        drop = set()
        for r in regions:
            if (r.kind != "dialogue" or r.det_class not in ("text_free", "text_bubble") or len(r.ocr_polys) < 2
                    or getattr(r, "no_touch", False) or not re.search("[ぁ-ゖ一-鿿]$", r.source_text)):
                continue
            x,y,w,h = cv2.boundingRect(np.int32(r.ocr_polys[-1]))
            if h < 3*w:
                continue
            for other in regions:
                if (id(other) in drop or other.det_class != "text_free" or other.kind != "dialogue"
                        or len(other.ocr_polys) != 1 or getattr(other, "no_touch", False)
                        or not re.fullmatch("[ぁ-ゖ]{1,2}[!?！？。]+", other.source_text)):
                    continue
                a,b,c,d = cv2.boundingRect(np.int32(other.ocr_polys[0]))
                if (abs(x+w/2-a-c/2) > .25*w or not -.30*w <= b-y-h <= .25*w
                        or not .5*w <= c <= 1.25*w or not c < d < 3*w):
                    continue
                r.source_text += other.source_text
                r.ocr_polys.extend(other.ocr_polys)
                r.boxes.extend(other.boxes)
                for key in ("line_texts", "line_angs"):
                    values = getattr(r, key, None)
                    if isinstance(values, list):
                        values.extend(getattr(other, key, None) or [])
                r.rect = cv2.boundingRect(np.int32(np.vstack(
                    [np.asarray(p).reshape(-1, 2) for p in r.ocr_polys])))
                drop.add(id(other))
                break
        return [r for r in regions if id(r) not in drop]

    @staticmethod
    def _protect_cjk_art(image, regions):
        for r in regions:
            if r.kind != "dialogue" or len(r.ocr_polys) != 1:
                continue
            x,y,w,h = cv2.boundingRect(np.int32(r.ocr_polys[0]))
            # A narrow, rotated Latin hallucination on an otherwise empty drawing.
            if (h >= 2*w and abs(r.angle) >= 75 and w*h < .16*r.rect[2]*r.rect[3]
                    and getattr(r, "ocr_score", 1.) < .86 and re.fullmatch("[A-Za-z ]{3,}", r.source_text)):
                r.kind, r.no_touch = "junk", True
            # Keep faint, tiny signatures in the artwork. Never apply the
            # contrast heuristic inside a speech bubble or to a full sentence.
            elif (r.det_class == "text_free" and h <= 20 and w <= 3*h
                  and len(r.source_text) <= 3 and not re.search("[!?。！？]", r.source_text)):
                patch = image[max(0,y):y+h, max(0,x):x+w]
                if patch.size and np.percentile(patch, 3) > 145 and np.median(patch) >= 240:
                    r.kind, r.no_touch = "junk", True

    @staticmethod
    def _vertical_gaps(image, region):
        """Look for a missed left column or a short horizontal tail inside the balloon."""
        boxes = [cv2.boundingRect(np.int32(q)) for q in (getattr(region, "ocr_polys", None) or [])]
        if len(boxes) < 2 or any(h <= w*1.65 for x, y, w, h in boxes):
            return
        centers = np.array([x + w/2 for x, y, w, h in boxes])
        steps = -np.diff(centers)
        pitch = float(np.median(steps))
        if pitch < 10 or np.max(np.abs(steps/pitch - 1)) > .35:
            return
        x, y, w, h = boxes[-1]
        left, top, width, height = region.rect
        cx = centers[-1] - pitch
        # A thin horizontal stroke at the bottom may be part of the last
        # kanji. Ask AR about the extended column instead of guessing the text.
        if region.det_class == "text_free" and top+height > y+h+.45*pitch:
            end = min(image.shape[0], top+height, round(y+h+pitch))
            tail = image[y+h:end, x:x+w]
            if tail.size:
                ink = (cv2.cvtColor(tail, cv2.COLOR_BGR2GRAY) < 160).astype(np.uint8)
                parts = cv2.connectedComponentsWithStats(ink)[2][1:]
                if any(.42*w <= c < .95*w and d < .24*w and a > 0 and b > 0
                       for a,b,c,d,area in parts):
                    crop = image[max(0,y-round(.12*w)):end, x:x+w]
                    poly = np.int32([[x,y],[x+w-1,y],[x+w-1,end-1],[x,end-1]])
                    yield "extend", poly, np.rot90(crop)
        windows = []
        if cx >= left + .22*pitch:
            windows.append((True, cx-.48*pitch, top, cx+.48*pitch, top+height))
        if len(boxes) >= 3 and y+h > max(b+d for a,b,c,d in boxes[:-1]) + .45*pitch:
            windows.append((False, centers[-1], y+h-pitch, centers[0]+.4*pitch, y+h+.12*pitch))
        for vertical, x0, y0, x1, y1 in windows:
            x0, y0 = max(0, round(x0)), max(0, round(y0))
            x1, y1 = min(image.shape[1], round(x1)), min(image.shape[0], round(y1))
            if x1 <= x0 or y1 <= y0:
                continue
            gray = cv2.cvtColor(image[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)
            bg = np.median(gray)
            if bg < 158:
                continue
            ink = (gray < min(148, bg-45)).astype(np.uint8)
            stats = cv2.connectedComponentsWithStats(ink)[2][1:]
            parts = [(a,b,a+c,b+d) for a,b,c,d,area in stats
                     if .006*pitch**2 < area < .65*pitch**2 and max(c,d) < 1.12*pitch
                     and a > 0 and b > 0 and a+c < x1-x0 and b+d < y1-y0]
            if len(parts) < 3:
                continue
            a,b = map(int, np.min(np.array(parts)[:,:2], axis=0))
            c,d = map(int, np.max(np.array(parts)[:,2:], axis=0))
            if vertical:
                if d-b < 1.2*pitch or b > .8*pitch or c-a < .35*pitch:
                    continue
            elif c-a < 1.1*pitch or not .32*pitch <= d-b <= pitch:
                continue
            a,b,c,d = a+x0,b+y0,c+x0,d+y0
            pad = round(pitch*.13)
            crop = image[max(0,b-pad):d+pad, max(0,a-pad):c+pad]
            poly = np.int32([[a,b],[c-1,b],[c-1,d-1],[a,d-1]])
            yield vertical, poly, np.rot90(crop) if vertical else crop

    def _recover_vertical_japanese(self, image, regions):
        candidates = [(r, v, p, crop) for r in regions
                      if r.kind == "dialogue" and not getattr(r, "no_touch", False)
                      for v, p, crop in self._vertical_gaps(image, r)]
        # Tight crops of isolated reactions can lose the margins AR expects.
        singles = []
        for r in regions:
            if (r.kind != "dialogue" or r.det_class != "text_bubble" or len(r.ocr_polys) != 1
                    or not re.fullmatch("[一-鿿]", r.source_text) or getattr(r, "no_touch", False)
                    or getattr(r, "ocr_score", 1.) >= .72):
                continue
            x, y, w, h = cv2.boundingRect(np.int32(r.ocr_polys[0]))
            if x < 0 or y < 0 or min(w,h) < 14 or max(w,h) > 1.4*min(w,h):
                continue
            glyph = image[y:y+h, x:x+w]
            if glyph.size and np.median(glyph) > 190:
                for scale in (.09, .125):
                    pad = round(scale*h)
                    singles.append((r, cv2.copyMakeBorder(
                        glyph, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=(255,255,255))))
        if singles:
            votes = self.ocr.rec_batch([crop for _, crop in singles])
            for i in range(0, len(votes)-1, 2):
                first, second = votes[i:i+2]
                if (first and second and first[0] == second[0] and min(first[1],second[1]) >= .78
                        and re.fullmatch("[ぁ-ゖァ-ヺ一-鿿]", first[0])):
                    r = singles[i][0]
                    r.source_text = first[0]
                    r.line_texts = [first[0]]
                    r.ocr_score = min(first[1],second[1])
        if not candidates:
            return
        _raise_if_stop()
        results = self.ocr.rec_batch([c[-1] for c in candidates])
        for (r, vertical, poly, _), result in zip(candidates, results):
            if not result or result[1] < .80:
                continue
            text = result[0].strip()
            if vertical == "extend":
                lines = getattr(r, "line_texts", None) or []
                if (lines and r.source_text.endswith(lines[-1]) and text.startswith(lines[-1])
                        and len(text) == len(lines[-1]) + 1 and text[-1].isalnum() and result[1] >= .9):
                    lines[-1] = text
                    r.source_text += text[-1]
                    r.ocr_polys[-1] = poly
                continue
            key = "".join(filter(str.isalnum, text))
            if not re.search("[ぁ-ヿ一-鿿]", key) or key in "".join(filter(str.isalnum, r.source_text)):
                continue
            if r.source_text.endswith((".", "…")):
                text = text.lstrip(".…")
            r.source_text += text
            for name, value in (("line_texts", text), ("line_angs", -90. if vertical else 0.)):
                items = getattr(r, name, None)
                if isinstance(items, list) and len(items) == len(r.ocr_polys):
                    items.append(value)
            r.ocr_polys.append(poly)
            x, y, w, h = r.rect
            a, b, c, d = cv2.boundingRect(poly)
            r.rect = (min(a,x), min(b,y), max(a+c,x+w)-min(a,x), max(b+d,y+h)-min(b,y))

    @staticmethod
    def _without_rim_fragments(regions):
        multi = [r.rect for r in regions if r.kind == "dialogue"
                 and r.det_class == "text_bubble" and len(r.ocr_polys or ()) >= 3]
        rejected = set()
        for r in regions:
            if r.kind != "dialogue":
                continue
            x, y, w, h = map(int, r.rect)
            if min(w, h) <= 0:
                continue
            score = getattr(r, "ocr_score", 1.)
            # Some merges retain the geometry but lose the line-to-text
            # mapping. Only discard an implausibly dense token when its
            # small corner polygon shares a baseline with a wide first row.
            if (len(r.ocr_polys or ()) >= 4 and not getattr(r, "line_texts", None)
                    and r.det_class in ("", "text_bubble")):
                token, _, rest = r.source_text.partition(" ")
                if (rest.isupper() and len(rest) >= 24 and len(token) >= 3
                        and (token.isdigit() or token.istitle())):
                    a, b, c, d = cv2.boundingRect(np.int32(r.ocr_polys[0]))
                    left, top, length, height = cv2.boundingRect(np.int32(r.ocr_polys[1]))
                    if (c <= .13*w and d <= .85*height and c < .34*d*len(token)
                            and b <= top < b+d and length >= .55*w
                            and (a+c < left or a > left+length)
                            and min(abs(a-x), abs(a+c-x-w)) < .07*w):
                        r.source_text = rest
                        r.ocr_polys = r.ocr_polys[1:]
            # Single fragments near a measured multiline balloon. A narrow
            # strip of the spiked outline may decode as a complete sentence.
            if r.det_class == "text_bubble" and len(r.ocr_polys or ()) in (1, 2):
                if any((w <= .13*c and h <= .24*d and w <= 1.3*h
                        and min(abs(x-a), abs(x+w-a-c)) <= .07*c
                        and min(abs(y-b), abs(y+h-b-d)) <= .11*d)
                       or (score < .60 and w >= 8*h and .95*c < w < 1.9*c
                           and abs(x+w/2-a-c/2) < .2*c and 0 <= y-b-d <= .4*d)
                       for a, b, c, d in multi):
                    rejected.add(id(r))
        return [r for r in regions if id(r) not in rejected]

    @staticmethod
    def _protect_printed_art(image, regions):
        """Guard Latin OCR against invented words on patterned art and balloon rims."""
        width = image.shape[1]
        for r in regions:
            if r.kind != "dialogue":
                continue
            x, y, w, h = map(int, r.rect)
            if min(w, h) <= 0:
                continue
            word = (r.source_text or "").strip()
            score = getattr(r, "ocr_score", 1.)
            # Mixed-height, illustrated logo and tiny credits in one detection.
            logo = (r.det_class == "text_free" and w > .62*width and h > .34*width
                    and 2 <= len(word.split()) <= 7 and len(r.ocr_polys or ()) >= 2)
            symbols = sum(c in "+*$^|~" for c in word)
            noisy = (score < .52 or (symbols >= 2 and (score < .8 or "++" in word
                                                       or symbols >= .10*len(word)))
                     or (score < .85 and symbols and len(word) <= 8)
                     or (score < .70 and symbols and len(word) > 16))
            if not (logo or noisy):
                continue
            roi = image[max(0,y):y+h:3, max(0,x):x+w:3]
            if not roi.size:
                continue
            chroma = np.mean(np.ptp(roi, axis=2) > 45)
            gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
            # Ordinary black or white lettering on a colored panel still
            # has contrasting ink. Protect dense low-contrast textures.
            contrast = np.mean((gray < 64) | (gray > 236))
            if noisy and chroma > .65 and contrast < (.25 if score < .85 and symbols else .12):
                r.kind, r.no_touch = "junk", True
            elif logo and chroma > .12 and np.mean(gray > 236) > .3:
                heights = [np.ptp(np.asarray(q).reshape(-1,2)[:,1]) for q in r.ocr_polys]
                if (max(heights) >= 2.4*max(1, min(heights))
                        or (len(heights) == 2 and min(heights) > .55*h)):
                    r.kind, r.no_touch = "sfx", True

    @staticmethod
    def _protect_title_art(image, regions):
        """Keep illustrated title lettering and its adjacent credit block intact."""
        height, width = image.shape[:2]
        # Credits splash pages contain a cover, decorative lettering and
        # several tiny staff badges. Keep the entire splash as printed.
        staff = sum(bool(re.match(r"^(?:PR|TL|TS|RD|CL|QC)\s*[|:]",
                                  (r.source_text or "").strip(), re.I)) for r in regions)
        if height <= 1.5*width and staff >= 3 and any(r.kind == "promo" for r in regions):
            for r in regions:
                r.kind, r.no_touch = "promo", True
            return
        credits = []
        for r in regions:
            words = (r.source_text or "").lower()
            if (re.search(r"\b(?:original (?:story|work)|storyboards?|illustrated by)\b", words)
                    and re.search(r"\b(?:art|artist|storyboards?|adaptation|illustration)\b", words)
                    and len(getattr(r, "ocr_polys", ()) or ()) >= 2):
                credits.append(r)
        for r in regions:
            if r.kind != "dialogue":
                continue
            x, y, w, h = map(int, r.rect)
            # A border or emblem can produce one implausibly short word.
            # Do not let a low-confidence read paint over the illustration.
            word = (r.source_text or "").strip()
            if (getattr(r, "no_touch", False) or
                    (len(word) <= 10 and getattr(r, "ocr_score", 1.) < .65
                     and (w > .65*width or abs(r.angle or 0) > 25)
                     and len(getattr(r, "ocr_polys", ()) or ()) <= 2)):
                r.kind, r.no_touch = "junk", True
                continue
            # Oversized outlined sound effects can straddle the balloon
            # border. Their single OCR polygon encloses sky and panel art.
            if (len(word) <= 9 and len(word.split()) == 1 and h >= .18*width
                    and .58*h <= w <= 1.8*h and len(r.ocr_polys or ()) == 1):
                sample = image[max(0,y):y+h:3, max(0,x):x+w:3]
                if (sample.size and np.mean(np.ptp(sample, axis=2) > 45) > .10
                        and np.mean(cv2.cvtColor(sample, cv2.COLOR_BGR2GRAY) < 70) < .035):
                    r.kind, r.no_touch = "sfx", True
                    continue
            if w < .48*width or h < .13*width or len(r.source_text.split()) > 7:
                continue
            for credit in credits:
                a, b, c, d = credit.rect
                if not (x < a+c/2 < x+w and 0 <= b-y-h < .38*width and d < .6*h):
                    continue
                sample = image[max(0,y):y+h:4, max(0,x):x+w:4]
                if sample.size and np.mean(np.ptp(sample, axis=2) > 42) > .25:
                    r.kind = credit.kind = "sfx"
                    r.no_touch = credit.no_touch = True
                    break

    def extract_regions_phase(self, image: np.ndarray,
                              pre_boxes: Optional[list] = None
            ) -> Tuple[List[TextRegion], Optional[np.ndarray], dict]:
        _page_cache: dict = {}
        h, w = image.shape[:2]
        _t_ext = time.time()
        if _android_gate("MANGA_PHASE_PRINTS"):
            print("[*] استخراج متن…", flush=True)
        unique_regions: List[TextRegion] = []
        page_boxes: list = []

        _raise_if_stop()
        arc = None
        if image.ndim == 3 and image.shape[2] >= 3:
            try:
                arc = self._isolated_arc(image)
            except JobCancelled:
                raise
            except (cv2.error, ValueError, np.linalg.LinAlgError):
                pass
        if arc is not None:
            unique_regions = [arc]
        elif self.det is not None:
            unique_regions, page_boxes = self._extract_regions_from_bubbles(
                image, page_cache=_page_cache, pre_boxes=pre_boxes)
            if (not self._ocr_3stage_active()) \
                    or os.environ.get("MANGA_DET_RESCUE", "").strip().lower() == "force":
                try:
                    unique_regions = self._rescue_missed_det_lines(
                        image, unique_regions, page_boxes)
                except Exception:
                    pass
        try:
            _gap = self._page_det_gap_pass(image, unique_regions, page_boxes)
            if _gap:
                unique_regions.extend(_gap)
            elif self.det is None:
                print("    [!] مدل حباب در دسترس نیست و OCR صفحه متنی پیدا نکرد.")
        except JobCancelled:
            raise
        except Exception as exc:
            print(f"    [!] بازیابی متن صفحه ناموفق بود: {exc}")
        _raise_if_stop()

        _raise_if_stop()

        _nt_n = 0
        for _r in unique_regions:
            if (_r.kind == "dialogue" and _r.source_text and _r.source_text.isascii()
                    and len(_r.source_text) <= 30 and abs(_r.angle or 0) >= 4
                    and len(getattr(_r, "ocr_polys", None) or []) == 1):
                self._retry_outline_ocr(image, _r)
            _t = (_r.source_text or "").strip()


            score = getattr(_r, "ocr_score", 1.0)
            free = getattr(_r, "det_class", "") == "text_free"
            if (score < .80 and _t.isascii() and
                    (free or (len(_t) < 14 and any(c.isdigit() for c in _t)))):
                _r.no_touch = True
                _nt_n += 1
            elif _t and not source_has_letters(_t):
                _r.no_touch = True
                _nt_n += 1
            else:
                _r.no_touch = False
        if _nt_n:
            print(f"[*] {_nt_n} ناحیهٔ فقط عدد/نماد → دست‌نخورده "
                  f"(نه ترجمه، نه پاکسازی)")


        if len(unique_regions) > 1:
            def _norm_t(t):
                return re.sub(r"\s+", " ", str(t or "")).strip()
            _kept: List[TextRegion] = []
            for _r in unique_regions:
                _rx, _ry, _rw, _rh = [int(v) for v in _r.rect[:4]]
                _rt = _norm_t(_r.source_text)
                _dup = False
                for _k in _kept:
                    _kx, _ky, _kw, _kh = [int(v) for v in _k.rect[:4]]
                    _ix = max(0, min(_rx + _rw, _kx + _kw) - max(_rx, _kx))
                    _iy = max(0, min(_ry + _rh, _ky + _kh) - max(_ry, _ky))
                    _inter = _ix * _iy
                    if _inter <= 0:
                        continue
                    _a1 = max(1, _rw * _rh)
                    _a2 = max(1, _kw * _kh)
                    _iom = _inter / min(_a1, _a2)
                    if _iom < 0.35:
                        continue
                    _kt = _norm_t(_k.source_text)
                    _same = bool(_rt and _kt and _rt == _kt
                                 and len(_rt.replace(" ", "")) >= 2)
                    _sub = bool(_rt and _kt and _iom >= 0.60
                                and (len(_kt) >= 8 and _rt in _kt
                                     or len(_rt) >= 8 and _kt in _rt))
                    if _same or _sub:
                        _dup = True
                        break
                if not _dup:
                    _kept.append(_r)
            if len(_kept) < len(unique_regions):
                print(f"[*] {len(unique_regions) - len(_kept)} ناحیهٔ تکراری "
                      f"حذف شد (متنِ یکسان)")
                unique_regions = _kept

        engine = getattr(getattr(self, "ocr", None), "engine", None)
        japanese = getattr(engine, "_japanese", False)
        if _latin_lang(self) and not japanese:
            unique_regions = self._without_rim_fragments(unique_regions)
            unique_regions = self._filter_bubble_rims(unique_regions)
            self._protect_title_art(image, unique_regions)
            self._protect_printed_art(image, unique_regions)
        elif isinstance(engine, _Ov2ArOcrEngine):
            self._protect_cjk_art(image, unique_regions)
            if japanese:
                for region in unique_regions:
                    self._separate_ruby(region)
                unique_regions = self._join_japanese_tails(unique_regions)
                self._recover_vertical_japanese(image, unique_regions)

        for _r in unique_regions:
            _r._det_rect = _r.rect
            if getattr(_r, "sys_split", False):
                continue
            if str(getattr(_r, "det_class", "") or "") != "text_free":
                continue
            _pl = getattr(_r, "ocr_polys", None) or []
            if len(_pl) != 1 or _r.kind != "dialogue":
                continue
            try:
                _pp = np.asarray(_pl[0], dtype=np.float32).reshape(-1, 2)
                _tx = int(_pp[:, 0].min()) - 3
                _ty = int(_pp[:, 1].min()) - 3
                _tX = int(_pp[:, 0].max()) + 4
                _tY = int(_pp[:, 1].max()) + 4
                if _tX - _tx >= 12 and _tY - _ty >= 8:
                    _r.rect = (_tx, _ty, _tX - _tx, _tY - _ty)
            except Exception:
                continue

        _raise_if_stop()
        if unique_regions:
            self._verify_angle_signs(image, unique_regions)

        # Stack-aware reading-order sort:
        # Regions in the same vertical column (horizontal overlap >= 45% of narrower width)
        # MUST always be ordered strictly top-to-bottom so a lower line never precedes an upper line.
        # Side-by-side regions are grouped into rows by vertical center overlap and sorted RTL or LTR.
        if len(unique_regions) > 1:
            _rtl = (self.reading_order == "rtl")
            _ordered = []
            _rem = list(unique_regions)
            # First sort coarsely by top y so row anchors start from the top of the page.
            _rem.sort(key=lambda r: (r.rect[1], -(r.rect[0] + r.rect[2]) if _rtl else r.rect[0]))
            while _rem:
                _anc = _rem.pop(0)
                _ax1, _ay1, _aw, _ah = _anc.rect[:4]
                _ax2, _ay2 = _ax1 + _aw, _ay1 + _ah
                _row = [_anc]
                _stay = []
                for _cand in _rem:
                    _cx1, _cy1, _cw, _ch = _cand.rect[:4]
                    _cx2, _cy2 = _cx1 + _cw, _cy1 + _ch
                    _hx = max(0, min(_ax2, _cx2) - max(_ax1, _cx1))
                    _vy = max(0, min(_ay2, _cy2) - max(_ay1, _cy1))
                    _min_w = max(1, min(_aw, _cw))
                    _min_h = max(1, min(_ah, _ch))
                    # Same vertical stack (e.g. stacked system lines): NEVER put in same row!
                    if _hx / float(_min_w) >= 0.45:
                        _stay.append(_cand)
                    elif _vy / float(_min_h) >= 0.45:
                        _row.append(_cand)
                    else:
                        _stay.append(_cand)
                _row.sort(key=lambda r: (-(r.rect[0] + r.rect[2]) if _rtl else r.rect[0], r.rect[1]))
                _ordered.extend(_row)
                _rem = _stay
            unique_regions = _ordered
        for idx, r in enumerate(unique_regions):
            r.id = idx

        _raise_if_stop()
        if unique_regions:
            try:
                self._classify_balloon_tones(image, unique_regions)
            except Exception:
                pass
            for _r in unique_regions:
                if self._is_free_sound_effect(_r, image):
                    _r.kind = "sfx"
                    _r.no_touch = True
            if _latin_lang(self):
                for _r in unique_regions:
                    if _r.kind != "dialogue":
                        continue
                    _t = (_r.source_text or "").strip()
                    _ang = abs(float(getattr(_r, "angle", 0.0) or 0.0))
                    _free = (getattr(_r, "det_class", "") == "text_free"
                             or getattr(_r, "bubble_style", "") == "free_text")
                    _sc = float(getattr(_r, "ocr_score", 1.0))
                    _nlines = len(getattr(_r, "ocr_polys", None) or [])
                    if (_free and _ang >= 75.0 and _nlines <= 1
                            and len(_t.replace(" ", "")) <= 8 and _sc < 0.90):
                        _r.kind = "sfx"
                        _r.no_touch = True

        dbg = None
        det_quads: list = []
        if self.debug and os.environ.get("MANGA_DBG_QUADS"):
            try:
                det_quads = self._dbg_collect_det_quads(
                    image, unique_regions, page_boxes) or []
            except Exception:
                det_quads = []
        if self.debug and unique_regions:
            dbg = self._draw_debug_regions(image, unique_regions, det_quads)
            try:
                _vh, _vw = image.shape[:2]
                _ob = getattr(self, "_ocr_backend_name", "") or "?"
                print(f"    [🔍] دیباگِ استخراج — {len(unique_regions)} ناحیه | "
                      f"تصویر {_vw}×{_vh} | ترتیب: {self.reading_order} | OCR: {_ob}")
                for r in unique_regions:
                    try:
                        x, y, rw, rh = [int(v) for v in r.rect]
                        polys = getattr(r, "ocr_polys", None) or []
                        _lys = []
                        for _p in polys:
                            try:
                                _pa = np.asarray(_p, dtype=np.float32).reshape(-1, 2)
                                _lys.append((float(_pa[:, 1].min()),
                                             float(_pa[:, 1].max())))
                            except Exception:
                                pass
                        _lys.sort()
                        _hs = [int(_b - _a) for _a, _b in _lys]
                        _gs = [int(_lys[_i + 1][0] - _lys[_i][1])
                               for _i in range(len(_lys) - 1)]
                        _txt = (r.source_text or "").replace("\n", " ⏎ ")
                        print(f"      #{r.id:02d} {r.kind}/{r.bubble_style} | "
                              f"rect=({x},{y},{rw},{rh}) | "
                              f"زاویه={float(getattr(r, 'angle', 0.0) or 0.0):+.1f}° | "
                              f"خط={len(_lys)} بلندی={_hs} فاصله={_gs}")
                        if _txt:
                            print(f"          متن: {_txt[:200]}"
                                  f"{'…' if len(_txt) > 200 else ''}")
                    except Exception:
                        continue
            except Exception:
                pass

        _ob2 = getattr(self, "_ocr_backend_name", "") or "?"
        _dt = time.time() - _t_ext
        if unique_regions:
            print(f"[+] متن استخراج شد: {len(unique_regions)} ناحیه | "
                  f"زمانِ استخراج: {_dt:.1f} ثانیه | موتور: {_ob2}")
        else:
            print("[!] هیچ متن/حبابی یافت نشد.")
        page_ctx = {"boxes": page_boxes, "quads": det_quads}
        return unique_regions, dbg, page_ctx

    def finish_page_phase(self, image: np.ndarray, regions: List[TextRegion],
                          skip_translate: bool = False,
                          precleaned: Optional[np.ndarray] = None,
                          final: bool = False,
                          det_quads: Optional[list] = None,
                          page_boxes: Optional[list] = None,
                          ) -> Tuple[np.ndarray, Optional[np.ndarray]]:
        _raise_if_stop()
        if not regions:
            return image.copy(), None

        page_debug: Optional[np.ndarray] = None

        dialogue_regions = [r for r in regions if r.kind == "dialogue" and not getattr(r, "no_touch", False)]
        promo_regions = [r for r in regions if r.kind == "promo"]
        sfx_regions = [r for r in regions if r.kind == "sfx"]
        junk_regions = [r for r in regions if r.kind == "junk"]
        raw_image_copy = image.copy()

        if getattr(self, "clean_only", False):
            _txt_ok = lambda r: bool(
                str(getattr(r, "source_text", "") or "").strip()
                or str(getattr(r, "translated_text", "") or "").strip())
            clean_targets = [r for r in regions
                             if r.kind in ("dialogue", "junk", "promo")
                             and _txt_ok(r)]
            if _gate_default_off("MANGA_CLEAN_TEXTFREE"):
                _tf = [r for r in regions if r.kind == "text_free"]
                if _tf:
                    clean_targets = clean_targets + _tf
                    if self.debug:
                        try:
                            print(f"  [*]text_free: +{len(_tf)} "
                                  f"ناحیه به پاکسازی اضافه شد "
                                  f"(متنِ واقعی — نه تبلیغ)", flush=True)
                        except Exception:
                            pass
            if self.debug and regions:
                page_debug = self._draw_debug_regions(image, regions, det_quads)
                try:
                    _kc = {}
                    for _r in regions:
                        if _r.kind not in ("dialogue", "junk"):
                            _kc[_r.kind] = _kc.get(_r.kind, 0) + 1
                    if _kc:
                        print(f"  [*]{len(regions) - len(clean_targets)}"
                              f" ناحیه رد شد (تبلیغ/SFX دست‌نخورده): {_kc}")
                except Exception:
                    pass
            if clean_targets:
                if precleaned is not None:
                    final_image = precleaned
                else:
                    if _android_gate("MANGA_PHASE_PRINTS"):
                        print("[*] پاکسازی متن…", flush=True)
                    _t0 = time.time()
                    final_image = self.clean_image(image, clean_targets,
                                                   page_boxes=page_boxes)
                    print(f"[+] پاکسازی: {time.time() - _t0:.1f} ثانیه با {self._clean_label()}")
            else:
                final_image = precleaned.copy() if precleaned is not None else image.copy()
            return final_image, page_debug

        if skip_translate:
            pass
        elif dialogue_regions:
            print(f"[*] ترجمه: {len(dialogue_regions)} حباب…")
            self.translate_regions(dialogue_regions)

        if (final and not self._single_chapter_stream() and not getattr(self, "clean_only", False)
                and not getattr(self, "fake_translate", False)
                and getattr(self, "_extraction_done", True)):
            for _g_round in range(1, 4):
                if stop_requested() or getattr(self, "_ais_fatal_err", ""):
                    break
                _g_missing = [r for r in dialogue_regions
                              if not (r.translated_text or "").strip()
                              and (r.source_text or "").strip()
                              and source_has_letters(r.source_text)]
                if not _g_missing:
                    break
                print(f"دورِ {_g_round}/۳: {_g_missing.__len__()} حباب هنوز ترجمه نشده — "
                      "تا ترجمهٔ کامل صبر میشود، انگلیسی نشان داده نمیشود…")
                try:
                    self.translate_regions(_g_missing)
                except (GeminiQuotaExhausted, JobCancelled):
                    raise
                except Exception as _g_err:
                    print(f"    دورِ {_g_round} خطا: {str(_g_err)[:80]}")
                    time.sleep(0.6)

        translated_regions = [r for r in dialogue_regions if r.translated_text]
        # On an incomplete stream leave untranslated lettering in the
        # original artwork. Never typeset a guessed OCR string as a fallback.
        if final and precleaned is not None and len(translated_regions) < len(dialogue_regions):
            precleaned = None
        _clean_regions = translated_regions
        if getattr(self, "clean_sfx", False) and sfx_regions:
            _clean_regions = _clean_regions + [
                r for r in sfx_regions
                if (r.translated_text or "").strip()]
        if _gate_default_off("MANGA_CLEAN_TEXTFREE"):
            _tf_free = [r for r in regions if r.kind == "text_free"]
            if _tf_free:
                _clean_regions = _clean_regions + _tf_free
        missing_n = sum(1 for r in dialogue_regions
                        if not r.translated_text
                        and (r.source_text or "").strip()
                        and source_has_letters(r.source_text))
        if missing_n and final:
            print(f"[!] {missing_n} حباب ترجمه نشد")
        if self.debug:
            if promo_regions:
                print(f"  [*] {len(promo_regions)} تبلیغ → دست‌نخورده «ازش رد شه»")
            if sfx_regions:
                _sfx = "پاک شدند" if getattr(self, "clean_sfx", False) else "دست‌نخورده"
                print(f"  [*] {len(sfx_regions)} SFX → {_sfx}")
            if junk_regions:
                print(f"  [*] {len(junk_regions)} junk → دست‌نخورده")

        if self.debug and regions:
            page_debug = self._draw_debug_regions(image, regions, det_quads)

        if _clean_regions:
            if precleaned is not None:
                cleaned_image = precleaned
            else:
                if _android_gate("MANGA_PHASE_PRINTS"):
                    print("[*] پاکسازی متن…", flush=True)
                _t0 = time.time()
                cleaned_image = self.clean_image(image, _clean_regions,
                                                 page_boxes=page_boxes)
                print(f"[+] پاکسازی: {time.time() - _t0:.1f} ثانیه با {self._clean_label()}")
            if final and os.environ.get("MANGA_LIVE_DIR"):
                try:
                    from manga_sections.reader_review import mark_residue
                    mark_residue(raw_image_copy, cleaned_image, translated_regions)
                except Exception as exc:
                    print("[!] reader quality:", type(exc).__name__)
            final_image = self.render_translations(
                cleaned_image,
                translated_regions,
                raw_image_copy)
            if not self.debug:
                for _r in translated_regions:
                    _txt = (_r.translated_text or "").strip().replace("\n", " / ")
                    if _txt:
                        print(f"    {_txt[:150]}")
        else:
            final_image = precleaned.copy() if precleaned is not None else image.copy()
        if (not final and precleaned is not None
                and not getattr(self, "clean_only", False)):
            _wait_regions = [r for r in dialogue_regions
                             if not (r.translated_text or "").strip()
                             and (r.source_text or "").strip()]
            if _wait_regions:
                try:
                    final_image = self._draw_loading_marks(
                        final_image, _wait_regions)
                except Exception as _lg_err:
                    if self.debug:
                        try:
                            print(f"    نشانِ لودینگ: {str(_lg_err)[:80]}")
                        except Exception:
                            pass
        return final_image, page_debug

    def _draw_loading_marks(self, image: np.ndarray,
                                 regions: List[TextRegion]) -> np.ndarray:
        img = image
        if img is None or img.size == 0 or not regions:
            return img
        h, w = img.shape[:2]
        _spin = int((time.time() * 90.0) % 360.0)
        for r in regions:
            try:
                _rx, _ry, _rw, _rh = r.rect
                x0, y0 = max(0, int(_rx)), max(0, int(_ry))
                x1 = min(w - 1, int(_rx + _rw) - 1)
                y1 = min(h - 1, int(_ry + _rh) - 1)
                bw, bh = x1 - x0, y1 - y0
                if bw < 26 or bh < 26:
                    continue
                cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
                rad = int(min(bw, bh) * 0.17)
                rad = max(8, min(rad, 44))
                th = max(2, rad // 5)
                col = (150, 150, 150)
                cv2.ellipse(img, (cx, cy), (rad, rad), _spin % 360,
                            0, 250, col, th, cv2.LINE_AA)
                _d = max(2, th - 1)
                _dy = min(cy + rad + th * 3, y1 - _d - 1)
                if _dy > cy:
                    for _k in (-1, 0, 1):
                        _px = cx + _k * (rad // 2 + _d * 2)
                        if x0 + _d < _px < x1 - _d:
                            cv2.circle(img, (_px, _dy), _d, col, -1, cv2.LINE_AA)
            except Exception:
                continue
        return img

    def process_core(self, image: np.ndarray) -> np.ndarray:
        _t_all = time.time()
        _t = time.time()
        regions, dbg, page_ctx = self.extract_regions_phase(image)
        _t_ext = time.time() - _t
        if dbg is not None:
            self._last_debug_image = dbg
        else:
            self._last_debug_image = None
        if not regions:
            try:
                print(f"[TIME] extract={_t_ext:.1f}s | "
                      f"total={time.time() - _t_all:.1f}s (بدونِ متن)",
                      flush=True)
            except Exception:
                pass
            return image
        _t_tone = 0.0
        _t = time.time()
        final_image, _ = self.finish_page_phase(
            image, regions, final=True,
            det_quads=page_ctx.get("quads"),
            page_boxes=page_ctx.get("boxes"))
        _t_fin = time.time() - _t
        try:
            print(f"[TIME] extract={_t_ext:.1f}s tone={_t_tone:.1f}s "
                  f"translate+clean+render={_t_fin:.1f}s "
                  f"total={time.time() - _t_all:.1f}s", flush=True)
        except Exception:
            pass
        return final_image

    def _classify_balloon_tones(self, image: np.ndarray,
                                regions: List[TextRegion]) -> None:
        clf = getattr(self, "_tone_clf", None)
        if clf is None:
            clf = BalloonToneClassifier()
            self._tone_clf = clf
        active = getattr(self, "active_tones", None)
        for r in regions:
            if getattr(r, "style_locked", False):
                continue
            try:
                tone = clf.classify_region(image, r)
                if tone and tone in BalloonToneClassifier.TONES:
                    if active and tone not in active:
                        tone = "normal"
                    r.bubble_style = tone
            except Exception:
                continue

    @staticmethod
    def _is_mostly_blank(image: np.ndarray, std_thresh: float = 12.0, unique_thresh: int = 24) -> bool:
        if image is None or image.size == 0:
            return True
        h, w = image.shape[:2]
        if h < 40 or w < 40:
            return True
        y0, y1 = int(h * 0.15), int(h * 0.85)
        x0, x1 = int(w * 0.1), int(w * 0.9)
        crop = image[y0:y1, x0:x1]
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) if crop.ndim == 3 else crop
        std = float(np.std(gray))
        if std >= 22:
            return False
        if std >= std_thresh:
            hist = cv2.calcHist([gray], [0], None, [64], [0, 256]).flatten()
            if np.count_nonzero(hist > gray.size * 0.002) >= unique_thresh:
                return False


        full = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
        lo, hi, _, _ = cv2.minMaxLoc(full)
        return hi - lo <= 18

    @staticmethod
    def _is_url(s: str) -> bool:
        low = s.lower()
        return (low.startswith("http://") or low.startswith("https://")
                or low.startswith("data:image/"))

    def _normalize_page_width(self, im: np.ndarray, target_w: Optional[int] = None) -> np.ndarray:
        if im is None or im.size == 0:
            return im
        if target_w is None:
            target_w = self.max_output_width
        if not target_w or target_w <= 0:
            return im
        h, w = im.shape[:2]
        if w == target_w:
            return im
        cap = self.max_output_width
        if cap and cap > 0 and target_w > cap:
            target_w = cap
        scale = target_w / float(w)
        new_w = int(target_w)
        new_h = max(1, int(round(h * scale)))

        if scale < 0.95:
            interp = cv2.INTER_AREA
        elif scale > 1.05:
            interp = cv2.INTER_CUBIC
        else:
            interp = cv2.INTER_LINEAR
        out = cv2.resize(im, (new_w, new_h), interpolation=interp)
        return np.ascontiguousarray(out)

    @staticmethod
    def _possible_boundary(tail, head):
        w = head.shape[1]
        radius = min(len(tail), len(head), max(48, w//7))
        strip = np.concatenate((tail[-radius:], head[:radius]), axis=0)
        gray = cv2.cvtColor(strip, cv2.COLOR_BGR2GRAY)
        seam = max(1, round(400*radius/w))
        small = cv2.resize(gray, (400, 2*seam), interpolation=cv2.INTER_AREA)
        if int(small.max()) - int(small.min()) < 36:
            return False
        for bw in (cv2.inRange(small, 0, 124), cv2.inRange(small, 155, 255)):
            _, _, stats, _ = cv2.connectedComponentsWithStats(bw, connectivity=8)
            x, y, width, h, area = stats[1:].T
            keep = ((width <= 50) & (h >= 4) & (h <= 45) &
                    (area >= 6) & (area < 650) & (width <= h*4))
            x, y, h = x[keep], y[keep]-seam, h[keep]
            near = (y < 20) & (y+h > -20)
            if not ((y[near] < 4).any() and ((y+h)[near] > -4).any()):
                continue
            for left, top, size in zip(x[near], y[near], h[near]):
                row = near & (np.abs(y-top) < 4) & (np.abs(h-size) < 4) & (np.abs(x-left) < 90)
                count = np.count_nonzero(row)
                if count >= 5 or (count >= 3 and top < 0 < top+size and size >= 8):
                    return True
                if count >= 2 and np.any(near & (np.abs(x-left) < 26)
                                        & (np.abs(h-size) < 3) & (y*top < 0)):
                    return True
        return False

    @staticmethod
    def _plain_boundary(band, edge):
        w = band.shape[1]
        scale = 480/w
        gray = cv2.cvtColor(band, cv2.COLOR_BGR2GRAY)
        small = cv2.resize(gray, (480, max(1, round(len(band)*scale))),
                           interpolation=cv2.INTER_AREA)
        seam = round(edge*scale)
        rects = []
        for mask in (cv2.inRange(small, 202, 255), cv2.inRange(small, 0, 52)):
            contours, tree = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
            if tree is None:
                continue
            for i in np.flatnonzero(tree[0, :, 3] < 0):
                x, y, a, h = cv2.boundingRect(contours[i])
                if not (a > 75 and h > 45 and y < seam-3 and y+h > seam+3
                        and x > 0 and x+a < 480 and y > 0 and y+h < len(small)
                        and cv2.contourArea(contours[i]) > .48*a*h):
                    continue
                k = tree[0, i, 2]
                lines = []
                while k >= 0:
                    _, v, c, d = cv2.boundingRect(contours[k])
                    if 5 <= d <= 48 and 2 <= c <= 5*d:
                        lines.append((v, v+d))
                    k = tree[0, k, 0]
                if (len(lines) >= 5 and min(t for t, _ in lines) < seam
                        and max(b for _, b in lines) > seam):
                    rects.append({"rect": tuple(round(v/scale) for v in (x,y,x+a,y+h))})
        return rects

    def _boundary_context(self, files, starts):
        if not self.repair_page_seams or len(files) < 2 or self.det is None:
            return {}
        result = {}
        tail = None
        for i, path in enumerate(files):
            _raise_if_stop()
            if path in starts and (i+1 == len(files) or files[i+1] in starts):
                tail = None
                continue
            image = self._imread_any(path)
            if image is None:
                tail = None
                continue
            h, w = image.shape[:2]
            depth = max(96, min(640, round(w * .6)))
            if (tail is not None and path not in starts and tail.shape[1] == w
                    and self._possible_boundary(tail, image)):
                edge = len(tail)
                band = np.concatenate((tail, image[:depth]), axis=0)
                try:
                    detect = getattr(self.det, "detect_boundary", None)
                    boxes = self._plain_boundary(band, edge)
                    if not boxes:
                        boxes = detect(band) if detect else self.det.detect(band, fast=True)
                except JobCancelled:
                    raise
                except Exception as exc:
                    print(f"[!] بررسی مرز {i}/{i+1}: {exc}")
                    boxes = []
                rects = []
                for box in boxes:
                    x, y, right, bottom = map(int, box["rect"])
                    if y >= edge - 2 or bottom <= edge + 2:
                        continue
                    if right - x > .95*w and bottom - y > .93*len(band):
                        continue
                    pad = max(6, w // 48)
                    rects.append((max(0, x-pad), y-edge-pad, min(w, right+pad),
                                  min(h, bottom-edge+pad)))
                if rects:
                    result[i-1] = rects
            tail = image[-depth:].copy()
        return result

    @staticmethod
    def _edge_owner(regions, height, incoming, outgoing=()):
        if not incoming and not outgoing:
            return regions

        def inside(r, box, origin):
            x, y, w, h = r.rect
            left, top, right, bottom = box
            overlap = min(right, x+w) - max(x, left)
            return (overlap > .55*w and
                    min(y+h, origin+bottom) - max(y, origin+top) > .55*h)

        owned = [r for r in regions if not any(inside(r, b, 0) for b in incoming)]
        continuation = set()
        for box in outgoing:
            candidates = [r for r in owned if r.kind == "dialogue" and inside(r, box, height)]
            continuation.update(map(id, candidates))
            runs = []
            for r in sorted(candidates, key=lambda r: r.rect[1]):
                x, y, w, h = r.rect
                for run in reversed(runs):
                    a, b, aw, ah = run[-1].rect
                    if (min(x+w, a+aw) - max(x, a) >= .5*min(w, aw)
                            and -.4*min(h, ah) <= y-b-ah <= 1.25*min(h, ah)):
                        run.append(r)
                        break
                else:
                    runs.append([r])
            for parts in runs:
                if len(parts) < 2 or parts[0].rect[1] >= height:
                    continue
                bottom = max(r.rect[1]+r.rect[3] for r in parts)
                if bottom <= height:
                    continue
                first = parts[0]
                x = min(r.rect[0] for r in parts)
                y = first.rect[1]
                right = max(r.rect[0]+r.rect[2] for r in parts)
                first.source_text = " ".join(r.source_text.strip() for r in parts)
                first.rect = (x, y, right-x, bottom-y)
                first.boxes = [poly for r in parts for poly in r.boxes]
                first.ocr_polys = [poly for r in parts for poly in r.ocr_polys]
                removed = {id(r) for r in parts[1:]}
                owned = [r for r in owned if id(r) not in removed]
        return [r for r in owned if r.rect[1] < height or id(r) in continuation]
