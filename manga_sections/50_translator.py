# BUILD-STRIP-START
# BUILD-STRIP-END
def model_is_lite(name) -> bool:
    return "lite" in str(name or "").lower()

def default_temperature_for(model) -> float:
    return 1.0 if model_is_lite(model) else 0.7

def _parse_sampling_spec(raw):
    if raw is None:
        return None, None
    if isinstance(raw, (int, float)):
        try:
            return min(2.0, max(0.0, float(raw))), None
        except Exception:
            return None, None
    s = str(raw).strip()
    if not s or s.lower() in ("auto", "none", "null", "default", "-"):
        return None, None
    if "," in s:
        return None, [p.strip() for p in s.split(",")]
    try:
        return min(2.0, max(0.0, float(s))), None
    except Exception:
        return None, None


class MangaTranslator:
    _LAMA_MIN_VRAM_GB = 3.5
    _ANDROID_LAMA_MIN_TOTAL_GB = 4.0
    _ANDROID_LAMA_MIN_AVAIL_GB = 0.4
    _ANDROID_LAMA_WARN_AVAIL_GB = 1.2
    _ANDROID_LAMA_STRONG_CPU_CORES = 6
    _title_tls = threading.local()

    @property
    def ocr(self):
        try:
            _tls = self.__dict__.get("_ocr_tls")
            if _tls is not None:
                _e = getattr(_tls, "engine", None)
                if _e is not None:
                    return _e
        except Exception:
            pass
        return self.__dict__.get("_ocr_main")

    @ocr.setter
    def ocr(self, v):
        self.__dict__["_ocr_main"] = v

    def _ocr_gpu_active(self) -> bool:
        try:
            _m = self.__dict__.get("_ocr_main")
            _ep = str(getattr(_m, "_ocr_ep_active", "") or "").strip()
            return bool(_ep) and not _ep.lower().startswith("cpu")
        except Exception:
            return False

    def _ensure_ocr_cpu(self):
        try:
            _e = self.__dict__.get("_ocr_cpu")
            if _e is not None:
                return _e
            if self.__dict__.get("_ocr_cpu_failed"):
                return None
            if not self._ocr_gpu_active():
                return None
            _main = self.__dict__.get("_ocr_main")
            if not isinstance(_main, RapidOCRBackend):
                return None
            try:
                _av = self._available_ram_gb()
            except Exception:
                _av = None
            if _av is not None and _av < 3.0:
                return None
            _e = RapidOCRBackend(lang=str(getattr(_main, "lang", "en") or "en"),
                                 prefer_gpu=False)
            if _e is None:
                self.__dict__["_ocr_cpu_failed"] = True
                return None
            self.__dict__["_ocr_cpu"] = _e
            return _e
        except Exception:
            self.__dict__["_ocr_cpu_failed"] = True
            return None

    def _ocr_dual_setup(self):
        try:
            if str(getattr(self, "device_pref", "auto") or "auto") == "cpu":
                return None
            _main = self.__dict__.get("_ocr_main")
            if not isinstance(_main, RapidOCRBackend):
                return None
            if not self._ocr_gpu_active():
                return None
            _twin = self._ensure_ocr_gpu2()
            if _twin is None:
                return None
            self.__dict__["_ocr_helper"] = _twin
            return _twin
        except Exception:
            return None

    def _ensure_ocr_cpu2(self):
        try:
            _e = self.__dict__.get("_ocr_cpu2")
            if _e is not None:
                return _e
            if self.__dict__.get("_ocr_cpu2_failed"):
                return None
            _main = self.__dict__.get("_ocr_main")
            if not isinstance(_main, RapidOCRBackend):
                return None
            if (os.cpu_count() or 2) < 4:
                self.__dict__["_ocr_cpu2_failed"] = True
                return None
            try:
                _av = self._available_ram_gb()
            except Exception:
                _av = None
            if _av is not None and _av < 3.5:
                self.__dict__["_ocr_cpu2_failed"] = True
                return None
            _e = RapidOCRBackend(
                lang=str(getattr(_main, "lang", "en") or "en"),
                prefer_gpu=False)
            if _e is None:
                self.__dict__["_ocr_cpu2_failed"] = True
                return None
            self.__dict__["_ocr_cpu2"] = _e
            return _e
        except Exception:
            self.__dict__["_ocr_cpu2_failed"] = True
            return None

    def _ensure_ocr_gpu2(self):
        try:
            _e = self.__dict__.get("_ocr_gpu2")
            if _e is not None:
                return _e
            if self.__dict__.get("_ocr_gpu2_failed"):
                return None
            _main = self.__dict__.get("_ocr_main")
            if not isinstance(_main, RapidOCRBackend):
                return None
            if getattr(_main, "_dml_locked", False):
                self.__dict__["_ocr_gpu2_failed"] = True
                return None
            if not self._ocr_gpu_active():
                self.__dict__["_ocr_gpu2_failed"] = True
                return None
            try:
                _av = self._available_ram_gb()
            except Exception:
                _av = None
            if _av is not None and _av < 3.5:
                self.__dict__["_ocr_gpu2_failed"] = True
                return None
            _e = RapidOCRBackend(
                lang=str(getattr(_main, "lang", "en") or "en"),
                prefer_gpu=True)
            if _e is None \
                    or str(getattr(_e, "_ocr_ep_active", "") or "") \
                    .lower().startswith("cpu"):
                self.__dict__["_ocr_gpu2_failed"] = True
                return None
            self.__dict__["_ocr_gpu2"] = _e
            return _e
        except Exception:
            self.__dict__["_ocr_gpu2_failed"] = True
            return None

    def _ensure_ocr_gpu3(self):
        try:
            _e = self.__dict__.get("_ocr_gpu3")
            if _e is not None:
                return _e
            if self.__dict__.get("_ocr_gpu3_failed"):
                return None
            _main = self.__dict__.get("_ocr_main")
            if not isinstance(_main, RapidOCRBackend):
                return None
            if getattr(_main, "_dml_locked", False):
                self.__dict__["_ocr_gpu3_failed"] = True
                return None
            if not self._ocr_gpu_active():
                self.__dict__["_ocr_gpu3_failed"] = True
                return None
            try:
                _vram = self._cuda_vram_gb()
            except Exception:
                _vram = 0.0
            if _vram < 5.0:
                self.__dict__["_ocr_gpu3_failed"] = True
                return None
            try:
                _av = self._available_ram_gb()
            except Exception:
                _av = None
            if _av is not None and _av < 3.0:
                self.__dict__["_ocr_gpu3_failed"] = True
                return None
            _e = RapidOCRBackend(
                lang=str(getattr(_main, "lang", "en") or "en"),
                prefer_gpu=True)
            if _e is None \
                    or str(getattr(_e, "_ocr_ep_active", "") or "") \
                    .lower().startswith("cpu"):
                self.__dict__["_ocr_gpu3_failed"] = True
                return None
            self.__dict__["_ocr_gpu3"] = _e
            return _e
        except Exception:
            self.__dict__["_ocr_gpu3_failed"] = True
            return None

    def _ensure_ocr_gpu4(self):
        return self._ensure_ocr_gpu_extra(4)

    def _ensure_ocr_gpu5(self):
        return self._ensure_ocr_gpu_extra(5)

    def _ensure_ocr_gpu6(self):
        return self._ensure_ocr_gpu_extra(6)

    def _ensure_ocr_gpu_extra(self, idx: int):
        _key = f"_ocr_gpu{idx}"
        _fail = f"_ocr_gpu{idx}_failed"
        try:
            _e = self.__dict__.get(_key)
            if _e is not None:
                return _e
            if self.__dict__.get(_fail):
                return None
            _main = self.__dict__.get("_ocr_main")
            if not isinstance(_main, RapidOCRBackend):
                self.__dict__[_fail] = True
                return None
            if not self._ocr_gpu_active():
                self.__dict__[_fail] = True
                return None
            try:
                _vram = self._cuda_vram_gb()
            except Exception:
                _vram = 0.0
            if _vram < 8.0:
                self.__dict__[_fail] = True
                return None
            try:
                _av = self._available_ram_gb()
            except Exception:
                _av = None
            if _av is not None and _av < 3.0:
                self.__dict__[_fail] = True
                return None
            _e = RapidOCRBackend(
                lang=str(getattr(_main, "lang", "en") or "en"),
                prefer_gpu=True)
            if _e is None \
                    or str(getattr(_e, "_ocr_ep_active", "") or "") \
                    .lower().startswith("cpu"):
                self.__dict__[_fail] = True
                return None
            self.__dict__[_key] = _e
            return _e
        except Exception:
            self.__dict__[_fail] = True
            return None

    def _ensure_ocr_cpu3(self):
        try:
            _e = self.__dict__.get("_ocr_cpu3")
            if _e is not None:
                return _e
            if self.__dict__.get("_ocr_cpu3_failed"):
                return None
            _main = self.__dict__.get("_ocr_main")
            if not isinstance(_main, RapidOCRBackend):
                return None
            if (os.cpu_count() or 2) < 6:
                self.__dict__["_ocr_cpu3_failed"] = True
                return None
            try:
                _av = self._available_ram_gb()
            except Exception:
                _av = None
            if _av is not None and _av < 4.5:
                self.__dict__["_ocr_cpu3_failed"] = True
                return None
            _e = RapidOCRBackend(
                lang=str(getattr(_main, "lang", "en") or "en"),
                prefer_gpu=False)
            if _e is None:
                self.__dict__["_ocr_cpu3_failed"] = True
                return None
            self.__dict__["_ocr_cpu3"] = _e
            return _e
        except Exception:
            self.__dict__["_ocr_cpu3_failed"] = True
            return None

    def _ensure_lama_cpu_twin(self):
        try:
            _s = self.__dict__.get("_lama_cpu_twin")
            if _s is not None:
                return _s
            if self.__dict__.get("_lama_cpu_twin_failed"):
                return None
            if str(getattr(self, "device_pref", "auto") or "auto") != "auto":
                return None
            if not self.use_lama:
                return None
            _main = getattr(self, "_lama", None)
            if _main is None:
                return None
            _ep = str(getattr(_main, "ep_used", "") or "").strip().lower()
            if _ep in ("", "cpu", "none"):
                return None
            self.__dict__["_lama_cpu_twin_failed"] = True
            return None
        except Exception:
            self.__dict__["_lama_cpu_twin_failed"] = True
            return None

    @staticmethod
    def _detect_paddle_gpu() -> bool:
        try:
            import paddle
            return bool(paddle.is_compiled_with_cuda() and paddle.device.get_device() is not None)
        except Exception:
            return False

    @staticmethod
    def _detect_torch_cuda() -> bool:
        try:
            import torch
            return bool(torch.cuda.is_available())
        except Exception:
            return False

    @staticmethod
    def _cuda_vram_gb() -> float:
        try:
            import torch
            if torch.cuda.is_available():
                props = torch.cuda.get_device_properties(0)
                return float(props.total_memory) / (1024 ** 3)
        except Exception:
            pass
        try:
            return float(_cuda_vram_gb_ctypes())
        except Exception:
            return 0.0
        return 0.0

    @staticmethod
    def _cuda_device_name() -> str:
        try:
            import torch
            if torch.cuda.is_available():
                return torch.cuda.get_device_name(0)
        except Exception:
            pass
        return ""

    @staticmethod
    def _available_ram_gb() -> float:
        try:
            if os.name == "nt":
                import ctypes
                class _MSE(ctypes.Structure):
                    _fields_ = [
                        ("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                    ]
                st = _MSE()
                st.dwLength = ctypes.sizeof(_MSE)
                if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
                    return st.ullAvailPhys / (1024 ** 3)
        except Exception:
            pass
        try:
            with open("/proc/meminfo", encoding="ascii") as f:
                for line in f:
                    if line.startswith("MemAvailable:"):
                        return int(line.split()[1]) / (1024 * 1024)
        except Exception:
            pass
        return 8.0

    def _decide_lama(self, force_gpu: Optional[bool],
                     force_lama: bool = False,
                     clean_method: str = "") -> bool:

        has_ort = ort is not None
        has_torch = _torch_available()
        has_cuda = self._detect_torch_cuda() or _ort_has_cuda()
        vram = self._cuda_vram_gb()
        name = self._cuda_device_name()

        cm = (clean_method or "").strip().lower()
        if cm == "opencv":
            print("[*] روش پاکسازی: opencv.")
            return False
        if cm == "lama-manga":
            print("[*] روش پاکسازی: lama.onnx (پیش‌فرض).")
            return True
        if cm == "lama-big":
            if _on_android():
                print("[*] big-lama روی گوشی نیست → lama.onnx.")
                return True
            if not has_torch:
                has_torch = _ensure_torch_cpu()
            if not has_torch:
                print("[*] lama-big این‌جا torch ندارد → lama.onnx.")
                return True
            print("[*] روش پاکسازی: big-lama.")
            return True

        if force_gpu is False and not force_lama:
            print("[*] --cpu → پاک‌سازی OpenCV سریع.")
            return False

        if not has_ort and not has_torch:
            print("[*] نه onnxruntime هست و نه torch → OpenCV inpaint.")
            return False

        if force_gpu is True:
            if _on_android():
                print("[*] --gpu روی گوشی → lama.onnx.")
                return True
            print(f"[*] --gpu → lama.onnx ({name or 'GPU'}).")
            return True

        if force_lama:
            if _on_android():
                print("[*] --lama روی گوشی → lama.onnx.")
                return True
            print("[*] --lama → پاک‌سازی big-LaMa فعال (روی CPU کندتر ولی تمیزتر).")
            return True

        if has_ort:
            print("[*] پاک‌سازی پیش‌فرض با lama.onnx + flat (سبک و سریع). "
                  "برای big-lama: --clean-method lama-big | برای OpenCV: --clean-method opencv")
            return True

        if has_cuda and (vram <= 0 or vram >= self._LAMA_MIN_VRAM_GB):
            print(f"[*] GPU مناسب ({name or 'CUDA'}, {vram:.1f} GB) → big-LaMa.")
            return True

        if has_cuda:
            print(f"[*] GPU هست ({name}, {vram:.1f} GB) ولی VRAM کم → OpenCV. "
                  f"برای اجبار: --lama یا --gpu")
            return False
        if has_torch and not _on_android():
            avail = self._available_ram_gb()
            if avail and avail < 2.2:
                print(f"[*] رم آزاد کم است ({avail:.1f}GB) → پاک‌سازی OpenCV "
                      "(بارگذاری big-lama می‌توانست پروسه را بکشد). "
                      "برای اجبار LaMa: --lama")
                return False
            print("[*] دسکتاپ/وب → پاک‌سازی پیش‌فرض با big-lama.pt "
                  "(روی CPU کندتر ولی تمیزتر). برای غیرفعال‌سازی: --cpu")
            return True

        print("[*] GPU نیست → OpenCV سریع. برای LaMa روی CPU: --lama")
        return False

    def __init__(
        self,
        api_key,
        provider: str = "gemini",
        ocr_langs: List[str] = None,
        model_name: Optional[str] = None,
        api_base: Optional[str] = None,
        font_path: Optional[str] = None,
        reading_order: Optional[str] = None,
        gpu: Optional[bool] = None,
        force_lama: bool = False,
        clean_method: Optional[str] = None,
        group_margin: int = 5,
        inpaint_radius: int = 3,
        mask_padding: int = 3,
        pad_ratio: float = 0.06,
        min_confidence: float = 0.12,
        det_confidence: float = 0.16,
        max_retries: int = 8,
        request_delay: float = 0.0,
        bubbles_per_request: int = 12,
        api_timeout: float = 30.0,
        max_chunk_height: int = 3600,
        chunk_overlap: int = 300,
        img_format: str = "webp",
        img_quality: int = 90,
        max_workers: int = 1,
        mag_ratio: float = 1.35,
        translation_temperature: float = 0.7,
        translation_top_p: float = 0.9,
        two_pass_ocr: bool = True,
        max_output_width: Optional[int] = None,
        debug: bool = False,
        fake_translate: bool = False,
        clean_only: bool = False,
        translate_retranslate: bool = False,
        style_fonts: bool = True,
        active_tones: Optional[List[str]] = None,
        instruction_text: Optional[str] = None,
        prompt_mode: Optional[str] = None,
        deep_thinking: bool = True,
        safety_settings: bool = False,
        max_tokens_mode: str = "auto",
        max_tokens_custom: int = 4096,
        clean_sfx: bool = False,
        repair_page_seams: bool = True,
        device_pref: str = "auto",
        glossary_path: Optional[str] = None,
        story_brief: bool = False,
        retouch_mode: bool = False,
        target_lang: str = "fa",
    ):
        self.target_lang = _langs.check_pair(ocr_langs, target_lang, clean_only=clean_only)
        self.retouch_mode = bool(retouch_mode)
        self.fake_translate = bool(fake_translate)
        self.clean_only = bool(clean_only)
        self._name_glossary: Dict[str, str] = {}
        self.glossary_path = glossary_path
        self._glossary_out_dir = ""
        self._glossary_dirty = False
        self.story_brief_enabled = bool(story_brief)
        self._chapter_brief: str = ""
        self._brief_corpus: List[str] = []
        self._mega_cut_depth: int = 0
        self._out_tok_boost: int = 0
        if glossary_path and os.path.isfile(glossary_path):
            self._load_glossary_file(glossary_path)
        _dev_pref = str(device_pref or "auto").strip().lower()
        if _dev_pref not in ("auto", "cpu", "gpu"):
            _dev_pref = "auto"
        self.device_pref = _dev_pref
        if _dev_pref != "auto" and gpu is None:
            gpu = (_dev_pref == "gpu")
        self.translate_retranslate = bool(translate_retranslate)
        self.deep_thinking = bool(deep_thinking) and (
            os.environ.get("MANGA_NO_THINKING", "").strip().lower()
            not in ("1", "true", "yes"))
        self.safety_settings = bool(safety_settings)
        self._last_finish_reason = ""
        self._reasoning_unsupported = False
        _mt_mode = str(max_tokens_mode or "auto").strip().lower()
        if _mt_mode not in ("auto", "8192", "16384", "32768",
                            "65536", "custom"):
            _mt_mode = "auto"
        self.max_tokens_mode = _mt_mode
        if _mt_mode == "custom":
            try:
                _mtv = int(max_tokens_custom or 4096)
            except Exception:
                _mtv = 4096
            self.max_output_tokens = (_mtv if _mtv >= 1024 else 4096)
        elif _mt_mode == "auto":
            self.max_output_tokens = None
        else:
            self.max_output_tokens = int(_mt_mode)
        self.clean_sfx = bool(clean_sfx) or (
            os.environ.get("MANGA_CLEAN_SFX", "0").strip() == "1")
        self.style_fonts = bool(style_fonts)
        self.active_tones = (set(active_tones) if active_tones else None)
        _raw_instr = (instruction_text or "").strip() or ""
        if _raw_instr and is_known_default_instruction(_raw_instr):
            _raw_instr = ""
        self.custom_instruction = _raw_instr
        _pm = ((prompt_mode if prompt_mode is not None
                else os.environ.get("MANGA_PROMPT_MODE", "")) or "professional").lower().strip()
        self.prompt_mode = _pm if _pm in PROMPT_MODES else "professional"
        self.det_confidence = float(det_confidence)
        provider = (provider or "gemini").lower().strip()
        if provider not in PROVIDER_PRESETS:
            raise ValueError(
                f"ارائه‌دهندهٔ ناشناخته: «{provider}». "
                f"گزینه‌ها: {', '.join(PROVIDER_PRESETS.keys())}"
            )
        self.provider = provider
        self.provider_cfg = PROVIDER_PRESETS[provider]
        self.provider_type = self.provider_cfg["type"]

        if provider == "aistudio":
            if isinstance(api_key, str):
                keys = [str(api_key).strip()]
            else:
                keys = [str(k or "").strip() for k in api_key
                        if str(k or "").strip()]
            if keys:
                try:
                    keys = [aistudio_normalize_cookie(keys[0])]
                except Exception:
                    pass
        elif isinstance(api_key, str):
            keys = [k.strip() for k in api_key.replace(";", ",").split(",") if k.strip()]
        else:
            keys = [k.strip() for k in api_key if k and str(k).strip()]
        random.shuffle(keys)
        if not keys and self.provider not in ("ollama", "aistudio", "gemini-free"):
            raise ValueError(f"حداقل یک کلید API برای {provider} لازم است.")
        if not keys and provider == "aistudio":
            raise ValueError("کوکی AI Studio لازم است (حالت aistudio).")
        if not keys:
            keys = ["ollama"]
        self._api_keys: List[str] = keys
        self._key_index: int = 0
        self._ocr_lock = threading.Lock()
        self._api_lock = threading.Lock()
        self._tls = threading.local()
        self._pace_lock = threading.Lock()
        self._fire_times: List[float] = []
        self._key_cooldown_until: Dict[str, float] = {}
        self.gemini_rpm_budget = 5
        self._daily_dead: Dict[Tuple[str, str], bool] = {}
        self._mt_dupe_memo: Dict[Tuple[str, str], Tuple[str, str]] = {}
        self._mt_dupe_lock = threading.Lock()

        self.model_name_raw = (model_name or "").strip()
        _user_models = parse_model_list(self.model_name_raw)
        self.model_list = _user_models
        _def_m = self.provider_cfg.get("default_model") or (
            "gpt-4o-mini" if provider == "custom" else "gemini-3.5-flash-lite")
        self.model_name = (_user_models[0] if _user_models else _def_m).strip()
        self._model_cascade: List[str] = []
        self._model_index: int = 0
        self._last_good_model: str = ""
        self._model_fail_counts: Dict[str, int] = {}
        self._model_ok_counts: Dict[str, int] = {}
        self._model_banned: set = set()
        _user_base = (api_base or "").strip()
        self.api_base = normalize_api_base(_user_base) if _user_base \
            else self.provider_cfg.get("base_url")
        if _user_base and self.api_base:
            _ftype, _fbase = detect_custom_api_format(self.api_base)
            if _ftype != "openai" or re.search(
                    r"/(?:chat/completions|responses|messages|completions)$",
                    self.api_base, flags=re.I):
                if provider in ("custom", "openai", "openrouter", "together",
                                "xai", "groq", "deepseek", "mistral",
                                "gemini-openai"):
                    if _ftype != self.provider_type:
                        print(f"[*] فرمت API از لینک شناخته شد: "
                              f"{CUSTOM_API_FORMAT_HINTS.get(_ftype, _ftype)}")
                    self.provider_type = _ftype
                    self.provider_cfg = dict(self.provider_cfg)
                    self.provider_cfg["type"] = _ftype
            self.api_base = _fbase if _fbase else self.api_base

        if not font_path:
            font_path = _langs.default_font(self.target_lang)
        self.font_path = font_path

        _DEFAULT_STYLE_FONTS = {
            "normal":         "Vazirmatn-Bold.ttf",
            "free_text":      "Vazirmatn-Regular.ttf",
            "shout":          "Vazirmatn-Black.ttf",
            "comedy_shout":   "Gandom.ttf",
            "whisper":        "Nahid.ttf",
            "thought":        "Samim-Bold.ttf",
            "system":         "Sahel-Bold.ttf",
            "letter":         "Amiri-Regular.ttf",
            "narrator":       "Shabnam-Bold.ttf",
            "monster":        "Sahel-Black.ttf",
            "cry":            "NotoNaskhArabic-Regular.ttf",
            "fear":           "Sahel-Light.ttf",
            "broadcast":      "Vazirmatn-Medium.ttf",
            "sun_thought":    "Parastoo.ttf",
            "square_thought": "NotoNaskhArabic-Bold.ttf",
            "black":          "Tanha.ttf",
        }
        self.font_by_style: Dict[str, str] = {
            k: font_path for k in _DEFAULT_STYLE_FONTS
        }
        self.reading_order = reading_order or _langs.direction(self.target_lang)
        self.group_margin = group_margin
        self.inpaint_radius = inpaint_radius
        self.mask_padding = mask_padding
        self.pad_ratio = pad_ratio
        self.min_confidence = min_confidence
        self.max_retries = max_retries
        self.request_delay = request_delay

        self.bubbles_per_request = max(1, int(bubbles_per_request or 15))

        self.min_translate_batch = max(1, int(getattr(self, "min_translate_batch", 15) or 15))

        self.chapter_one_request = True

        self._mt_stream_calls: int = 0
        self._mt_stream_ok: int = 0
        self._mt_rescue_calls: int = 0

        self.erase_bubble_interior = False
        self.api_timeout = float(api_timeout) if api_timeout and api_timeout > 0 else 30.0
        self._daily_fail_streak: int = 0
        self._daily_fail_model: str = ""
        self.max_chunk_height = max_chunk_height
        self.chunk_overlap = chunk_overlap
        self.img_format = img_format
        self.img_quality = img_quality
        self.max_workers = max(1, int(max_workers))
        self.mag_ratio = mag_ratio
        self._temp_uniform, self._temp_spec_list = _parse_sampling_spec(
            translation_temperature)
        self._topp_uniform, self._topp_spec_list = _parse_sampling_spec(
            translation_top_p)
        self._temp_by_model: Dict[str, float] = {}
        self._topp_by_model: Dict[str, float] = {}
        self._bind_sampling_specs()
        self.two_pass_ocr = bool(two_pass_ocr)
        if os.environ.get(
                "MANGA_TWO_PASS_OFF", "").strip().lower() in (
                "1", "true", "yes"):
            self.two_pass_ocr = False
        self.max_output_width = max_output_width
        self._extraction_done = True
        self.repair_page_seams = bool(repair_page_seams)
        self.debug = bool(debug)
        self._last_debug_image = None

        self._lama = None
        self._lama_lock = threading.Lock()
        self._lama_preload_started = False
        self._ocr_tls = threading.local()
        self._ocr_img_parallel = False
        self._lama_tls = threading.local()
        self._title_skip_patterns: List[str] = []
        MangaTranslator._title_skip_patterns = []
        if not hasattr(MangaTranslator, "_page_clean_lock"):
            MangaTranslator._page_clean_lock = threading.Lock()
        self.client = None
        self.openai_client = None

        if not font_path or not os.path.isfile(font_path):
            raise FileNotFoundError(
                "No usable font found. Check the network or specify a TTF or OTF with --font."
            )

        if self.style_fonts:
            try:
                _dirs = [os.path.dirname(os.path.abspath(font_path)),
                         os.path.join(os.getcwd(), "fonts")]
                try:
                    _dirs.append(os.path.join(
                        os.path.dirname(os.path.abspath(__file__)), "fonts"))
                except Exception:
                    pass
                _dirs = [d for d in dict.fromkeys(_dirs) if d and os.path.isdir(d)]
                _auto_loaded = []
                for _st, _fname in _DEFAULT_STYLE_FONTS.items():
                    if _st == "normal":
                        continue
                    for _d in _dirs:
                        _cand = os.path.join(_d, _fname)
                        if os.path.isfile(_cand):
                            self.font_by_style[_st] = _cand
                            _auto_loaded.append(_st)
                            break
                if os.path.abspath(str(self.font_by_style.get("system") or "")) == os.path.abspath(str(font_path)):
                    for _d in _dirs:
                        _hit = ""
                        for _prio in ("code", "mono", "system", "sahel-bold",
                                      "vazirmatn-medium", "shabnam-bold", "sahel"):
                            for _f in sorted(os.listdir(_d)):
                                _fl = _f.lower()
                                if _fl.endswith((".ttf", ".otf")) and _prio in _fl:
                                    _hit = os.path.join(_d, _f)
                                    break
                            if _hit:
                                break
                        if _hit:
                            self.font_by_style["system"] = _hit
                            break
                if _auto_loaded:
                    print(f"[*] فونت خودکار برای {len(_auto_loaded)} سبک بالن از پوشهٔ fonts بارگذاری شد.")
            except Exception:
                pass

        if gpu is None:
            _dml = False
            try:
                _dml = (os.name == "nt") and _ort_has_dml()
            except Exception:
                _dml = False
            ocr_gpu = (self._detect_paddle_gpu() or self._detect_torch_cuda()
                       or _ort_has_cuda() or _dml)
            try:
                _nv = _nvidia_gpu_present()
            except Exception:
                _nv = False
            if ocr_gpu and _dml and not _ort_has_cuda():
                print("[*] GPU (DirectML — AMD/Intel) شناسایی شد؛ OCR و پاکسازی "
                      "روی GPU اجرا می‌شه (برای اجبار به CPU از --cpu استفاده کن).")
            elif ocr_gpu:
                print("[*] GPU شناسایی شد؛ OCR روی GPU اجرا می‌شه (برای اجبار به CPU از --cpu استفاده کن).")
            elif _nv:
                print("[*] کارتِ NVIDIA پیدا شد ولی onnxruntime فعلی بدونِ CUDA است "
                      "→ OCR روی CPU. (بارِ بعدی استارت، onnxruntime-gpu خودکار "
                      "نصب میشود؛ یا دستی: pip install 'onnxruntime-gpu[cuda,cudnn]==1.26.0')")
            else:
                _dx = False
                try:
                    _dx = _directx_gpu_present()
                except Exception:
                    _dx = False
                if _dx:
                    print("[*] GPU ویندوزی (AMD/Intel) پیدا شد ولی onnxruntime فعلی "
                          "بدونِ DirectML است → OCR روی CPU. (بارِ بعدی استارت، "
                          "onnxruntime-directml خودکار نصب میشود؛ یا دستی: "
                          "pip install onnxruntime-directml)")
                else:
                    print("[*] GPU پیدا نشد؛ OCR روی CPU اجرا می‌شه.")
        else:
            ocr_gpu = bool(gpu)
            if self.device_pref == "gpu":
                print("[*] تنظیمِ دستگاه: GPU — استخراجِ متن و پاکسازی فقط روی GPU.")
            elif self.device_pref == "cpu":
                print("[*] تنظیمِ دستگاه: CPU — استخراجِ متن و پاکسازی فقط روی CPU.")
            elif ocr_gpu:
                print("[*] --gpu زده شده؛ OCR روی GPU.")
            else:
                print("[*] --cpu زده شده؛ OCR روی CPU.")

        self.use_gpu = ocr_gpu

        _cm = (clean_method or "").strip().lower()
        if _cm not in ("lama-manga", "lama-big", "opencv"):
            _cm = ""
        self.clean_method = _cm
        self.use_lama = self._decide_lama(force_gpu=gpu, force_lama=force_lama,
                                          clean_method=self.clean_method)
        self._inpainter_name = "OpenCV"

        self.ocr_langs = ocr_langs or ["en"]
        lang_map = {
            "en": "en", "fa": "fa", "ko": "korean", "ja": "japan", "zh": "ch",
            "korean": "korean", "hangul": "korean",
            "japan": "japan", "japanese": "japan", "jp": "japan",
            "ch": "ch", "chinese": "ch", "chin": "ch", "cn": "ch",
            "fr": "french", "de": "german", "es": "spanish", "it": "italian",
            "pt": "portuguese", "ru": "russian", "ar": "arabic",
            "french": "french", "german": "german", "spanish": "spanish",
            "italian": "italian", "portuguese": "portuguese",
            "russian": "russian", "arabic": "arabic",
        }
        _langs_n = [str(x).lower().strip() for x in self.ocr_langs if str(x).strip()]
        _prio = [x for x in _langs_n if x not in ("en", "latin", "english")] \
            + [x for x in _langs_n if x in ("en", "latin", "english")]
        if not _prio:
            _prio = ["en"]
        # Preserve multi-language selections (e.g. ["ja", "en"] -> "ja+en") for strict token filtering!
        _ov2_lang_spec = "+".join(_langs_n) if _langs_n else "en"
        main_lang = "en"
        for lang in _prio:
            if lang == "multi":
                main_lang = "multi"
                _ov2_lang_spec = "multi"
                break
            if lang in lang_map:
                main_lang = lang_map[lang]
                break
        # Keep the multi-script backend but only the explicitly selected languages.
        if len(set(_langs_n) & {"zh", "ko", "ja"}) >= 2:
            main_lang = "multi"
        if len(_langs_n) == 1 and _langs_n[0] in lang_map:
            _ov2_lang_spec = _langs_n[0]

        device = "gpu" if ocr_gpu else "cpu"
        self.ocr = None
        self._ocr_backend_name = "none"

        avail_ram = self._available_ram_gb()
        if avail_ram < 6.0:
            if self.max_workers > 2:
                print(f"[*] RAM آزاد کم است ({avail_ram:.1f} GB) → workers={self.max_workers} به ۲ محدود شد.")
                self.max_workers = 2
        if self.max_workers <= 1:
            try:
                self.max_workers = 1 if _on_android() else _parallel_budget("ocr")
            except Exception:
                self.max_workers = 1 if _on_android() else 2
        elif _on_android() and not int(os.environ.get("MANGA_EXT_WORKERS", "0") or 0):
            self.max_workers = 1
        try:
            _clean_w = _parallel_budget("clean")
        except Exception:
            _clean_w = 2
        try:
            print(f"[*] توانِ موازی: OCR تا {self.max_workers} ناحیهٔ همزمان "
                  f"| پاکسازی تا {_clean_w} خوشهٔ همزمان "
                  f"(cpu={self._cpu_core_count()}, "
                  f"ram={avail_ram:.1f}GB, "
                  f"gpu={'بله' if self.use_gpu else 'نخ'})")
        except Exception:
            pass

        # A separately installed PaddleOCR must not preempt the GPU AR path.
        prefer_ar = self.use_gpu and _ov2_ctc_wanted() and _ov2_ar_wanted(_ov2_lang_spec)
        use_paddle = _HAS_PADDLE and avail_ram >= 6.0 and not prefer_ar
        if _HAS_PADDLE and avail_ram < 6.0:
            print(f"[*] RAM آزاد کم است ({avail_ram:.1f} GB) → PaddleOCR سنگین لود نمی‌شود؛ RapidOCR سبک استفاده می‌شود.")

        if use_paddle:
            print(f"[*] در حال بارگذاری PaddleOCR | lang={main_lang} device={device} ...")
            ocr_kwargs = dict(
                lang=main_lang,
                text_det_thresh=0.25,
                text_det_box_thresh=0.4,
                text_det_unclip_ratio=1.8,
            )
            try:
                try:
                    engine = PaddleOCR(
                        use_textline_orientation=True,
                        device=device,
                        enable_mkldnn=False,
                        **ocr_kwargs,
                    )
                except TypeError:
                    try:
                        engine = PaddleOCR(
                            use_angle_cls=True,
                            use_gpu=ocr_gpu,
                            enable_mkldnn=False,
                            **ocr_kwargs,
                        )
                    except TypeError:
                        try:
                            engine = PaddleOCR(
                                use_textline_orientation=True,
                                device=device,
                                **ocr_kwargs,
                            )
                        except TypeError:
                            engine = PaddleOCR(
                                use_angle_cls=True,
                                use_gpu=ocr_gpu,
                                **ocr_kwargs,
                            )
                self.ocr = PaddleOCRWrapper(engine)
                self._ocr_backend_name = "paddle"
                print(f"[+] PaddleOCR آماده | lang={main_lang} | device={device}")
            except Exception as e:
                print(f"[!] PaddleOCR لود نشد ({e}) → RapidOCR ONNX")

        try:
            _nw_env = int(os.environ.get("MANGA_OCR_WORKERS", "0") or 0)
            if _nw_env > 0:
                self.max_workers = min(8, _nw_env)
        except Exception:
            pass

        if self.ocr is None and _on_android():
            try:
                self.ocr = RapidOCRBackend(
                    lang=_ov2_lang_spec, prefer_gpu=self.use_gpu,
                    mobile_engine=True)
                self._ocr_backend_name = "rapidocr"
                if getattr(self.ocr, "_mobile", None) is not None:
                    native = self.ocr._mobile
                    engine_name = "OpenOCRv2-CTC" if native._ov2_rec else "PP-OCRv6"
                    if native.mlkit is not None:
                        engine_name = "ML Kit → " + engine_name
                    print("[*] Android OCR:", engine_name)
                else:
                    print("[*] اندروید: پلِ native آماده نشد → RapidOCRِ "
                          "پایتونیِ PC (فالبک — کندتر)")
            except Exception as e:
                print(f"[!] موتورِ OCR گوشی لود نشد ({e})")
                raise

        if self.ocr is None:
            try:
                self.ocr = RapidOCRBackend(lang=_ov2_lang_spec, prefer_gpu=self.use_gpu)
                self._ocr_backend_name = "rapidocr"
            except Exception as e:
                print(f"[!] RapidOCR هم لود نشد ({e})", file=sys.stderr)
                raise ImportError(
                    "هیچ OCR در دسترس نیست.\n"
                    "  پیشنهاد: pip install paddleocr\n"
                    "  یا: pip install rapidocr  (یا rapidocr-onnxruntime)"
                ) from e

        if self.ocr is not None:
            _thr = int(getattr(self.ocr, "ocr_threads", 0) or 0)
            if _thr > 0:
                try:
                    _cores = self._cpu_core_count() or (os.cpu_count() or 4)
                except Exception:
                    _cores = os.cpu_count() or 4
                _want = max(2, min(int(self.max_workers or 2),
                                      max(1, _cores // _thr)))
                if _want < int(self.max_workers or 2):
                    print(f"[*] همترازیِ OCR: workers={self.max_workers} → "
                          f"{_want} ({_want} ورکر × {_thr} نخ ≈ "
                          f"{_cores} هسته — ضدِ تشتت)")
                    self.max_workers = _want

        print(f"[*] OCR: {self._ocr_backend_name} | workers={self.max_workers}")

        self.det = None
        self.det_confidence = float(getattr(self, "det_confidence", 0.28) or 0.28)
        if not getattr(self, "retouch_mode", False):
            try:
                print("[*] بارگذاری مدل تشخیص حباب…")
                self.det = RTDetrV2ONNXDetector(
                    prefer_gpu=self.use_gpu,
                    conf_thresh=self.det_confidence,
                    iou_thresh=0.45,
                    threads=min(4, max(2, int(self.max_workers or 2), _available_cpu_cores() // 2)),
                    multi_scale=(self._ocr_backend_name == "rapidocr"),
                )
            except Exception as e:
                print(f"[!] RT-DETR لود نشد ({e}). در صورت پشتیبانی موتور، OCR صفحه اجرا می‌شود.")
                self.det = None

        if self.provider_type == "gemini-free":
            self._key_index = 0
            self.client = None
            self.openai_client = None
            _gf_def = []
            try:
                _gf_def = list(gemini_free_models())
            except Exception:
                _gf_def = ["gemini-3.6-flash", "gemini-4-hydrogen",
                           "gemini-3.8-flash", "gemini-3.5-flash-thinking",
                           "gemini-flash-lite"]
            _user_gf = [m for m in (getattr(self, "model_list", None) or [])
                        if str(m or "").strip()]
            self._model_cascade = _user_gf or _gf_def
            if self.model_name and self.model_name not in self._model_cascade:
                self._model_cascade = [self.model_name] + list(self._model_cascade)
            self.model_name = self._model_cascade[0]
            if len(self._model_cascade) > 1:
                print(f"[*] مترجم: {self.model_name} (gemini-free — بدون کلید "
                      f"| +{len(self._model_cascade) - 1} فال‌بک)")
            else:
                print(f"[*] مترجم: {self.model_name} (gemini-free — بدون کلید)")
        elif self.provider_type == "gemini":
            if not _HAS_GEMINI and _HAS_OPENAI:
                print("[!] google-genai روی این دستگاه نیست → "
                      "Gemini از مسیر سازگار openai (SDK واقعی) اجرا می‌شود")
                self.provider_cfg = PROVIDER_PRESETS["gemini-openai"]
                self.provider_type = "openai"
                self.api_base = self.provider_cfg["base_url"]
            elif not _HAS_GEMINI:
                raise ImportError(
                    "برای استفاده از Gemini باید google-genai نصب باشد:\n"
                    "  pip install google-genai"
                )

            self._key_index = 0
            if not self.clean_only and not self.fake_translate:
                self._apply_api_key(self._api_keys[0])
            else:
                self.client = None
            self._model_cascade = self._build_model_cascade(self.model_name, self.client)
            self.model_name = self._model_cascade[0]
            _nm = len(getattr(self, "model_list", []) or [])
            if _nm > 1:
                print(f"[*] مترجم: {self.model_name} (+{_nm - 1} مدلِ فال‌بک: "
                      f"{', '.join(self._model_cascade[1:_nm])})")
                if len(self._api_keys) > 1:
                    print(f"    {len(self._api_keys)} کلید (چرخش خودکار)")
            elif len(self._api_keys) > 1:
                print(f"[*] مترجم: {self.model_name} | {len(self._api_keys)} کلید")
            else:
                print(f"[*] مترجم: {self.model_name}")
        else:
            if not _HAS_OPENAI and self.provider_type == "openai" \
                    and not self.clean_only and not self.fake_translate:
                print("[!] openai نصب نیست — مسیرِ HTTP/SSE مستقیم استفاده می‌شود.")
            self._key_index = 0
            if not self.clean_only and not self.fake_translate:
                self._apply_api_key(self._api_keys[0])
            else:
                self.client = None
            self._model_cascade = ([m for m in
                                    (getattr(self, "model_list", None) or [])]
                                   or [self.model_name])
            self.model_name = self._model_cascade[0]
            if len(self._model_cascade) > 1:
                print(f"[*] مترجم: {self.model_name} "
                      f"(+{len(self._model_cascade) - 1} مدلِ فال‌بک: "
                      f"{', '.join(self._model_cascade[1:])}) ({self.provider})")
            else:
                print(f"[*] مترجم: {self.model_name} ({self.provider})")
            if len(self._api_keys) > 1:
                print(f"    {len(self._api_keys)} کلید (جابه‌جایی خودکار)")

    @staticmethod
    def _total_ram_gb() -> float:
        try:
            with open("/proc/meminfo", encoding="ascii") as f:
                for line in f:
                    if line.startswith("MemTotal:"):
                        return int(line.split()[1]) / (1024 * 1024)
        except Exception:
            pass
        return 0.0

    def _lama_model_class(self):
        try:
            _backend = (os.environ.get("MANGA_LAMA_BACKEND", "auto")
                        or "auto").strip().lower()
            if _backend == "auto":
                _backend = {"lama-manga": "onnx", "lama-big": "torch"}.get(
                    getattr(self, "clean_method", "") or "",
                    "onnx" if ort is not None else "auto")
            if _backend == "torch":
                return None
            return LamaMangaONNX
        except Exception:
            return None

    def preload_lama_async(self):
        if getattr(self, "_lama_preload_started", False) or not self.use_lama:
            return
        self._lama_preload_started = True

        def _warm():
            try:
                _t_wait = time.time()
                _avail = self._available_ram_gb() or 0.0
                _dml_wait = bool(getattr(self, "use_gpu", False) and not _cuda_ep_ready())
                if ((not getattr(self, "use_gpu", False)) and _avail < 4.5) or _dml_wait:
                    while _extract_phase_active() and time.time() - _t_wait < 3600.0:
                        time.sleep(0.2)
                else:
                    time.sleep(0.4)
                _l = self._get_lama()
                if _l is not None:
                    try:
                        print("[*] LaMa پیش‌بارگذاری شد (پس‌زمینه)")
                    except Exception:
                        pass
            except Exception:
                pass

        def _download_only():
            try:
                _t0 = time.time()
                _cls = self._lama_model_class()
                if _cls is None:
                    return
                _path = _cls._download_model()
                if _path:
                    print(f"[*] مدلِ پاکسازی از قبل دانلود شد "
                          f"({time.time() - _t0:.0f}s) — فازِ ۲ بدونِ "
                          f"انتظارِ اینترنت")
            except Exception:
                pass

        try:
            threading.Thread(target=_download_only, daemon=True,
                             name="lama-dl-during-extract").start()
        except Exception:
            pass
        try:
            self._lama_warm_thread = threading.Thread(
                target=_warm, daemon=True, name="lama-preload")
            self._lama_warm_thread.start()
        except Exception:
            self._lama_preload_started = False

    def _get_lama(self, threads: int = 0, force: bool = False):
        _owner = getattr(self, "_lama_owner", None)
        if _owner is not None and _owner is not self:
            try:
                return _owner._get_lama(threads=threads, force=force)
            except Exception:
                pass
        try:
            _tls = self.__dict__.get("_lama_tls")
            if _tls is not None:
                _s = getattr(_tls, "sess", None)
                if _s is not None:
                    return _s
        except Exception:
            pass
        _t_lw = time.time()
        with self._lama_lock:
            try:
                _lw = time.time() - _t_lw
                if _lw > 0.3:
                    print(f"[TIME] lama-wait={_lw:.1f}s "
                          f"(سشن در نخِ دیگر ساخته می‌شد)", flush=True)
            except Exception:
                pass
            _l = self._get_lama_locked()
            _want_sw = (threads and _l is not None and self.use_lama
                        and int(threads) != int(getattr(self, "_lama_threads", 0) or 0)
                        and isinstance(_l, LamaMangaONNX))
            if _want_sw and str(getattr(_l, "ep_used", "") or "cpu").lower() \
                    not in ("", "cpu", "none"):
                try:
                    print(f"    [~] سوئیچِ LaMa به {threads} نخ رد شد "
                          f"(EP: {getattr(_l, 'ep_used', '?')})", flush=True)
                except Exception:
                    pass
                _want_sw = False
            if _want_sw and not self._lama_switch_ok(int(threads),
                                                     force=force):
                try:
                    _av = self._available_ram_gb()
                    _old = int(getattr(self, "_lama_threads", 0) or 0)
                    _cool = (time.time() - float(
                        getattr(self, "_lama_switch_at", 0.0) or 0.0)) < 2.0
                    print(f"    [~] سوئیچِ LaMa به {threads} نخ رد شد "
                          f"(سشن: {_old} نخ، رم: {_av:.2f}GB، "
                          f"خنک‌کاری: {'بله' if _cool and not force else 'خیر'})",
                          flush=True)
                except Exception:
                    pass
                _want_sw = False
            if _want_sw:
                self._lama_switch_at = time.time()
                _new = self._build_lama_cpu(int(threads))
                if _new is not None:
                    self._lama = _new
                    self._lama_threads = int(threads)
                    try:
                        print(f"    [*] سشنِ LaMa → {threads} نخ "
                              "(پچِ کم → هسته‌های بیکار پر می‌شود)", flush=True)
                    except Exception:
                        pass
                else:
                    try:
                        _av = self._available_ram_gb()
                        print(f"    [!] ساختِ سشنِ LaMa با {threads} نخ ناموفق "
                              f"(رمِ آزاد: {_av:.2f}GB) → سشنِ قبلی حفظ شد",
                              flush=True)
                    except Exception:
                        pass
            return self._lama

    def _lama_switch_ok(self, threads: int, force: bool = False) -> bool:
        try:
            _now = time.time()
            if not force and (_now - float(
                    getattr(self, "_lama_switch_at", 0.0) or 0.0) < 2.0):
                return False
            _old = int(getattr(self, "_lama_threads", 0) or 0)
            if _old and abs(int(threads) - _old) < 2:
                return False
            if not (1 <= int(threads) <= 4):
                return False
            _av = self._available_ram_gb()
            _thr_min = 0.12 if int(threads) < _old else 0.28
            if _av and _av < _thr_min:
                return False
            return True
        except Exception:
            return False

    def _build_lama_cpu(self, threads: int):
        try:
            return LamaMangaONNX(prefer_gpu=False, threads=max(1, int(threads)))
        except Exception:
            return None

    def _get_lama_cpu_safe(self):
        _owner = getattr(self, "_lama_owner", None)
        if _owner is not None and _owner is not self:
            try:
                return _owner._get_lama_cpu_safe()
            except Exception:
                pass
        _s = getattr(self, "_lama_cpu_safe", None)
        if _s is not None:
            return _s
        if getattr(self, "_lama_cpu_safe_failed", False):
            return None
        _lk = getattr(self, "_lama_cpu_safe_lock", None)
        if _lk is None:
            import threading as _th
            _lk = _th.Lock()
            self._lama_cpu_safe_lock = _lk
        with _lk:
            _s = getattr(self, "_lama_cpu_safe", None)
            if _s is not None:
                return _s
            if getattr(self, "_lama_cpu_safe_failed", False):
                return None
            try:
                _cores = int(self._cpu_core_count() or 4)
                _t = max(1, min(4, _cores))
                try:
                    _av = self._available_ram_gb()
                except Exception:
                    _av = None
                if _av and _av < 0.30:
                    self._lama_cpu_safe_failed = True
                    try:
                        print(f"    [~] سشنِ CPUِ امنِ LaMa ساخته نشد "
                              f"(رمِ آزاد: {_av:.2f}GB)", flush=True)
                    except Exception:
                        pass
                    return None
                try:
                    print(f"    [*] ساختِ سشنِ CPUِ امنِ LaMa (نجاتِ پچ)…",
                          flush=True)
                except Exception:
                    pass
                _mp = getattr(self, "_lama_model_path", None)
                _s = LamaMangaONNX(prefer_gpu=False, threads=_t,
                                   model_path=_mp) if _mp else \
                    LamaMangaONNX(prefer_gpu=False, threads=_t)
                self._lama_cpu_safe = _s
            except Exception:
                self._lama_cpu_safe_failed = True
                _s = None
            return _s

    def _force_box_gradient_fill(self, image: np.ndarray,
                                 cx0: int, cy0: int, cx1: int, cy1: int):
        try:
            _fbs = getattr(self, "_lama_force_rect_boxes", None) or []
            if not _fbs:
                return None
            for _fb in _fbs:
                _bx0, _by0 = int(_fb[0]), int(_fb[1])
                _bx1, _by1 = int(_fb[2]), int(_fb[3])
                _ix0, _iy0 = max(cx0, _bx0), max(cy0, _by0)
                _ix1, _iy1 = min(cx1, _bx1), min(cy1, _by1)
                if _ix1 - _ix0 < 24 or _iy1 - _iy0 < 24:
                    continue
                _ex0 = max(_ix0, _bx0 + 8)
                _ey0 = max(_iy0, _by0 + 8)
                _ex1 = min(_ix1, _bx1 - 7)
                _ey1 = min(_iy1, _by1 - 7)
                if _ex1 - _ex0 < 12 or _ey1 - _ey0 < 12:
                    continue
                _sub = image[_ey0:_ey1, _ex0:_ex1]
                _g = cv2.cvtColor(_sub, cv2.COLOR_BGR2GRAY)
                _blk_med = float(np.median(_g))
                _thr = min(130.0, max(60.0, _blk_med + 25.0))
                _dark = (_g < _thr).astype(np.uint8)
                _src_f = _sub.astype(np.float32)
                _k = 31
                _num = cv2.blur(_src_f * _dark[..., None], (_k, _k))
                _den = cv2.blur(_dark.astype(np.float32), (_k, _k))
                _dk_px = _src_f[_dark > 0]
                _fb_col = (np.median(_dk_px, axis=0)
                           if _dk_px.size >= 30
                           else np.array([0.0, 0.0, 0.0]))
                _fill = np.where(
                    _den[..., None] > 0.02,
                    _num / np.maximum(_den, 1e-6)[..., None],
                    _fb_col[None, None, :]).astype(np.float32)
                _out = image[cy0:cy1, cx0:cx1].copy()
                _out[_ey0 - cy0:_ey1 - cy0,
                     _ex0 - cx0:_ex1 - cx0] = np.clip(
                    np.rint(_fill), 0, 255).astype(np.uint8)
                return _out
        except Exception:
            return None
        return None

    def _get_lama_locked(self):

        if self._lama is None and self.use_lama:
            _av = self._available_ram_gb()
            _gate_gb = 0.32 if _on_android() else 1.0
            if _av and _av < _gate_gb:
                print(f"[!] رم آزاد خیلی کم است ({_av:.1f}GB < "
                      f"{_gate_gb}GB) → پاک‌سازی "
                      "OpenCV (بارگذاری LaMa حذف شد تا کرش نکند).")
                self.use_lama = False
                self._inpainter_name = "OpenCV"
                return None
            _backend = (os.environ.get("MANGA_LAMA_BACKEND", "auto")
                        or "auto").strip().lower()
            if _backend == "auto":
                _backend = {"lama-manga": "onnx", "lama-big": "torch"}.get(
                    getattr(self, "clean_method", "") or "",
                    "onnx" if ort is not None else "auto")
            if _backend == "onnx":
                _want_torch = False
            elif _backend == "torch":
                if not _torch_available():
                    _ensure_torch_cpu()
                _want_torch = _torch_available()
                if not _want_torch:
                    print("    [!] torch نصب نشد → lama.onnx")
            else:
                _want_torch = _torch_available()
            if _want_torch:
                try:
                    print("    [*] بارگذاری big-lama.pt (TorchScript) ...")
                    self._lama = LamaTorch(prefer_gpu=self.use_gpu)
                    self._inpainter_name = "big-LaMa"
                except Exception as e:
                    print(f"    [!] big-LaMa ناموفق ({e}) → LaMa-Manga ONNX")
            elif self._lama is None:
                print("    [*] بارگذاری lama.onnx ...")
            if self._lama is None and self.use_lama:
                try:
                    _thr = min(8, _available_cpu_cores())
                    _lama_gpu = bool(self.use_gpu)
                    if (_lama_gpu and not _on_android()
                            and not _cuda_ep_ready()
                            and str(os.environ.get("MANGA_LAMA_DML", "") or "").strip() != "1"
                            and getattr(self, "device_pref", "auto") == "auto"
                            and getattr(self, "clean_only", False)):
                        _lama_gpu = False
                    self._lama = LamaMangaONNX(
                        prefer_gpu=_lama_gpu,
                        threads=_thr,
                    )
                    try:
                        self._lama_model_path = getattr(
                            self._lama, "model_path", None)
                    except Exception:
                        pass
                    self._inpainter_name = "LaMa-Manga"
                except Exception as e2:
                    print(f"    [!] LaMa-Manga ناموفق ({e2}) → LaMa ONNX")
                    try:
                        self._lama = LamaONNX(
                            prefer_gpu=self.use_gpu,
                            threads=max(1, int(getattr(self, "max_workers", 2) or 2)),
                        )
                        self._inpainter_name = "LaMa"
                    except Exception as e3:
                        print(f"    [!] LaMa هم ناموفق ({e3}) → OpenCV")
                        self.use_lama = False
                        self._lama = None
                        self._inpainter_name = "OpenCV"
        if self._lama is not None and not getattr(self, "_lama_threads_seen", False):
            self._lama_threads = int(getattr(self._lama, "thr_used", 0) or 0)
            self._lama_threads_seen = True
        return self._lama

    @staticmethod
    def _cpu_core_count() -> int:
        try:
            n = os.cpu_count()
            if n:
                return int(n)
        except Exception:
            pass
        try:
            with open("/proc/cpuinfo", encoding="ascii") as f:
                return sum(1 for ln in f if ln.startswith("processor"))
        except Exception:
            pass
        return 4

    def _mask_key(self, key: str) -> str:
        if not key:
            return "(خالی)"
        if len(key) <= 10:
            return key[:3] + "..."
        return key[:6] + "..." + key[-4:]

    def _is_banned_or_invalid_key_error(self, err: Exception) -> bool:
        msg = str(err).lower()

        indicators = (
            "api key not valid",
            "api_key_invalid",
            "invalid api key",
            "api key expired",
            "api_key_service_blocked",
            "consumer_suspended",
            "has been blocked",
            "key is invalid",
            "incorrect api key",
            "authentication failed",
            "unauthenticated",
            "permission_denied",
        )

        if "401" in msg and any(x in msg for x in ("key", "auth", "credential", "token")):
            return True
        return any(ind in msg for ind in indicators)

    def _is_model_unavailable_error(self, err: Exception) -> bool:
        msg = str(err)
        low = msg.lower()
        return (
            "503" in msg
            or "UNAVAILABLE" in msg
            or "404" in msg
            or "NOT_FOUND" in msg
            or "high demand" in low
            or "try again later" in low
            or "currently experiencing" in low
            or "model not found" in low
            or "not found for api version" in low
            or "is not supported" in low
            or "no longer available" in low
            or "please update your code to use a newer model" in low
            or "developer instruction is not enabled" in low
            or "invalid_argument" in low
        )

    def _is_model_permanently_gone(self, err: Exception) -> bool:
        msg = str(err).lower()
        return (
            "404" in str(err)
            or "not_found" in msg
            or "no longer available" in msg
            or "please update your code to use a newer model" in msg
            or "model not found" in msg
            or "developer instruction is not enabled" in msg
            or "system instruction is not enabled" in msg
            or "is not supported for" in msg
            or "not enabled for models/" in msg
            or ("invalid_argument" in msg and "instruction" in msg)
            or ("invalid_argument" in msg and "not enabled" in msg)
        )

    @staticmethod
    def _static_fallback_models(primary: str) -> List[str]:
        preferred = list(GEMINI_FLASH_MODELS_OFFLINE)
        cascade = [primary] if primary else []
        for m in preferred:
            if m and m not in cascade:
                cascade.append(m)
        return cascade or preferred

    @staticmethod
    def _model_sort_key(name: str) -> tuple:
        n = name.lower().replace("models/", "")
        ver_m = re.search(r"gemini-(\d+(?:\.\d+)?)", n)
        major_minor = 0.0
        if ver_m:
            try:
                major_minor = float(ver_m.group(1))
            except ValueError:
                major_minor = 0.0

        is_lite = "lite" in n
        is_flash = "flash" in n
        is_pro = "pro" in n and "flash" not in n
        is_preview = "preview" in n
        is_latest = n.endswith("-latest") or n in (
            "gemini-flash-latest", "gemini-flash-lite-latest", "gemini-pro-latest"
        )

        if is_lite:
            type_rank = 0
        elif is_flash:
            type_rank = 1
        elif is_preview:
            type_rank = 2
        elif is_pro:
            type_rank = 3
        else:
            type_rank = 4

        if is_latest and major_minor <= 0:
            version_rank = 50.0
        else:
            version_rank = -major_minor

        age_penalty = 0 if major_minor >= 2.0 or is_latest else 10
        return (age_penalty, type_rank, version_rank, n)

    def _discover_models_from_api(self, client) -> List[str]:
        names: List[str] = []
        ban_substrings = (
            "image", "tts", "live", "audio", "embedding", "gemma",
            "robotics", "omni", "nano-banana", "imagen", "computer-use",
            "computer_use", "antigravity", "veo", "lyria", "chirp",
            "dialog", "code-execution", "aqa", "text-embedding",
            "gecko", "vision", "dream", "bard",
        )
        try:
            for m in client.models.list():
                raw = getattr(m, "name", None) or ""
                short = raw.replace("models/", "").strip()
                if not short:
                    continue
                low = short.lower()
                if any(b in low for b in ban_substrings):
                    continue
                if not low.startswith("gemini"):
                    continue
                _dg = re.match(r"gemini-(\d+)", low)
                if _dg:
                    try:
                        if int(_dg.group(1)) <= 2:
                            continue
                    except ValueError:
                        pass

                actions = getattr(m, "supported_actions", None) or []
                methods = getattr(m, "supported_generation_methods", None) or []
                ok = False
                if actions:
                    ok = "generateContent" in actions
                elif methods:
                    ok = "generateContent" in methods
                else:
                    ok = True
                if not ok:
                    continue
                names.append(short)
        except Exception as e:
            _msg = str(e).split(chr(10))[0][:120]
            print(f"    [!] کشفِ SDK مدل ناموفق: {_msg} → تلاشِ REST")

        if not names:
            names = self._discover_models_via_rest()
        if not names:
            return []

        uniq = sorted(set(names), key=self._model_sort_key)
        return uniq

    def _discover_models_via_rest(self) -> List[str]:
        key = ""
        try:
            key = (self._current_api_key() or "").strip()
        except Exception:
            key = ""
        if not key:
            return []
        ban_substrings = (
            "image", "tts", "live", "audio", "embedding", "gemma",
            "robotics", "omni", "nano-banana", "imagen", "computer-use",
            "computer_use", "antigravity", "veo", "lyria", "chirp",
            "dialog", "code-execution", "aqa", "text-embedding",
            "gecko", "vision", "dream", "bard",
        )
        out: List[str] = []
        try:
            r = _HTTP_GET(
                "https://generativelanguage.googleapis.com/v1beta/models",
                params={"pageSize": 1000, "key": key},
                timeout=20,
            )
            r.raise_for_status()
            data = r.json() or {}
            for m in (data.get("models") or []):
                raw = str(m.get("name") or "")
                short = raw.replace("models/", "").strip()
                if not short:
                    continue
                low = short.lower()
                if not low.startswith("gemini"):
                    continue
                if any(b in low for b in ban_substrings):
                    continue
                _dg = re.match(r"gemini-(\d+)", low)
                if _dg:
                    try:
                        if int(_dg.group(1)) <= 2:
                            continue
                    except ValueError:
                        pass
                methods = m.get("supportedGenerationMethods") or []
                if methods and "generateContent" not in methods:
                    continue
                out.append(short)
        except Exception as e:
            _msg = str(e).split(chr(10))[0][:120]
            print(f"    [!] کشفِ REST مدل هم ناموفق: {_msg}")
            return []
        if out:
            print(f"[*] {len(out)} مدل زنده از REST گوگل گرفته شد.")
        return sorted(set(out), key=self._model_sort_key)

    @staticmethod
    def _is_bad_translate_model(name: str) -> bool:
        low = (name or "").lower().replace("models/", "")
        ban = (
            "computer-use", "computer_use", "antigravity", "veo", "lyria",
            "image", "tts", "live", "audio", "embedding", "gemma", "robotics",
            "omni", "imagen", "chirp", "aqa", "dream",
            "gemini-pro-latest", "transcribe", "decision",
        )
        if any(b in low for b in ban):
            return True
        if not low.startswith("gemini"):
            return True
        _m = re.match(r"gemini-(\d+)", low)
        if _m:
            try:
                if int(_m.group(1)) <= 2:
                    return True
            except ValueError:
                return False
        return False

    @staticmethod
    def _is_bad_list_model(name: str) -> bool:
        return MangaTranslator._is_bad_translate_model(name)

    @staticmethod
    def _extract_suggested_model(err: Exception) -> Optional[str]:

        msg = str(err or "")

        m = re.search(r"use models?/([a-zA-Z0-9._\-]+)", msg, flags=re.I)
        if m:
            name = m.group(1).strip().replace("models/", "")
            if name.lower().startswith("gemini"):
                return name
        m = re.search(r"models/([a-zA-Z0-9._\-]+)", msg)
        if m:
            name = m.group(1).strip()
            if name.lower().startswith("gemini") and "no longer available" not in msg.lower():
                return name
        return None

    def _build_model_cascade(self, primary: str, client=None) -> List[str]:
        primary = (primary or "").strip().replace("models/", "")
        if primary and self._is_bad_translate_model(primary):
            primary = ""

        user_list = [m.strip().replace("models/", "") for m in
                     (getattr(self, "model_list", None) or [])
                     if str(m or "").strip()]
        _explicit_single = (len(user_list) == 1
                            and self.provider_type == "aistudio"
                            and user_list[0].lower().startswith(("gemini", "gemma")))
        if not _explicit_single:
            user_list = [m for m in user_list if not self._is_bad_translate_model(m)]
        _banned = getattr(self, "_model_banned", set())
        if _banned and user_list:
            _dropped = [m for m in user_list if m in _banned]
            if _dropped:
                print(f"[*] مدلهایِ بن‌شده از صف حذف شدند: {'، '.join(_dropped)}")
            user_list = [m for m in user_list if m not in _banned]
        if primary and primary not in user_list and primary not in _banned:
            user_list.insert(0, primary)

        if user_list:
            if (self.provider_type == "aistudio" and len(user_list) > 1
                    and not getattr(self, "retouch_mode", False)):
                try:
                    from manga import aistudio_list_models
                    _ck0 = str(self._current_api_key() or "")
                    if _ck0:
                        _disc0 = [m for m in (aistudio_list_models(_ck0) or [])
                                  if m not in _banned]
                        if _disc0:
                            _dset = set(_disc0)
                            _kept = [m for m in user_list if m in _dset]
                            _drop_p = [m for m in user_list if m not in _dset]
                            if _drop_p:
                                print(f"[*] مدلهای پولی/حذف‌شده در AI Studio کنار گذاشته شدند: {'، '.join(_drop_p)}")
                            for _dm in _disc0:
                                if (not self._is_bad_translate_model(_dm)
                                        and _dm not in _kept):
                                    _kept.append(_dm)
                            if _kept:
                                user_list = _kept
                except Exception:
                    pass
            print(f"[*] مدل‌هایِ انتخابیِ شما: {' → '.join(user_list)}"
                  " — فقط همین‌ها استفاده می‌شوند.")
            return user_list

        if self._single_chapter_stream() or getattr(self, "retouch_mode", False):
            static = self._static_fallback_models(primary or "gemini-3.5-flash-lite")
            kept = [m for m in static if m not in getattr(self, "_model_banned", set())]
            return kept or static

        discovered: List[str] = []
        if self.provider_type == "aistudio" and not user_list:
            try:
                from manga import aistudio_list_models
                _ck = ""
                try:
                    _ck = str(self._current_api_key() or "")
                except Exception:
                    _ck = ""
                if _ck:
                    discovered = [m for m in (aistudio_list_models(_ck) or [])
                                  if m not in getattr(self, "_model_banned", set())]
                    if discovered:
                        print(f"[*] {len(discovered)} مدلِ معتبر از AI Studio کشف شد"
                              f" — {' → '.join(discovered[:8])}"
                              f"{'…' if len(discovered) > 8 else ''}")
            except Exception as _ae:
                print(f"[!] کشفِ مدلهایِ AI Studio ممکن نشد ({str(_ae)[:100]})")
        elif client is not None:
            discovered = self._discover_models_from_api(client)

        discovered = [m for m in discovered
                      if m not in getattr(self, "_model_banned", set())]

        if discovered:
            discovered = [m for m in discovered if not self._is_bad_translate_model(m)]
            discovered = sorted(set(discovered), key=self._model_sort_key)

            try:
                _keys_txt = ""
                try:
                    _keys_txt = str(self._current_api_key() or "")
                except Exception:
                    _keys_txt = ""
                if (self.provider_type != "aistudio"
                        and _keys_txt and len(discovered) > 1):
                    _good, _res = gemini_style_probe_many(discovered, _keys_txt)
                    if _good:
                        _drop = [m for m in discovered if m not in _good]
                        if _drop:
                            print(
                                f"[*] سنجشِ زندهٔ سبک: {len(_good)} مدلِ سالم "
                                f"ماند؛ حذف شد: {'، '.join(_drop[:6])}"
                                + ("…" if len(_drop) > 6 else ""))
                        discovered = _good
                    elif _res:
                        print("[!] سنجشِ زنده: هیچ مدلی جوابِ سالم نداد — "
                              "چرخِ خام همان رفتارِ «خطا → مدلِ بعدی» را دارد.")
            except Exception as _pe:
                print(f"[!] سنجشِ زندهٔ سبک انجام نشد ({str(_pe)[:80]}) — "
                      "ادامه با فهرستِ خام.")

            print(
                f"[*] {len(discovered)} مدل فعال از API | "
                f"{' → '.join(discovered[:10])}{'…' if len(discovered) > 10 else ''}"
            )

            cascade: List[str] = []
            for m in user_list:
                if m in discovered and m not in cascade:
                    cascade.append(m)
                elif m not in cascade:
                    cascade.append(m)
            for m in discovered:
                if m not in cascade:
                    cascade.append(m)

            def _costly(n: str) -> bool:
                low = n.lower()
                return ("pro" in low and "flash" not in low)

            if cascade:
                head = [m for m in user_list if m in cascade]
                rest = [m for m in cascade if m not in head]
                cheap = [m for m in rest if not _costly(m)]
                costly = [m for m in rest if _costly(m)]
                cascade = head + cheap + costly
                return cascade

        print("[*] کشف API ممکن نشد / خالی → fallback محافظه‌کارانه")
        static = self._static_fallback_models(primary or "gemini-3.5-flash-lite")
        kept = [m for m in static if m not in getattr(self, "_model_banned", set())]
        out = user_list + [m for m in (kept or static) if m not in user_list]
        return out or static

    def _note_model_ok(self, name: str = "") -> None:
        try:
            name = (name or self._thread_model() or "").replace("models/", "").strip()
        except Exception:
            name = (name or "").replace("models/", "").strip()
        if not name:
            return
        self._model_ok_counts[name] = self._model_ok_counts.get(name, 0) + 1
        self._model_fail_counts.pop(name, None)

    def _note_model_fail(self, name: str = "", ban_after: int = 3) -> bool:
        try:
            name = (name or self._thread_model() or "").replace("models/", "").strip()
        except Exception:
            name = (name or "").replace("models/", "").strip()
        if not name:
            return False
        if self._model_ok_counts.get(name, 0) > 0:
            return False
        n = self._model_fail_counts.get(name, 0) + 1
        self._model_fail_counts[name] = n
        if n < ban_after:
            return False
        self._model_fail_counts.pop(name, None)
        self._model_banned.add(name)
        print(f"    [!] مدل «{name}» {ban_after} بار در دسترس نبود → بن شد؛ "
              f"دیگر امتحان نمیشود.")
        return True

    def _drop_current_model_and_switch(self, reason: str = "") -> bool:

        if not self._model_cascade:
            return False
        dead = self.model_name
        if dead in self._model_cascade:
            self._model_cascade = [m for m in self._model_cascade
                                   if m != dead]
        if not self._model_cascade:
            print(f"    [!] مدل «{dead}» حذف شد ولی مدل دیگری در cascade نیست.")
            return False

        if self._model_index >= len(self._model_cascade):
            self._model_index = len(self._model_cascade) - 1
        self.model_name = self._model_cascade[self._model_index]
        self._set_thread_model(self.model_name, self._model_index)
        extra = f" ({reason})" if reason else ""
        print(f"    [!] مدل «{dead}» حذف شد → ادامه از: {self.model_name} "
              f"[{self._model_index + 1}/{len(self._model_cascade)}]{extra}")
        return True

    def _switch_to_next_model(self, reason: str = "") -> bool:

        banned = getattr(self, "_model_banned", set())
        tls = getattr(self, "_tls", None)
        local = getattr(tls, "local_cascade", None) if tls is not None else None
        if local:
            li = int(getattr(tls, "local_index", 0) or 0)
            while li + 1 < len(local) and local[li + 1] in banned:
                li += 1
            li += 1
            if li >= len(local):
                return False
            tls.local_index = li
            name = local[li]
            self._set_thread_model(name, li)
            extra = f" ({reason})" if reason else ""
            print(f"    [*] مدل بعدی: {name} [{li + 1}/{len(local)}]{extra}")
            return True
        if not self._model_cascade:
            return False
        next_idx = self._model_index
        while (next_idx + 1 < len(self._model_cascade)
               and self._model_cascade[next_idx + 1] in banned):
            next_idx += 1
        next_idx += 1
        if next_idx >= len(self._model_cascade):
            return False
        self._model_index = next_idx
        self.model_name = self._model_cascade[self._model_index]
        self._set_thread_model(self.model_name, self._model_index)
        extra = f" ({reason})" if reason else ""
        print(f"    [*] مدل بعدی: {self.model_name} "
              f"[{self._model_index + 1}/{len(self._model_cascade)}]{extra}")
        return True

    def _reset_model_cascade(self, reason: str = "") -> None:
        banned = getattr(self, "_model_banned", set())
        _head_dead = bool(self._model_cascade) \
            and self._model_cascade[0] in banned
        if not self._model_cascade or _head_dead:
            client = getattr(self, "client", None)
            try:
                client = self._thread_client()
            except Exception:
                pass
            rebuilt = self._build_model_cascade(
                getattr(self, "_last_good_model", "") or "",
                client=client,
            )
            _banned = getattr(self, "_model_banned", set())
            _static = [m for m in self._static_fallback_models("gemini-3.5-flash-lite")
                       if m not in _banned] or self._static_fallback_models("gemini-3.5-flash-lite")
            self._model_cascade = rebuilt or _static
        self._model_index = 0
        self.model_name = self._model_cascade[0]
        try:
            self._set_thread_model(self.model_name, 0)
        except Exception:
            pass
        extra = f" ({reason})" if reason else ""
        print(
            f"    [*] ریست cascade مدل → {self.model_name} "
            f"[1/{len(self._model_cascade)}]{extra}"
        )

    def _switch_to_next_key(self, reason: str = "", cycle: bool = False) -> bool:

        if not self._api_keys:
            return False
        _n = len(self._api_keys)
        _now = time.monotonic()
        _cand = -1
        for _i in range(1, _n + 1):
            _idx = self._key_index + _i
            if _idx >= _n:
                if not cycle:
                    break
                _idx %= _n
            if _now >= self._key_cooldown_until.get(
                    self._api_keys[_idx], 0.0):
                _cand = _idx
                break
        if _cand < 0:
            if not cycle:
                return False
            _cand = min(range(_n), key=lambda i: self._key_cooldown_until.get(
                self._api_keys[i], 0.0))
        self._key_index = _cand
        key = self._api_keys[self._key_index]
        self._apply_api_key(key)

        extra = f" ({reason})" if reason else ""
        print(f"    [*] کلید API شماره {self._key_index + 1}/{len(self._api_keys)} فعال شد"
              f" | مدل فعلی: {self.model_name}{extra}.")
        return True

    def _remove_current_key_and_switch(self, reason: str = "") -> bool:
        if not self._api_keys:
            return False
        bad_key = self._api_keys[self._key_index]
        masked = self._mask_key(bad_key)
        print(f"    [!] کلید فعلی ({masked}) حذف شد. دلیل: {reason or 'نامعتبر/بن'}")
        del self._api_keys[self._key_index]
        if not self._api_keys:
            return False
        if self._key_index >= len(self._api_keys):
            self._key_index = 0
        key = self._api_keys[self._key_index]
        self._apply_api_key(key)
        print(f"    [*] کلید API شماره {self._key_index + 1}/{len(self._api_keys)} فعال شد.")
        return True

    def _apply_api_key(self, key: str, timeout_s: float = None) -> None:
        if self.provider_type in ("aistudio", "gemini-free"):
            tls = getattr(self, "_tls", None)
            if tls is not None:
                tls.api_key = key
            self.client = None
            self.openai_client = None
            return
        if timeout_s:
            timeout_s = float(timeout_s)
        else:
            timeout_s = float(getattr(self, "api_timeout", 30.0) or 30.0)
        if not hasattr(self, "_client_cache"):
            self._client_cache = {}
        once = self._single_chapter_stream()
        cache_key = (self.provider_type, key, int(timeout_s), once)
        if self.provider_type == "gemini":
            client = self._client_cache.get(cache_key)
            if client is None:
                try:
                    http_opts = None
                    if genai_types is not None and hasattr(genai_types, "HttpOptions"):
                        http_opts = genai_types.HttpOptions(timeout=int(timeout_s * 1000))
                        if once and hasattr(genai_types, "HttpRetryOptions"):
                            http_opts.retry_options = genai_types.HttpRetryOptions(attempts=1)
                    if http_opts is not None:
                        client = genai.Client(api_key=key, http_options=http_opts)
                    else:
                        client = genai.Client(
                            api_key=key,
                            http_options={"timeout": int(timeout_s * 1000)},
                        )
                except Exception:
                    if once:
                        raise
                    client = genai.Client(api_key=key)
                self._client_cache[cache_key] = client
            self.client = client
            tls = getattr(self, "_tls", None)
            if tls is not None:
                tls.client = client
                tls.api_key = key
        else:
            if not _HAS_OPENAI:
                self.openai_client = None
                tls = getattr(self, "_tls", None)
                if tls is not None:
                    tls.openai_client = None
                    tls.api_key = key
                return
            oc = self._client_cache.get(cache_key)
            if oc is None:
                oc = OpenAI(
                    api_key=key,
                    base_url=self.api_base,
                    max_retries=0 if once else 2,
                    timeout=timeout_s,
                )
                self._client_cache[cache_key] = oc
            self.openai_client = oc
            tls = getattr(self, "_tls", None)
            if tls is not None:
                tls.openai_client = oc
                tls.api_key = key

    def _thread_client(self):

        tls = getattr(self, "_tls", None)
        if tls is not None and getattr(tls, "client", None) is not None:
            return tls.client
        return self.client

    def _thread_openai(self):
        tls = getattr(self, "_tls", None)
        if tls is not None and getattr(tls, "openai_client", None) is not None:
            return tls.openai_client
        return self.openai_client

    def _thread_model(self) -> str:
        tls = getattr(self, "_tls", None)
        if tls is not None and getattr(tls, "model_name", None):
            return tls.model_name
        return self.model_name

    @property
    def translation_temperature(self) -> float:
        m = ""
        try:
            m = (self._thread_model() or "").strip()
        except Exception:
            m = ""
        if not m:
            m = str(getattr(self, "model_name", "") or "").strip()
        ov = getattr(self, "_temp_by_model", {}).get(m)
        if ov is not None:
            return ov
        u = getattr(self, "_temp_uniform", None)
        if u is not None:
            return u
        return default_temperature_for(m)

    @translation_temperature.setter
    def translation_temperature(self, v) -> None:
        u, _ = _parse_sampling_spec(v)
        self._temp_uniform = u

    @property
    def translation_top_p(self) -> float:
        m = ""
        try:
            m = (self._thread_model() or "").strip()
        except Exception:
            m = ""
        if not m:
            m = str(getattr(self, "model_name", "") or "").strip()
        ov = getattr(self, "_topp_by_model", {}).get(m)
        if ov is not None:
            return ov
        u = getattr(self, "_topp_uniform", None)
        if u is not None:
            return u
        return 0.9

    @translation_top_p.setter
    def translation_top_p(self, v) -> None:
        u, _ = _parse_sampling_spec(v)
        self._topp_uniform = u

    def _bind_sampling_specs(self) -> None:
        ms = list(self.model_list or []) or [self.model_name]
        for attr, store, hi in (("_temp_spec_list", "_temp_by_model", 2.0),
                                ("_topp_spec_list", "_topp_by_model", 1.0)):
            spec = getattr(self, attr, None)
            if not spec:
                continue
            d = getattr(self, store)
            for i, m in enumerate(ms):
                if i >= len(spec):
                    break
                v = str(spec[i] or "").strip()
                if not v or v.lower() in ("auto", "none", "null", "-"):
                    continue
                try:
                    d[m] = min(hi, max(0.0, float(v)))
                except Exception:
                    pass

    def _set_thread_model(self, name: str, index: int | None = None) -> None:
        tls = getattr(self, "_tls", None)
        if tls is not None:
            tls.model_name = name
            if index is not None:
                tls.model_index = index
        self.model_name = name
        if index is not None:
            self._model_index = index

    def _pace_before_gemini_call(self) -> None:
        try:
            now = time.monotonic()
            wait = 0.0
            with self._pace_lock:
                hist = [t for t in self._fire_times if now - t < 60.0]
                self._fire_times = hist
                budget = self._global_min_interval()
                max_burst = max(1, int(round(60.0 / budget)))
                if len(hist) >= max_burst:
                    wait = max(0.0, budget - (now - hist[0]))
                self._fire_times.append(now + wait)
            if wait > 0:
                time.sleep(min(wait + 0.05, 30.0))
        except Exception:
            pass

    def _global_min_interval(self) -> float:
        n_keys = max(1, len(getattr(self, "_api_keys", []) or [1]))
        per_key = float(getattr(self, "gemini_rpm_budget", 8) or 8)
        return 60.0 / max(1.0, per_key * n_keys)

    @staticmethod
    def _quota_retry_delay(err: Exception) -> float:
        try:
            s = str(err)
            m = re.search(r"retryDelay['\"]?\s*[:=]\s*['\"]?(\d+(?:\.\d+)?)\s*s", s)
            if m:
                return float(m.group(1))
            m = re.search(r"[Rr]etry-[Aa]fter['\"]?\s*[:=]\s*['\"]?(\d+)", s)
            if m:
                return float(m.group(1))
            m = re.search(r"(\d+(?:\.\d+)?)\s*s(?:econds?)?\s+(?:until|before)", s)
            if m:
                return float(m.group(1))
        except Exception:
            pass
        return 0.0

    @staticmethod
    def _is_daily_quota_error(err: Exception) -> bool:
        s = str(err or "")
        return ("PerDay" in s
                or "GenerateRequestsPerDay" in s
                or "GenerateContentDaily" in s
                or "requests per day" in s.lower()
                or "daily" in s.lower() and "quota" in s.lower())

    def _current_api_key(self) -> str:
        key = getattr(self, "_tls", None) and getattr(self._tls, "api_key", None)
        if key:
            return key
        if 0 <= self._key_index < len(self._api_keys):
            return self._api_keys[self._key_index]
        return ""

    def _mark_key_cooldown(self, err: Exception) -> float:
        try:
            d = self._quota_retry_delay(err)
            d = max(15.0, min(float(d or 0.0), 300.0))
            key = getattr(self, "_tls", None) and getattr(self._tls, "api_key", None)
            if key:
                with self._pace_lock:
                    self._key_cooldown_until[key] = time.monotonic() + d + 2.0
                print(f"    [*] کلید فعلی تا {d:.0f}s استراحت می‌کند "
                      f"(سهمیه/نرخ).")
            return d
        except Exception:
            return 15.0

    def _pick_random_api_key(self, *, reason: str = "صفحه جدید") -> None:

        if not self._api_keys:
            return
        if len(self._api_keys) == 1:
            self._apply_api_key(self._api_keys[0])
            return

        now = time.monotonic()
        ok_idx = [i for i, k in enumerate(self._api_keys)
                  if now >= self._key_cooldown_until.get(k, 0.0)]
        pool = ok_idx or list(range(len(self._api_keys)))
        idx = random.choice(pool)
        key = self._api_keys[idx]
        self._key_index = idx
        self._apply_api_key(key)
        cd = "" if ok_idx else " (همه در استراحت)"
        print(f"    [*] کلید تصادفی {idx + 1}/{len(self._api_keys)} "
              f"({reason}) | {self._mask_key(key)}{cd}")

    def _ocr_lang_flags(self):

        langs = [str(x).lower().strip() for x in (getattr(self, "ocr_langs", None) or ["en"])]
        if "multi" in langs:
            return True, True, True, True
        allow_en = any(
            l == "en" or l.startswith("en") or l in (
                "latin", "fr", "french", "de", "german", "es", "spanish",
                "it", "italian", "pt", "portuguese", "nl", "dutch")
            for l in langs)
        allow_ko = any(l == "ko" or l.startswith("ko") or l in ("korean", "hangul") for l in langs)
        allow_ja = any(l == "ja" or l.startswith("ja") or l in ("jp", "japanese") for l in langs)
        allow_zh = any(l in ("zh", "ch", "cn", "chinese") or l.startswith("zh") for l in langs)

        if langs == ["en"] or (len(langs) == 1 and langs[0].startswith("en")):
            allow_ko = allow_ja = allow_zh = False
            allow_en = True
        return allow_en, allow_ko, allow_ja, allow_zh
