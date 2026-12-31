# BUILD-STRIP-START
# BUILD-STRIP-END
def _cjk_dominant(t: str) -> bool:
    try:
        _cjk = 0
        _lat = 0
        for _c in t:
            if "\u2e80" <= _c <= "\u9fff" or "\uf900" <= _c <= "\ufaff" \
                    or "\uff00" <= _c <= "\uffef":
                _cjk += 1
            elif _c.isascii() and _c.isalpha():
                _lat += 1
        if _cjk == 0:
            return False
        return _cjk >= max(2, _lat)
    except Exception:
        return False


_MOBILE_LANG_MAP = {
    "en": "latin", "latin": "latin", "english": "latin", "fa": "latin",
    "korean": "ko", "ko": "ko",
    "japan": "ja", "ja": "ja", "japanese": "ja",
    "ch": "zh", "zh": "zh", "chinese": "zh", "ch_sim": "zh",
    "zh_hans": "zh", "zh_hant": "zh", "zh-tw": "zh", "zh_tw": "zh",
    "multi": "multi",
}

def _mobile_lang(lang):
    return _MOBILE_LANG_MAP.get(str(lang or "en").lower(), "latin")

def _pc_x86_64() -> bool:
    try:
        if _on_android():
            return False
        import platform as _pf
        return _pf.machine().lower() in ("x86_64", "amd64", "x64")
    except Exception:
        return False


def _ov_ocr_enabled() -> bool:
    try:
        return bool(_ov_ocr_wanted())
    except Exception:
        _raw = str(os.environ.get("MANGA_OV_OCR", "") or "").strip().lower()
        if _raw:
            return _raw not in ("0", "off", "false", "no", "disabled")
        try:
            return (os.cpu_count() or 4) <= 2
        except Exception:
            return False


def _ov_make_thread_safe(ov_eng) -> bool:
    _names = ("text_det", "text_cls", "text_rec")
    _sess_attrs = ("infer", "session")
    _patched = 0

    class _TlSession:
        __slots__ = ("_base", "_model", "_local")

        def __init__(self, base, model):
            self._base = base
            self._model = model
            self._local = threading.local()

        def _req(self):
            _r = getattr(self._local, "req", None)
            if _r is None:
                _r = self._model.create_infer_request()
                self._local.req = _r
            return _r

        def __call__(self, input_content):
            _r = self._req()
            _r.infer(inputs=[input_content])
            return _r.get_output_tensor().data

        def __getattr__(self, name):
            return getattr(self._base, name)

    for _pn in _names:
        try:
            _part = getattr(ov_eng, _pn, None)
            if _part is None:
                continue
            for _sa in _sess_attrs:
                _sess = getattr(_part, _sa, None)
                _req = getattr(_sess, "session", None)
                if _req is None or not hasattr(_req, "get_compiled_model"):
                    continue
                _model = _req.get_compiled_model()
                if _model is None:
                    continue
                setattr(_part, _sa, _TlSession(_sess, _model))
                _patched += 1
                break
        except Exception:
            continue
    return _patched >= 1


class _OvOcrResult:
    __slots__ = ("boxes", "txts", "scores")

    def __init__(self, boxes, txts, scores):
        self.boxes = boxes
        self.txts = txts
        self.scores = scores


class _OvOcrEngineAdapter:

    def __init__(self, ov_eng):
        self._ov = ov_eng
        self._ov_lock = None
        if not _ov_make_thread_safe(ov_eng):
            self._ov_lock = threading.Lock()

    def __call__(self, image_bgr, use_det=True, use_cls=False,
                 use_rec=True, **kw):
        if self._ov_lock is not None:
            with self._ov_lock:
                return self._run_ov(image_bgr, use_det, use_cls,
                                    use_rec, **kw)
        return self._run_ov(image_bgr, use_det, use_cls, use_rec, **kw)

    def _run_ov(self, image_bgr, use_det, use_cls, use_rec, **kw):
        try:
            res = self._ov(image_bgr, use_det=use_det,
                           use_cls=use_cls, use_rec=use_rec)
        except TypeError:
            res = self._ov(image_bgr)
        if isinstance(res, tuple):
            res = res[0]
        boxes, txts, scores = [], [], []
        if use_rec is False:
            for it in (res or []):
                try:
                    _arr = np.asarray(it, dtype=np.float32)
                    if _arr.ndim == 2 and _arr.shape[0] >= 4 \
                            and _arr.shape[1] >= 2:
                        if np.ptp(_arr[:, 0]) >= 2 and np.ptp(_arr[:, 1]) >= 2:
                            boxes.append(_arr)
                except Exception:
                    continue
            return _OvOcrResult(boxes, [], [])
        for it in (res or []):
            try:
                if not isinstance(it, (list, tuple)) or not it:
                    continue
                first = it[0]
                _is_box = False
                _arr = None
                try:
                    _arr = np.asarray(first)
                    _is_box = (_arr.ndim == 2 and _arr.shape[0] >= 4)
                except Exception:
                    _is_box = False
                if len(it) >= 3 and _is_box:
                    boxes.append(_arr.astype(np.float32))
                    txts.append(str(it[1]))
                    scores.append(float(it[2]))
                elif _is_box and len(it) == 1:
                    boxes.append(_arr.astype(np.float32))
                    txts.append("")
                    scores.append(0.0)
                elif len(it) >= 2 and isinstance(first, str):
                    txts.append(str(first))
                    scores.append(float(it[1]))
                elif _is_box:
                    boxes.append(_arr.astype(np.float32))
            except Exception:
                continue
        return _OvOcrResult(boxes, txts, scores)


class _OvNewApiAdapter:
    def __init__(self, eng):
        self._ov = eng
        self._ov_lock = None
        if not _ov_make_thread_safe(eng):
            self._ov_lock = threading.Lock()

    def __call__(self, image_bgr, use_det=True, use_cls=False,
                 use_rec=True, **kw):
        if self._ov_lock is not None:
            with self._ov_lock:
                return self._ov(image_bgr, use_det=use_det,
                                use_cls=use_cls, use_rec=use_rec)
        return self._ov(image_bgr, use_det=use_det,
                        use_cls=use_cls, use_rec=use_rec)

    def __getattr__(self, name):
        return getattr(self._ov, name)


_OV2_REC_SIZES = ((64, 64), (96, 48), (112, 40), (128, 32))
_OV2_COMMON_PUNCT = set(" \t.,!?;:'\"-–—…()[]{}<>/\\@#$%^&*+=_~`|°•·©®™×÷±★☆")
_OV2_ZH_PUNCT = set("，。！？；：、“”‘’（）《》【】—…·～、")
_OV2_JA_PUNCT = set("、。！？「」『』（）【】・ー〜…～：；")


def _ov2_ctc_wanted() -> bool:
    try:
        if _on_android() or not _pc_x86_64():
            return False
    except Exception:
        return False
    _raw = str(os.environ.get("MANGA_OV2_CTC", "") or "").strip().lower()
    if _raw:
        return _raw not in ("0", "off", "false", "no", "disabled")
    return True


def _ov2_ctc_lang_indices(vocab, lang: str):
    """Build sorted int32 array of allowed CTC token IDs for one or more languages.

    Strict mode: non-Latin languages (`ja`, `zh`, `ko`, `ar`, `fa`, `ru`) do NOT
    include ASCII letters A-Za-z unless `en`/`latin` is also selected (e.g. `"ja+en"`).
    Digits 0-9 and punctuation remain allowed so numbers like `9분` / `第4話` work.
    """
    _raw = str(lang or "en").strip().lower()
    _parts = [p.strip() for p in re.split(r"[,+\s]+", _raw) if p.strip()]
    if not _parts:
        _parts = ["en"]
    _norm = set()
    for _p in _parts:
        if _p in ("all", "multi", "auto"):
            return np.arange(len(vocab), dtype=np.int32)
        if _p in ("en", "english", "latin", "fr", "french", "de", "german",
                  "es", "spanish", "it", "italian", "pt", "portuguese"):
            _norm.add("en")
        elif _p in ("zh", "ch", "chinese", "ch_sim", "zh_hans", "zh_hant",
                    "zh-tw", "zh_tw", "chin", "cn"):
            _norm.add("zh")
        elif _p in ("ja", "jp", "japan", "japanese"):
            _norm.add("ja")
        elif _p in ("ko", "kr", "korean", "hangul"):
            _norm.add("ko")
        elif _p in ("ar", "fa", "arabic", "persian"):
            _norm.add("ar")
        elif _p in ("ru", "cyrillic", "russian"):
            _norm.add("ru")
        else:
            return np.arange(len(vocab), dtype=np.int32)
    _want_en = "en" in _norm
    _want_zh = "zh" in _norm
    _want_ja = "ja" in _norm
    _want_ko = "ko" in _norm
    _want_ar = "ar" in _norm
    _want_ru = "ru" in _norm
    _keep = [0]
    for _i in range(1, len(vocab)):
        _ch = vocab[_i]
        if not isinstance(_ch, str) or len(_ch) != 1:
            continue
        _cp = ord(_ch)
        _digit = 48 <= _cp <= 57
        _ascii_alpha = (65 <= _cp <= 90) or (97 <= _cp <= 122)
        _ascii_print = 32 <= _cp <= 126
        _fw = 0xFF01 <= _cp <= 0xFF5E
        _fw_alpha = (0xFF21 <= _cp <= 0xFF3A) or (0xFF41 <= _cp <= 0xFF5A)
        _cjk = (0x4E00 <= _cp <= 0x9FFF or 0x3400 <= _cp <= 0x4DBF
                or 0xF900 <= _cp <= 0xFAFF or 0x20000 <= _cp <= 0x2EBEF)
        _ok = _digit or (_ch in _OV2_COMMON_PUNCT)
        if _want_en and (_ascii_print or _ch in _OV2_COMMON_PUNCT):
            _ok = True
        if not _ok and _want_zh:
            _ok = (_ch in _OV2_ZH_PUNCT) or _cjk or (_fw and not _fw_alpha)
        if not _ok and _want_ja:
            _ok = ((_ch in _OV2_JA_PUNCT) or (0x3040 <= _cp <= 0x30FF)
                   or (0x31F0 <= _cp <= 0x31FF) or (0xFF65 <= _cp <= 0xFF9F)
                   or _cjk or (_fw and not _fw_alpha))
        if not _ok and _want_ko:
            _ok = ((_ch in _OV2_ZH_PUNCT) or (0xAC00 <= _cp <= 0xD7AF)
                   or (0x1100 <= _cp <= 0x11FF) or (0x3130 <= _cp <= 0x318F)
                   or (_fw and not _fw_alpha))
        if not _ok and _want_ar:
            _ok = ((_ch in "،؛؟ـ") or (0x0600 <= _cp <= 0x06FF)
                   or (0x0750 <= _cp <= 0x077F) or (0xFB50 <= _cp <= 0xFDFF)
                   or (0xFE70 <= _cp <= 0xFEFF))
        if not _ok and _want_ru:
            _ok = 0x0400 <= _cp <= 0x04FF
        if _ok and not _want_en and _ascii_alpha:
            _ok = False
        if _ok:
            _keep.append(_i)
    return np.asarray(_keep, dtype=np.int32)


class _Ov2CtcOcrEngine:
    """Fast CPU OCR engine: PP-OCRv6_det_small + OpenOCRv2-Rec-CTC via OpenVINO
    with pre-argmax per-language vocabulary slicing and shape-grouped batching."""

    _DET_MEAN = np.asarray((0.485, 0.456, 0.406), dtype=np.float32)
    _DET_STD = np.asarray((0.229, 0.224, 0.225), dtype=np.float32)

    def __init__(self, det_cm, rec_cm, vocab, allow_idx,
                 limit_side_len: int = 960, limit_type: str = "max",
                 batch_size: int = 8, backend: str = "openvino",
                 det_in_name: str = "", rec_in_name: str = "",
                 backend_label: str = ""):
        from rapidocr.ch_ppocr_det.utils import DBPostProcess
        self._det_cm = det_cm
        self._rec_cm = rec_cm
        self._backend = backend
        self._det_in_name = det_in_name
        self._rec_in_name = rec_in_name
        self._vocab = vocab
        self._allow_idx = allow_idx
        self._limit_side = max(320, min(1600, int(limit_side_len or 960)))
        self._limit_type = limit_type if limit_type in ("min", "max") else "max"
        self._batch_size = max(1, min(16, int(batch_size or 8)))
        self._db_post = DBPostProcess(
            thresh=0.3, box_thresh=0.5, max_candidates=1000, unclip_ratio=1.6)
        self._local = threading.local()
        self._ov_lock = _DML_RUN_LOCK if re.search("dml|directml", str(backend_label), re.I) else None
        self.backend_name = backend_label or ("OpenVINO" if backend == "openvino" else "ONNXRuntime")
        self.lang_tokens = int(len(allow_idx))

    def _run_det(self, arr: np.ndarray) -> np.ndarray:
        if self._backend == "ort":
            if self._ov_lock is not None:
                with self._ov_lock:
                    return self._det_cm.run(None, {self._det_in_name: arr})[0]
            return self._det_cm.run(None, {self._det_in_name: arr})[0]
        return self._det_req().infer({0: arr})[0]

    def _run_rec(self, batch: np.ndarray) -> np.ndarray:
        if self._backend == "ort":
            if self._ov_lock is not None:
                with self._ov_lock:
                    return self._rec_cm.run(None, {self._rec_in_name: batch})[0]
            return self._rec_cm.run(None, {self._rec_in_name: batch})[0]
        return self._rec_req().infer({0: batch})[0]

    def _det_req(self):
        _r = getattr(self._local, "det_req", None)
        if _r is None:
            _r = self._det_cm.create_infer_request()
            self._local.det_req = _r
        return _r

    def _rec_req(self):
        _r = getattr(self._local, "rec_req", None)
        if _r is None:
            _r = self._rec_cm.create_infer_request()
            self._local.rec_req = _r
        return _r

    def _detect_boxes(self, image_bgr: np.ndarray):
        h, w = image_bgr.shape[:2]
        if h < 4 or w < 4:
            return []
        if self._limit_type == "max" and max(h, w) > self._limit_side:
            _ratio = self._limit_side / float(max(h, w))
        elif self._limit_type == "min" and min(h, w) < self._limit_side:
            _ratio = self._limit_side / float(min(h, w))
        else:
            _ratio = 1.0
        rh = max(32, int(round(h * _ratio / 32.0) * 32))
        rw = max(32, int(round(w * _ratio / 32.0) * 32))
        rz = cv2.resize(image_bgr, (rw, rh)) if (rw != w or rh != h) else image_bgr
        arr = ((rz.astype(np.float32) * (1.0 / 255.0) - self._DET_MEAN)
               / self._DET_STD).transpose(2, 0, 1)[None]
        pred = self._run_det(np.ascontiguousarray(arr))
        boxes, _ = self._db_post(pred, (h, w))
        if boxes is None or len(boxes) == 0:
            return []
        quads = []
        for _b in boxes:
            _q = np.asarray(_b, dtype=np.float32).reshape(-1, 2)
            if _q.shape[0] >= 4 and np.ptp(_q[:, 0]) >= 3 and np.ptp(_q[:, 1]) >= 3:
                quads.append(_q[:4])
        quads.sort(key=lambda q: (float(q[0, 1]), float(q[0, 0])))
        return quads

    @staticmethod
    def _order_quad(pts: np.ndarray) -> np.ndarray:
        _c = pts[np.argsort(pts[:, 0], kind="stable")]
        _l = _c[:2][np.argsort(_c[:2, 1], kind="stable")]
        _r = _c[2:][np.argsort(_c[2:, 1], kind="stable")]
        return np.asarray([_l[0], _r[0], _r[1], _l[1]], dtype=np.float32)

    def crop_text_regions(self, image_bgr: np.ndarray, boxes):
        out = []
        for _b in boxes:
            _pts = np.asarray(_b, dtype=np.float32).reshape(-1, 2)[:4]
            if _pts.shape[0] != 4:
                continue
            _pts = self._order_quad(_pts)
            w1 = float(np.linalg.norm(_pts[0] - _pts[1]))
            w2 = float(np.linalg.norm(_pts[2] - _pts[3]))
            h1 = float(np.linalg.norm(_pts[0] - _pts[3]))
            h2 = float(np.linalg.norm(_pts[1] - _pts[2]))
            cw = max(2, int(round(max(w1, w2))))
            ch = max(2, int(round(max(h1, h2))))
            dst = np.array([[0, 0], [cw, 0], [cw, ch], [0, ch]], dtype=np.float32)
            M = cv2.getPerspectiveTransform(_pts, dst)
            crop = cv2.warpPerspective(
                image_bgr, M, (cw, ch),
                borderMode=cv2.BORDER_REPLICATE, flags=cv2.INTER_CUBIC)
            if crop.shape[0] >= 1.5 * crop.shape[1]:
                crop = np.ascontiguousarray(np.rot90(crop))
            out.append(crop)
        return out

    def _decode_row(self, row: np.ndarray):
        _allow = self._allow_idx
        _sub = row[:, _allow]
        _local_ids = _sub.argmax(axis=1)
        _ids = _allow[_local_ids]
        _prev = np.concatenate(([0], _ids[:-1]))
        _sel = (_ids != 0) & (_ids != _prev)
        if not _sel.any():
            return "", 0.0
        _scores = _sub[np.arange(len(_local_ids)), _local_ids]
        _txt = "".join(self._vocab[int(_i)] for _i in _ids[_sel])
        return _txt, float(_scores[_sel].mean())

    def _rec_crops(self, crops):
        if not crops:
            return [], []
        from PIL import Image as _PILImage
        groups = {}
        for _i, _c in enumerate(crops):
            if _c is None or getattr(_c, "size", 0) == 0 or min(_c.shape[:2]) < 2:
                continue
            _h, _w = _c.shape[:2]
            _ratio = min(20, max(1, round(_w / max(1.0, float(_h)))))
            _sz = _OV2_REC_SIZES[_ratio - 1] if _ratio <= 4 else (32 * _ratio, 32)
            groups.setdefault(_sz, []).append((_i, _c))
        txts = [""] * len(crops)
        scores = [0.0] * len(crops)
        _bs = self._batch_size
        for _sz, _items in groups.items():
            _tw, _th = _sz
            for _st in range(0, len(_items), _bs):
                _chunk = _items[_st:_st + _bs]
                _batch = np.empty((len(_chunk), 3, _th, _tw), dtype=np.float32)
                for _bi, (_, _c) in enumerate(_chunk):
                    _rgb = _PILImage.fromarray(_c[:, :, ::-1]).resize(
                        _sz, _PILImage.Resampling.BICUBIC)
                    _arr = np.asarray(_rgb, dtype=np.float32).transpose(2, 0, 1)
                    _batch[_bi] = (_arr * (1.0 / 255.0) - 0.5) * 2.0
                _probs = self._run_rec(_batch)
                for _bi, (_oi, _) in enumerate(_chunk):
                    txts[_oi], scores[_oi] = self._decode_row(_probs[_bi])
        return txts, scores

    def recognize_txt(self, strips):
        _txts, _scores = self._rec_crops(list(strips or []))
        return _OvOcrResult([], _txts, _scores)

    def __call__(self, image_bgr, use_det=True, use_cls=False, use_rec=True, **kw):
        if image_bgr is None or getattr(image_bgr, "size", 0) == 0:
            return _OvOcrResult([], [], [])
        if not use_det:
            if not use_rec:
                return _OvOcrResult([], [], [])
            _txts, _scores = self._rec_crops([image_bgr])
            return _OvOcrResult([], _txts, _scores)
        quads = self._detect_boxes(image_bgr)
        if not quads:
            return _OvOcrResult([], [], [])
        if not use_rec:
            return _OvOcrResult(quads, [], [])
        crops = self.crop_text_regions(image_bgr, quads)
        _txts, _scores = self._rec_crops(crops)
        _b, _t, _s = [], [], []
        for _q, _tx, _sc in zip(quads, _txts, _scores):
            if str(_tx or "").strip():
                _b.append(_q)
                _t.append(str(_tx))
                _s.append(float(_sc))
        return _OvOcrResult(_b, _t, _s)


# Optional CPU recognizer. Use the existing detector, crop order and result API.
_AR_REV = "36b196a78beb0964a2714b638598170da871249b"
_AR_FILES = (
    ("openocrv2_rec_ar_int8.onnx", "ar/int8/recognizer.onnx",
     "51d95a9cf0ffa9083094fa7e957fcd9e2e671b27d04c56f00282e97b67b9bfd1"),
    ("openocrv2_ar_decoder.safetensors", "ar/int8/decoder.safetensors",
     "4bfadbe2a78152603039f8b242afd0f91ffa03570a2a34904b377e8f166a644c"),
    ("openocrv2_ar_preprocess.json", "ar/preprocess.json",
     "d5b67a0bfe9468ae0aabf7ca1f48d4d1488588182512e16fe6fe1d0b6668ad39"),
)
_AR_GPU_FILES = (
    ("openocrv2_rec_ar_fp16.onnx", "ar/fp16/recognizer.onnx",
     "6b87199a6902c420d9e3cdfb31dbaeb766ee97d6550e1fb02f4b0ddcbeba8a20"),
    ("openocrv2_ar_decoder_fp16.safetensors", "ar/fp16/decoder.safetensors",
     "520f48ad4101943284c43d2eca16600dde3744aaf23e7c2c14225d047f2f9df5"),
    _AR_FILES[-1],
)
_AR_LOCK = threading.RLock()


def _ov2_ar_files(mdir=None, fp16=False):
    """Use verified release assets, falling back to the same pinned upstream revision."""
    import hashlib
    root = os.getenv("MANGA_OV2_AR_DIR")
    directory = root or mdir or _model_cache_dir("rapidocr_models")
    paths = []
    for asset, name, expected in (_AR_GPU_FILES if fp16 else _AR_FILES):
        _raise_if_stop()
        path = os.path.join(directory, asset)
        if root and not os.path.isfile(path):
            path = os.path.join(root, name)

        def verify(filename):
            with open(filename, "rb") as stream:
                return hashlib.file_digest(stream, "sha256").hexdigest() == expected

        with _dl_file_lock(os.path.abspath(path)):
            if root:
                # A user-supplied offline directory must never be modified.
                if not verify(path):
                    raise ValueError(f"OpenOCRv2 AR checksum mismatch: {asset}")
            elif not os.path.isfile(path) or not verify(path):
                os.makedirs(directory, exist_ok=True)
                candidate = path + ".download"
                for url in (
                    _RAPIDOCR_MIRROR + asset,
                    "https://github.com/amirwolf512k/Manga-AutoTranslate/releases/download/models/" + asset,
                    f"https://huggingface.co/Yesianrohn/OpenOCRv2-CPU/resolve/{_AR_REV}/{name}",
                ):
                    _raise_if_stop()
                    try:
                        _dl_to(url, candidate, name=asset, attempts=1)
                        if not verify(candidate):
                            os.remove(candidate)
                            continue
                        os.replace(candidate, path)
                        break
                    except JobCancelled:
                        raise
                    except Exception:
                        continue
                else:
                    raise RuntimeError(f"No verified OpenOCRv2 AR download for {asset}")
        paths.append(path)
    return paths


def _ov2_ar_wanted(lang):
    if sys.version_info < (3, 11) or np.dtype(np.intp).itemsize < 8:
        return False
    value = os.getenv("MANGA_OV2_AR", "auto").strip().lower()
    if value != "auto":
        return value in ("1", "on", "yes", "true")
    languages = set(re.split(r"[,+\s]+", str(lang).lower().strip()))
    return languages <= {"en", "english", "latin", "ja", "jp", "japan", "japanese",
                         "zh", "ch", "chinese", "ch_sim", "zh_hans", "zh_hant",
                         "zh_tw", "zh-tw", "ko", "kr", "korean", "cn", "chin", "hangul", "multi"}


def _ov2_ar_loop_noise(text: str, score: float) -> bool:
    if not text or score >= 0.68 or len(text) < 20:
        return False
    toks = text.split()
    if len(toks) >= 6:
        from collections import Counter
        top_n = Counter(toks).most_common(1)[0][1]
        if top_n >= max(5, int(len(toks) * 0.55)):
            return True
    return False


def _ov2_ar_script_allowed(text: str, allow_langs: set) -> bool:
    if not text or not allow_langs or ("multi" in allow_langs):
        return True
    has_lat = has_ko = has_ja = has_han = has_ar = has_ru = False
    for ch in text:
        o = ord(ch)
        if ch.isascii() and ch.isalpha():
            has_lat = True
        elif 0xAC00 <= o <= 0xD7AF or 0x1100 <= o <= 0x11FF or 0x3130 <= o <= 0x318F:
            has_ko = True
        elif 0x3040 <= o <= 0x30FF or 0x31F0 <= o <= 0x31FF or 0xFF65 <= o <= 0xFF9F:
            has_ja = True
        elif 0x4E00 <= o <= 0x9FFF or 0x3400 <= o <= 0x4DBF or 0xF900 <= o <= 0xFAFF:
            has_han = True
        elif 0x0600 <= o <= 0x06FF or 0x0750 <= o <= 0x077F:
            has_ar = True
        elif 0x0400 <= o <= 0x04FF:
            has_ru = True
    if not (has_lat or has_ko or has_ja or has_han or has_ar or has_ru):
        return True
    if has_ko and "ko" in allow_langs:
        return True
    if has_ja and "ja" in allow_langs:
        return True
    if has_han and ("ja" in allow_langs or "zh" in allow_langs):
        return True
    if has_ar and "ar" in allow_langs:
        return True
    if has_ru and "ru" in allow_langs:
        return True
    if has_lat and "en" in allow_langs:
        return True
    return False


class _Ov2ArOcrEngine(_Ov2CtcOcrEngine):
    variant = "AR-INT8"

    def _retry_kanji(self, images, rows):
        """Vote on marginal Japanese lines with several tighter vertical margins."""
        from collections import Counter
        choices, crops = [], []
        for i, (im, (text, score)) in enumerate(zip(images, rows)):
            h, w = im.shape[:2]
            if not (.50 < score < .87 and w >= 2*h and h >= 12 and re.search("[一-鿿]", text)):
                continue
            for pad in sorted({round(h*f) for f in (.10, .15, .20)}):
                choices.append(i)
                crops.append(im[pad:-pad])
        if not crops:
            return rows
        _raise_if_stop()
        votes = {}
        for i, (text, score) in zip(choices, self._ar(crops)):
            old, baseline = rows[i]
            if (score >= baseline - .04 and re.search("[一-鿿]", text)
                    and sum(map(str.isalnum, text)) == sum(map(str.isalnum, old))):
                votes.setdefault(i, []).append((text, score))
        rows = list(rows)
        for i, results in votes.items():
            text, count = Counter(t for t, _ in results).most_common(1)[0]
            if count >= 2 and text != rows[i][0]:
                rows[i] = (text, min(score for t, score in results if t == text))
        return rows

    def _rec_crops(self, crops):
        import hashlib
        texts, scores = [""] * len(crops), [0.] * len(crops)
        # Some low-confidence rescues return exactly the same line. Cache
        # only hashes + results, per worker and per engine (thus per language).
        cache = getattr(self._local, "lines", None)
        if cache is None:
            cache = self._local.lines = {}
        pending = {}
        for i, crop in enumerate(crops):
            if crop is None or not crop.size or min(crop.shape[:2]) < 2:
                continue
            key = (crop.shape, hashlib.blake2b(
                np.ascontiguousarray(crop), digest_size=16).digest())
            if key in cache:
                texts[i], scores[i] = cache[key]
            else:
                pending.setdefault(key, []).append(i)
        if pending:
            # OpenVINO shares output buffers and the BLAS limiter is process-wide.
            with _AR_LOCK:
                images = [crops[idx[0]][:, :, ::-1] for idx in pending.values()]
                rows = self._ar(images)
                if getattr(self, "_japanese", False):
                    rows = self._retry_kanji(images, rows)
            if len(rows) != len(pending):
                raise ValueError("Incomplete OpenOCRv2 AR batch")
            for (key, indices), (text, score) in zip(pending.items(), rows):
                sc_f = float(score) if np.isfinite(score) else 0.0
                if _ov2_ar_loop_noise(text, sc_f):
                    text, sc_f = "", 0.0
                if len(cache) >= 96:
                    cache.pop(next(iter(cache)))
                cache[key] = (text, sc_f)
                for i in indices:
                    texts[i], scores[i] = cache[key]
        _strict = getattr(self, "_strict_langs", None)
        if _strict and not ("en" in _strict or "multi" in _strict):
            if not any(_ov2_ar_script_allowed(t, _strict) and any(c.isalpha() and not c.isascii() for c in t) for t in texts if t):
                for i, t in enumerate(texts):
                    if t and not _ov2_ar_script_allowed(t, _strict):
                        texts[i], scores[i] = "", 0.0
        return texts, scores


def _ov2_gpu_candidates():
    try:
        _preload_pip_cuda_libs()
    except Exception:
        pass
    try:
        import torch as _t_cu
        if _t_cu.cuda.is_available():
            _ = _t_cu.empty(1, device="cuda")
    except Exception:
        pass
    try:
        if hasattr(ort, "preload_dlls"):
            try:
                ort.preload_dlls(cuda=True, cudnn=True, msvc=True, directory="")
            except TypeError:
                ort.preload_dlls()
    except Exception:
        pass
    try:
        _avail = list(ort.get_available_providers() or [])
    except Exception:
        _avail = []
    _gpu_cands = []
    # A failed LaMa session does not decide the OCR model's capabilities.
    if "CUDAExecutionProvider" in _avail:
        _gpu_cands.append(("CUDA", ["CUDAExecutionProvider", "CPUExecutionProvider"], 16, False))
    if "DmlExecutionProvider" in _avail and os.name == "nt":
        _gpu_cands.append(("DirectML", ["DmlExecutionProvider", "CPUExecutionProvider"], 16, True))
    return _gpu_cands


def _ov2_gpu_sessions(_det_p, _rec_p, _provs, _is_dml):
    _so = ort.SessionOptions()
    _so.log_severity_level = 3
    _so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    if _is_dml:
        _so.enable_mem_pattern = False
        _so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    _popts = None
    try:
        _popts = _build_provider_options(_provs)
    except Exception:
        _popts = None
    try:
        _det_s = ort.InferenceSession(_det_p, _so, providers=_provs, provider_options=_popts)
        _rec_s = ort.InferenceSession(_rec_p, _so, providers=_provs, provider_options=_popts)
    except TypeError:
        _det_s = ort.InferenceSession(_det_p, _so, providers=_provs)
        _rec_s = ort.InferenceSession(_rec_p, _so, providers=_provs)
    for session in (_det_s, _rec_s):
        if session.get_providers()[0] != _provs[0]:
            raise RuntimeError(f"ORT failed to activate {_provs[0]}")
        if hasattr(session, "disable_fallback"):
            session.disable_fallback()
    return _det_s, _rec_s


def _patch_ov2_ar_decoder(decoder):
    if getattr(decoder, "_manga_fast_matmul", False):
        return decoder
    for _l in getattr(decoder, "layers", ()):
        _l._inv_sq = np.float32(_l.size ** -0.5)
    _inv_eps = np.float32(1e-6)

    def _fast_decode(memory):
        memory = np.ascontiguousarray(memory, dtype=np.float32)
        if memory.ndim != 3 or memory.shape[2] != decoder.dim or not memory.shape[1]:
            raise ValueError(f"Expected AR memory [B,N,{decoder.dim}], received {memory.shape}")
        batch = len(memory)
        if not batch:
            return []
        projected = [layer.project(memory) for layer in decoder.layers]
        n_layers = len(decoder.layers)
        cache = np.empty((n_layers, 2, batch, decoder.heads, decoder.limit, decoder.size), np.float32)
        rows = np.arange(batch)
        previous = np.full(batch, decoder.bos, dtype=np.int64)
        pieces = [[] for _ in range(batch)]
        confidence = np.zeros(batch, dtype=np.float64)
        cos_all, sin_all = decoder.cos, decoder.sin
        emb, vocab, out_norm = decoder.embedding, decoder.vocab, decoder.out_norm
        layers = decoder.layers
        chars_arr = decoder.characters
        for step in range(decoder.limit):
            x = emb[previous]
            b = len(x)
            c_st = cos_all[step]
            s_st = sin_all[step]
            for li in range(n_layers):
                l = layers[li]
                kv = projected[li]
                past = cache[li]
                xn = x * (l.n1 / np.sqrt(np.mean(x * x, axis=-1, keepdims=True) + _inv_eps))
                qkv = (xn @ l.qkv).reshape(b, 3, l.heads, l.size)
                qk = qkv[:, :2]
                ev = qk[..., ::2]
                od = qk[..., 1::2]
                q = np.empty((b, l.heads, l.size), np.float32)
                q[..., ::2] = ev[:, 0] * c_st - od[:, 0] * s_st
                q[..., 1::2] = ev[:, 0] * s_st + od[:, 0] * c_st
                k_past = past[0, :b]
                v_past = past[1, :b]
                k_past[:, :, step, ::2] = ev[:, 1] * c_st - od[:, 1] * s_st
                k_past[:, :, step, 1::2] = ev[:, 1] * s_st + od[:, 1] * c_st
                v_past[:, :, step] = qkv[:, 2]
                sc = np.matmul(q[:, :, None, :], k_past[:, :, :step + 1].swapaxes(-1, -2))[:, :, 0, :]
                sc *= l._inv_sq
                sc -= sc.max(-1, keepdims=True)
                np.exp(sc, out=sc)
                sc /= sc.sum(-1, keepdims=True)
                att = np.matmul(sc[:, :, None, :], v_past[:, :, :step + 1])[:, :, 0, :].reshape(b, -1)
                x = x + att @ l.proj
                xn = x * (l.n2 / np.sqrt(np.mean(x * x, axis=-1, keepdims=True) + _inv_eps))
                qc = (xn @ l.q).reshape(b, l.heads, l.size)
                sc2 = np.matmul(qc[:, :, None, :], kv[0].swapaxes(-1, -2))[:, :, 0, :]
                sc2 *= l._inv_sq
                sc2 -= sc2.max(-1, keepdims=True)
                np.exp(sc2, out=sc2)
                sc2 /= sc2.sum(-1, keepdims=True)
                att2 = np.matmul(sc2[:, :, None, :], kv[1])[:, :, 0, :].reshape(b, -1)
                x = x + att2 @ l.cross
                xn = x * (l.n3 / np.sqrt(np.mean(x * x, axis=-1, keepdims=True) + _inv_eps))
                pair = xn @ l.up
                h2 = pair.shape[1] // 2
                gate = pair[:, :h2]
                up = pair[:, h2:]
                x = x + ((gate / (1.0 + np.exp(-np.clip(gate, -80.0, 80.0)))) * up) @ l.down
            xo = x * (out_norm / np.sqrt(np.mean(x * x, axis=-1, keepdims=True) + _inv_eps))
            logits = xo @ vocab
            ids_out = np.argmax(logits, axis=1)
            best = logits[np.arange(len(ids_out)), ids_out]
            if not np.isfinite(best).all():
                raise ValueError("Nonfinite AR decoder scores")
            keep = np.flatnonzero(ids_out)
            if not len(keep):
                break
            logits -= best[:, None]
            np.exp(logits, out=logits)
            scores = 1.0 / logits.sum(axis=1)
            for pos in keep:
                r = rows[pos]
                pieces[r].append(chars_arr[ids_out[pos]])
                confidence[r] += scores[pos]
            if len(keep) < len(rows):
                cache[:, :, :len(keep), :, :step + 1] = cache[:, :, keep, :, :step + 1]
                projected = [kv[:, keep] for kv in projected]
                rows = rows[keep]
                previous = ids_out[keep]
            else:
                previous = ids_out
        return [("".join(chars_l), float(sc / len(chars_l)) if chars_l else float("nan"))
                for chars_l, sc in zip(pieces, confidence)]

    decoder.__call__ = _fast_decode
    decoder._manga_fast_matmul = True
    return decoder


def _build_ov2_ar_engine(mdir, lang, det_speed, gpu=None):
    import json
    _ensure_ov2_ar_runtime()
    from safetensors.numpy import load_file
    from openocrv2_cpu.recognition import Recognizer
    from openocrv2_cpu.runtime import Ort, OV
    model, decoder, meta = _ov2_ar_files(mdir, fp16=bool(gpu))
    det_name = "PP-OCRv6_det_small.onnx"
    det_path = os.path.join(mdir, det_name)
    if not os.path.isfile(det_path):
        _ensure_rapidocr_models(mdir, files=[det_name])
    threads = min(4, _available_cpu_cores())
    with open(meta, encoding="utf-8") as f:
        config = json.load(f)
    is_dml = bool(gpu and gpu[3])
    if is_dml:
        widths = [64]*2 + [112, 160, 192] + [240]*2 + [304]*2 + [336] + [368]*2 + [416] + [496]*3 + [528]*2 + [624]*2
    else:
        widths = [64]*2 + [32 * r for r in range(3, 21)]
    _lang_parts = [p.strip().lower() for p in re.split(r"[,+\s]+", str(lang or "en")) if p.strip()]
    latin = set(_lang_parts) <= {"en", "english", "latin", "fr", "french", "de", "german",
                                 "es", "spanish", "it", "italian", "pt", "portuguese"}
    if latin:
        # Keep the original aspect ratio for medium Latin text instead of
        # stretching e.g. a 6:1 crop to 8:1.
        widths[2:7] = [96, 128, 160, 192, 224]
    det_backend = "ort"
    det_input = ""
    rec_bs = 16 if gpu else 12
    if gpu:
        label, providers, _, is_dml = gpu
        det_session, rec_session = _ov2_gpu_sessions(det_path, model, providers, is_dml)
        det_input = det_session.get_inputs()[0].name
        rec_input = rec_session.get_inputs()[0].name

        def encoder(batch):
            if is_dml:
                with _DML_RUN_LOCK:
                    return rec_session.run(None, {rec_input: batch})[0]
            return rec_session.run(None, {rec_input: batch})[0]

        backend = "ORT-" + label
    else:
        det_session = None
        try:
            import openvino as ov
            _core = ov.Core()
            try:
                _ov_cache = os.path.join(mdir, ".ov_cache")
                os.makedirs(_ov_cache, exist_ok=True)
                _core.set_property({"CACHE_DIR": _ov_cache})
            except Exception:
                pass
            encoder = OV(_core, model, threads)
            encoder(np.zeros((1, 3, 32, 64), np.float32))
            backend = "OpenVINO"
            try:
                _ov_cfg = {"PERFORMANCE_HINT": "LATENCY", "NUM_STREAMS": "1",
                           "INFERENCE_NUM_THREADS": int(threads),
                           "ENABLE_CPU_PINNING": False}
                det_session = _core.compile_model(det_path, "CPU", _ov_cfg)
                det_backend = "openvino"
            except Exception:
                det_session = None
        except (ImportError, OSError, RuntimeError, ValueError, AttributeError, TypeError):
            encoder = Ort(model, threads)
            backend = "ORT-CPU"
        if det_session is None:
            det = Ort(det_path, threads)
            det_session, det_input = det.session, det.input
    rec = Recognizer("ar", encoder, config, load_file(decoder), widths, rec_bs, threads)
    d = rec.decoder
    # Mixed scripts, brand names and acronyms occur in CJK dialogue.
    # Keep +en for CJK compaction and preserve EOS (0) with remapped BOS.
    _voc_spec = lang if latin else (str(lang or "multi") + "+en" if not ({"multi", "all", "auto"} & set(_lang_parts)) else "multi")
    if _voc_spec != "multi":
        ids = _ov2_ctc_lang_indices(d.characters[:d.bos], _voc_spec)
        if len(ids) < d.bos:
            d.characters = [d.characters[i] for i in ids]
            d.vocab = np.ascontiguousarray(d.vocab[:, ids])
            d.embedding = np.ascontiguousarray(d.embedding[[*ids, d.bos]])
            d.bos = len(ids)
    _patch_ov2_ar_decoder(d)
    policy = det_speed or {}
    engine = _Ov2ArOcrEngine(
        det_session, None, [], range(d.bos),
        limit_side_len=policy.get("Det.limit_side_len", 960),
        limit_type=policy.get("Det.limit_type", "max"),
        backend=det_backend, det_in_name=det_input, backend_label=backend)
    engine._ar = rec
    engine._japanese = bool({"ja", "jp", "japanese", "japan"} & set(_lang_parts))
    _sl = set()
    for _lp in _lang_parts:
        if _lp in ("multi", "all", "auto"):
            _sl.add("multi")
        elif _lp in ("en", "english", "latin", "fr", "french", "de", "german", "es", "spanish", "it", "italian", "pt", "portuguese"):
            _sl.add("en")
        elif _lp in ("ja", "jp", "japan", "japanese"):
            _sl.add("ja")
        elif _lp in ("ko", "kr", "korean", "hangul"):
            _sl.add("ko")
        elif _lp in ("zh", "ch", "chinese", "ch_sim", "zh_hans", "zh_hant", "zh-tw", "zh_tw", "chin", "cn"):
            _sl.add("zh")
        elif _lp in ("ar", "fa", "arabic", "persian"):
            _sl.add("ar")
        elif _lp in ("ru", "cyrillic", "russian"):
            _sl.add("ru")
    if _sl and "multi" not in _sl:
        engine._strict_langs = _sl
    if gpu:
        engine.variant = "AR-FP16"
        engine._cpu_args = (mdir, lang, det_speed)
        engine._run_det(np.zeros((1, 3, 64, 96), np.float32))
    engine._rec_crops([np.full((32, 128, 3), 255, np.uint8)])
    return engine


def _build_ov2_ctc_engine(mdir, lang: str, det_speed=None,
                          prefer_gpu: bool = False):
    if not _ov2_ctc_wanted() or not mdir:
        return None
    candidates = _ov2_gpu_candidates() if prefer_gpu else []
    if _ov2_ar_wanted(lang):
        for gpu in candidates:
            try:
                return _build_ov2_ar_engine(mdir, lang, det_speed, gpu=gpu)
            except JobCancelled:
                raise
            except Exception as exc:
                print(f"[!] OpenOCRv2 AR {gpu[0]} unavailable ({type(exc).__name__})")
        if prefer_gpu:
            print("[!] OpenOCRv2 AR: falling back to CPU INT8")
        try:
            return _build_ov2_ar_engine(mdir, lang, det_speed)
        except JobCancelled:
            raise
        except Exception as exc:
            print(f"[!] OpenOCRv2 AR unavailable ({type(exc).__name__}), using CTC")
    try:
        import json as _json
        _det_p = os.path.join(mdir, "PP-OCRv6_det_small.onnx")
        _rec_p = os.path.join(mdir, "openocrv2_rec_ctc.onnx")
        _voc_p = os.path.join(mdir, "openocrv2_ctc_characters.json")
        if not (os.path.isfile(_det_p) and os.path.isfile(_rec_p)
                and os.path.isfile(_voc_p)
                and os.path.getsize(_det_p) > 100_000
                and os.path.getsize(_rec_p) > 100_000
                and os.path.getsize(_voc_p) > 1000):
            try:
                _ensure_rapidocr_models(
                    mdir, files=["PP-OCRv6_det_small.onnx",
                                 "openocrv2_rec_ctc.onnx",
                                 "openocrv2_ctc_characters.json"])
            except Exception:
                pass
        if not (os.path.isfile(_det_p) and os.path.isfile(_rec_p)
                and os.path.isfile(_voc_p)
                and os.path.getsize(_det_p) > 100_000
                and os.path.getsize(_rec_p) > 100_000
                and os.path.getsize(_voc_p) > 1000):
            return None
        with open(_voc_p, encoding="utf-8") as _vf:
            _vocab = _json.load(_vf)
        if not isinstance(_vocab, list) or len(_vocab) < 100:
            return None
        _allow = _ov2_ctc_lang_indices(_vocab, lang)
        try:
            _ls = int((det_speed or {}).get("Det.limit_side_len", 960))
            _lt = str((det_speed or {}).get("Det.limit_type", "max"))
        except Exception:
            _ls, _lt = 960, "max"
        _eng = None
        _probe_img = np.full((96, 384, 3), 255, np.uint8)
        cv2.putText(_probe_img, "OCR PROBE 123", (12, 62),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.4, (0, 0, 0), 3)
        # 1) GPU paths (CUDA / DirectML) when requested and available
        if prefer_gpu:
            for _lbl, _provs, _bs, _is_dml in candidates:
                try:
                    _det_s, _rec_s = _ov2_gpu_sessions(_det_p, _rec_p, _provs, _is_dml)
                    _cand = _Ov2CtcOcrEngine(
                        _det_s, _rec_s, _vocab, _allow,
                        limit_side_len=_ls, limit_type=_lt, batch_size=_bs,
                        backend="ort",
                        det_in_name=_det_s.get_inputs()[0].name,
                        rec_in_name=_rec_s.get_inputs()[0].name,
                        backend_label=f"ORT-{_lbl}")
                    _pr = _cand(_probe_img)
                    _pt = " ".join(str(x) for x in (_pr.txts or [])).upper()
                    # Check digits/probe (even in non-English strict modes digits "123" are always allowed!)
                    if "123" in _pt or "PROBE" in _pt or "OCR" in _pt or len(_pr.txts or []) >= 1:
                        _eng = _cand
                        break
                except Exception:
                    _eng = None
                    continue
        # 2) CPU OpenVINO (fastest on x86_64 PC CPU)
        if _eng is None:
            try:
                import openvino as _ov
                _core = _ov.Core()
                try:
                    _cache = os.path.join(mdir, ".ov_cache")
                    os.makedirs(_cache, exist_ok=True)
                    _core.set_property({"CACHE_DIR": _cache})
                except Exception:
                    pass
                _cfg = {"PERFORMANCE_HINT": "LATENCY", "NUM_STREAMS": "1"}
                _det_cm = _core.compile_model(_det_p, "CPU", _cfg)
                _rec_cm = _core.compile_model(_rec_p, "CPU", _cfg)
                _eng = _Ov2CtcOcrEngine(
                    _det_cm, _rec_cm, _vocab, _allow,
                    limit_side_len=_ls, limit_type=_lt, batch_size=8,
                    backend="openvino", backend_label="OpenVINO")
            except Exception:
                _eng = None
        # 3) CPU ONNXRuntime fallback (Linux containers / HF Space without OpenVINO)
        if _eng is None:
            _so = ort.SessionOptions()
            _so.log_severity_level = 3
            _so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
            _so.intra_op_num_threads = min(4, _available_cpu_cores())
            _so.inter_op_num_threads = 1
            _so.add_session_config_entry("session.intra_op.allow_spinning", "0")
            _so.add_session_config_entry("session.inter_op.allow_spinning", "0")
            _det_s = ort.InferenceSession(_det_p, _so, providers=["CPUExecutionProvider"])
            _rec_s = ort.InferenceSession(_rec_p, _so, providers=["CPUExecutionProvider"])
            _eng = _Ov2CtcOcrEngine(
                _det_s, _rec_s, _vocab, _allow,
                limit_side_len=_ls, limit_type=_lt, batch_size=8,
                backend="ort",
                det_in_name=_det_s.get_inputs()[0].name,
                rec_in_name=_rec_s.get_inputs()[0].name,
                backend_label="ORT-CPU")
        _pr = _eng(_probe_img)
        _pt = " ".join(str(x) for x in (_pr.txts or [])).upper()
        if not ("123" in _pt or "PROBE" in _pt or "OCR" in _pt or len(_pr.txts or []) >= 1):
            return None
        return _eng
    except Exception as _e:
        try:
            print(f"[!] OpenOCRv2-CTC فعال نشد ({str(_e)[:110]}) → موتور قبلی")
        except Exception:
            pass
        return None


def _build_openvino_ocr_engine(mdir, det_name, rec_name,
                                det_speed=None):
    if not _pc_x86_64() or not _ov_ocr_enabled():
        return None
    try:
        if _ORT_CUDA_OK is True:
            return None
    except Exception:
        pass
    try:
        import os as _os
        det_path = _os.path.join(mdir or "", str(det_name or ""))
        rec_path = _os.path.join(mdir or "", str(rec_name or ""))
        if not (_os.path.isfile(det_path) and _os.path.isfile(rec_path)
                and _os.path.getsize(det_path) > 100_000
                and _os.path.getsize(rec_path) > 100_000):
            return None
        keys_path = ""
        for _k in ("ppocrv6_chars.txt", "korean_chars.txt",
                   "ppocr_keys_v1.txt", "en_dict.txt"):
            _kp = _os.path.join(mdir or "", _k)
            if _os.path.isfile(_kp) and _os.path.getsize(_kp) > 100:
                keys_path = _kp
                break
        _ov_threads = 0
        try:
            _ovt_raw = str(os.environ.get("MANGA_OV_THREADS", "") or "").strip().lower()
            if _ovt_raw in ("off", "none", "unlimited", "-1"):
                _ov_threads = -1
            elif _ovt_raw:
                _ov_threads = int(float(_ovt_raw))
        except Exception:
            _ov_threads = 0
        if _ov_threads == 0:
            _ov_threads = _cpu_ocr_budget()[1]
        try:
            _ls = int((det_speed or {}).get("Det.limit_side_len", 960))
            _lt = str((det_speed or {}).get("Det.limit_type", "max"))
            _ls = max(320, min(1280, _ls))
            _lt = _lt if _lt in ("min", "max") else "max"
        except Exception:
            _ls, _lt = 960, "max"

        try:
            from rapidocr import RapidOCR as _NewRapidOCR, EngineType as _ET
            if hasattr(_ET, "OPENVINO"):
                _p = {
                    "Det.engine_type": _ET.OPENVINO,
                    "Rec.engine_type": _ET.OPENVINO,
                    "Cls.engine_type": _ET.OPENVINO,
                    "Det.model_path": det_path,
                    "Rec.model_path": rec_path,
                    "Det.limit_side_len": _ls,
                    "Det.limit_type": _lt,
                    "Global.max_side_len": 100000,
                }
                _cls_p = _os.path.join(mdir or "", "ch_ppocr_mobile_v2.0_cls_mobile.onnx")
                if _os.path.isfile(_cls_p) and _os.path.getsize(_cls_p) > 100_000:
                    _p["Cls.model_path"] = _cls_p
                if keys_path:
                    _p["Rec.rec_keys_path"] = keys_path
                if _ov_threads > 0:
                    _p["EngineConfig.openvino.inference_num_threads"] = int(_ov_threads)
                _eng = _NewRapidOCR(params=_p)
                _probe = np.full((96, 384, 3), 255, np.uint8)
                cv2.putText(_probe, "OCR PROBE 123", (12, 62),
                            cv2.FONT_HERSHEY_SIMPLEX, 1.4, (0, 0, 0), 3)
                _pr = _eng(_probe)
                _pt = " ".join(str(x) for x in (getattr(_pr, "txts", None) or []))
                if "PROBE" in _pt or "OCR" in _pt:
                    return _OvNewApiAdapter(_eng)
        except Exception:
            pass

        from rapidocr_openvino import RapidOCR as _OvRapidOCR
        kw = {"det_model_path": det_path, "rec_model_path": rec_path}
        if _ov_threads > 0:
            kw["inference_num_threads"] = int(_ov_threads)
        kw["det_limit_side_len"] = _ls
        kw["det_limit_type"] = _lt
        kw["max_side_len"] = 100000
        if keys_path:
            kw["rec_keys_path"] = keys_path
        eng = _OvRapidOCR(**kw)
        if keys_path:
            try:
                _pp = eng.text_rec.postprocess_op
                _chars = [l.decode("utf-8").strip("\n").strip("\r\n")
                          for l in open(keys_path, "rb").readlines()]
                if len(_pp.character) == len(_chars) + 1:
                    _pp.character = ["blank"] + _chars + [" "]
                    _pp.dict = {c: i for i, c in enumerate(_pp.character)}
            except Exception:
                pass
        try:
            _probe = np.full((96, 384, 3), 255, np.uint8)
            cv2.putText(_probe, "OCR PROBE 123", (12, 62),
                        cv2.FONT_HERSHEY_SIMPLEX, 1.4, (0, 0, 0), 3)
            _pr = eng(_probe)
            _pi = _pr[0] if isinstance(_pr, tuple) else _pr
            _pt = " ".join(str(x[1]) for x in (_pi or [])
                           if isinstance(x, (list, tuple)) and len(x) >= 2)
            if "PROBE" not in _pt and "OCR" not in _pt:
                return None
        except Exception:
            return None
        return _OvOcrEngineAdapter(eng)
    except Exception as _e:
        try:
            print(f"[!] موتورِ OpenVINO OCR فعال نشد ({str(_e)[:110]}) "
                  f"→ ORT-CPU")
        except Exception:
            pass
        return None


_PAD_STATS = {"ms": 0.0, "n": 0, "lines": 0}

def _ocr_pad_white(img, pad: int):
    if img is None or getattr(img, "size", 0) == 0 or pad <= 0:
        return img
    try:
        return cv2.copyMakeBorder(
            img, pad, pad, pad, pad, cv2.BORDER_ISOLATED,
            (255.0, 255.0, 255.0))
    except Exception:
        return img

def _ocr_unpad_boxes(lines, pad: int, src_wh):
    if pad <= 0 or not lines:
        return lines
    _h, _w = int(src_wh[0]), int(src_wh[1])
    try:
        for _ln in lines:
            _b = _ln[0]
            _a = np.asarray(_b, dtype=np.float32)
            if _a.ndim != 2 or _a.shape[1] != 2 or _a.shape[0] < 4:
                continue
            _a[:, 0] -= pad
            _a[:, 1] -= pad
            np.clip(_a[:, 0], 0.0, max(0.0, float(_w - 1)), out=_a[:, 0])
            np.clip(_a[:, 1], 0.0, max(0.0, float(_h - 1)), out=_a[:, 1])
            if isinstance(_b, np.ndarray):
                _b[:] = _a
            else:
                _ln[0] = _a.tolist()
    except Exception:
        pass
    return lines

def _pad_stats_note(t0, nlines):
    try:
        _PAD_STATS["ms"] += (time.time() - t0) * 1000.0
        _PAD_STATS["n"] += 1
        _PAD_STATS["lines"] += int(nlines or 0)
        if _PAD_STATS["n"] % 8 == 0:
            print(f"[⚡] پدلِ اندروید: {_PAD_STATS['n']} OCR | "
                  f"مجموعِ {_PAD_STATS['ms'] / 1000.0:.1f}s | "
                  f"میانگینِ {_PAD_STATS['ms'] / max(1, _PAD_STATS['n']):.0f}ms | "
                  f"{_PAD_STATS['lines']} خط")
    except Exception:
        pass

def _ov2_android_ctc_wanted() -> bool:
    try:
        if not _on_android():
            return False
    except Exception:
        return False
    _raw = str(os.environ.get("MANGA_OV2_CTC", "") or "").strip().lower()
    if _raw:
        return _raw not in ("0", "off", "false", "no", "disabled")
    return True


def _ov2_order_quad(pts: np.ndarray) -> np.ndarray:
    _c = pts[np.argsort(pts[:, 0], kind="stable")]
    _l = _c[:2][np.argsort(_c[:2, 1], kind="stable")]
    _r = _c[2:][np.argsort(_c[2:, 1], kind="stable")]
    return np.asarray([_l[0], _r[0], _r[1], _l[1]], dtype=np.float32)


def _ov2_crop_quad(image_bgr: np.ndarray, quad: np.ndarray) -> np.ndarray:
    _pts = np.asarray(quad, dtype=np.float32).reshape(-1, 2)[:4]
    if _pts.shape[0] != 4:
        return np.zeros((0, 0, 3), dtype=np.uint8)
    _pts = _ov2_order_quad(_pts)
    w1 = float(np.linalg.norm(_pts[0] - _pts[1]))
    w2 = float(np.linalg.norm(_pts[2] - _pts[3]))
    h1 = float(np.linalg.norm(_pts[0] - _pts[3]))
    h2 = float(np.linalg.norm(_pts[1] - _pts[2]))
    cw = max(2, int(round(max(w1, w2))))
    ch = max(2, int(round(max(h1, h2))))
    dst = np.array([[0, 0], [cw, 0], [cw, ch], [0, ch]], dtype=np.float32)
    M = cv2.getPerspectiveTransform(_pts, dst)
    crop = cv2.warpPerspective(
        image_bgr, M, (cw, ch),
        borderMode=cv2.BORDER_REPLICATE, flags=cv2.INTER_CUBIC)
    if crop.shape[0] >= 1.5 * crop.shape[1]:
        crop = np.ascontiguousarray(np.rot90(crop))
    return crop


class _Ov2AndroidRec:
    """No-root Android OpenOCRv2-CTC engine using the APK's ORT Java shim
    (CPU only, threads=4, no XNNPACK) with exact PC-parity line detection
    (pad=0, use_dilation=False) and pre-argmax language vocab slicing."""

    _DET_MEAN = np.asarray((0.485, 0.456, 0.406), dtype=np.float32)
    _DET_STD = np.asarray((0.229, 0.224, 0.225), dtype=np.float32)

    def __init__(self, sess, in_name: str, vocab, allow_idx,
                 det_sess=None, det_in_name: str = ""):
        self._sess = sess
        self._in_name = in_name
        self._det_sess = det_sess
        self._det_in_name = det_in_name
        self._db_post = None
        if det_sess is not None:
            try:
                from rapidocr.ch_ppocr_det.utils import DBPostProcess
                self._db_post = DBPostProcess(
                    thresh=0.3, box_thresh=0.5, max_candidates=1000, unclip_ratio=1.6)
            except Exception:
                self._det_sess = None
        self._vocab = vocab
        self._allow_idx = allow_idx
        self._lock = threading.Lock()
        self.lang_tokens = int(len(allow_idx))

    def detect_boxes(self, image_bgr: np.ndarray, limit_side: int = 960):
        if self._det_sess is None or self._db_post is None:
            return None
        if image_bgr is None or getattr(image_bgr, "size", 0) == 0:
            return []
        h, w = image_bgr.shape[:2]
        if h < 4 or w < 4:
            return []
        _ratio = float(limit_side) / float(max(h, w)) if max(h, w) > limit_side else 1.0
        rh = max(32, int(round(h * _ratio / 32.0) * 32))
        rw = max(32, int(round(w * _ratio / 32.0) * 32))
        rz = cv2.resize(image_bgr, (rw, rh)) if (rw != w or rh != h) else image_bgr
        arr = ((rz.astype(np.float32) * (1.0 / 255.0) - self._DET_MEAN)
               / self._DET_STD).transpose(2, 0, 1)[None]
        with self._lock:
            pred = self._det_sess.run(None, {self._det_in_name: np.ascontiguousarray(arr)})[0]
        boxes, _ = self._db_post(pred, (h, w))
        if boxes is None or len(boxes) == 0:
            return []
        quads = []
        for _b in boxes:
            _q = np.asarray(_b, dtype=np.float32).reshape(-1, 2)
            if _q.shape[0] >= 4 and np.ptp(_q[:, 0]) >= 3 and np.ptp(_q[:, 1]) >= 3:
                quads.append(_q[:4])
        quads.sort(key=lambda q: (float(q[0, 1]), float(q[0, 0])))
        return quads

    def _decode_row(self, row: np.ndarray):
        _allow = self._allow_idx
        _sub = row[:, _allow]
        _local_ids = _sub.argmax(axis=1)
        _ids = _allow[_local_ids]
        _prev = np.concatenate(([0], _ids[:-1]))
        _sel = (_ids != 0) & (_ids != _prev)
        if not _sel.any():
            return "", 0.0
        _scores = _sub[np.arange(len(_local_ids)), _local_ids]
        _txt = "".join(self._vocab[int(_i)] for _i in _ids[_sel])
        return _txt, float(_scores[_sel].mean())

    def recognize(self, crop_bgr: np.ndarray):
        if crop_bgr is None or getattr(crop_bgr, "size", 0) == 0 or min(crop_bgr.shape[:2]) < 2:
            return "", 0.0
        from PIL import Image as _PILImage
        _h, _w = crop_bgr.shape[:2]
        _ratio = min(20, max(1, round(_w / max(1.0, float(_h)))))
        _sz = _OV2_REC_SIZES[_ratio - 1] if _ratio <= 4 else (32 * _ratio, 32)
        _rgb = _PILImage.fromarray(crop_bgr[:, :, ::-1]).resize(
            _sz, _PILImage.Resampling.BICUBIC)
        _arr = np.asarray(_rgb, dtype=np.float32).transpose(2, 0, 1)[None]
        _inp = np.ascontiguousarray((_arr * (1.0 / 255.0) - 0.5) * 2.0, dtype=np.float32)
        with self._lock:
            _probs = self._sess.run(None, {self._in_name: _inp})[0]
        return self._decode_row(_probs[0])


def _patch_android_ort_fast_copy():
    """Patch older APK onnxruntime shims at runtime so OnnxTensor -> numpy uses
    1 bulk Java FloatBuffer.get(float[]) call instead of iterating floats in Python."""
    try:
        if not _on_android() or getattr(ort, "_manga_fast_copy_patched", False):
            return
        from java import jarray as _ja, jfloat as _jf

        def _fast_out(t):
            try:
                shape = [int(v) for v in list(t.getInfo().getShape())]
                n = 1
                for d in shape:
                    n *= int(d)
                if n <= 0:
                    return np.empty(shape, dtype=np.float32)
                fb = t.getFloatBuffer()
                try:
                    mv = memoryview(fb)
                    arr = np.frombuffer(mv, dtype=np.float32)
                    if arr.size == n:
                        return arr.reshape(shape).copy()
                except Exception:
                    pass
                try:
                    if fb.hasArray():
                        ja = fb.array()
                        off = int(fb.arrayOffset()) + int(fb.position())
                        arr = np.asarray(ja, dtype=np.float32)
                        if arr.size >= off + n:
                            return arr[off:off + n].reshape(shape).copy()
                except Exception:
                    pass
                ja = _ja(_jf)(n)
                fb.duplicate().get(ja)
                arr = np.asarray(ja, dtype=np.float32)
                if arr.size == n:
                    return arr.reshape(shape).copy()
                return None
            except Exception:
                return None

        ort._tensor_out_to_numpy = _fast_out
        ort._manga_fast_copy_patched = True
    except Exception:
        pass


def _build_ov2_android_rec(lang: str, threads: int = 4):
    if not _ov2_android_ctc_wanted():
        return None
    _patch_android_ort_fast_copy()
    try:
        import json as _json
        _root = os.environ.get("MANGA_FILES_DIR") or os.getcwd()
        _mdir = os.path.join(_root, "rapidocr_models")
        os.makedirs(_mdir, exist_ok=True)
        _rec_p = os.path.join(_mdir, "openocrv2_rec_ctc.onnx")
        _voc_p = os.path.join(_mdir, "openocrv2_ctc_characters.json")
        if not (os.path.isfile(_rec_p) and os.path.getsize(_rec_p) > 100_000
                and os.path.isfile(_voc_p) and os.path.getsize(_voc_p) > 1000):
            try:
                _ensure_rapidocr_models(
                    _mdir, files=["openocrv2_rec_ctc.onnx",
                                  "openocrv2_ctc_characters.json"])
            except Exception:
                pass
        if not (os.path.isfile(_rec_p) and os.path.getsize(_rec_p) > 100_000
                and os.path.isfile(_voc_p) and os.path.getsize(_voc_p) > 1000):
            return None
        with open(_voc_p, encoding="utf-8") as _vf:
            _vocab = _json.load(_vf)
        if not isinstance(_vocab, list) or len(_vocab) < 100:
            return None
        _allow = _ov2_ctc_lang_indices(_vocab, lang)
        _so = ort.SessionOptions()
        _so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        _so.intra_op_num_threads = max(1, min(4, int(threads or 4)))
        _so.inter_op_num_threads = 1
        # Keep pure CPU EP on Android — XNNPACK segfaults on ORT 1.28.0 ARM64 rec models.
        _sess = ort.InferenceSession(
            _rec_p, sess_options=_so, providers=["CPUExecutionProvider"])
        _in_name = _sess.get_inputs()[0].name
        _det_sess = None
        _det_in = ""
        for _cand_det in (
            os.path.join(_mdir, "PP-OCRv6_det_small.onnx"),
            os.path.join(_root, "models", "det", "inference.onnx"),
        ):
            if os.path.isfile(_cand_det) and os.path.getsize(_cand_det) > 100_000:
                try:
                    _det_so = ort.SessionOptions()
                    _det_so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
                    _det_so.intra_op_num_threads = max(1, min(4, int(threads or 4)))
                    _det_so.inter_op_num_threads = 1
                    _det_sess = ort.InferenceSession(
                        _cand_det, sess_options=_det_so, providers=["CPUExecutionProvider"])
                    _det_in = _det_sess.get_inputs()[0].name
                    break
                except Exception:
                    _det_sess = None
        _rec = _Ov2AndroidRec(_sess, _in_name, _vocab, _allow,
                              det_sess=_det_sess, det_in_name=_det_in)
        _probe = np.full((48, 192, 3), 255, np.uint8)
        cv2.putText(_probe, "TEST", (10, 36),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 0), 2)
        _pt, _ = _rec.recognize(_probe)
        if not _pt.strip():
            return None
        return _rec
    except Exception as _e:
        try:
            print(f"[!] OpenOCRv2-CTC اندروید فعال نشد ({str(_e)[:110]}) → PP-OCRv6")
        except Exception:
            pass
        return None


def _mlkit_script(lang):
    parts = str(lang).lower().split("+")
    if any(p not in _MOBILE_LANG_MAP or p in ("multi", "fa") for p in parts):
        return None
    scripts = {_mobile_lang(p) for p in parts} - {"latin"}
    return next(iter(scripts), "latin") if len(scripts) <= 1 else None


def _mlkit_sheets(image, rects):
    """Pack detector crops without rescaling. Map sheet coordinates back to page pixels."""
    h, w = image.shape[:2]
    pad, side = 14, 1024
    x = y = pad
    bottom = right = 0
    tiles = []
    for i, (l, t, r, b) in enumerate(rects):
        l, t, r, b = max(0, l-4), max(0, t-4), min(w, r+4), min(h, b+4)
        width, height = r-l, b-t
        if min(width, height) < 16 or max(width, height) > side-2*pad:
            continue
        if x+width+pad > side:
            x, y = pad, bottom+2*pad
        if y+height+pad > side:
            yield tiles, (bottom+pad, right+pad)
            x = y = pad
            bottom = right = 0
            tiles = []
        tiles.append((i, x, y, width, height, l, t))
        right, bottom = max(right, x+width), max(bottom, y+height)
        x += width+2*pad
    if tiles:
        yield tiles, (bottom+pad, right+pad)


def _mlkit_read(bridge, image, rects, script):
    import json
    hits = {}
    for tiles, shape in _mlkit_sheets(image, rects):
        sheet = np.full(shape, 255, np.uint8)
        for i, x, y, w, h, l, t in tiles:
            sheet[y:y+h, x:x+w] = cv2.cvtColor(image[t:t+h, l:l+w], cv2.COLOR_BGR2GRAY)
        ok, png = cv2.imencode(".png", sheet, [cv2.IMWRITE_PNG_COMPRESSION, 1])
        if not ok:
            continue
        groups, rejected = {}, set()
        for text, confidence, *points in json.loads(str(bridge.recognize(png.tobytes(), script))):
            poly = np.asarray(points, np.int32).reshape(4, 2)
            x0, y0 = poly.min(axis=0)
            x1, y1 = poly.max(axis=0)
            for i, x, y, w, h, l, t in tiles:
                if x0 >= x+w or x1 <= x or y0 >= y+h or y1 <= y:
                    continue
                # A line spanning adjacent tiles, a rotated caption or uncertain
                # characters require a fresh pass on the unmodified source crop.
                if (x0 < x-2 or y0 < y-2 or x1 > x+w+2 or y1 > y+h+2 or
                        not .76 <= confidence <= 1 or not text.strip() or "�" in text
                        or min(x1-x0, y1-y0) < 7 or y1-y0 > 1.4*(x1-x0)
                        or abs(MangaTranslator._poly_long_side_angle(poly)) > 12):
                    rejected.add(i)
                    continue
                poly_page = poly + np.int32([l-x, t-y])
                groups.setdefault(i, []).append((text.strip(), poly_page))
        for i, lines in groups.items():
            if i in rejected:
                continue
            lines.sort(key=lambda pair: (pair[1][0, 1], pair[1][0, 0]))
            words, polys = map(list, zip(*lines))
            joined = " ".join(words)
            pattern = {"latin": "[A-Za-z]", "ko": "[가-힣]", "ja": "[ぁ-ヿ一-鿿]",
                       "zh": "[一-鿿]"}[script]
            if not re.search(pattern, joined) or not source_has_letters(joined):
                continue
            stats = MangaTranslator._sweep_bubble_ink(image, rects[i])
            if stats is None:
                continue
            origin, ink, border, heights = stats
            if len(heights) > len(lines) or MangaTranslator._sweep_ink_coverage(
                    ink, border, polys, origin) < .90:
                continue
            hits[i] = (joined, polys, [MangaTranslator._poly_long_side_angle(p)
                                     for p in polys], words, [-1]*len(lines))
    return hits


class PaddleAndroidOCR:

    def __init__(self, lang: str = "en"):
        try:
            from java import jclass
            self._bridge = jclass(
                "com.amirwolf.mangatranslator.PaddleOcrBridge")
        except Exception as e:
            raise RuntimeError(
                "پلِ PaddleOcrBridge در APKِ نصب‌شده نیست — APKِ جدید "
                " را نصب کن: " + str(e)[:90])
        self.lang = _mobile_lang(lang)
        self.mlkit = None
        self.mlkit_script = _mlkit_script(lang)
        if self.mlkit_script and os.getenv("MANGA_MLKIT", "1") != "0":
            try:
                self.mlkit = jclass("com.amirwolf.mangatranslator.MlKitOcrBridge")
            except Exception:
                pass  # Older APKs can still load updated Python sources.
        self.debug = True
        self._multi_pref = None
        self._multi_ko_logged = False
        self._ov2_rec = None
        self._ov2_ctc_active = False
        try:
            from java import jclass as _jc, dynamic_proxy as _dp

            class _PyDlSink(_dp(_jc("com.paddle.ocr.util.OcrProgressSink"))):
                def onProgress(self, line):
                    try:
                        print(str(line))
                    except Exception:
                        pass

            _jc("com.amirwolf.mangatranslator.OcrModelStore"
                ).setProgressSink(_PyDlSink())
        except Exception:
            pass
        try:
            _cpu_n = os.cpu_count() or 4
        except Exception:
            _cpu_n = 4
        try:
            _intra = _android_perf_threads()
        except Exception:
            _intra = 4 if _cpu_n > 4 else 2
        try:
            _env_th = int(os.environ.get("MANGA_OCR_THREADS", "0") or 0)
            if _env_th > 0:
                _intra = _env_th
        except Exception:
            pass
        # Try OpenOCRv2-CTC first so we never download/load PP-OCRv6_medium_rec unless fallback is needed.
        try:
            self._ov2_rec = _build_ov2_android_rec(lang, threads=max(1, min(4, int(_intra or 4))))
        except Exception:
            self._ov2_rec = None
        if self._ov2_rec is not None:
            self._ov2_ctc_active = True
            _ok_init = False
            if hasattr(self._bridge, "initDetOnly"):
                try:
                    _ok_init = bool(self._bridge.initDetOnly(_intra))
                except Exception:
                    _ok_init = False
            if not _ok_init:
                try:
                    _ok_init = bool(self._bridge.init(_intra, str(self.lang or "en")))
                except TypeError:
                    _ok_init = bool(self._bridge.init(_intra))
        else:
            try:
                _ok_init = bool(self._bridge.init(_intra, str(self.lang or "en")))
            except TypeError:
                _ok_init = bool(self._bridge.init(_intra))
        if not _ok_init:
            raise RuntimeError(
                "initِ PaddleOcrBridge ناموفق بود (RapidOCR/APK/دانلودِ مدل؟)")
        try:
            _img = np.full((64, 64, 3), 255, dtype=np.uint8)
            self._raw_bgr = hasattr(self._bridge, "recognizeBgr")
            if self._ov2_rec is not None and hasattr(self._bridge, "recognizeDetBgr"):
                _det_probe = self._bridge.recognizeDetBgr(_img.tobytes(), 64, 64)
                if not _det_probe or not str(_det_probe[0]).startswith("META"):
                    self._raw_bgr = False
                    _det_probe = self._bridge.recognizeDet(self._pack(_img)[0])
                if not _det_probe or not str(_det_probe[0]).startswith("META"):
                    raise RuntimeError(
                        "خروجیِ سلف‌تستِ det اندروید نامعتبر است: "
                        + str([str(x)[:80] for x in (_det_probe or [])])[:200])
            else:
                _out = self._call_auto(self._pack(_img), self.lang)
                if self._raw_bgr and (not _out or not str(_out[0]).startswith("META")):
                    self._raw_bgr = False
                    _out = self._call_auto(self._pack(_img), self.lang)
                if not _out or not str(_out[0]).startswith("META"):
                    raise RuntimeError(
                        "خروجیِ سلف‌تستِ RapidOCRِ اندروید نامعتبر است: "
                        + str([str(x)[:80] for x in (_out or [])])[:200])
        except RuntimeError:
            raise
        except Exception as e:
            raise RuntimeError(
                "سلف‌تستِ پلِ RapidOCRِ اندروید مردود شد: "
                + str(e)[:90])
        if self._ov2_rec is not None:
            print(f"[+] اندروید: تشخیص با OpenOCRv2-CTC زبان‌محدود "
                  f"({lang}: {self._ov2_rec.lang_tokens} توکن) | "
                  f"det=Paddle نیتیو (PP-OCRv6_medium_rec فقط هنگام fallback دانلود می‌شود)")
        else:
            print(f"[+] OCR گوشی: RapidOCRِ اندروید آماده | "
                  f"RapidOcrAndroidOnnx (نیتیو) | det=PP-OCRv6_small "
                  f"cls=خاموش rec=PP-OCRv6_medium/{self.lang} "
                  f"| threads={_intra} | pad=50 | det/rec-only نیتیو")

    _MULTI_CONF_FLOOR = 0.72

    def _pack(self, image):
        # Bound Java heap use on long pages. Keep PNG for legacy builds.
        img = np.ascontiguousarray(image)
        if (self._raw_bgr and img.ndim == 3 and img.shape[2] == 3
                and img.dtype == np.uint8 and img.nbytes <= 4 * 1024 * 1024):
            return img.tobytes(), img.shape[1], img.shape[0]
        ok, buf = cv2.imencode(".png", img)
        if not ok:
            raise ValueError("Could not encode OCR input")
        return buf.tobytes(), 0, 0

    def _call_auto(self, buf, lang):
        try:
            data, w, h = buf
            if w:
                return self._bridge.recognizeBgr(data, lang, w, h)
            return self._bridge.recognizeAuto(data, lang, 1, 1)
        except Exception as e:
            print(f"[!] خطایِ پدلِ اندروید: {str(e)[:140]}")
            return None

    @staticmethod
    def _meta_score(out):
        texts, confs = [], []
        for item in (out or []):
            s = str(item)
            if s.startswith(("META", "ERR")):
                continue
            parts = s.split("|", 4)
            if len(parts) < 5:
                continue
            try:
                conf = float(parts[1])
            except Exception:
                continue
            txt = parts[3].strip()
            if not txt or conf < 0.25:
                continue
            texts.append(txt)
            confs.append(conf)
        return texts, (sum(confs) / len(confs) if confs else 0.0)

    def _ocr_multi(self, buf):
        if self._multi_pref == "ko":
            out_a = self._call_auto(buf, "ko")
            ta, ca = self._meta_score(out_a)
            if ta and ca >= self._MULTI_CONF_FLOOR \
                    and not str((out_a or [""])[0]).startswith("ERR"):
                return out_a
            out_b = self._call_auto(buf, "multi")
            tb, cb = self._meta_score(out_b)
            if tb and cb > ca + 0.02 \
                    and not str((out_b or [""])[0]).startswith("ERR"):
                self._multi_pref = None
                return out_b
            if ta:
                return out_a
            self._multi_pref = None
            return out_b if tb else out_a
        out1 = self._call_auto(buf, "multi")
        t1, c1 = self._meta_score(out1)
        if (t1 and c1 >= self._MULTI_CONF_FLOOR) \
                or str((out1 or [""])[0]).startswith("ERR"):
            return out1
        out2 = self._call_auto(buf, "ko")
        t2, c2 = self._meta_score(out2)
        if out2 and t2 and c2 > c1 + 0.02 \
                and not str(out2[0]).startswith("ERR"):
            if not self._multi_ko_logged:
                self._multi_ko_logged = True
                print("[*] چندزبانه: متنِ کره‌ای شناخته شد → recِ کره‌ای "
                      "(مدلِ ~۱۳.۵MB فقط بار اول دانلود شد)")
            self._multi_pref = "ko"
            return out2
        return out1 if t1 else (out2 if t2 else out1)

    def ocr(self, image_bgr, crop_mode: bool = False):
        if image_bgr is None or getattr(image_bgr, "size", 0) == 0:
            return None
        _t0 = time.time()
        if getattr(self, "_ov2_rec", None) is not None:
            try:
                _quads = self._ov2_rec.detect_boxes(image_bgr)
                if _quads is None:
                    _quads = self.det_only(image_bgr)
                if not _quads:
                    _pad_stats_note(_t0, 0)
                    return None
                _quads.sort(key=lambda q: (float(q[0, 1]), float(q[0, 0])))
                _lines = []
                for _q in _quads:
                    _crop = _ov2_crop_quad(image_bgr, _q)
                    if _crop.size == 0 or min(_crop.shape[:2]) < 2:
                        continue
                    _txt, _conf = self._ov2_rec.recognize(_crop)
                    _txt = str(_txt or "").strip()
                    if not _txt or float(_conf) < 0.25:
                        continue
                    _lines.append([np.asarray(_q, dtype=np.float32).reshape(4, 2),
                                   (_txt, float(_conf))])
                _pad_stats_note(_t0, len(_lines))
                return [_lines] if _lines else None
            except Exception as _oe:
                print(f"[!] خطایِ OpenOCRv2-CTC اندروید ({str(_oe)[:100]}) → PP-OCRv6")
        try:
            buf = self._pack(image_bgr)
            out = (self._ocr_multi(buf) if self.lang == "multi"
                   else self._call_auto(buf, self.lang))
        except Exception as e:
            print(f"[!] خطایِ پدلِ اندروید: {str(e)[:140]}")
            return None
        if not out:
            _pad_stats_note(_t0, 0)
            return None
        lines = []
        for item in out:
            s = str(item)
            if s.startswith("META"):
                continue
            parts = s.split("|", 4)
            if len(parts) < 5:
                continue
            try:
                conf = float(parts[1])
            except Exception:
                conf = 1.0
            txt = parts[3].strip()
            if not txt or conf < 0.25:
                continue
            try:
                nums = [float(v) for v in parts[2].split(",")]
                if len(nums) != 8:
                    continue
                box = np.asarray(nums, dtype=np.float32).reshape(4, 2)
            except Exception:
                continue
            lines.append([box, (txt, float(conf))])
        _pad_stats_note(_t0, len(lines))
        return [lines] if lines else None

    def det_only(self, image_bgr):
        if image_bgr is None or getattr(image_bgr, "size", 0) == 0:
            return []
        if getattr(self, "_ov2_rec", None) is not None:
            try:
                _q = self._ov2_rec.detect_boxes(image_bgr)
                if _q is not None:
                    return _q
            except Exception:
                pass
        try:
            data, w, h = self._pack(image_bgr)
            out = (self._bridge.recognizeDetBgr(data, w, h) if w
                   else self._bridge.recognizeDet(data))
        except Exception as e:
            print(f"[!] خطایِ detِ پدلِ اندروید: {str(e)[:140]}")
            return []
        quads = []
        for item in (out or []):
            s = str(item)
            if s.startswith(("META", "ERR")):
                continue
            try:
                nums = [float(v) for v in s.replace(" ", "").split(",")]
                if len(nums) != 8:
                    continue
                _q = np.asarray(nums, dtype=np.float32).reshape(4, 2)
                if np.ptp(_q[:, 0]) >= 2 and np.ptp(_q[:, 1]) >= 2:
                    quads.append(_q)
            except Exception:
                continue
        return quads

    def rec_only(self, image_bgr):
        if image_bgr is None or getattr(image_bgr, "size", 0) == 0:
            return None
        if getattr(self, "_ov2_rec", None) is not None:
            try:
                _c = (np.ascontiguousarray(np.rot90(image_bgr))
                      if image_bgr.shape[0] >= 1.5 * image_bgr.shape[1]
                      else image_bgr)
                _t, _s = self._ov2_rec.recognize(_c)
                _t = str(_t or "").strip()
                if _t:
                    return _t, float(_s)
                return None
            except Exception:
                pass
        try:
            data, w, h = self._pack(image_bgr)
            out = (self._bridge.recognizeRecBgr(data, w, h) if w
                   else self._bridge.recognizeRec(data))
        except Exception as e:
            print(f"[!] خطایِ recِ پدلِ اندروید: {str(e)[:140]}")
            return None
        for item in (out or []):
            s = str(item)
            if s.startswith(("META", "ERR")):
                continue
            parts = s.split("|", 4)
            if len(parts) < 5:
                continue
            try:
                conf = float(parts[1])
            except Exception:
                conf = 0.0
            txt = parts[3].strip()
            if not txt:
                return None
            return txt, float(conf)
        return None

def _mt_boost_crop(crop_bgr: np.ndarray):
    try:
        h, w = crop_bgr.shape[:2]
    except Exception:
        return crop_bgr, 0, 1.0
    pad = 12
    scale = 1.0
    m = min(h, w)
    if m < 96:
        scale = 3.0
    elif max(h, w) < 480:
        scale = 2.0
    out = cv2.copyMakeBorder(crop_bgr, pad, pad, pad, pad,
                             cv2.BORDER_CONSTANT, value=(255, 255, 255))
    if scale > 1.01:
        out = cv2.resize(out, None, fx=scale, fy=scale,
                         interpolation=cv2.INTER_CUBIC)
    return out, pad, scale

def _mt_map_boxes(lines, pad: float, scale: float):
    out = []
    if pad == 0 and scale == 1.0:
        return lines
    for box, pair in (lines or []):
        try:
            b = np.asarray(box, dtype=np.float32).reshape(-1, 2)
            b = (b - float(pad)) / float(scale)
            out.append([b.astype(np.float32), pair])
        except Exception:
            continue
    return out

_MT_STATS = {"n": 0, "ms": 0.0, "st1": 0, "st2": 0, "st3": 0}

def _mt_stats_note(t0: float, stage: int) -> None:
    try:
        _MT_STATS["n"] += 1
        _MT_STATS["ms"] += (time.time() - t0) * 1000.0
        _MT_STATS[f"st{stage}"] += 1
        if _MT_STATS["n"] % 20 == 0:
            n = _MT_STATS["n"]
            print(f"[⚡] پدلِ اندروید (نردبانِ مرجع): {n} کراپ | "
                  f"رسمی={_MT_STATS['st1']} | "
                  f"میانگینِ {_MT_STATS['ms'] / max(1, n):.0f}ms")
    except Exception:
        pass

class MtLadderOCR:

    _MT_MODES = ("padandroid",)

    def __init__(self, lang: str, build_onnx=None, build_pad=None):
        self._lang = lang
        self._build_onnx = None
        self._build_pad = build_pad
        self._pad = None
        self._pad_tried = False
        self._mode = "padandroid"

    def _engine_pad(self):
        if self._pad_tried:
            return self._pad
        self._pad_tried = True
        if self._build_pad is None:
            return None
        try:
            self._pad = self._build_pad()
        except Exception as e:
            print(f"[!] رپیدِ رسمیِ اندروید آماده نشد: {str(e)[:110]}")
            self._pad = None
        return self._pad

    def ocr(self, image_bgr: np.ndarray, crop_mode: bool = False):
        if image_bgr is None or getattr(image_bgr, "size", 0) == 0:
            return None
        _t0 = time.time()
        if not crop_mode:
            eng0 = self._engine_pad()
            if eng0 is None:
                _mt_stats_note(_t0, 1)
                return None
            try:
                return eng0.ocr(image_bgr)
            except Exception as e:
                print(f"[!] رپیدِ رسمیِ اندروید خطا داد: {str(e)[:110]}")
                _mt_stats_note(_t0, 1)
                return None

        eng0 = self._engine_pad()
        if eng0 is None:
            _mt_stats_note(_t0, 1)
            return None
        try:
            boosted, pad, scale = _mt_boost_crop(image_bgr)
            r0 = eng0.ocr(boosted)
            lines1 = _mt_map_boxes(r0[0], pad, scale) \
                if r0 and r0[0] else []
        except Exception as e:
            print(f"[!] رپیدِ رسمیِ اندروید خطا داد: {str(e)[:110]}")
            lines1 = []
        _mt_stats_note(_t0, 1)
        return [lines1] if lines1 else None


_MT_MODE_FA = {
    "padandroid": "رپیدِ رسمیِ اندروید",
}

_MT_PURGE_EXTRA = ("PP-OCRv6_det_small.int8.onnx",)
_PURGE_MARKER = ".onnx_loser_models_purged"

def _purge_loser_onnx_models() -> str:
    try:
        if not _gate_default_off("MANGA_PURGE_ONNX_MODELS"):
            return ""
        _mdir = os.path.join(
            os.environ.get("MANGA_FILES_DIR") or os.getcwd(),
            "rapidocr_models")
        if not os.path.isdir(_mdir):
            return ""
        _mk = os.path.join(_mdir, _PURGE_MARKER)
        if os.path.isfile(_mk):
            return ""
        _names = set(_RAPIDOCR_FILES) | set(_MT_PURGE_EXTRA)
        _keep = ()
        _freed = 0
        _n = 0
        for _fn in sorted(os.listdir(_mdir)):
            _fp = os.path.join(_mdir, _fn)
            if not os.path.isfile(_fp):
                continue
            if _fn in _keep:
                continue
            if _fn in _names or _fn.endswith(".part") \
                    or _fn.endswith(".part.url"):
                try:
                    _freed += os.path.getsize(_fp)
                    os.remove(_fp)
                    _n += 1
                except Exception:
                    pass
        try:
            with open(_mk, "w", encoding="utf-8") as _f:
                _f.write("purged at %s (APP_VER %s)\n"
                         % (time.strftime("%Y-%m-%d %H:%M"), APP_VER))
        except Exception:
            pass
        if _n:
            print("[🧹] %d فایلِ مدلِ بازنده (%s) از گوشی حذف شد"
                  % (_n, _fmt_mb(_freed)))
            return ("مدلهایِ بازنده حذف شد: %d فایل / %s آزاد شد — "
                    "روشِ فعال = RapidOcrAndroidOnnx نیتیو (v1.14.511؛ "
                    "مدلهایِ ONNX فقط فالبکند)"
                    % (_n, _fmt_mb(_freed)))
        return ""
    except Exception:
        return ""

def speed_lab_env(p: dict) -> str:
    try:
        for _k in ("MANGA_OCR_THREADS", "MANGA_XNN_THREADS",
                   "MANGA_CROP_DET_CAP", "MANGA_CROP_ENH_SCALE"):
            os.environ.pop(_k, None)

        os.environ.pop("MANGA_MOBILE_OCR_EP", None)
        _w = speed_test_load()
        _lad = "padandroid"
        os.environ["MANGA_MT_MODE"] = "padandroid"
        _ms_l = ""
        try:
            _lm = (_w or {}).get("ladder_ms") or {}
            if _lm.get(_lad):
                _ms_l = " (%.0fms/کراپ — تستِ سرعت)" % float(_lm[_lad])
        except Exception:
            _ms_l = ""

        _purge = _purge_loser_onnx_models()

        for _k in ("n", "ms", "st1", "st2", "st3"):
            _MT_STATS[_k] = 0 if _k != "ms" else 0.0
        for _k in ("ms", "n", "lines"):
            _PAD_STATS[_k] = 0 if _k != "ms" else 0.0

        _sp = ""
        if _on_android():
            try:
                _d = _android_ep_desc()
                if _d:
                    _sp = " | شتابِ گوشی: " + _d
            except Exception:
                _sp = ""

        if _purge:
            return ("[⚡] روشِ استخراج: RapidOcrAndroidOnnx نیتیو — همانِ "
                    "PP-OCRv6 (det=small + rec=medium)، pad=50، "
                    "cls=روشن(۱۸۰)%s%s | v%s: %s"
                    % (_ms_l, _sp, APP_VER, _purge))
        return ("[⚡] روشِ استخراج: RapidOcrAndroidOnnx نیتیو — همانِ "
                "PP-OCRv6 (det=small + rec=medium)، pad=50، cls=روشن(۱۸۰) "
                "(فالبک: RapidOCRِ پایتونیِ PC)%s%s"
                % (_ms_l, _sp))
    except Exception:
        return ""


_SPEED_TEST_FILE = "speed_test.json"

def _speed_test_path() -> str:
    return os.path.join(os.environ.get("MANGA_FILES_DIR") or os.getcwd(),
                        _SPEED_TEST_FILE)

def speed_test_load():
    try:
        with open(_speed_test_path(), "r", encoding="utf-8") as _f:
            _d = json.loads(_f.read() or "{}")
        if isinstance(_d, dict) and str(_d.get("ladder") or ""):
            return _d
    except Exception:
        pass
    return None

def _speed_test_save(d: dict) -> None:
    try:
        with open(_speed_test_path(), "w", encoding="utf-8") as _f:
            json.dump(d, _f, ensure_ascii=False, indent=2)
    except Exception as _e:
        print(f"[!] ذخیرهٔ نتیجهٔ «تستِ سرعت» ناموفق: {str(_e)[:120]}")

def _speed_test_pool(page, det0, cap: int = 24):
    try:
        _boxes = []
        for _item in (det0 or []):
            try:
                if not (isinstance(_item, (list, tuple)) and _item):
                    continue
                _b = np.asarray(_item[0], dtype=np.float32).reshape(-1, 2)
                _x, _y, _w, _h = cv2.boundingRect(_b.astype(np.int32))
                if _w < 8 or _h < 8:
                    continue
                _boxes.append((_w * _h, _x, _y, _w, _h))
            except Exception:
                continue
        if not _boxes:
            return []
        _boxes.sort(key=lambda t: -t[0])
        _H, _W = page.shape[:2]
        _out = []
        for _a, _x, _y, _w, _h in _boxes[:cap]:
            _x0, _y0 = max(0, _x), max(0, _y)
            _x1, _y1 = min(_W, _x + _w), min(_H, _y + _h)
            if _x1 - _x0 < 8 or _y1 - _y0 < 8:
                continue
            _out.append(page[_y0:_y1, _x0:_x1].copy())
        return _out
    except Exception:
        return []

def _speed_test_tiles(page, cap: int = 24):
    try:
        _H, _W = page.shape[:2]
        if not _H or not _W:
            return []
        _side = 512.0
        _ny = max(1, min(6, int(round(_H / _side)) or 1))
        _nx = max(1, min(6, int(round(_W / _side)) or 1))
        while _nx * _ny > cap:
            if _nx >= _ny and _nx > 1:
                _nx -= 1
            elif _ny > 1:
                _ny -= 1
            else:
                break
        _out = []
        for _iy in range(_ny):
            for _ix in range(_nx):
                _y0, _y1 = (_H * _iy) // _ny, (_H * (_iy + 1)) // _ny
                _x0, _x1 = (_W * _ix) // _nx, (_W * (_ix + 1)) // _nx
                if _y1 - _y0 < 64 or _x1 - _x0 < 64:
                    continue
                _out.append(page[_y0:_y1, _x0:_x1].copy())
        return _out[:cap]
    except Exception:
        return []

def _speed_test_window(runner, pool, per_mode, should_stop=None):
    _n, _tsum, _err = 0, 0.0, None
    try:
        runner(pool[0])
    except Exception as _e:
        return 0, 0.0, str(_e), False
    _t0 = time.time()
    _stopped = False
    while (time.time() - _t0) < per_mode:
        for _crop in pool:
            if should_stop is not None and should_stop():
                _stopped = True
                break
            _t1 = time.time()
            try:
                runner(_crop)
            except Exception as _e:
                _err = str(_e)
                break
            _tsum += time.time() - _t1
            _n += 1
            if (time.time() - _t0) >= per_mode:
                break
        if _err or _stopped:
            break
    return _n, _tsum, _err, _stopped

def speed_test_run(src, langs=("en",), per_mode=60.0, log=print,
                   should_stop=None, backend=None):
    try:
        per_mode = max(5.0, float(per_mode or 60.0))
    except Exception:
        per_mode = 60.0
    lang = (langs[0] if langs else "en") or "en"
    _modes = tuple(MtLadderOCR._MT_MODES)
    log("[⚡] تستِ سرعتِ استخراج: %d روش (%s) × %d ثانیه"
        % (len(_modes),
           " + ".join(_MT_MODE_FA.get(_m, _m) for _m in _modes),
           int(per_mode)))
    log("[⚡] در این حالت ترجمه انجام نمیشود — فقط استخراجِ متن "
        "اندازهگیری میشود؛ لطفاً برنامه را باز نگه دار…")
    _t_all = time.time()
    try:
        page = MangaTranslator._imread_any(src)
    except Exception as _e:
        log("[!] تصویر ورودی باز نشد: %s" % str(_e)[:140])
        return None
    if page is None or getattr(page, "size", 0) == 0:
        log("[!] تصویر ورودی باز نشد (%s)" % os.path.basename(str(src or "")))
        return None
    try:
        be = backend if backend is not None else RapidOCRBackend(
            lang=lang, mobile_engine=True)
    except Exception as _e:
        log("[!] موتورِ OCR ساخته نشد: %s" % str(_e)[:140])
        return None
    _lad0 = getattr(be, "_mobile", None)
    if not isinstance(_lad0, MtLadderOCR):
        log("[!] «تستِ سرعت» رویِ نردبانِ مرجع کار میکند — این دستگاه "
            "نردبان ندارد (PC/موتورِ دیگر). از اپِ گوشی تست کن.")
        return None

    _prev = speed_test_load() or {}
    _nnapi_pending = bool(_prev.get("nnapi_pending"))

    try:
        _padbe = be._build_paddle_android(lang)
    except Exception:
        _padbe = None

    log("[⚡] استخرِ کراپهایِ واقعی از تصویر…")
    _res0 = None
    if _padbe is not None:
        try:
            _res0 = _padbe.ocr(page, crop_mode=False)
        except Exception as _e:
            _res0 = None
            log("[!] تشخیصِ تمامصفحه خطا داد: %s" % str(_e)[:140])
    pool = _speed_test_pool(page, _res0)
    if not pool:
        pool = _speed_test_tiles(page)
        log("[⚡] تشخیصِ تمامصفحه چیزی ندید — با %d کاشیِ واقعیِ خودِ "
            "صفحه ادامه میدهیم؛ همهٔ روشها اندازهگیری میشوند." % len(pool))
    if not pool:
        log("[!] تصویر خیلی ریز/خالی است — یک صفحهٔ بزرگتر امتحان کن.")
        return None
    log("[⚡] %d کراپِ آماده — پنجرهها شروع میشوند…" % len(pool))

    _res = {"app": APP_VER,
            "ts": time.strftime("%Y-%m-%d %H:%M"),
            "per_mode": int(per_mode), "crops": len(pool),
            "ladder": str(_prev.get("ladder") or "full"),
            "ep": str(_prev.get("ep") or "auto"),
            "ladder_ms": {}, "ep_ms": {},
            "ladder_n": {}, "ep_n": {},
            "nnapi_pending": False}
    _total = len(_modes)
    _wi = 0

    for _mode in _modes:
        _wi += 1
        _need_ok = {"padandroid": _padbe is not None}[_mode]
        if not _need_ok:
            _res["ladder_ms"][_mode] = None
            log("[⚡] (%d/%d) روشِ %s (%s) → رد شد (موتورش رویِ این دستگاه آماده نیست)"
                % (_wi, _total, _MT_MODE_FA.get(_mode, _mode), _mode))
            continue
        os.environ["MANGA_MT_MODE"] = _mode
        try:
            _lad = MtLadderOCR(lang, build_pad=lambda: _padbe)
        except Exception as _e:
            _res["ladder_ms"][_mode] = None
            log("[⚡] (%d/%d) روشِ %s (%s) → نردبان ساخته نشد: %s"
                % (_wi, _total, _MT_MODE_FA.get(_mode, _mode), _mode,
                   str(_e)[:100]))
            continue
        _n, _ts, _err, _stp = _speed_test_window(
            lambda c, _l=_lad: _l.ocr(c, crop_mode=True),
            pool, per_mode, should_stop=should_stop)
        _ms = (_ts * 1000.0 / _n) if _n else None
        _res["ladder_ms"][_mode] = _ms
        _res["ladder_n"][_mode] = _n
        if _err:
            log("[⚡] (%d/%d) روشِ %s (%s) → خطا: %s"
                % (_wi, _total, _MT_MODE_FA.get(_mode, _mode), _mode,
                   str(_err)[:100]))
        elif _stp:
            log("[⚡] (%d/%d) روشِ %s (%s) → متوقف شد (%d کراپ)"
                % (_wi, _total, _MT_MODE_FA.get(_mode, _mode), _mode, _n))
            _speed_test_save(_res)
            return _res
        else:
            log("[⚡] (%d/%d) روشِ %s (%s) → %d کراپ | میانگینِ %.0fms/کراپ"
                % (_wi, _total, _MT_MODE_FA.get(_mode, _mode), _mode,
                   _n, _ms))
        _speed_test_save(_res)


    _ok_l = {k: v for k, v in _res["ladder_ms"].items() if v}
    _ok_e = {k: v for k, v in _res["ep_ms"].items() if v}
    if not _ok_l and not _ok_e:
        log("[!] هیچ پنجرهٔ سالمی تمام نشد — نتیجه‌ای ذخیره نشد.")
        return None
    _best_l = min(_ok_l, key=_ok_l.get) if _ok_l else \
        str(_prev.get("ladder") or "full")
    _best_e = min(_ok_e, key=_ok_e.get) if _ok_e else \
        str(_prev.get("ep") or "auto")
    _res["ladder"], _res["ep"] = _best_l, _best_e
    _res["seconds"] = int(time.time() - _t_all)
    _speed_test_save(_res)
    _tbl = " | ".join("%s(%s)=%.0fms" % (_MT_MODE_FA.get(k, k), k, v)
                      for k, v in sorted(_ok_l.items(), key=lambda kv: kv[1]))
    log("[⚡] جدولِ روشها (سریع → کند): %s" % (_tbl or "—"))
    log("[⚡] شتاب‌دهندهٔ جداگانه ندارد — RapidOCR رویِ CPU با "
        "EngineConfig.numThreads اجرا میشود.")
    log("[⚡] برنده: روشِ %s (%s؛ %s) → ذخیره شد (تنها روش — "
        "شتاب‌دهندهٔ جداگانه ندارد)."
        % (_MT_MODE_FA.get(_best_l, _best_l), _best_l,
           ("%.0fms/کراپ" % _ok_l[_best_l]) if _best_l in _ok_l else "—"))
    try:
        log("[⚡] کلِ تست: %d دقیقه و %d ثانیه"
            % (_res["seconds"] // 60, _res["seconds"] % 60))
    except Exception:
        pass
    return _res

def _mt_speed_report() -> str:
    try:
        _n = int(_MT_STATS.get("n") or 0)
        if _n <= 0:
            return ""
        _ms = float(_MT_STATS.get("ms") or 0.0)
        _out = ("[🧪] گزارشِ سرعتِ استخراج: %d کراپ | میانگینِ %.0fms | "
                "رسمی=%d"
                % (_n, _ms / max(1, _n), int(_MT_STATS.get("st1") or 0)))
        try:
            _pn = int(_PAD_STATS.get("n") or 0)
            if _pn > 0:
                _out += (" | رپیدِ رسمیِ تنهایی: میانگینِ %.0fms"
                         % (float(_PAD_STATS.get("ms") or 0.0) / _pn))
        except Exception:
            pass
        try:
            _lad = str(os.environ.get("MANGA_MT_MODE", "") or "").strip().lower()
            _out += " | روش=%s" % (_lad if _lad else "padandroid")
        except Exception:
            pass
        return _out
    except Exception:
        return ""

_RAPIDOCR_RECOVER_LOCK = threading.Lock()

_ANDROID_OCR_EP_STATE = {"ep": None, "threads": 0}
_ANDROID_OCR_EP_CACHE = "android_ocr_ep.json"

def _android_perf_threads() -> int:
    try:
        _n = os.cpu_count() or 4
    except Exception:
        _n = 4
    try:
        _freqs = []
        for _i in range(min(_n, 16)):
            try:
                with open("/sys/devices/system/cpu/cpu%d/cpufreq/"
                          "cpuinfo_max_freq" % _i, "r") as _f:
                    _freqs.append(int((_f.read() or "0").strip()))
            except Exception:
                continue
        _freqs = [v for v in _freqs if v > 0]
        if len(_freqs) >= 2:
            _mx = max(_freqs)
            _thr = int(_mx * 0.72)
            _big = sum(1 for v in _freqs if v >= _thr)
            if 1 <= _big <= len(_freqs):
                return max(2, min(4, _big, _n))
    except Exception:
        pass
    return 4 if _n >= 6 else max(1, min(2, _n))

def _android_ep_cache_path() -> str:
    return os.path.join(
        os.environ.get("MANGA_FILES_DIR") or os.getcwd(),
        _ANDROID_OCR_EP_CACHE)

def _android_device_key() -> str:
    try:
        from java import jclass as _jc
        return str(_jc("android.os.Build").MODEL or "")
    except Exception:
        return ""

def _android_ep_cache_load() -> dict:
    try:
        with open(_android_ep_cache_path(), "r", encoding="utf-8") as _f:
            _d = json.loads(_f.read() or "{}")
        return _d if isinstance(_d, dict) else {}
    except Exception:
        return {}

def _android_ep_cache_save(_d: dict) -> None:
    try:
        with open(_android_ep_cache_path(), "w", encoding="utf-8") as _f:
            json.dump(_d, _f, ensure_ascii=False, indent=2)
    except Exception:
        pass

def _android_ocr_ep_pick(det_path: str, threads: int, log=print):
    _env = str(os.environ.get("MANGA_ANDROID_OCR_EP", "") or "").strip().lower()
    if _env in ("cpu", "xnnpack"):
        return _env, "env"
    if _env == "nnapi":
        log("[*] NNAPI برای OCRِ گوشی دستی روشن شد (وابسته به دستگاه "
            "است؛ اگر ناپایدار/کند بود: MANGA_ANDROID_OCR_EP=auto)")
        return "nnapi", "env"
    if _env in ("0", "off", "no", "none", "false", "disabled"):
        return None, "env"
    try:
        _key = "%s:%d:%s:%d:%s" % (
            os.path.basename(det_path),
            os.path.getsize(det_path),
            str(getattr(ort, "__version__", "?")),
            int(threads), _android_device_key())
        _cached = _android_ep_cache_load()
        if _cached.get("key") == _key \
                and _cached.get("ep") in ("cpu", "xnnpack"):
            return _cached["ep"], "cache"
    except Exception:
        _key = ""
        _cached = {}
    _ms = {}
    _x = np.random.RandomState(7).rand(1, 3, 960, 640).astype(np.float32)
    for _name in ("cpu", "xnnpack"):
        _sess = None
        try:
            _so = ort.SessionOptions()
            _so.graph_optimization_level = \
                ort.GraphOptimizationLevel.ORT_ENABLE_ALL
            _so.intra_op_num_threads = int(threads)
            _so.inter_op_num_threads = 1
            if _name == "xnnpack":
                _so.append_execution_provider(
                    "XnnpackExecutionProvider",
                    {"intra_op_num_threads": str(int(threads))})
            _sess = ort.InferenceSession(
                det_path, sess_options=_so,
                providers=[("CPUExecutionProvider", {})])
            _in_n = _sess.get_inputs()[0].name
            _ou_n = _sess.get_outputs()[0].name
            _sess.run([_ou_n], {_in_n: _x})
            _best = None
            for _ in range(3):
                _t0 = time.perf_counter()
                _sess.run([_ou_n], {_in_n: _x})
                _dt = time.perf_counter() - _t0
                _best = _dt if _best is None else min(_best, _dt)
            _ms[_name] = (_best or 0.0) * 1000.0
        except Exception as _e:
            _ms[_name] = None
            try:
                _ms[_name + "_err"] = str(_e)[:90]
            except Exception:
                pass
        finally:
            try:
                del _sess
            except Exception:
                pass
    try:
        import gc as _gc
        _gc.collect()
    except Exception:
        pass
    _cpu_ms, _xnn_ms = _ms.get("cpu"), _ms.get("xnnpack")
    if _xnn_ms and (not _cpu_ms or _xnn_ms < _cpu_ms * 0.92):
        _ep = "xnnpack"
    elif _cpu_ms:
        _ep = "cpu"
    else:
        log("[!] بنچمارکِ EPِ OCR گوشی جواب نداد → CPU (بدونِ تغییر)")
        return None, "err"
    try:
        if _key:
            _android_ep_cache_save({
                "key": _key, "ep": _ep, "threads": int(threads),
                "ms_cpu": (round(_cpu_ms, 1) if _cpu_ms else None),
                "ms_xnnpack": (round(_xnn_ms, 1) if _xnn_ms else None),
                "ts": time.strftime("%Y-%m-%d %H:%M")})
    except Exception:
        pass
    try:
        if _cpu_ms and _xnn_ms:
            log("[*] بنچمارکِ شتابدهندهٔ OCR گوشی: CPU=%.0fms | "
                "XNNPACK=%.0fms → %s%s"
                % (_cpu_ms, _xnn_ms, _ep.upper(),
                   (" (%.2fx)" % (_cpu_ms / _xnn_ms))
                   if _ep == "xnnpack" else ""))
        else:
            _xerr = str(_ms.get("xnnpack_err") or "")[:60]
            log("[*] بنچمارکِ شتابدهندهٔ OCR گوشی: CPU=%s | "
                "XNNPACK=%s%s → %s"
                % (("%.0fms" % _cpu_ms) if _cpu_ms else "ناموفق",
                   ("%.0fms" % _xnn_ms) if _xnn_ms else "ناموجود",
                   (" (%s)" % _xerr) if (_xnn_ms is None and _xerr) else "",
                   _ep.upper()))
    except Exception:
        pass
    return _ep, "bench"

def _android_install_rapidocr_ep(ep: Optional[str], threads: int) -> bool:
    if not _on_android():
        return False
    try:
        from rapidocr.inference_engine.onnxruntime.provider_config \
            import ProviderConfig
    except Exception:
        return False
    ep = str(ep or "").strip().lower()
    threads = max(1, int(threads or 1))
    if ep not in ("xnnpack", "nnapi"):
        ep = "cpu"
    if (_ANDROID_OCR_EP_STATE.get("ep") == ep
            and int(_ANDROID_OCR_EP_STATE.get("threads") or 0) == threads):
        return True
    _orig = getattr(ProviderConfig, "_manga_orig_get_ep_list", None)
    if _orig is None:
        _orig = ProviderConfig.get_ep_list
        ProviderConfig._manga_orig_get_ep_list = _orig
    if ep == "cpu":
        ProviderConfig.get_ep_list = _orig
    else:
        def _manga_get_ep_list(self):
            _eps = ProviderConfig._manga_orig_get_ep_list(self)
            try:
                if ep == "xnnpack":
                    _eps.insert(0, ("XnnpackExecutionProvider",
                                    {"intra_op_num_threads":
                                     str(threads)}))
                elif ep == "nnapi":
                    _eps.insert(0, ("NnapiExecutionProvider", {}))
            except Exception:
                pass
            return _eps
        ProviderConfig.get_ep_list = _manga_get_ep_list
    _ANDROID_OCR_EP_STATE.update(ep=ep, threads=threads)
    return True

def _android_ep_desc() -> str:
    try:
        _ep = _ANDROID_OCR_EP_STATE.get("ep")
        _th = int(_ANDROID_OCR_EP_STATE.get("threads") or 0)
        if not _ep:
            _c = _android_ep_cache_load()
            _ep = _c.get("ep") if _c.get("ep") in ("cpu", "xnnpack") \
                else None
            _th = int(_c.get("threads") or 0)
        if not _th:
            _th = _android_perf_threads()
        _eps = str(_ep or "auto").upper()
        return "فالبکِ پایتونی: نخ=%d | EP=%s" % (_th, _eps)
    except Exception:
        return ""

_OCR_STATS = {"n": 0, "ms": 0.0}

def _ocr_stats_note(t0: float) -> None:
    try:
        _OCR_STATS["n"] += 1
        _OCR_STATS["ms"] += (time.time() - t0) * 1000.0
        if _OCR_STATS["n"] % 25 == 0:
            print("[⚡] OCR: %d ناحیه | میانگینِ %.0fms"
                  % (_OCR_STATS["n"],
                     _OCR_STATS["ms"] / max(1, _OCR_STATS["n"])))
    except Exception:
        pass

def _ocr_reuse_cpu_memory():
    """Allow ONNX to reuse temporary CPU buffers when the machine has headroom."""
    if (_on_android() or np.dtype(np.intp).itemsize < 8
            or os.environ.get("MANGA_LOW_MEM") == "1"):
        return False
    free = MangaTranslator._available_ram_gb()
    try:
        with open("/sys/fs/cgroup/memory.max", encoding="ascii") as f:
            limit = int(f.read())
        with open("/sys/fs/cgroup/memory.current", encoding="ascii") as f:
            free = min(free, (limit - int(f.read())) / (1024 ** 3))
    except (OSError, ValueError):
        pass
    return free >= 4.0


class RapidOCRBackend:

    def __init__(self, lang: str = "en", prefer_gpu: Optional[bool] = None,
                 mobile_engine: bool = False):
        self.lang = lang
        self._new_api = False
        self._mobile = None
        try:
            self._cjk_guard = _gate_default_off("MANGA_CJK_GUARD") and \
                str(lang).lower() in ("en", "latin", "english")
        except Exception:
            self._cjk_guard = False
        self._prefer_gpu = prefer_gpu
        if _on_android():
            try:
                self._init_mobile_engine(lang)
            except Exception:
                self._mobile = None
            if self._mobile is not None:
                return
        try:
            if not _ensure_rapidocr_pkg():
                raise ImportError("rapidocr نصب نیست و نصب خودکار ناموفق بود")
            from rapidocr import RapidOCR as NewRapidOCR
            try:
                import logging as _lg

                class _QuietRapidOCR(_lg.Filter):
                    def filter(self, rec):
                        return rec.levelno >= _lg.ERROR

                for _ln in ("RapidOCR", "rapidocr"):
                    _lg.getLogger(_ln).addFilter(_QuietRapidOCR())
                    _lg.getLogger(_ln).propagate = False
            except Exception:
                pass
            _low = str(lang).lower()
            _rec_params = None
            if _low in ("korean", "ko"):
                try:
                    from rapidocr import OCRVersion as _OV, ModelType as _MT, LangRec as _LR
                    _rec_params = {
                        "Rec.lang_type": getattr(_LR, "KOREAN", _LR.KOREAN),
                        "Rec.ocr_version": _OV.PPOCRV5,
                        "Rec.model_type": _MT.MOBILE,
                    }
                except Exception as e:
                    print(f"[!] پیکربندی مدل کره‌ای RapidOCR نشد ({e}) → مدل پیش‌فرض")
            elif _low in ("japan", "ja", "japanese"):
                try:
                    from rapidocr import OCRVersion as _OV, ModelType as _MT, LangRec as _LR
                    _japan = getattr(_LR, "JAPAN", None)
                    if _japan is not None:
                        _rec_params = {
                            "Rec.lang_type": _japan,
                            "Rec.ocr_version": _OV.PPOCRV4,
                            "Rec.model_type": _MT.MOBILE,
                        }
                    else:
                        print("[!] LangRec.JAPAN در rapidocr نیست → مدل پیش‌فرض")
                except Exception as e:
                    print(f"[!] پیکربندی مدل ژاپنی RapidOCR نشد ({e}) → مدل پیش‌فرض")
            import os as _os
            _mdir = _os.path.join(
                _os.environ.get("MANGA_FILES_DIR") or _os.getcwd(),
                "rapidocr_models")
            try:
                _os.makedirs(_mdir, exist_ok=True)
            except Exception:
                _mdir = None
            _base = {"Global.model_root_dir": _mdir} if _mdir else {}
            self._small_models = _pc_ocr_small(lang, prefer_gpu)
            _det_n, _rec_n = _rapidocr_model_pair(lang, small=self._small_models)
            if self._small_models and not _on_android():
                import rapidocr
                bundled = _os.path.join(_os.path.dirname(rapidocr.__file__), "models")

                if (_mdir and not all(_os.path.isfile(_os.path.join(_mdir, f))
                                      for f in (_det_n, _rec_n))
                        and all(_os.path.isfile(_os.path.join(bundled, f))
                                for f in (_det_n, _rec_n, "ch_ppocr_mobile_v2.0_cls_mobile.onnx"))):
                    _mdir = bundled
            if _mdir and _ov2_ctc_wanted():
                try:
                    _early_det_speed = _ocr_det_resize_policy(lang) or {}
                    _ov2_early = _build_ov2_ctc_engine(
                        _mdir, lang, _early_det_speed,
                        prefer_gpu=bool(prefer_gpu))
                except JobCancelled:
                    raise
                except Exception:
                    _ov2_early = None
                if _ov2_early is not None:
                    self.engine = _ov2_early
                    _p_ov2 = dict(_rec_params or {})
                    _p_ov2.update(_base)
                    _p_ov2.update(_early_det_speed)
                    self._eng_params = _p_ov2
                    self._new_api = True
                    self._ov_ocr_active = ("OpenVINO" in _ov2_early.backend_name)
                    self._ov2_ctc_active = True
                    self._gpu_locked = ("CUDA" in _ov2_early.backend_name or "DirectML" in _ov2_early.backend_name)
                    self._dml_locked = ("DirectML" in _ov2_early.backend_name)
                    # Scheduler uses the CPU prefix to avoid spawning extra GPU workers.
                    self._ocr_ep_active = (_ov2_early.backend_name if self._gpu_locked
                                           else "CPUExecutionProvider")
                    self.ocr_threads = max(1, min(6, os.cpu_count() or 4))
                    try:
                        print(f"[+] OpenOCRv2-{getattr(_ov2_early, 'variant', 'CTC')} ({_ov2_early.backend_name}) آماده | "
                              f"lang={lang} ({_ov2_early.lang_tokens} توکن) | "
                              f"det=PP-OCRv6_small")
                    except Exception:
                        pass
                    return
            if _mdir:
                try:
                    _ensure_rapidocr_models(_mdir, files=[_det_n, _rec_n])
                except Exception as _e:
                    print(f"[!] پیش‌دانلود مدل‌ها ناموفق: {_e}")
            _gpu_flags = {}
            if _mdir:
                try:
                    for _sec, _fn in (
                            ("Det", _det_n),
                            ("Rec", _rec_n),
                            ("Cls", "ch_ppocr_mobile_v2.0_cls_mobile.onnx")):
                        _mp = _os.path.join(_mdir, _fn)
                        if _os.path.isfile(_mp) \
                                and _os.path.getsize(_mp) > 100_000:
                            _base[f"{_sec}.model_path"] = _mp
                    if _rec_n in ("PP-OCRv6_medium_rec_onnx.onnx",
                                    "PP-OCRv5_korean_rec.onnx"):
                        _keys = ("ppocrv6_chars.txt"
                                   if _rec_n.startswith("PP-OCRv6")
                                   else "korean_chars.txt")
                        try:
                            _ensure_rapidocr_models(_mdir, files=[_keys])
                        except Exception:
                            pass
                        _kp = _os.path.join(_mdir, _keys)
                        if _os.path.isfile(_kp) \
                                and _os.path.getsize(_kp) > 100:
                            _base["Rec.rec_keys_path"] = _kp
                except Exception as _e2:
                    print(f"[!] مسیرِ صریحِ مدلِ OCR نشد ({_e2}) → auto")
            try:
                _want = bool(prefer_gpu) and (_ORT_CUDA_OK is not False)
                _ocr_head = (_best_providers_for("ocr", prefer_gpu=_want)
                               or ["CPUExecutionProvider"])[0]
                _ep_active = ""
                if _ocr_head == "CUDAExecutionProvider":
                    _cuda_ok = False
                    try:
                        _detn = ""
                        try:
                            _detn = _det_n
                        except Exception:
                            _detn = ""
                        _probe_p = _os.path.join(_mdir or "", _detn or "")
                        if _os.path.isfile(_probe_p):
                            _ps = ort.InferenceSession(
                                _probe_p,
                                providers=["CUDAExecutionProvider",
                                           "CPUExecutionProvider"])
                            _cuda_ok = (
                                _ps.get_providers()[0]
                                == "CUDAExecutionProvider")
                            _ep_active = ",".join(_ps.get_providers())
                    except Exception as _pe:
                        _cuda_ok = False
                        _ep_active = str(_pe)[:90]
                    if _cuda_ok:
                        self._gpu_locked = True
                        _gpu_flags["EngineConfig.onnxruntime.use_cuda"] = True
                        _gpu_flags["EngineConfig.onnxruntime.cuda_ep_cfg.cudnn_conv_use_max_workspace"] = "1"
                        _algo_h3 = _cudnn_algo_search()
                        if _algo_h3:
                            _gpu_flags["EngineConfig.onnxruntime.cuda_ep_cfg.cudnn_conv_algo_search"] = _algo_h3
                        _gpu_flags["EngineConfig.onnxruntime.cuda_ep_cfg.do_copy_in_default_stream"] = "1"
                        _gpu_flags["EngineConfig.onnxruntime.cuda_ep_cfg.arena_extend_strategy"] = "kNextPowerOfTwo"
                    else:
                        print(f"[!] CUDA در عمل لود نشد ({_ep_active or 'بدونِ جزئیات'}) "
                              f"→ OCR روی CPU. راه‌حل: pip install "
                              f"'onnxruntime-gpu[cuda,cudnn]==1.26.0'")
                        _ocr_head = "CPUExecutionProvider"
                if _ocr_head == "DmlExecutionProvider":
                    _dml_ok = False
                    try:
                        _probe = []
                        for _nm in (_det_n, _rec_n):
                            try:
                                _p3 = _os.path.join(_mdir or "",
                                                      str(_nm or ""))
                            except Exception:
                                _p3 = ""
                            if _os.path.isfile(_p3) \
                                    and _os.path.getsize(_p3) > 100_000:
                                _probe.append(_p3)
                        _dml_ok = bool(_probe) and all(
                            _dml_probe_model(_p) for _p in _probe)
                    except Exception:
                        _dml_ok = False
                    if _dml_ok:
                        _gpu_flags["EngineConfig.onnxruntime.use_dml"] = True
                        self._dml_locked = True
                        self._gpu_locked = True
                    else:
                        print("[!] DirectML در عمل لود نشد (درایور/DirectX را "
                              "آپدیت کن) → OCR روی CPU.")
                        _ocr_head = "CPUExecutionProvider"
                elif _ocr_head == "CoreMLExecutionProvider":
                    _gpu_flags["EngineConfig.onnxruntime.use_coreml"] = True
                if _gpu_flags:
                    _base.update(_gpu_flags)
                    print(f"[*] EPِ OCR: {_ocr_head}")
                self._ocr_ep_active = _ocr_head
            except Exception:
                _gpu_flags = {}
            try:
                import os as _os2
            except Exception:
                _os2 = os
            try:
                _ocr_th = int(_os2.environ.get("MANGA_OCR_THREADS", "0") or 0)
            except Exception:
                _ocr_th = 0
            try:
                _env_ort_h4 = int(_os2.environ.get("MANGA_ORT_THREADS", "0") or 0)
            except Exception:
                _env_ort_h4 = 0
            _intra = None
            if _ocr_th > 0:
                _intra = max(1, _ocr_th)
            elif _env_ort_h4 > 0:
                _intra = max(1, _env_ort_h4)
            elif _on_android():
                _intra = _android_perf_threads()
            elif not _gpu_flags:
                _intra = _cpu_ocr_budget()[1]
            else:
                try:
                    import platform as _pfl
                    _mx86 = (_pfl.machine() or "").lower() in (
                        "x86_64", "amd64", "x64")
                    _ncpu = os.cpu_count() or 2
                    if _mx86 and _ncpu >= 8:
                        _intra = 8
                    elif _ncpu >= 4:
                        _intra = 4
                    else:
                        _intra = 2
                except Exception:
                    _intra = 2
            _threads = {
                "EngineConfig.onnxruntime.intra_op_num_threads": int(_intra),
                "EngineConfig.onnxruntime.inter_op_num_threads": 1,
            }
            if not _gpu_flags and _ocr_reuse_cpu_memory():
                _threads["EngineConfig.onnxruntime.enable_cpu_mem_arena"] = True
            _android_ep_disp = ""
            if _on_android():
                try:
                    _detp = _os2.path.join(_mdir or "", str(_det_n or ""))
                    if not _os2.path.isfile(_detp):
                        _detp = ""
                except Exception:
                    _detp = ""
                if _detp:
                    try:
                        _aep = _android_ocr_ep_pick(
                            _detp, int(_intra))[0]
                    except Exception as _ae:
                        print(f"[!] انتخابِ شتابدهندهٔ OCR گوشی ناموفق "
                              f"({str(_ae)[:90]}) → CPU")
                        _aep = None
                    if _aep and _aep != "cpu":
                        if _android_install_rapidocr_ep(_aep, int(_intra)):
                            _android_ep_disp = f" | EP گوشی={_aep.upper()}"
                        else:
                            _aep = None
                    elif _aep == "cpu":
                        _android_install_rapidocr_ep("cpu", int(_intra))
            _det_speed = _ocr_det_resize_policy(lang) or {}
            _det_disp = ""
            if _det_speed:
                _det_disp = (f" | det={_det_speed.get('Det.limit_side_len', 736)}"
                                f"/{_det_speed.get('Det.limit_type', 'min')}")
            _det_pad_disp = ""
            try:
                _ppx = _ocr_det_pad_px()
                if _ppx > 0:
                    _det_pad_disp = f" | pad={_ppx}"
            except Exception:
                pass
            if self._small_models:
                _det_disp += " | PP-OCRv6 small"
            _intra_disp = _intra
            self.ocr_threads = int(_intra)
            _ov_eng = None
            if not _gpu_flags:
                try:
                    _ov2_eng = _build_ov2_ctc_engine(_mdir, lang, _det_speed)
                except JobCancelled:
                    raise
                except Exception:
                    _ov2_eng = None
                if _ov2_eng is not None:
                    self.engine = _ov2_eng
                    try:
                        _p_ov2 = dict(_rec_params or {})
                    except Exception:
                        _p_ov2 = {}
                    _p_ov2.update(_base)
                    _p_ov2.update(_threads)
                    _p_ov2.update(_det_speed)
                    self._eng_params = _p_ov2
                    self._new_api = True
                    self._ov_ocr_active = "OpenVINO" in _ov2_eng.backend_name
                    self._ocr_ep_active = "CPUExecutionProvider"
                    self._ov2_ctc_active = True
                    try:
                        print(f"[+] OpenOCRv2-{getattr(_ov2_eng, 'variant', 'CTC')} ({_ov2_eng.backend_name}) آماده | "
                              f"lang={lang} ({_ov2_eng.lang_tokens} توکن) | "
                              f"det=PP-OCRv6_small{_det_disp}{_det_pad_disp}")
                    except Exception:
                        pass
                    return

            if not _gpu_flags and (not self._small_models or os.getenv("MANGA_OV_OCR")):
                try:
                    _ov_eng = _build_openvino_ocr_engine(
                        _mdir, _det_n, _rec_n, _det_speed)
                except Exception:
                    _ov_eng = None
            if _ov_eng is not None:
                self.engine = _ov_eng
                try:
                    _p_ov = dict(_rec_params or {})
                except Exception:
                    _p_ov = {}
                _p_ov.update(_base)
                _p_ov.update(_threads)
                _p_ov.update(_det_speed)
                self._eng_params = _p_ov
                self._new_api = True
                self._ov_ocr_active = True
                try:
                    print(f"[+] RapidOCR (OpenVINO, PP-OCRv5/v6) آماده | "
                          f"lang={lang} | موتور=OpenVINO (شتابِ CPUِ PC)"
                          f"{_det_disp}{_det_pad_disp} | cls=روشن(۱۸۰)")
                except Exception:
                    pass
                return
            if _rec_params is not None:
                _p = dict(_rec_params)
                _p.update(_base)
                _p.update(_threads)
                _p.update(_det_speed)
                try:
                    self.engine = NewRapidOCR(params=_p)
                    self._eng_params = _p
                except Exception as _eg:
                    _aep_now = _ANDROID_OCR_EP_STATE.get("ep")
                    if (not _gpu_flags) and _on_android() \
                            and _aep_now not in (None, "cpu"):
                        print(f"[!] EPِ {_aep_now.upper()} برایِ OCR نشد "
                              f"({str(_eg)[:110]}) → CPU")
                        _android_install_rapidocr_ep("cpu", int(_intra))
                        self.engine = NewRapidOCR(params=_p)
                        self._eng_params = _p
                    elif not _gpu_flags:
                        raise
                    else:
                        print(f"[!] EPِ GPU برایِ OCR نشد ({str(_eg)[:130]}) → CPU")
                        _p2 = {k: v for k, v in _p.items() if k not in _gpu_flags}
                        self.engine = NewRapidOCR(params=_p2)
                        self._eng_params = _p2
                        self._dml_locked = False
                        self._gpu_locked = False
                        self._ocr_ep_active = "CPUExecutionProvider"
                self._new_api = True
                self._gpu_warmup()
                self._android_ep_warmup()
                _ep_disp = (f" | EP={getattr(self, '_ocr_ep_active', '')}"
                               if str(getattr(self, "_ocr_ep_active", "") or "").strip()
                               else "")
                print(f"[+] RapidOCR (ONNX, PP-OCRv5) آماده | lang={lang} | threads={_intra_disp}{_ep_disp}{_android_ep_disp}{_det_disp}{_det_pad_disp} | cls=روشن(۱۸۰)")
                return
            _pb = dict(_base)
            _pb.update(_threads)
            _pb.update(_det_speed)
            try:
                self.engine = NewRapidOCR(params=_pb)
                self._eng_params = _pb
            except Exception as _eg:
                _aep_now = _ANDROID_OCR_EP_STATE.get("ep")
                if (not _gpu_flags) and _on_android() \
                        and _aep_now not in (None, "cpu"):
                    print(f"[!] EPِ {_aep_now.upper()} برایِ OCR نشد "
                          f"({str(_eg)[:110]}) → CPU")
                    _android_install_rapidocr_ep("cpu", int(_intra))
                    self.engine = NewRapidOCR(params=_pb)
                    self._eng_params = _pb
                elif not _gpu_flags:
                    raise
                else:
                    print(f"[!] EPِ GPU برایِ OCR نشد ({str(_eg)[:130]}) → CPU")
                    _pb2 = {k: v for k, v in _pb.items() if k not in _gpu_flags}
                    self.engine = NewRapidOCR(params=_pb2)
                    self._eng_params = _pb2
                    self._dml_locked = False
                    self._gpu_locked = False
                    self._ocr_ep_active = "CPUExecutionProvider"
            self._new_api = True
            self._gpu_warmup()
            self._android_ep_warmup()
            _ep_disp = (f" | EP={getattr(self, '_ocr_ep_active', '')}"
                           if str(getattr(self, "_ocr_ep_active", "") or "").strip()
                           else "")
            print(f"[+] RapidOCR (ONNX, PP-OCRv5/v6) آماده | lang={lang} | threads={_intra_disp}{_ep_disp}{_android_ep_disp}{_det_disp}{_det_pad_disp} | cls=روشن(۱۸۰)")
            return
        except Exception as e:
            import traceback as _tb
            print(f"[!] RapidOCR (API جدید) لود نشد: {e}")
            print("[!] " + _tb.format_exc()[-900:])
        if not _HAS_RAPIDOCR:
            raise ImportError(
                "pip install rapidocr (یا rapidocr-onnxruntime)"
                + (" — روی اندروید: APKِ v1.14.505 به بالا نصب کن "
                   "(rapidocr + omegaconf وتور شده)" if _on_android() else ""))
        self.engine = RapidOCR()
        print(f"[+] RapidOCR (ONNX, PP-OCRv3 قدیمی) آماده | lang={lang}")

    def _init_mobile_engine(self, lang: str) -> None:
        _pb = self._build_paddle_android(lang)
        if _pb is not None:
            self._mobile = _pb
            return
        print("[!] موتورِ native گوشی آماده نشد → فالبکِ RapidOCRِ "
              "پایتونی (کندتر؛ APKِ v1.14.508 به بالا + دانلودِ مدل لازم است)")
        self._mobile = None

    def _build_paddle_android(self, lang: str):
        try:
            return PaddleAndroidOCR(lang)
        except Exception as e:
            print(f"[!] RapidOCRِ اندروید آماده نشد: {str(e)[:130]}")
            return None

    @staticmethod
    def _deaccent(txt: str) -> str:
        """Strip combining accents ONLY from Latin base characters so Japanese
        dakuten/handakuten (が/だ/ば/ぱ/じ/ペ) and Arabic/Persian marks stay intact."""
        try:
            import unicodedata as _ud
            out = []
            for ch in txt:
                if ord(ch) < 0x0250:
                    d = _ud.normalize("NFKD", ch)
                    out.append("".join(c for c in d if not _ud.combining(c)))
                else:
                    out.append(ch)
            return "".join(out)
        except Exception:
            return txt

    def _det_dbg_engine(self):
        _e = getattr(self, "_det_dbg_eng", None)
        if _e is not None:
            return _e
        if getattr(self, "_det_dbg_tried", False):
            return None
        self._det_dbg_tried = True
        try:
            from rapidocr import RapidOCR as NewRapidOCR
            _p = {}
            for _k, _v in (getattr(self, "_eng_params", None) or {}).items():
                if not str(_k).startswith(("Global.", "Det.", "EngineConfig.")):
                    continue
                if "use_cuda" in _k or "use_dml" in _k or "use_coreml" in _k \
                        or "cuda_ep_cfg" in _k:
                    continue
                _p[_k] = _v
            self._det_dbg_eng = NewRapidOCR(params=_p)
        except Exception as _e2:
            print(f"[!] موتورِ detِ دیباگ ساخته نشد ({str(_e2)[:90]})")
            self._det_dbg_eng = None
        return self._det_dbg_eng

    def _engine_run_mode(self, image_bgr, use_det=True, use_cls=True, use_rec=True):
        if getattr(self, "_dml_locked", False):
            with _DML_RUN_LOCK:
                return self.engine(image_bgr, use_det=use_det,
                                   use_cls=use_cls, use_rec=use_rec)
        return self.engine(image_bgr, use_det=use_det,
                           use_cls=use_cls, use_rec=use_rec)

    def det_only(self, image_bgr: np.ndarray,
                 white_pad: int = 0) -> List[np.ndarray]:
        if image_bgr is None or getattr(image_bgr, "size", 0) == 0:
            return []
        _nat = getattr(self, "_mobile", None)
        if _nat is not None:
            try:
                return _nat.det_only(image_bgr)
            except Exception:
                return []
        if not getattr(self, "_new_api", False):
            return []
        _pad = max(_ocr_det_pad_px(), max(0, int(white_pad or 0)))
        _img = _ocr_pad_white(image_bgr, _pad)
        out = None
        try:
            out = self._engine_run_mode(_img, use_det=True, use_cls=False, use_rec=False)
        except Exception as _de:
            _msg = str(_de).lower()
            if ("detection result is empty" not in _msg
                    and "text detection result is empty" not in _msg):
                if self._gpu_recover(_de):
                    try:
                        out = self._engine_run_mode(
                            _img, use_det=True, use_cls=False, use_rec=False)
                    except Exception:
                        out = None
                else:
                    out = None
        if out is None:
            eng = self._det_dbg_engine()
            if eng is None:
                return []
            try:
                out = eng(_img, use_det=True, use_cls=False, use_rec=False)
            except Exception:
                return []
        boxes = getattr(out, "boxes", None)
        if boxes is None:
            return []
        quads: List[np.ndarray] = []
        try:
            for _b in np.asarray(boxes):
                try:
                    _q = np.asarray(_b, dtype=np.float32).reshape(-1, 2)
                    if _q.shape[0] >= 4 and np.ptp(_q[:, 0]) >= 2 \
                            and np.ptp(_q[:, 1]) >= 2:
                        quads.append(_q)
                except Exception:
                    continue
        except Exception:
            return []
        if _pad > 0 and quads:
            for _q in quads:
                _q[:, 0] -= _pad
                _q[:, 1] -= _pad
                np.clip(_q[:, 0], 0.0, max(0.0, float(image_bgr.shape[1] - 1)),
                        out=_q[:, 0])
                np.clip(_q[:, 1], 0.0, max(0.0, float(image_bgr.shape[0] - 1)),
                        out=_q[:, 1])
            quads = [q for q in quads
                     if np.ptp(q[:, 0]) >= 2 and np.ptp(q[:, 1]) >= 2]
        return quads

    def crop_quads(self, image_bgr: np.ndarray,
                   quads: List[np.ndarray]) -> List[np.ndarray]:
        if image_bgr is None or not quads:
            return []
        _eng = getattr(self, "engine", None)
        _real = getattr(_eng, "_ov", _eng)
        _crop_fn = getattr(_real, "crop_text_regions", None)
        if callable(_crop_fn):
            try:
                _arr = [np.asarray(q, dtype=np.float32).reshape(4, 2)
                        for q in quads]
                return list(_crop_fn(image_bgr, np.asarray(_arr, dtype=np.float32)))
            except Exception:
                pass
        h, w = image_bgr.shape[:2]
        out: List[np.ndarray] = []
        for q in quads:
            pts = np.asarray(q, dtype=np.float32).reshape(-1, 2)
            if pts.shape[0] == 4:
                w1 = float(np.linalg.norm(pts[0] - pts[1]))
                w2 = float(np.linalg.norm(pts[2] - pts[3]))
                h1 = float(np.linalg.norm(pts[0] - pts[3]))
                h2 = float(np.linalg.norm(pts[1] - pts[2]))
                cw = max(4, int(max(w1, w2)))
                ch = max(4, int(max(h1, h2)))
                dst = np.array([[0, 0], [cw, 0], [cw, ch], [0, ch]],
                               dtype=np.float32)
                M = cv2.getPerspectiveTransform(pts, dst)
                crop = cv2.warpPerspective(
                    image_bgr, M, (cw, ch),
                    borderMode=cv2.BORDER_REPLICATE,
                    flags=cv2.INTER_CUBIC,
                )
                if crop.shape[0] * 1.0 / max(1, crop.shape[1]) >= 1.5:
                    crop = np.rot90(crop)
                out.append(crop)
            else:
                x0 = max(0, int(np.floor(pts[:, 0].min())))
                y0 = max(0, int(np.floor(pts[:, 1].min())))
                x1 = min(w, int(np.ceil(pts[:, 0].max())))
                y1 = min(h, int(np.ceil(pts[:, 1].max())))
                out.append(image_bgr[y0:y1, x0:x1])
        return out

    def rec_batch(self, strips: List[np.ndarray],
                  use_cls: bool = False) -> List[Optional[Tuple[str, float]]]:
        if not strips:
            return []
        _eng = getattr(self, "engine", None)
        _real = getattr(_eng, "_ov", _eng)
        _rec_fn = getattr(_real, "recognize_txt", None)
        if getattr(self, "_mobile", None) is None \
                and getattr(self, "_new_api", False) and callable(_rec_fn):
            def _run_batch():
                _imgs = list(strips)
                if use_cls:
                    _cls_fn = getattr(_real, "cls_and_rotate", None)
                    if callable(_cls_fn):
                        _imgs, _ = _cls_fn(_imgs)
                return _rec_fn(_imgs)

            try:
                _lock = getattr(_eng, "_ov_lock", None)
                if getattr(self, "_dml_locked", False):
                    with _DML_RUN_LOCK:
                        _res = _run_batch()
                elif _lock is not None:
                    with _lock:
                        _res = _run_batch()
                else:
                    _res = _run_batch()
            except Exception as _be:
                if self._gpu_recover(_be):
                    try:
                        _eng = getattr(self, "engine", None)
                        _real = getattr(_eng, "_ov", _eng)
                        _rec_fn = getattr(_real, "recognize_txt", None)
                        if callable(_rec_fn):
                            _res = _run_batch()
                        else:
                            _res = None
                    except Exception:
                        _res = None
                else:
                    _res = None
            if _res is not None:
                _txts = getattr(_res, "txts", None) or []
                _scores = getattr(_res, "scores", None) or []
                _out: List[Optional[Tuple[str, float]]] = []
                for _i in range(len(strips)):
                    if _i < len(_txts) and _txts[_i]:
                        _t = self._deaccent(str(_txts[_i])).strip()
                        _s = float(_scores[_i]) if _i < len(_scores) else 1.0
                        _out.append((_t, _s) if _t else None)
                    else:
                        _out.append(None)
                return _out
        return [self.rec_only(s, use_cls=use_cls) for s in strips]

    def _rec_rescue_engine(self):
        _e = getattr(self, "_rec_rescue_eng", None)
        if _e is not None:
            return _e
        if getattr(self, "_rec_rescue_tried", False):
            return None
        self._rec_rescue_tried = True
        try:
            from rapidocr import RapidOCR as NewRapidOCR
            _p = {}
            for _k, _v in (getattr(self, "_eng_params", None) or {}).items():
                if not str(_k).startswith(("Global.", "Rec.", "EngineConfig.")):
                    continue
                if "use_cuda" in _k or "use_dml" in _k or "use_coreml" in _k \
                        or "cuda_ep_cfg" in _k:
                    continue
                _p[_k] = _v
            self._rec_rescue_eng = NewRapidOCR(params=_p)
        except Exception as _e2:
            print(f"[!] موتورِ recِ نجات ساخته نشد ({str(_e2)[:90]})")
            self._rec_rescue_eng = None
        return self._rec_rescue_eng

    def rec_only(self, image_bgr: np.ndarray, use_cls: bool = True):
        if image_bgr is None or getattr(image_bgr, "size", 0) == 0:
            return None
        _nat = getattr(self, "_mobile", None)
        if _nat is not None:
            try:
                return _nat.rec_only(image_bgr)
            except Exception:
                return None
        if not getattr(self, "_new_api", False):
            return None
        out = None
        try:
            out = self._engine_run_mode(image_bgr, use_det=False,
                                        use_cls=bool(use_cls), use_rec=True)
        except Exception:
            out = None
        if out is None:
            eng = self._rec_rescue_engine()
            if eng is None:
                return None
            try:
                out = eng(image_bgr, use_det=False, use_cls=bool(use_cls),
                          use_rec=True)
            except Exception:
                return None
        try:
            txts = getattr(out, "txts", None)
            scores = getattr(out, "scores", None)
            if txts is None:
                return None
            _t = " ".join(str(t) for t in (txts or [])).strip()
            _s = float(np.mean([float(s) for s in (scores or [0.0])])) \
                if scores is not None else 0.0
            if not _t:
                return None
            return _t, _s
        except Exception:
            return None

    def _engine_run_nolock(self, image_bgr):
        try:
            return self.engine(image_bgr, use_det=True, use_cls=True,
                               use_rec=True)
        except TypeError:
            return self.engine(image_bgr)

    def _engine_run(self, image_bgr):
        if getattr(self, "_dml_locked", False):
            with _DML_RUN_LOCK:
                return self._engine_run_nolock(image_bgr)
        return self._engine_run_nolock(image_bgr)

    def _gpu_recover(self, err, force: bool = False) -> bool:
        if not getattr(self, "_gpu_locked", False):
            return False
        if not force:
            _m = str(err).lower()
            if not any(_s in _m for _s in (
                    "887a0006", "80070057", "gpu will not respond",
                    "device hung", "device removed", "dml", "directml",
                    "cuda", "cublas", "cudnn", "cufft", "cudart", "cupti",
                    "gpu", "out of memory", "outofmemory")):
                return False
        with _RAPIDOCR_RECOVER_LOCK:
            if not getattr(self, "_gpu_locked", False):
                return True
            try:
                if isinstance(self.engine, _Ov2ArOcrEngine) and hasattr(self.engine, "_cpu_args"):
                    self.engine = _build_ov2_ar_engine(*self.engine._cpu_args)
                    self._gpu_locked = self._dml_locked = False
                    self._ov_ocr_active = "OpenVINO" in self.engine.backend_name
                    self._ocr_ep_active = "CPUExecutionProvider"
                    print("[!] GPU error: OpenOCRv2 AR switched to CPU INT8")
                    return True
                from rapidocr import RapidOCR as NewRapidOCR
                _p = dict(getattr(self, "_eng_params", None) or {})
                if not _p:
                    return False
                for _k in list(_p.keys()):
                    if _k in ("EngineConfig.onnxruntime.use_cuda",
                                 "EngineConfig.onnxruntime.use_dml",
                                 "EngineConfig.onnxruntime.use_coreml") \
                            or "cuda_ep_cfg" in _k:
                        _p.pop(_k, None)
                self.engine = NewRapidOCR(params=_p)
                self._eng_params = _p
                self._dml_locked = False
                self._gpu_locked = False
                self._ocr_ep_active = "CPUExecutionProvider"
                print("[!] خطایِ GPU در OCR → موتور رویِ CPU بازساخته شد "
                      "(کیفیت حفظ شد؛ بقیهٔ صفحات بدونِ وقفه)")
                return True
            except Exception:
                return False

    def _gpu_warmup(self):
        if not getattr(self, "_gpu_locked", False):
            return
        _fails = 0
        _attempts = (
            (110, 520),
            (320, 900),
        )
        for _hh, _ww in _attempts:
            try:
                _img = np.full((_hh, _ww, 3), 255, np.uint8)
                try:
                    cv2.rectangle(_img, (10, 10), (_ww - 10, _hh - 10),
                                  (0, 0, 0), 2)
                    cv2.putText(_img, "MANGA 12345", (22, _hh // 2),
                                cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 0), 3)
                except Exception:
                    pass
                try:
                    self._engine_run(_img)
                except Exception as _we:
                    _wm = str(_we).lower()
                    if ("detection result is empty" in _wm
                            or "text detection result is empty" in _wm):
                        continue
                    raise
            except Exception:
                _fails += 1
        if _fails >= len(_attempts):
            print("[*] GPU در گرم‌کردنِ OCR جواب نداد → همان موتور روی "
                  "CPU بازساخته میشود.")
            try:
                self._gpu_recover(Exception("warmup failed"), force=True)
            except Exception:
                pass

    def _android_ep_warmup(self):
        if not _on_android():
            return
        _ep = _ANDROID_OCR_EP_STATE.get("ep")
        try:
            _hh, _ww = 300, 900
            _img = np.full((_hh, _ww, 3), 255, np.uint8)
            try:
                cv2.rectangle(_img, (8, 8), (_ww - 8, _hh - 8),
                              (0, 0, 0), 2)
                cv2.putText(_img, "MANGA 12345", (24, _hh // 2),
                            cv2.FONT_HERSHEY_SIMPLEX, 1.1, (0, 0, 0), 3)
            except Exception:
                pass
            self._engine_run(_img)
        except Exception as _e:
            _m = str(_e).lower()
            if "detection result is empty" in _m \
                    or "text detection result is empty" in _m:
                return
            if _ep not in (None, "cpu"):
                print(f"[!] گرمکردنِ EPِ {_ep.upper()} مردود شد "
                      f"({str(_e)[:90]}) → CPU")
                try:
                    from rapidocr import RapidOCR as NewRapidOCR
                    _android_install_rapidocr_ep(
                        "cpu", int(getattr(self, "ocr_threads", 4)))
                    _p = dict(getattr(self, "_eng_params", None) or {})
                    if _p:
                        self.engine = NewRapidOCR(params=_p)
                except Exception:
                    pass

    def ocr(self, image_bgr: np.ndarray, crop_mode: bool = False):

        if image_bgr is None or image_bgr.size == 0:
            return None
        if self._mobile is not None:
            try:
                _out = self._mobile.ocr(image_bgr, crop_mode=crop_mode)
            except Exception as _e:
                print(f"[!] خطایِ OCRِ موبایل: {str(_e)[:150]}")
                return None
            if not _out or not _out[0]:
                return None
            _lines = []
            _ncjk = 0
            for _box, _pair in _out[0]:
                try:
                    _t = self._deaccent(str(_pair[0])).strip()
                    if not _t:
                        continue
                    if self._cjk_guard and _cjk_dominant(_t):
                        _ncjk += 1
                        continue
                    _s = float(_pair[1])
                    _lines.append([_box, (_t, _s)])
                except Exception:
                    continue
            if _ncjk:
                print(f"    [OCR] {_ncjk} خطِ پر از نویسهٔ چینی حذف شد "
                      "(گاردِ لاتین)")
            return [_lines] if _lines else None
        _pad = _ocr_det_pad_px()
        _img = _ocr_pad_white(image_bgr, _pad)
        if self._new_api:
            for _att in range(2):
                try:
                    _t_oc = time.time()
                    out = self._engine_run(_img)
                    _ocr_stats_note(_t_oc)
                    txts = getattr(out, "txts", None)
                    if not txts:
                        return None
                    boxes = getattr(out, "boxes", None)
                    scores = getattr(out, "scores", None)
                    lines = []
                    for i, t in enumerate(txts):
                        t = self._deaccent(str(t)).strip()
                        if not t:
                            continue
                        score = float(scores[i]) if scores is not None and i < len(scores) else 1.0
                        box = boxes[i] if boxes is not None and i < len(boxes) else [[0, 0], [1, 0], [1, 1], [0, 1]]
                        lines.append([np.asarray(box, dtype=np.float32), (t, score)])
                    _ocr_unpad_boxes(lines, _pad, image_bgr.shape[:2])
                    return [lines] if lines else None
                except Exception as e:
                    msg = str(e).lower()
                    if "text detection result is empty" in msg or "detection result is empty" in msg:
                        return None
                    if _att == 0 and self._gpu_recover(e):
                        continue
                    print(f"    [OCR] خطای موتور OCR: {str(e)[:150]}")
                    return None
        try:
            result, _ = self._engine_run(_img)
        except Exception as e:
            msg = str(e).lower()
            if "text detection result is empty" in msg or "detection result is empty" in msg:
                return None
            if self._gpu_recover(e):
                try:
                    result, _ = self._engine_run(_img)
                except Exception:
                    return None
            else:
                return None
        if not result:
            return None
        lines = []
        for item in result:
            if len(item) < 3:
                continue
            box, text, score = item[0], item[1], item[2]
            text = self._deaccent(str(text)).strip()
            if not text:
                continue
            lines.append([box, (text, float(score))])
        _ocr_unpad_boxes(lines, _pad, image_bgr.shape[:2])
        return [lines] if lines else None


def _device_pref() -> str:
    try:
        _v = os.environ.get("MANGA_DEVICE", "").strip().lower()
        if _v in ("cpu", "gpu"):
            return _v
    except Exception:
        pass
    return "auto"

def _dual_device_enabled() -> bool:
    try:
        if _device_pref() != "auto":
            return False
        _v = os.environ.get("MANGA_DUAL_DEVICE", "").strip().lower()
        if _v in ("1", "true", "yes", "on"):
            return True
        if _v in ("0", "false", "no", "off"):
            return False
    except Exception:
        pass
    return False

def _gpu_head_of(session):
    try:
        for _p in (session.get_providers() or []):
            if not str(_p).lower().startswith("cpu"):
                return str(_p)
    except Exception:
        pass
    return None

def _android_like_env() -> bool:
    try:
        if os.path.isfile("/system/build.prop"):
            return True
        if os.environ.get("ANDROID_ROOT") or os.environ.get("ANDROID_DATA"):
            return True
        if "android" in (os.uname().release or "").lower():
            return True
    except Exception:
        pass
    return False

def _on_android() -> bool:
    try:
        import java
        return True
    except Exception:
        return False

def _android_gate(env_name: str) -> bool:
    _v = str(os.environ.get(env_name, "") or "").strip().lower()
    if _v in ("1", "true", "yes", "on"):
        return True
    if _v in ("0", "false", "no", "off"):
        return False
    return bool(_on_android())

def _gate_default_on(env_name: str) -> bool:
    return str(os.environ.get(env_name, "") or "").strip().lower() \
        not in ("0", "false", "no", "off")


def _gate_default_off(env_name: str) -> bool:
    return str(os.environ.get(env_name, "") or "").strip().lower() \
        in ("1", "true", "yes", "on")

class PaddleOCRWrapper:

    def __init__(self, engine):
        self.engine = engine

    def ocr(self, image_bgr: np.ndarray):
        try:
            if hasattr(self.engine, "predict"):
                return self.engine.predict(image_bgr)
            return self.engine.ocr(image_bgr)
        except Exception:
            return None
