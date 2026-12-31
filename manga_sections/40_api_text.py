# BUILD-STRIP-START
# BUILD-STRIP-END
PROVIDER_PRESETS = {
    "gemini": {
        "type": "gemini",
        "default_model": "gemini-3.5-flash-lite",
        "env_key": "GEMINI_API_KEY",
    },
    "gemini-free": {
        "type": "gemini-free",
        "default_model": "gemini-3.6-flash",
        "env_key": "",
    },
    "aistudio": {
        "type": "aistudio",
        "default_model": "gemini-3.5-flash-lite",
        "env_key": "AISTUDIO_COOKIE",
    },
    "gemini-openai": {
        "type": "openai",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "default_model": "gemini-3.6-flash",
        "env_key": "GEMINI_API_KEY",
    },
    "openai": {
        "type": "openai",
        "base_url": "https://api.openai.com/v1",
        "default_model": "gpt-4o-mini",
        "env_key": "OPENAI_API_KEY",
    },
    "chatgpt": {
        "type": "openai",
        "base_url": "https://api.openai.com/v1",
        "default_model": "gpt-4o-mini",
        "env_key": "OPENAI_API_KEY",
    },
    "deepseek": {
        "type": "openai",
        "base_url": "https://api.deepseek.com",
        "default_model": "deepseek-chat",
        "env_key": "DEEPSEEK_API_KEY",
    },
    "groq": {
        "type": "openai",
        "base_url": "https://api.groq.com/openai/v1",
        "default_model": "llama-3.3-70b-versatile",
        "env_key": "GROQ_API_KEY",
    },
    "xai": {
        "type": "openai",
        "base_url": "https://api.x.ai/v1",
        "default_model": "grok-2-latest",
        "env_key": "XAI_API_KEY",
    },
    "grok": {
        "type": "openai",
        "base_url": "https://api.x.ai/v1",
        "default_model": "grok-2-latest",
        "env_key": "XAI_API_KEY",
    },
    "together": {
        "type": "openai",
        "base_url": "https://api.together.xyz/v1",
        "default_model": "meta-llama/Llama-3.3-70B-Instruct-Turbo",
        "env_key": "TOGETHER_API_KEY",
    },
    "openrouter": {
        "type": "openai",
        "base_url": "https://openrouter.ai/api/v1",
        "default_model": "google/gemini-3.8-flash",
        "env_key": "OPENROUTER_API_KEY",
    },
    "ollama": {
        "type": "openai",
        "base_url": "http://localhost:11434/v1",
        "default_model": "llama3.2",
        "env_key": "OLLAMA_API_KEY",
    },
    "custom": {
        "type": "openai",
        "base_url": "",
        "default_model": "",
        "env_key": "CUSTOM_API_KEY",
    },
}

def normalize_api_base(url: str) -> str:
    if not url:
        return ""
    u = str(url).strip().strip('"').strip("'").rstrip("/")
    if not u:
        return ""
    if "://" not in u:
        u = "https://" + u
    try:
        from urllib.parse import urlparse
        p = urlparse(u)
        host = (p.hostname or "").lower()
    except Exception:
        return ""
    if not host:
        return ""
    if "." not in host and host != "localhost" and not host.startswith("127."):
        return ""
    return u

CUSTOM_API_FORMAT_HINTS = {
    "openai": "OpenAI Chat Completions (/chat/completions)",
    "openai-responses": "OpenAI Responses API (/responses)",
    "anthropic": "Anthropic Compatible (/messages)",
    "google-endpoint": "Google Generative AI (:generateContent)",
}

def detect_custom_api_format(url: str) -> Tuple[str, str]:
    u = str(url or "").strip().strip('"').strip("'").rstrip("/")
    if not u:
        return "openai", ""
    if ":generateContent" in u or ":streamGenerateContent" in u:
        cut = u.find(":generateContent")
        if cut < 0:
            cut = u.find(":streamGenerateContent")
        u = u[:cut]
        if "/models/" in u:
            u = u[: u.rfind("/models/")]
        elif u.endswith("/models"):
            u = u[: -len("/models")]
        return "google-endpoint", u.rstrip("/")
    low = u.lower()
    for suffix, ftype in (
        ("/chat/completions", "openai"),
        ("/responses", "openai-responses"),
        ("/messages", "anthropic"),
        ("/completions", "openai"),
    ):
        if low.endswith(suffix):
            return ftype, u[: -len(suffix)].rstrip("/")
    return "openai", u

def explain_api_http_error(code: int, body: str) -> Tuple[bool, str]:
    b = str(body or "")
    bl = b.lower()
    if ("freetiererror" in bl or "within opencode" in bl
            or "free tier" in bl and "opencode" in bl):
        return True, ("کلید سالم است ✅ ولی مدل‌های «free» اوپن‌کد فقط داخل "
                      "خود برنامهٔ OpenCode کار می‌کنند و از بیرون رد می‌شوند "
                      "— باید مدل پولی همان سرویس یا کلید/سرویس دیگری بگذاری")
    if ("model is unavailable" in bl or "model_not_found" in bl
            or "does not exist" in bl or "no such model" in bl
            or "model not found" in bl
            or "not allowed to access" in bl
            or "does not have access" in bl
            or "unavailable model" in bl):
        return True, ("کلید پذیرفته شد ✅ ولی این مدل در سرویس فعال نیست "
                      "— نام مدل را عوض کن (مدل باید در پنل سرویس فعال/موجود باشد)")
    if ("quota" in bl and ("exceed" in bl or "exceeded" in bl)) \
            or "insufficient_quota" in bl or "billing" in bl \
            or "insufficient credit" in bl or "credit balance" in bl:
        return True, "کلید سالم است ✅ ولی اعتبار/سهمیهٔ حساب تمام شده"
    if "invalid api key" in bl or ("invalid" in bl and "key" in bl) \
            or "unauthorized" in bl or "authentication" in bl \
            or "invalid_api_key" in bl or "wrong api key" in bl:
        return False, "کلید نامعتبر است — کلید را دوباره چک کن"
    if code in (401, 403):
        return False, f"کلید نامعتبر/رد شد ({code})"
    if code == 429:
        return True, "معتبر ولی Rate-limit (429) — کمی بعد دوباره"
    if code == 402:
        return True, "کلید سالم است ✅ ولی اعتبار حساب تمام شده (402)"
    if code == 404:
        return True, ("کلید پذیرفته شد ✅ ولی این آدرس/مدل روی سرویس نیست "
                      "(404) — لینک و نام مدل را چک کن")
    detail = " ".join(b.split())[:120]
    return False, f"HTTP {code}" + (f" — {detail}" if detail else "")

def test_api_keys(keys_text: str, provider: str = "gemini",
                  api_base: str = "", timeout: float = 15.0,
                  model: str = "") -> list:
    import urllib.request
    import urllib.error
    import urllib.parse
    import time as _time

    prov0 = str(provider or "gemini").strip().lower()
    if prov0 == "gemini-free":
        try:
            from manga import gemini_free_test_connection
        except Exception as e:
            return [{"key": "gemini-free", "ok": False,
                     "error": "موتور gemini-free در دسترس نیست: %s" % str(e)[:80],
                     "ms": 0}]
        r = gemini_free_test_connection(model=model)
        if r.get("ok"):
            return [{"key": "gemini-free (رایگان بدون کلید)", "ok": True,
                     "error": "",
                     "note": ("متصل به Gemini وب — مدل: %s (%d مدل آماده)"
                              % (r.get("model") or "gemini-3.6-flash",
                                 len(r.get("models") or []))),
                     "ms": int(r.get("ms") or 0)}]
        return [{"key": "gemini-free (رایگان بدون کلید)", "ok": False,
                 "error": str(r.get("error") or "ناموفق")[:180],
                 "ms": int(r.get("ms") or 0)}]
    if prov0 == "aistudio":
        import time as _t
        ck = str(keys_text or "").strip()
        if not ck:
            return [{"key": "کوکی", "ok": False,
                     "error": "کوکی AI Studio خالی است", "ms": 0}]
        try:
            from manga import aistudio_test_connection
        except Exception as e:
            return [{"key": "کوکی", "ok": False,
                     "error": "موتور AI Studio در دسترس نیست: %s"
                              % str(e)[:80], "ms": 0}]
        _t0 = _t.time()
        try:
            res = aistudio_test_connection(ck, model=model)
            ms_t = int((_t.time() - _t0) * 1000)
            accs = res.get("accounts") or []
            if accs:
                out_rows = []
                for a in accs:
                    lb = a.get("label") or ("حساب %d" % (int(a.get("authuser") or 0) + 1))
                    if a.get("ok"):
                        out_rows.append({
                            "key": lb, "ok": True, "error": "",
                            "note": ("سالم — %d مدل رایگان (تست: %s)"
                                     % (len(a.get("models") or []),
                                        a.get("model") or "")),
                            "ms": ms_t,
                        })
                    else:
                        out_rows.append({
                            "key": lb, "ok": False,
                            "error": a.get("error") or "ناموفق",
                            "ms": ms_t,
                        })
                return out_rows
            if res.get("ok"):
                return [{"key": "کوکی", "ok": True, "error": "",
                         "note": "%d مدلِ رایگان" % len(res.get("models") or []),
                         "ms": ms_t}]
            return [{"key": "کوکی", "ok": False,
                     "error": str(res.get("error") or "ناموفق")[:180],
                     "ms": ms_t}]
        except Exception as e:
            return [{"key": "کوکی", "ok": False,
                     "error": str(e)[:180],
                     "ms": int((_t.time() - _t0) * 1000)}]

    keys = [k.strip() for k in re.split(r"[\s,;\n]+", str(keys_text or ""))
            if k.strip()]
    if not keys:
        return [{"key": "", "ok": False, "error": "کلیدی وارد نشده", "ms": 0}]

    prov = str(provider or "gemini").strip().lower()
    if prov not in PROVIDER_PRESETS:
        prov = "gemini"
    preset = PROVIDER_PRESETS[prov]
    base = normalize_api_base(api_base) or (preset.get("base_url") or "")
    user_model = str(model or "").strip()

    def _mask(k: str) -> str:
        if len(k) <= 12:
            return "***"
        return k[:7] + "…" + k[-4:]

    results = []
    for k in keys:
        r = {"key": _mask(k), "ok": False, "error": "", "ms": 0}
        t0 = _time.time()
        try:
            if preset["type"] == "gemini" and not api_base:
                url = ("https://generativelanguage.googleapis.com/"
                       "v1beta/models?key=" + urllib.parse.quote(k)
                       + "&pageSize=1")
                req = urllib.request.Request(
                    url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    r["ok"] = (getattr(resp, "status", 200) == 200)
                    r["error"] = "" if r["ok"] else f"HTTP {resp.status}"
            else:
                if not base:
                    raise ValueError("لینک (Base URL) وارد نشده")
                ftype, fbase = detect_custom_api_format(base)
                fbase = fbase.rstrip("/")
                if ftype == "anthropic":
                    post_url = fbase if fbase.endswith("/v1") else fbase + "/v1"
                    post_url += "/messages"
                    body = json.dumps({
                        "model": user_model or "claude-3-5-haiku-20241022",
                        "max_tokens": 1,
                        "messages": [{"role": "user", "content": "hi"}],
                    }).encode("utf-8")
                    req = urllib.request.Request(
                        post_url, data=body, method="POST",
                        headers={
                            "User-Agent": "Mozilla/5.0",
                            "Content-Type": "application/json",
                            "x-api-key": k,
                            "anthropic-version": "2023-06-01",
                            "Authorization": "Bearer " + k,
                        })
                    with urllib.request.urlopen(req, timeout=timeout) as resp:
                        r["ok"] = (getattr(resp, "status", 200) == 200)
                        r["error"] = "" if r["ok"] else f"HTTP {resp.status}"
                elif ftype == "google-endpoint":
                    gmodel = user_model or "gemini-3.5-flash-lite"
                    post_url = fbase + "/models/" \
                        + urllib.parse.quote(gmodel) + ":generateContent"
                    body = json.dumps({
                        "contents": [{"parts": [{"text": "hi"}]}],
                        "generationConfig": {"maxOutputTokens": 1},
                    }).encode("utf-8")
                    req = urllib.request.Request(
                        post_url, data=body, method="POST",
                        headers={
                            "User-Agent": "Mozilla/5.0",
                            "Content-Type": "application/json",
                            "x-goog-api-key": k,
                            "Authorization": "Bearer " + k,
                        })
                    with urllib.request.urlopen(req, timeout=timeout) as resp:
                        r["ok"] = (getattr(resp, "status", 200) == 200)
                        r["error"] = "" if r["ok"] else f"HTTP {resp.status}"
                else:
                    url = fbase.rstrip("/")
                    if not url.endswith("/v1"):
                        url += "/v1"
                    url += "/models"
                    req = urllib.request.Request(
                        url, headers={
                            "User-Agent": "Mozilla/5.0",
                            "Authorization": "Bearer " + k,
                        })
                    try:
                        with urllib.request.urlopen(
                                req, timeout=timeout) as resp:
                            r["ok"] = (getattr(resp, "status", 200) == 200)
                            r["error"] = ("" if r["ok"]
                                          else f"HTTP {resp.status}")
                    except urllib.error.HTTPError as e2:
                        if e2.code in (404, 405):
                            m = user_model or "gpt-4o-mini"
                            if ftype == "openai-responses":
                                post_url = fbase.rstrip("/") + "/responses"
                                body = json.dumps({
                                    "model": m,
                                    "input": "hi",
                                    "max_output_tokens": 16,
                                }).encode("utf-8")
                            else:
                                post_url = (fbase.rstrip("/")
                                            + "/chat/completions")
                                body = json.dumps({
                                    "model": m,
                                    "messages": [{"role": "user",
                                                  "content": "hi"}],
                                    "max_tokens": 1,
                                }).encode("utf-8")
                            req2 = urllib.request.Request(
                                post_url, data=body, method="POST",
                                headers={
                                    "User-Agent": "Mozilla/5.0",
                                    "Content-Type": "application/json",
                                    "Authorization": "Bearer " + k,
                                })
                            with urllib.request.urlopen(
                                    req2, timeout=timeout) as resp:
                                r["ok"] = (getattr(resp, "status", 200) == 200)
                                r["error"] = ("" if r["ok"]
                                              else f"HTTP {resp.status}")
                        else:
                            raise
        except urllib.error.HTTPError as e:
            body = ""
            try:
                body = (e.read() or b"")[:600].decode("utf-8", "ignore")
            except Exception:
                pass
            ok, msg = explain_api_http_error(e.code, body)
            r["ok"] = ok
            r["error"] = msg
        except urllib.error.URLError as e:
            r["error"] = f"اتصال برقرار نشد: {getattr(e, 'reason', e)}"
        except Exception as e:
            r["error"] = str(e)[:160]
        r["ms"] = int((_time.time() - t0) * 1000)
        results.append(r)
    return results

def format_key_test_text(res: list) -> str:
    if not res:
        return "کلیدی وارد نشده"
    lines = []
    for i, r in enumerate(res, 1):
        key = str(r.get("key", "") or "***")
        ms = int(r.get("ms") or 0)
        err = str(r.get("error") or "")
        if r.get("ok") and err:
            lines.append(f"⚠️ کلید {i} ({key}): سالم ولی هشدار — {err}  [{ms}ms]")
        elif r.get("ok"):
            note = str(r.get("note") or "")
            lines.append(f"✔ کلید {i} ({key}): سالم است"
                         + (f" — {note}" if note else "") + f"  [{ms}ms]")
        else:
            lines.append(f"✘ کلید {i} ({key}): خراب" + (f" — {err}" if err else "") + f"  [{ms}ms]")
    return "\n".join(lines)

def source_has_letters(text: str) -> bool:
    _t = str(text or "")
    _letters = [_ch for _ch in _t if _ch.isalpha()]
    if not _letters:
        return False
    if len(_letters) == 1 and _letters[0].isascii() \
            and any(_c.isdigit() for _c in _t):
        return False
    return True

GEMINI_FLASH_MODELS_OFFLINE = [
    "gemini-helium",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-4-hydrogen",
    "gemini-3.8-flash",
    "gemini-flash-lite-latest",
    "gemini-flash-latest",
]

def gemini_offline_models() -> List[str]:
    return list(GEMINI_FLASH_MODELS_OFFLINE)

_GEMINI_PROBE_PROMPT = (
    "این دیالوگ‌های مانگا را به فارسیِ محاوره‌ایِ طبیعیِ گفتاری "
    "ترجمه کن — دقیقاً ۴ خطِ شماره‌دار. لحن: صمیمی و کوچه‌بازاری؛ "
    "هرگز کتابی/رسمی/نوشتاری ننویس.\n"
    "1. Hey, watch this!\n"
    "2. No way! You're kidding me, right?\n"
    "3. Ugh... I'm beat. Let's head home.\n"
    "4. Come on, don't be like that!"
)

_GEMINI_BOOKISH_MARKERS = (
    "می‌باشد", "می‌باشند", "می‌باشیم", "می‌باشید",
    "آیا", "بنابراین", "می‌گردد", "گردید", "می‌بایست",
    "خواهد بود", "خواهد شد", "خواهد رفت", "خواهد کرد",
    "می‌خواهم", "می‌خواهی", "می‌خواهیم", "می‌توانم",
    "می‌توانی", "می‌رویم", "نمی‌دانم", "منزل",
)

_GEMINI_CASUAL_MARKERS = (
    "می‌خوام", "می‌خوای", "می‌تونم", "می‌تونی", "می‌ریم",
    "بریم", "بذار", "بزار", "ببین", "نمی‌دونم", "نمی‌دونی",
    "میزاب", "شوخی", "وای", "خب", "ایول", "یارو",
    "خسته‌ام", "خسته‌م", "جمدی", "باور",
)

def _gemini_probe_norm(text: str) -> str:
    return str(text or "").replace("\u200c", "").replace("\u200f", "")

def _gemini_probe_score(text: str) -> Tuple[str, List[str], List[str]]:
    norm = _gemini_probe_norm(text)
    bookish = [m for m in _GEMINI_BOOKISH_MARKERS
               if _gemini_probe_norm(m) in norm]
    casual = [m for m in _GEMINI_CASUAL_MARKERS
              if _gemini_probe_norm(m) in norm]
    verdict = "ok"
    if len(bookish) >= 2 or (bookish and not casual):
        verdict = "bookish"
    return verdict, bookish, casual

def gemini_style_probe(model: str, api_key: str,
                       timeout: float = 24.0) -> dict:
    import urllib.request
    import urllib.error
    import urllib.parse
    model = str(model or "").replace("models/", "").strip()
    key = str(api_key or "").strip()
    if not model or not key:
        return {"verdict": "error", "reason": "مدل/کلید خالی", "text": ""}
    url = ("https://generativelanguage.googleapis.com/v1beta/models/"
           + urllib.parse.quote(model)
           + ":generateContent?key=" + urllib.parse.quote(key))
    body = {"contents": [{"role": "user",
                          "parts": [{"text": _GEMINI_PROBE_PROMPT}]}],
            "generationConfig": {"temperature": 0.7,
                                 "maxOutputTokens": 400}}
    try:
        req = urllib.request.Request(
            url, data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json",
                     "User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(2 * 1024 * 1024)
            data = json.loads(raw.decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        try:
            detail = str(e.read(400), "utf-8", "replace")
        except Exception:
            detail = ""
        why = f"HTTP {e.code}" + (f" — {detail[:110]}" if detail else "")
        return {"verdict": "error", "reason": why, "text": ""}
    except Exception as e:
        return {"verdict": "error",
                "reason": str(e).split(chr(10))[0][:110], "text": ""}
    parts: List[str] = []
    try:
        for cand in (data.get("candidates") or []):
            for p in ((cand.get("content") or {}).get("parts") or []):
                _t = str(p.get("text") or "")
                if _t:
                    parts.append(_t)
    except Exception:
        parts = []
    text = "\n".join(parts).strip()
    if not text:
        return {"verdict": "error",
                "reason": "پاسخِ خالی (سهمیه/مدلِ خاموش)", "text": ""}
    _fa = [ch for ch in text if "\u0600" <= ch <= "\u06ff"]
    if len(_fa) < 12:
        return {"verdict": "error", "reason": "متنِ فارسی در پاسخ نبود",
                "text": text[:80]}
    verdict, bookish, casual = _gemini_probe_score(text)
    reason = ("محاوره‌ای ✓"
              + (f" ({len(casual)} نشانه)" if casual else "")
              ) if verdict == "ok" else (
              "کتابی ✗ — " + "، ".join(bookish[:3]))
    return {"verdict": verdict, "reason": reason, "text": text[:200]}

_GEMINI_STYLE_CACHE: dict = {}
_GEMINI_STYLE_TTL_OK_S = 6.0 * 3600.0
_GEMINI_STYLE_TTL_ERR_S = 600.0

def gemini_style_probe_many(models, keys_text, timeout: float = 24.0,
                            max_workers: int = 8, fresh: bool = False
                            ) -> Tuple[List[str], dict]:
    import time as _time
    from concurrent.futures import ThreadPoolExecutor
    keys = [k.strip() for k in re.split(r"[\s,;\n]+", str(keys_text or ""))
            if k.strip()]
    models = [str(m or "").replace("models/", "").strip()
              for m in (models or []) if str(m or "").strip()]
    if not models:
        return [], {}
    now = _time.time()
    results: dict = {}
    todo: List[str] = []
    for m in models:
        hit = _GEMINI_STYLE_CACHE.get(m)
        if hit:
            ttl = (_GEMINI_STYLE_TTL_OK_S
                   if hit[1].get("verdict") == "ok"
                   else _GEMINI_STYLE_TTL_ERR_S)
            if not fresh and (now - hit[0]) < ttl:
                results[m] = hit[1]
                continue
        todo.append(m)

    def _work(m: str):
        last = {"verdict": "error", "reason": "کلیدی نبود", "text": ""}
        for k in keys[:3]:
            last = gemini_style_probe(m, k, timeout)
            if last.get("verdict") != "error":
                break
        return m, last

    if todo:
        try:
            with ThreadPoolExecutor(max_workers=max(1, max_workers)) as ex:
                for m, r in ex.map(_work, todo):
                    results[m] = r
                    _GEMINI_STYLE_CACHE[m] = (_time.time(), r)
        except Exception:
            for m in todo:
                if m not in results:
                    results[m] = {"verdict": "error",
                                  "reason": "سنجش انجام نشد", "text": ""}
    good = [m for m in models
            if (results.get(m) or {}).get("verdict") == "ok"]
    return good, results

def _clean_model_token(m: str) -> str:
    m = re.sub(r"[\\'\"\[\]{}()<>]+", "", str(m or ""))
    m = m.strip().strip(",").strip()
    m = re.sub(r"\s+", " ", m).strip()
    return m.strip()

def parse_model_list(raw: str) -> List[str]:
    if isinstance(raw, (list, tuple)):
        items = [str(x) for x in raw]
    else:
        items = re.split(r"[\s,;\n]+", str(raw or ""))
    out: List[str] = []
    for m in items:
        m = _clean_model_token(m)
        if m and m.lower() != "auto" and m not in out:
            out.append(m)
    return out

def join_model_list(models: List[str]) -> str:
    return ", ".join(str(m or "").strip() for m in (models or [])
                      if str(m or "").strip())

def list_provider_models(provider: str, keys_text: str, api_base: str = "",
                         timeout: float = 20.0) -> Tuple[List[str], str]:
    import urllib.request
    import urllib.error
    import urllib.parse

    prov = str(provider or "gemini").strip().lower()
    if prov == "gemini-free":
        try:
            from manga import gemini_free_models
            return list(gemini_free_models()), ""
        except Exception as e:
            return ["gemini-helium", "gemini-3.6-flash", "gemini-4-hydrogen",
                    "gemini-3.8-flash", "gemini-3.5-flash-thinking",
                    "gemini-3.5-flash-thinking-lite", "gemini-flash-lite"], ""
    if prov == "aistudio":
        ck = str(keys_text or "").strip()
        if not ck:
            return [], "کوکی AI Studio خالی است"
        try:
            from manga import aistudio_list_models
            models = aistudio_list_models(ck)
            models = [str(m).strip().replace("models/", "")
                      for m in (models or []) if str(m or "").strip()]
            if models:
                return sorted(set(models)), ""
            return [], "AI Studio مدلی برنگرداند"
        except Exception as e:
            return [], str(e)[:160]
    keys = [k.strip() for k in re.split(r"[\s,;\n]+", str(keys_text or ""))
            if k.strip()]

    def _get(url: str, headers: dict) -> Tuple[Optional[dict], str]:
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": "Mozilla/5.0", **headers})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read(4 * 1024 * 1024)
                return json.loads(raw.decode("utf-8", "replace")), ""
        except urllib.error.HTTPError as e:
            return None, f"HTTP {e.code}"
        except Exception as e:
            return None, str(e).split(chr(10))[0][:120]

    tried = 0
    for k in keys:
        tried += 1
        if prov == "gemini":
            url = ("https://generativelanguage.googleapis.com/v1beta/models"
                   "?key=" + urllib.parse.quote(k) + "&pageSize=200")
            data, err = _get(url, {})
            if not data:
                continue
            out: List[str] = []
            for it in (data.get("models") or []):
                name = str(it.get("name") or "").strip()
                if name.startswith("models/"):
                    name = name[len("models/"):]
                if not name:
                    continue
                meths = it.get("supportedGenerationMethods") or []
                if meths and "generateContent" not in meths:
                    continue
                if MangaTranslator._is_bad_list_model(name):
                    continue
                out.append(name)
            if out:
                return sorted(set(out), key=MangaTranslator._model_sort_key), ""
            if data.get("models") is not None:
                return [], "مدلی پیدا نشد"
            continue
        base = normalize_api_base(api_base) or ""
        if not base:
            return [], "لینک (Base URL) وارد نشده"
        ftype, fbase = detect_custom_api_format(base)
        fbase = fbase.rstrip("/")
        if ftype == "anthropic":
            u = (fbase if fbase.endswith("/v1") else fbase + "/v1") + "/models"
            data, err = _get(u, {"x-api-key": k,
                                 "anthropic-version": "2023-06-01"})
        elif ftype == "google-endpoint":
            u = fbase + "/models?key=" + urllib.parse.quote(k) + "&pageSize=200"
            data, err = _get(u, {})
        else:
            u = fbase + ("" if fbase.endswith("/models") else "/models")
            data, err = _get(u, {"Authorization": "Bearer " + k})
        if not data:
            continue
        ids: List[str] = []
        for it in (data.get("models") or data.get("data") or []):
            _id = str((it.get("id") if isinstance(it, dict) else it)
                      or "").strip()
            if _id:
                ids.append(_id)
        if ids:
            return sorted(set(ids)), ""
        continue
    if not tried:
        return [], "کلیدی وارد نشده"
    return [], "دریافت فهرست ناموفق بود (کلید/لینک را با «تست کلیدها» چک کنید)"

def _ask(prompt: str) -> str:
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return ""

def _prompt_custom_endpoint(base: str = "", model: str = "") -> Tuple[str, str]:

    print("── تنظیم سرویس دلخواه (۴ فرمت: OpenAI / Responses / Anthropic / Google) ──")
    print("    لینک کامل endpoint را هم می‌شود چسباند — فرمت خودکار شناخته می‌شود:")
    print("    …/chat/completions | …/responses | …/messages | …:generateContent")
    for _attempt in range(3):
        if not base:
            raw = _ask("دامنهٔ API (مثال: https://api.example.com/v1) "
                       "[خالی = انصراف]: ")
            if not raw:
                break
            base = normalize_api_base(raw)
            if base:
                print(f"  ✔ دامنه: {base}")
            else:
                print("  ✗ این آدرس معتبر نیست — مثل https://api.example.com/v1 بنویس "
                      "(https:// اگر جا افتاده باشد خودکار اضافه می‌شود).")
                continue
        if model:
            break
        model = _ask("نام مدل (مثال: gpt-4o-mini) [خالی = انصراف]: ")
        if model:
            break
        print("  ✗ مدل نمی‌تواند خالی باشد — مثال: gpt-4o-mini")
    return base, model

class GeminiQuotaExhausted(Exception):
    pass

@dataclass
class TextRegion:
    id: int
    boxes: List[np.ndarray]
    source_text: str = ""
    translated_text: str = ""
    rect: Tuple[int, int, int, int] = field(default=(0, 0, 0, 0))
    angle: float = 0.0
    kind: str = "dialogue"
    bubble_style: str = "normal"
    det_class: str = ""

    page_index: int = -1
    page_file: str = ""

    ocr_polys: List[np.ndarray] = field(default_factory=list)

    angle_flat_veto: bool = False

class BalloonToneClassifier:
    TONES = (
        "normal", "shout", "comedy_shout", "whisper",
        "sun_thought", "thought", "free_text", "system",
        "monster", "cry", "fear", "broadcast", "letter",
        "narrator", "square_thought", "black",
    )

    def __init__(self):
        pass

    @staticmethod
    def _shape_features(cnt, bw_: int, bh_: int):
        area = float(cv2.contourArea(cnt))
        peri = float(cv2.arcLength(cnt, True))
        if area < 40.0 or peri < 4.0:
            return None
        hull = cv2.convexHull(cnt)
        hull_area = float(cv2.contourArea(hull))
        hull_peri = float(cv2.arcLength(hull, True))
        solidity = area / hull_area if hull_area > 0.0 else 1.0
        peri_ratio = peri / hull_peri if hull_peri > 0.0 else 1.0
        circularity = 4.0 * 3.14159265 * area / (peri * peri)
        mrect = cv2.minAreaRect(cnt)
        rect_area = float(mrect[1][0] * mrect[1][1])
        rectangularity = area / rect_area if rect_area > 0.0 else 0.0
        approx = cv2.approxPolyDP(cnt, 0.015 * peri, True)
        n_vert = len(approx)
        min_dim = max(8.0, float(min(bw_, bh_)))
        n_deep = 0
        n_mod = 0
        n_micro = 0
        max_rd = 0.0
        try:
            cnt_d = cv2.approxPolyDP(cnt, max(0.8, 0.003 * peri), True)
            hull_idx = cv2.convexHull(cnt_d, returnPoints=False)
            if hull_idx is not None and len(hull_idx) > 3:
                d = cv2.convexityDefects(cnt_d, hull_idx)
                if d is not None and d.size >= 4:
                    d2 = np.asarray(d).reshape(-1, 4)
                    rds = (d2[:, 3].astype(np.float64) / 256.0) / min_dim
                    max_rd = float(rds.max()) if rds.size else 0.0
                    n_deep = int((rds >= 0.052).sum())
                    n_mod = int(((rds >= 0.016) & (rds < 0.052)).sum())
                    n_micro = int(((rds >= 0.006) & (rds < 0.016)).sum())
        except Exception:
            pass
        return (area, peri, solidity, circularity, rectangularity,
                n_vert, n_deep, n_mod, n_micro, peri_ratio, max_rd)

    @staticmethod
    def _contour_turn_stats(cnt):
        try:
            pts = cnt.reshape(-1, 2).astype(np.float32)
            m = len(pts)
            if m < 16:
                return None
            idx = np.linspace(0, m - 1, 72, endpoint=False, dtype=np.int32)
            p = pts[idx]
            v1 = p - np.roll(p, 3, axis=0)
            v2 = np.roll(p, -3, axis=0) - p
            n1 = np.hypot(v1[:, 0], v1[:, 1])
            n2 = np.hypot(v2[:, 0], v2[:, 1])
            valid = (n1 > 1e-3) & (n2 > 1e-3)
            if int(valid.sum()) < 16:
                return None
            cross = v1[:, 0] * v2[:, 1] - v1[:, 1] * v2[:, 0]
            dot = v1[:, 0] * v2[:, 0] + v1[:, 1] * v2[:, 1]
            ang = np.arctan2(cross, dot)
            if float(ang.sum()) < 0.0:
                ang = -ang
            pos_sharp = int((ang > 0.68).sum())
            pos_vsharp = int((ang > 1.02).sum())
            neg_cusp = int((ang < -0.38).sum())
            neg_deep = int((ang < -0.68).sum())
            s = np.where(np.abs(ang) > 0.12, np.sign(ang), 0.0)
            nz = s[s != 0.0]
            sign_changes = int((nz[1:] != nz[:-1]).sum()) if len(nz) > 2 else 0
            cen = p.mean(axis=0)
            rad = np.hypot(p[:, 0] - cen[0], p[:, 1] - cen[1])
            rmean = float(rad.mean()) or 1.0
            rnorm = rad / rmean
            rad_std = float(np.std(rnorm))
            rad_diff_std = float(np.std(np.diff(np.append(rnorm, rnorm[0]))))
            return {
                "pos_sharp": pos_sharp,
                "pos_vsharp": pos_vsharp,
                "neg_cusp": neg_cusp,
                "neg_deep": neg_deep,
                "sign_changes": sign_changes,
                "rad_std": rad_std,
                "rad_diff_std": rad_diff_std,
                "max_ang": float(ang.max()),
                "min_ang": float(ang.min()),
            }
        except Exception:
            return None

    @staticmethod
    def _quadrant_spread(st, labels_n: int, min_a: int, max_a: int,
                         sx: int, sy: int) -> Tuple[int, int]:
        cnt = 0
        qmask = 0
        for k in range(1, labels_n):
            a = int(st[k, cv2.CC_STAT_AREA])
            if not (min_a <= a <= max_a):
                continue
            cx = float(st[k, cv2.CC_STAT_LEFT]) + float(st[k, cv2.CC_STAT_WIDTH]) * 0.5
            cy = float(st[k, cv2.CC_STAT_TOP]) + float(st[k, cv2.CC_STAT_HEIGHT]) * 0.5
            cnt += 1
            q = (0 if cx < sx else 1) + (0 if cy < sy else 2)
            qmask |= (1 << q)
        quads = bin(qmask).count("1")
        return cnt, quads

    @staticmethod
    def _radial_vs_tangential(gray_clean: np.ndarray, thr: int,
                              mask: np.ndarray, sx: int, sy: int,
                              min_a: int, max_a: int) -> Tuple[int, int, int]:
        dark = ((gray_clean < thr) & (mask > 0)).astype(np.uint8)
        if int(dark.sum()) < 20:
            return 0, 0, 0
        nc, lab, st, _ = cv2.connectedComponentsWithStats(dark, connectivity=8)
        cnt = 0
        radial_hits = 0
        tang_hits = 0
        qmask = 0
        for k in range(1, nc):
            a = int(st[k, cv2.CC_STAT_AREA])
            if not (min_a <= a <= max_a):
                continue
            x = int(st[k, cv2.CC_STAT_LEFT])
            y = int(st[k, cv2.CC_STAT_TOP])
            bw = int(st[k, cv2.CC_STAT_WIDTH])
            bh = int(st[k, cv2.CC_STAT_HEIGHT])
            cx = x + bw * 0.5
            cy = y + bh * 0.5
            cnt += 1
            q = (0 if cx < sx else 1) + (0 if cy < sy else 2)
            qmask |= (1 << q)
            if max(bw, bh) >= 1.25 * max(1, min(bw, bh)):
                sub = (lab[y:y + bh, x:x + bw] == k)
                ys_l, xs_l = np.nonzero(sub)
                if len(xs_l) >= 4:
                    dx_p = xs_l.astype(np.float32) - xs_l.mean()
                    dy_p = ys_l.astype(np.float32) - ys_l.mean()
                    cov00 = float(np.dot(dx_p, dx_p))
                    cov11 = float(np.dot(dy_p, dy_p))
                    cov01 = float(np.dot(dx_p, dy_p))
                    tr = cov00 + cov11
                    det = cov00 * cov11 - cov01 * cov01
                    disc = max(0.0, tr * tr * 0.25 - det) ** 0.5
                    lam = tr * 0.5 + disc
                    vx = cov01 if abs(cov01) > 1e-4 else (lam - cov11)
                    vy = (lam - cov00) if abs(cov01) > 1e-4 else cov01
                    vn = float(np.hypot(vx, vy))
                    rn = float(np.hypot(cx - sx, cy - sy))
                    if vn > 1e-3 and rn > 1e-3:
                        cos_a = abs((vx * (cx - sx) + vy * (cy - sy)) / (vn * rn))
                        if cos_a >= 0.65:
                            radial_hits += 1
                        elif cos_a <= 0.45:
                            tang_hits += 1
        quads = bin(qmask).count("1")
        return cnt, quads, (radial_hits - tang_hits)

    def _is_dashed_ring(self, gray_clean: np.ndarray, bg_lum: float,
                        ch: int, cw: int, sx: int, sy: int,
                        comp_mask: Optional[np.ndarray],
                        rx0_l: int, ry0_l: int, rx1_l: int, ry1_l: int) -> bool:
        ring = np.zeros((ch, cw), dtype=np.uint8)
        if comp_mask is not None:
            d_out = cv2.dilate(comp_mask, np.ones((9, 9), np.uint8), iterations=1)
            d_in = cv2.erode(comp_mask, np.ones((7, 7), np.uint8), iterations=1)
            ring = cv2.subtract(d_out, d_in)
        else:
            cx_e = (rx0_l + rx1_l) // 2
            cy_e = (ry0_l + ry1_l) // 2
            ax_x = max(8, int((rx1_l - rx0_l) * 0.58))
            ax_y = max(8, int((ry1_l - ry0_l) * 0.58))
            cv2.ellipse(ring, (cx_e, cy_e), (ax_x, ax_y), 0, 0, 360, 255, 10)
            cv2.rectangle(ring, (max(0, rx0_l - 10), max(0, ry0_l - 10)),
                          (min(cw - 1, rx1_l + 10), min(ch - 1, ry1_l + 10)), 255, 6)
        thr = max(100, int(round(bg_lum)) - 42)
        max_a = max(60, int(0.015 * ch * cw))
        dashes, quads, rad_bal = self._radial_vs_tangential(
            gray_clean, thr, ring, sx, sy, 4, max_a)
        return dashes >= 7 and quads >= 3 and rad_bal <= 2

    def _has_sun_rays(self, gray_clean: np.ndarray, bg_lum: float,
                      ch: int, cw: int, sx: int, sy: int,
                      comp_mask: Optional[np.ndarray],
                      rx0_l: int, ry0_l: int, rx1_l: int, ry1_l: int) -> bool:
        if comp_mask is not None:
            k_out = max(13, min(25, int(round(min(ch, cw) * 0.11)) | 1))
            dil = cv2.dilate(comp_mask, np.ones((k_out, k_out), np.uint8), iterations=1)
            inner = cv2.dilate(comp_mask, np.ones((5, 5), np.uint8), iterations=1)
            outer = cv2.subtract(dil, inner)
        else:
            outer = np.zeros((ch, cw), dtype=np.uint8)
            cx_e = (rx0_l + rx1_l) // 2
            cy_e = (ry0_l + ry1_l) // 2
            ax_x = max(10, int((rx1_l - rx0_l) * 0.64))
            ax_y = max(10, int((ry1_l - ry0_l) * 0.64))
            cv2.ellipse(outer, (cx_e, cy_e), (ax_x, ax_y), 0, 0, 360, 255,
                        max(12, min(24, min(ch, cw) // 7)))
        thr = max(105, int(round(bg_lum)) - 42)
        max_a = max(80, int(0.014 * ch * cw))
        rays, quads, rad_bal = self._radial_vs_tangential(
            gray_clean, thr, outer, sx, sy, 4, max_a)
        return rays >= 10 and quads >= 3 and rad_bal >= 3

    @staticmethod
    def _has_thought_dots(gray_clean: np.ndarray, bg_lum: float,
                          comp_mask: np.ndarray, ch: int, cw: int) -> bool:
        try:
            dil = cv2.dilate(comp_mask, np.ones((9, 9), np.uint8), iterations=1)
            dark = ((gray_clean < max(105, int(round(bg_lum)) - 50))
                    & (dil == 0)).astype(np.uint8)
            if int(dark.sum()) < 24:
                return False
            nc, _, st, _ = cv2.connectedComponentsWithStats(dark, connectivity=8)
            dots = 0
            min_a = max(18, int(0.0009 * ch * cw))
            max_a = max(140, int(0.012 * ch * cw))
            for k in range(1, nc):
                a = int(st[k, cv2.CC_STAT_AREA])
                if not (min_a <= a <= max_a):
                    continue
                bw = int(st[k, cv2.CC_STAT_WIDTH])
                bh = int(st[k, cv2.CC_STAT_HEIGHT])
                if bw < 5 or bh < 5:
                    continue
                ar = max(bw, bh) / max(1.0, float(min(bw, bh)))
                fill = a / float(bw * bh)
                if ar <= 1.40 and 0.35 <= fill <= 0.88:
                    dots += 1
            return dots >= 2
        except Exception:
            return False

    @staticmethod
    def _has_double_rect_frame(gray_clean: np.ndarray, bg_lum: float,
                               comp_mask: np.ndarray, ch: int, cw: int) -> bool:
        try:
            d_out = cv2.dilate(comp_mask, np.ones((13, 13), np.uint8), iterations=1)
            d_in = cv2.dilate(comp_mask, np.ones((5, 5), np.uint8), iterations=1)
            band = cv2.subtract(d_out, d_in)
            thr = max(100, int(round(bg_lum)) - 40)
            dark_band = ((gray_clean < thr) & (band > 0)).astype(np.uint8)
            band_px = int((band > 0).sum())
            if band_px < 40:
                return False

            frac = float(dark_band.sum()) / float(band_px)
            if frac >= 0.22:
                nc, _, st, _ = cv2.connectedComponentsWithStats(dark_band, connectivity=8)
                long_segs = sum(
                    1 for k in range(1, nc)
                    if max(int(st[k, cv2.CC_STAT_WIDTH]),
                           int(st[k, cv2.CC_STAT_HEIGHT])) >= min(ch, cw) * 0.35
                )
                return long_segs >= 2
            return False
        except Exception:
            return False

    @staticmethod
    def _outline_style(gray, bg, sx, sy, bounds):
        x0, y0, x1, y1 = bounds
        width, height = x1-x0, y1-y0
        if min(width, height) < 26:
            return None


        white = (gray >= min(216, int(bg) - 37)).astype(np.uint8)
        _, labels, stats, _ = cv2.connectedComponentsWithStats(white, connectivity=4)
        label = labels[sy, sx]
        if label == 0:
            return None
        x, y, w, h, area = map(int, stats[label])
        side = min(w,h)
        if side < 23 or area < .18*width*height or area > 1.65*width*height:
            return None
        if sum((x == 0, y == 0, x+w == gray.shape[1], y+h == gray.shape[0])) >= 2:
            return None
        shape = (labels == label).astype(np.uint8)
        cnt = max(cv2.findContours(shape, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0],
                  key=cv2.contourArea)
        hull = cv2.convexHull(cnt)
        solid = cv2.contourArea(cnt) / max(1., cv2.contourArea(hull))
        ratio = cv2.arcLength(cnt, True) / max(1., cv2.arcLength(hull, True))
        box = cv2.minAreaRect(cnt)[1]
        extent = cv2.contourArea(cnt) / max(1., box[0]*box[1])
        eps = max(1.15, side * .022)
        pts = cv2.approxPolyDP(cnt, eps, True)[:, 0].astype(np.float32)
        edges = pts - np.roll(pts, 1, axis=0)
        nxt = np.roll(edges, -1, axis=0)
        angles = np.degrees(np.arctan2(edges[:,1]*nxt[:,0] - edges[:,0]*nxt[:,1],
                                       np.sum(edges*nxt, axis=1)))
        tips = int((angles > 68).sum())
        dents = int((angles < -35).sum())
        corners = len(cv2.approxPolyDP(hull, eps, True))


        outer = cv2.dilate(shape, np.ones((9,9),np.uint8))
        ring = outer - cv2.erode(shape, np.ones((7,7),np.uint8))
        count, quadrants, balance = BalloonToneClassifier._radial_vs_tangential(
            gray, min(165, int(bg)-60), ring, sx, sy, 2, max(24, int(area*.04)))
        if count >= 8 and quadrants >= 3:
            if balance >= 3 or (ratio > 1.65 and count >= 11):
                return "sun_thought"
            if solid > .82 and balance <= 0:
                return "whisper"
        if ratio > 1.55 and len(pts) >= 36 and tips >= 14:
            return "sun_thought"
        if solid < .76 and tips >= 5 and dents >= 4:
            return "shout"
        if tips >= 4 and dents >= 3 and solid < .9:
            return "comedy_shout"
        if extent > .87:
            return None
        if corners <= 9 and solid > .84 and 1 <= tips <= 4 and dents >= 1:
            return "broadcast"
        detail = BalloonToneClassifier._shape_features(cnt, w, h)
        if detail and detail[7] >= 7 and ratio > 1.09 and tips < 4:
            return "fear"
        if solid > .84 and dents >= 5 and tips <= 3:
            return "thought"


        if solid >= .86 and corners >= 10:
            satellites = []
            dxs, dys, widths, heights, areas = stats.T
            small = np.minimum(widths, heights)
            wide = np.maximum(widths, heights)
            candidates = ((small >= 2) & (wide <= .18*side) & (wide <= 1.7*small)
                          & (areas >= .43*widths*heights))

            for dx, dy, dw, dh, a in stats[candidates][:48]:
                px, py = float(dx+dw*.5), float(dy+dh*.5)
                dist = -cv2.pointPolygonTest(cnt, (px,py), True)
                if 0 < dist < .5*side:
                    for ox, oy, od, size in satellites:
                        span = np.hypot(px-ox, py-oy)
                        if not .045*side < span < .26*side or abs(od-dist) < .54*span:
                            continue


                        near, far = (a, size) if dist < od else (size, a)
                        if near > 1.25 * far and near >= max(7, .0015*area):
                            return "thought"
                    satellites.append((px, py, dist, a))
            if ratio <= 1.16 and tips <= 3:
                return "normal"
        return None

    def classify_region(self, image_bgr: np.ndarray, region) -> str:
        try:
            if getattr(region, "sys_split", False):
                return "system"
            if image_bgr is None or image_bgr.size == 0:
                return "normal"
            h_img, w_img = image_bgr.shape[:2]
            rx, ry, rw, rh = [int(v) for v in region.rect[:4]]
            if rw < 10 or rh < 10:
                return "normal"
            x0, y0 = max(0, rx), max(0, ry)
            x1, y1 = min(w_img, rx + rw), min(h_img, ry + rh)
            if x1 - x0 < 10 or y1 - y0 < 10:
                return "normal"

            pad = max(18, min(64, int(round(0.24 * max(rw, rh)))))
            cx0 = max(0, x0 - pad)
            cy0 = max(0, y0 - pad)
            cx1 = min(w_img, x1 + pad)
            cy1 = min(h_img, y1 + pad)
            crop = image_bgr[cy0:cy1, cx0:cx1]
            ch0, cw0 = crop.shape[:2]
            if ch0 < 12 or cw0 < 12:
                return "normal"
            if crop.ndim == 3 and crop.shape[2] == 4:
                alpha = crop[:, :, 3:4].astype(np.float32) / 255.0
                rgb = crop[:, :, :3].astype(np.float32)
                crop = (rgb * alpha + 255.0 * (1.0 - alpha)).astype(np.uint8)


            sc = 1.0
            max_dim = max(ch0, cw0)
            if max_dim > 192:
                sc = 192.0 / float(max_dim)
                nw = max(16, int(round(cw0 * sc)))
                nh = max(16, int(round(ch0 * sc)))
                crop = cv2.resize(crop, (nw, nh), interpolation=cv2.INTER_AREA)
            ch, cw = crop.shape[:2]
            gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) if crop.ndim == 3 else crop

            text_mask = np.zeros((ch, cw), dtype=np.uint8)
            pts_list = []
            for p in (getattr(region, "ocr_polys", None) or []):
                try:
                    pa = np.asarray(p, dtype=np.float32).reshape(-1, 2)
                    if pa.shape[0] < 3:
                        continue
                    pa_loc = (pa - np.array([cx0, cy0], dtype=np.float32)) * sc
                    cv2.fillPoly(text_mask, [np.rint(pa_loc).astype(np.int32)], 255)
                    pts_list.append(pa_loc)
                except Exception:
                    continue
            rx0_l = max(0, int(round((x0 - cx0) * sc)))
            ry0_l = max(0, int(round((y0 - cy0) * sc)))
            rx1_l = min(cw, int(round((x1 - cx0) * sc)))
            ry1_l = min(ch, int(round((y1 - cy0) * sc)))

            if pts_list:
                text_mask = cv2.dilate(text_mask, np.ones((3, 3), np.uint8), iterations=1)
                all_p = np.concatenate(pts_list, axis=0)
                ix0 = max(0, int(all_p[:, 0].min()))
                iy0 = max(0, int(all_p[:, 1].min()))
                ix1 = min(cw, int(all_p[:, 0].max()) + 1)
                iy1 = min(ch, int(all_p[:, 1].max()) + 1)
                seed_x = int(np.clip((ix0 + ix1) // 2, 0, cw - 1))
                seed_y = int(np.clip((iy0 + iy1) // 2, 0, ch - 1))
            else:
                ix0, iy0, ix1, iy1 = rx0_l, ry0_l, rx1_l, ry1_l
                seed_x = int(np.clip((ix0 + ix1) // 2, 0, cw - 1))
                seed_y = int(np.clip((iy0 + iy1) // 2, 0, ch - 1))

            ins_x = max(1, (rx1_l - rx0_l) // 10)
            ins_y = max(1, (ry1_l - ry0_l) // 10)
            in_y0, in_y1 = ry0_l + ins_y, max(ry0_l + ins_y + 1, ry1_l - ins_y)
            in_x0, in_x1 = rx0_l + ins_x, max(rx0_l + ins_x + 1, rx1_l - ins_x)
            sub_g = gray[in_y0:in_y1, in_x0:in_x1]
            sub_tm = text_mask[in_y0:in_y1, in_x0:in_x1]
            bg_vals = sub_g[sub_tm == 0]
            if bg_vals.size < 16:
                bg_vals = gray[ry0_l:ry1_l, rx0_l:rx1_l].ravel()
            if bg_vals.size == 0:
                return "normal"
            hist16 = np.bincount(bg_vals // 16, minlength=16)
            mode_bin = int(np.argmax(hist16))
            mode_mask = (bg_vals >= mode_bin * 16 - 8) & (bg_vals <= mode_bin * 16 + 24)
            bg_lum = float(np.median(bg_vals[mode_mask])) if mode_mask.any() else float(np.median(bg_vals))

            if crop.ndim == 3:
                sub_bgr = crop[in_y0:in_y1, in_x0:in_x1]
                sub_g2 = gray[in_y0:in_y1, in_x0:in_x1]
                _bm = (sub_tm == 0) & (np.abs(sub_g2.astype(np.int16) - int(round(bg_lum))) <= 25)
                if int(_bm.sum()) >= 8:
                    bg_bgr = np.median(sub_bgr[_bm], axis=0)
                else:
                    bg_bgr = np.median(sub_bgr.reshape(-1, 3), axis=0)
                b_, g_, r_ = float(bg_bgr[0]), float(bg_bgr[1]), float(bg_bgr[2])
            else:
                b_ = g_ = r_ = bg_lum
            sat = max(r_, g_, b_) - min(r_, g_, b_)

            gray_clean = gray.copy()
            if pts_list:
                gray_clean[text_mask > 0] = int(np.clip(round(bg_lum), 0, 255))

            det_cls = str(getattr(region, "det_class", "") or "")


            if bg_lum < 95.0:
                fg = (gray_clean < min(145, int(round(bg_lum)) + 48)).astype(np.uint8)
                nlab, lab, st, _ = cv2.connectedComponentsWithStats(fg, connectivity=8)
                lbl = int(lab[seed_y, seed_x])
                if lbl == 0:
                    patch = lab[max(0, seed_y - 6):min(ch, seed_y + 7),
                                max(0, seed_x - 6):min(cw, seed_x + 7)]
                    nz = patch[patch > 0]
                    if nz.size:
                        lbl = int(np.bincount(nz).argmax())
                if lbl > 0:
                    comp_mask = (lab == lbl).astype(np.uint8) * 255
                    cnts, _ = cv2.findContours(comp_mask, cv2.RETR_EXTERNAL,
                                               cv2.CHAIN_APPROX_SIMPLE)
                    if cnts:
                        cnt = max(cnts, key=cv2.contourArea)
                        feat = self._shape_features(cnt, cw, ch)
                        if feat is not None:
                            (area, _, solidity, circularity, rectangularity,
                             n_vert, n_deep, n_mod, n_micro, peri_ratio, _) = feat
                            if area < 0.80 * float(ch * cw):
                                if ((n_deep >= 4 and solidity < 0.87)
                                        or (n_vert >= 14 and solidity < 0.84)
                                        or (peri_ratio >= 1.24 and solidity < 0.88)):
                                    return "monster"
                                if rectangularity >= 0.86 and solidity >= 0.90 and sat >= 22:
                                    return "system"
                                if rectangularity >= 0.91 and solidity >= 0.94 and n_vert <= 6:
                                    return "narrator"
                                return "black"
                if det_cls == "text_free":
                    return "black" if float((sub_g < 95).mean()) > 0.60 else "free_text"
                return "black"

            if det_cls in ("bubble", "text_bubble", "") and bg_lum >= 180 and sat < 22:
                tone = self._outline_style(gray_clean, bg_lum, seed_x, seed_y,
                                           (rx0_l, ry0_l, rx1_l, ry1_l))
                if tone:
                    return tone


            tol = 40 if sat < 22 else 52
            fg = (np.abs(gray_clean.astype(np.int16) - int(round(bg_lum))) <= tol).astype(np.uint8)
            nlab, lab, st, _ = cv2.connectedComponentsWithStats(fg, connectivity=8)
            lbl = int(lab[seed_y, seed_x])
            if lbl == 0:
                patch = lab[max(0, seed_y - 6):min(ch, seed_y + 7),
                            max(0, seed_x - 6):min(cw, seed_x + 7)]
                nz = patch[patch > 0]
                if nz.size:
                    lbl = int(np.bincount(nz).argmax())
            if lbl <= 0:
                return "free_text" if det_cls == "text_free" else "normal"

            comp_area = float(st[lbl, cv2.CC_STAT_AREA])
            comp_mask = (lab == lbl).astype(np.uint8) * 255
            perim_px = (
                int((comp_mask[0, :] > 0).sum()) + int((comp_mask[-1, :] > 0).sum())
                + int((comp_mask[:, 0] > 0).sum()) + int((comp_mask[:, -1] > 0).sum())
            )
            touch_frac = float(perim_px) / float(max(1, 2 * (ch + cw)))


            if comp_area > 0.74 * float(ch * cw) or touch_frac >= 0.55:
                if self._is_dashed_ring(gray_clean, bg_lum, ch, cw,
                                        seed_x, seed_y, None,
                                        ix0, iy0, ix1, iy1):
                    return "whisper"
                if self._has_sun_rays(gray_clean, bg_lum, ch, cw,
                                      seed_x, seed_y, None,
                                      ix0, iy0, ix1, iy1):
                    return "sun_thought"
                if det_cls == "text_free":
                    return "free_text"

                if float(np.std(bg_vals)) > 22.0:
                    return "free_text"
                return "normal"

            cnts, _ = cv2.findContours(comp_mask, cv2.RETR_EXTERNAL,
                                       cv2.CHAIN_APPROX_NONE)
            if not cnts:
                return "normal"
            cnt = max(cnts, key=cv2.contourArea)
            feat = self._shape_features(cnt, cw, ch)
            if feat is None:
                return "normal"
            (area, peri, solidity, circularity, rectangularity,
             n_vert, n_deep, n_mod, n_micro, peri_ratio, max_rd) = feat
            tstats = self._contour_turn_stats(cnt)


            if rectangularity >= 0.83 and solidity >= 0.87:

                if (r_ - b_) >= 15.0 and sat >= 14.0 and r_ >= 175.0:
                    return "letter"

                if sat >= 22.0 or (5 <= n_vert <= 10 and rectangularity < 0.96
                                   and solidity >= 0.92 and sat >= 10.0):
                    return "system"

                if (1 <= n_deep <= 3 and max_rd >= 0.08
                        and tstats is not None and tstats["pos_vsharp"] >= 5):
                    return "broadcast"

                if self._has_double_rect_frame(gray_clean, bg_lum, comp_mask, ch, cw):
                    return "square_thought"
                if 100.0 <= bg_lum <= 228.0 and sat < 18.0:
                    return "square_thought"
                if rectangularity < 0.91 and n_vert >= 6 and n_deep == 0:
                    return "square_thought"
                if rectangularity >= 0.89 and solidity >= 0.93:
                    return "narrator"
                return "square_thought"


            if (1 <= n_deep <= 3 and max_rd >= 0.11 and solidity >= 0.78
                    and n_vert <= 11
                    and tstats is not None and tstats["neg_deep"] >= 1
                    and tstats["sign_changes"] <= 10):
                return "broadcast"



            if (solidity >= 0.81 and peri_ratio >= 1.30
                    and tstats is not None and tstats["sign_changes"] >= 18
                    and n_deep <= 3):
                return "fear"

            if (n_deep >= 4 and solidity < 0.88) or (
                    n_vert >= 13 and solidity < 0.84 and circularity < 0.65):

                is_cloud = False
                if tstats is not None:
                    if (tstats["neg_cusp"] >= 4
                            and tstats["pos_vsharp"] <= 4
                            and solidity >= 0.76):
                        is_cloud = True
                if is_cloud or (solidity >= 0.78 and (tstats is None or tstats["pos_vsharp"] <= 6)
                                and self._has_thought_dots(gray_clean, bg_lum, comp_mask, ch, cw)):
                    return "thought"
                if solidity >= 0.76 and circularity >= 0.36:
                    return "comedy_shout"
                return "shout"


            _has_dots = self._has_thought_dots(gray_clean, bg_lum, comp_mask, ch, cw)
            _cusp_dom = (
                tstats is not None
                and tstats["neg_cusp"] >= 4
                and tstats["pos_vsharp"] <= 3
                and abs(tstats["min_ang"]) > tstats["max_ang"] * 1.02
            )
            if _has_dots or _cusp_dom or (
                    n_mod >= 4 and 0.78 <= solidity < 0.96 and circularity < 0.85
                    and (tstats is None or abs(tstats["min_ang"]) >= tstats["max_ang"] * 0.90)):
                return "thought"


            if tstats is not None and peri_ratio >= 1.06 and solidity >= 0.76:
                sc_n = tstats["sign_changes"]

                if peri_ratio >= 1.24 or sc_n >= 20 or (n_micro >= 6 and tstats["pos_sharp"] >= 12):
                    return "fear"

                if sc_n >= 6 or n_mod >= 2 or (0.80 <= solidity <= 0.95 and circularity < 0.78):
                    return "cry"
            elif (0.80 <= solidity <= 0.95 and peri_ratio >= 1.07
                  and (n_mod >= 3 or n_micro >= 5)):
                return "cry"


            if solidity >= 0.82 and circularity >= 0.55:
                if self._is_dashed_ring(gray_clean, bg_lum, ch, cw,
                                        seed_x, seed_y, comp_mask,
                                        rx0_l, ry0_l, rx1_l, ry1_l):
                    return "whisper"
                if self._has_sun_rays(gray_clean, bg_lum, ch, cw,
                                      seed_x, seed_y, comp_mask,
                                      rx0_l, ry0_l, rx1_l, ry1_l):
                    return "sun_thought"


            if circularity >= 0.55 and self._has_thought_dots(
                    gray_clean, bg_lum, comp_mask, ch, cw):
                return "thought"

            if sat >= 24 and 5 <= n_vert <= 10 and solidity >= 0.90 and rectangularity >= 0.76:
                return "system"

            return "normal"
        except Exception:
            return "normal"

    def classify(self, crop_bgr: np.ndarray, inner=None) -> str:
        try:
            if crop_bgr is None or crop_bgr.size == 0:
                return "normal"
            h, w = crop_bgr.shape[:2]
            if h < 10 or w < 10:
                return "normal"

            class _TmpReg:
                __slots__ = ("rect", "ocr_polys", "det_class", "sys_split")
                def __init__(self):
                    self.rect = (0, 0, w, h)
                    self.ocr_polys = []
                    self.det_class = ""
                    self.sys_split = False

            reg = _TmpReg()
            if inner is not None:
                try:
                    ix0, iy0, ix1, iy1 = [int(v) for v in inner]
                    reg.ocr_polys = [np.array(
                        [[ix0, iy0], [ix1, iy0], [ix1, iy1], [ix0, iy1]],
                        dtype=np.int32)]
                except Exception:
                    pass
            return self.classify_region(crop_bgr, reg)
        except Exception:
            return "normal"

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".avif", ".heic", ".heif"}

WATERMARK_PATTERNS = (
    "lunatoons", "lunatoon", "nadeinkorea", "made in korea", "madeinkorea",
    "asurascans", "asura", "flamecomics", "reaper scans", "reaperscans",
    "mangadex", "webtoon", "tapas", "toomics", "lezhin", "tappytoon",
    "kaynscan", "kayn scan", "scar.com", "scarcom", "wanscan", "wan scan",
    "vortexscans", "vortex scans", "vortexscan", "ikemanga", "likemanga",
    "munpia", "nullscans", "luminous", "flame comics", "cosmic scans",
    "asuracomic", "asuracomics", "discord.gg",
    "read this series", "readthis series", "read thisseries", "readthisseries",
    "series at", "seriesat", "support us", "to support", "supportus",
    "join our community", "discord server", "for the latest updates",
    "your support is needed", "community discord", "invite you", "we invite",
    "this chapter was brought", "brought to you by", "show your support",
    "dear readers", "happy reading", "dive deeper", "unlock up to",
    "exclusively on", "storm at", "join the storm",
    "redice studio", "redice", "leafsky", "wasakbasak", "wasak basak",
    "cho wooneh", "hermode", "dotori", "3b2s",
    "faster update", "faster updates", "quality & quantity",
    "quality and quantity", "pay our staff", "pay the staff",
    "genz toons", "genztoons", "genz", "toons.org", "toons .org",
    "mgeko",
    "read only at", "best content", "best manga", "official site",
    "official website", "early access", "exclusive chapter",
    "exclusive chapters", "patreon", "ko-fi", "kofi",
    "paypal", "buy us a coffee", "buymeacoffee", "tip jar",
    "follow us on", "follow us at", "follow our", "translator:",
    "typesetting:", "proofreading", "scanlation", "scanlated",
    "retranslate", "do not reupload", "do not repost",
    "do not retranslate", "do not remove", "all rights reserved",
)

DOMAIN_TLDS = (
    "com", "org", "net", "io", "info", "xyz", "app", "dev",
    "site", "online", "web", "biz", "us", "uk", "kr",
    "jp", "cn", "ru", "de", "fr", "es", "pt", "br", "id",
    "gg", "link", "page", "club", "fun", "live", "news", "blog",
    "ink", "toon", "scans",
    "me", "tv", "cc", "co", "ai", "mobi", "pro", "top",
    "store", "shop", "website", "space", "host", "press",
    "media", "team", "wiki", "zone", "run", "icu", "cyou",
    "buzz", "vip", "pw", "art", "fans", "moe", "systems",
    "sbs", "cafe", "tools", "tips", "today", "social",
    "community", "network", "digital",
)

DOMAIN_RE = re.compile(
    r"(?i)\b(?:https?://|www\.)?"
    r"[a-z0-9](?:[a-z0-9\-]{1,61}[a-z0-9])"
    r"\.(?:" + "|".join(DOMAIN_TLDS) + r")\b"
)

PROMO_RE = re.compile(
    r"(?i)("
    r"read\s*this\s*series|"
    r"series\s*(first\s*)?at|"
    r"support\s*us|"
    r"to\s*support|"
    r"show\s*your\s*support|"
    r"brought\s*to\s*you|"
    r"this\s*chapter\s*was\s*brought|"
    r"dear\s*readers|"
    r"happy\s*reading|"
    r"dive\s*deeper|"
    r"unlock\s*up\s*to|"
    r"exclusively\s*on|"
    r"vortex\s*scans?|"
    r"ike\s*manga|"
    r"like\s*manga|"
    r"kayn\s*scan|"
    r"scar\.?\s*com|"
    r"wan\s*scan|"
    r"discord\s*(server|\.gg)|"
    r"join\s*(our|ou|the)\s*(community|storm)|"
    r"latest\s*updates|"
    r"support\s*is\s*needed|"
    r"we\s*invite|"
    r"invite\s*(you|yu)|"
    r"community\s*discord|"
    r"for\s*the\s*latest|"
    r"scan\s*\.?\s*com|"
    r"redice\s*studio|"
    r"wasak\s*basak|"
    r"leaf\s*sky|"
    r"3b2s"
    r")"
)

SFX_WORD_RE = re.compile(
    r"(?i)^("
    r"sfx|효과음?|효과|의성어|의태어|"
    r"[a-z]*(?:aaa+|ooo+|uuu+|eee+|iii+)[a-z]*|"
    r"[a-z]*[aeiou]{4,}[a-z]*|"
    r"boom|bang|crash|whoosh|swish|thud|clang|zap|pow|bam|wham|crack|smash|"
    r"roar|growl|hiss|screech|beep|ding|click|tick|tock|splash|drip|"
    r"gasp|sigh|sniff|cough|hic|ugh|argh|kugh|keck|kahack|gorulz|"
    r"thunk|slash|stab|slash|clang|clank|thump|wham|slam|snap|"
    r"ah+|oh+|uh+|hm+|mm+|ha+ha*|he+he*|hi+hi*|wa+h*|ya+h*|"
    r"kuh+|guh+|ngh+|ugh+|arg+|aarg+|"
    r"ドン|ガン|バン|ドカン|ズドン|バキ|メキ|ゴゴゴ|ドドド|ザワ|シーン|"
    r"クスクス|ゲラゲラ|ワハハ|ヒヒヒ|ニヤニヤ|ギラギラ|キラキラ|ピカピカ|"
    r"쿵|쾅|펑|탁|딱|삐|삑|철컥|덜컹|우당탕|쿵쿵|두근|벌벌|흔들|"
    r"轰|砰|啪|咔|哗|呼|哈|嘿|啊|哦|嗯|哼|"
    r"[!?.…]{2,}"
    r")[!?.…]*$"
)

HANGUL_RE = re.compile(r"[\uac00-\ud7a3]+")

def uncensor_swears(text: str) -> str:

    if not text:
        return text

    result = text

    result = re.sub(
        r"\bwhat\s*the\s*f+[*@#$%^&._\-]*\b",
        "what the fuck ",
        result,
        flags=re.IGNORECASE,
    )
    result = re.sub(r"\bwhat\s*theF\b", "what the fuck", result, flags=re.IGNORECASE)
    result = re.sub(r"\btheF\b", "the fuck", result, flags=re.IGNORECASE)
    result = re.sub(r"\bw+t+f+\b", "what the fuck", result, flags=re.IGNORECASE)
    result = re.sub(
        r"\bthe\s*f+(?:uck)?\s*is\b",
        "the fuck is",
        result,
        flags=re.IGNORECASE,
    )

    replacements = [

        (r"\bf+u+[*@#$%^&._\-]*c+k+i+n+g?\b", "fucking"),
        (r"\bf+u+[*@#$%^&._\-]*c+k+\b", "fuck"),
        (r"\bf+[*@#$%^&._\-]+c+k+\b", "fuck"),
        (r"\bf[*@#$%^&._\-]{1,5}ck(?:ing)?\b", "fuck"),

        (r"\bf+[*@#$%^&._\-]*o+k+\b(?=[?!.,…]|$|\s)", "fuck"),
        (r"\bfck\b", "fuck"),
        (r"\bfuk\b", "fuck"),

        (r"\bs+h+[*@#$%^&._\-]*i+t+\b", "shit"),
        (r"\bs+h+[*@#$%^&._\-]+t+\b", "shit"),
        (r"\bsh[*@#$%^&._\-]{1,4}t\b", "shit"),
        (r"\bsht\b", "shit"),

        (r"\bb+i+[*@#$%^&._\-]*t+c+h+\b", "bitch"),
        (r"\bb+[*@#$%^&._\-]+t+c+h+\b", "bitch"),
        (r"\bb[*@#$%^&._\-]{1,4}tch\b", "bitch"),

        (r"\ba+s+s+[*@#$%^&._\-]*h+o+l+e+\b", "asshole"),
        (r"\ba+r+s+e+[*@#$%^&._\-]*h+o+l+e+\b", "arsehole"),
        (r"\ba[*@#$%^&._\-]{1,4}shole\b", "asshole"),

        (r"\bd+a+m+n+\b", "damn"),
        (r"\bd+a+m+m+i+t+\b", "dammit"),
        (r"\bd+i+c+k+\b", "dick"),
        (r"\bd[*@#$%^&._\-]{1,4}ck\b", "dick"),
        (r"\bc+o+c+k+\b", "cock"),
        (r"\bp+u+s+s+y+\b", "pussy"),
        (r"\bc+u+n+t+\b", "cunt"),
        (r"\bc[*@#$%^&._\-]{1,4}nt\b", "cunt"),
        (r"\bm+o+t+h+e+r+f+u+c+k+e+r+\b", "motherfucker"),
        (r"\bm+o+t+h+e+r+[*@#$%^&._\-]*f+u+c+k+e+r+\b", "motherfucker"),
        (r"\bb+a+s+t+a+r+d+\b", "bastard"),
        (r"\bh+e+l+l+\b", "hell"),
        (r"\bg+o+d\s*d+a+m+n?\b", "goddamn"),
        (r"\bd+a+m+n\s*i+t\b", "dammit"),
    ]

    for pattern, repl in replacements:
        result = re.sub(pattern, repl, result, flags=re.IGNORECASE)

    result = re.sub(r"\s{2,}", " ", result)
    result = re.sub(r"\s+([?!.,…])", r"\1", result)
    return result.strip()

_LIVE_SLOT_BY_KEY: Dict[str, int] = {}
_LIVE_SLOT_LOCK = threading.Lock()

_LIVE_SEQ_LOCK = threading.Lock()
_LIVE_SEQ_STATE: Dict[str, dict] = {}

def _live_seq_state(d: str) -> dict:
    st = _LIVE_SEQ_STATE.get(d)
    if st is None:
        _next = 1
        try:
            while os.path.isfile(os.path.join(d, f"live_{_next:04d}.jpg")):
                _next += 1
        except Exception:
            pass
        st = {"next": _next, "pending": {}}
        _LIVE_SEQ_STATE[d] = st
    return st

def _live_seq_reset() -> None:
    try:
        with _LIVE_SEQ_LOCK:
            _LIVE_SEQ_STATE.clear()
    except Exception:
        pass

def _live_seq_flush() -> None:
    try:
        with _LIVE_SEQ_LOCK:
            for d, st in list(_LIVE_SEQ_STATE.items()):
                if not st["pending"]:
                    continue
                _mx = st["next"]
                for _slot in sorted(st["pending"].keys()):
                    _pl = st["pending"].pop(_slot)
                    _img = _live_payload_load(_pl)
                    if _img is not None:
                        _write_live_now(_img, d, _slot, _pl.get("key"),
                                        bool(_pl.get("slot_new")),
                                        bool(_pl.get("dbg")))
                    _mx = max(_mx, _slot + 1)
                st["pending"] = {}
                st["next"] = _mx
    except Exception:
        pass

def _live_payload_load(pl: dict):
    try:
        if pl.get("kind") == "path":
            return cv2.imread(pl["data"])
        _buf = pl.get("data")
        if _buf is not None:
            return cv2.imdecode(_buf, cv2.IMREAD_COLOR)
    except Exception:
        pass
    return None

def _write_live_now(img, d: str, slot: int, key, slot_new: bool,
                    dbg: bool) -> None:
    _ovl = getattr(img, "ovl", None)
    _base = getattr(img, "base", None)
    _sent = os.path.join(d, ".count")
    try:
        with open(_sent, encoding="utf-8") as f:
            n = int(f.read().strip() or "0")
    except Exception:
        n = 0
    h, w = img.shape[:2]
    tw = 900
    _sc = 1.0
    if w > tw:
        _sc = float(tw) / float(w)
        img = cv2.resize(img, (tw, max(1, round(h * tw / w))),
                         interpolation=cv2.INTER_AREA)
    out_name = os.path.join(d, f"live_{slot:04d}.jpg")
    _first_write = not os.path.isfile(out_name)
    temp = os.path.join(d, f".page_{slot:04d}.tmp.jpg")
    try:
        from PIL import Image as _PILImage
        _PILImage.fromarray(
            cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        ).save(temp, format="JPEG", quality=80,
               optimize=True, progressive=True)
    except Exception:
        if not cv2.imwrite(temp, img, [cv2.IMWRITE_JPEG_QUALITY, 80]):
            return
    os.replace(temp, out_name)
    if dbg and _ovl is not None and _base is not None:
        try:
            import json as _json
            _bimg = _base
            if _bimg.shape[1] != img.shape[1]:
                _bimg = cv2.resize(
                    _base, (img.shape[1],
                            max(1, round(_base.shape[0] * _sc))),
                    interpolation=cv2.INTER_AREA)
            cv2.imwrite(os.path.join(d, f"live_{slot:04d}_base.jpg"),
                        _bimg, [cv2.IMWRITE_JPEG_QUALITY, 86])
            _oj = {
                "size": [int(img.shape[1]), int(img.shape[0])],
                "det": [[round(float(v) * _sc, 1) for v in b[:4]]
                        + [str(b[4] if len(b) > 4 else "")]
                        for b in (_ovl.get("det") or [])],
                "pdet": [[[round(float(x) * _sc, 1),
                           round(float(y) * _sc, 1)] for x, y in q]
                         for q in (_ovl.get("pdet") or [])],
                "rec": [[round(float(v) * _sc, 1) for v in r[:4]]
                        + [str(v) for v in r[4:]]
                        for r in (_ovl.get("rec") or [])],
            }
            with open(os.path.join(d, f"live_{slot:04d}.json"), "w",
                      encoding="utf-8") as f:
                _json.dump(_oj, f, ensure_ascii=False)
        except Exception:
            pass
    with open(_sent, "w", encoding="utf-8") as f:
        f.write(str(max(n, slot)))
    try:
        with open(os.path.join(d, "mtimes.txt"), "a", encoding="utf-8") as f:
            f.write(f"{slot} {int(time.time() * 1000)}\n")
    except Exception:
        pass
    if not dbg and (key is None or slot_new or _first_write):
        print(f"[*] صفحهٔ {slot} آماده شد", flush=True)

class _DebugPageVis(np.ndarray):
    ovl = None
    base = None


def _live_dump(src, dbg: bool = False, key: Optional[str] = None,
               slot: Optional[int] = None) -> None:
    d = (os.environ.get("MANGA_LIVE_DEBUG_DIR" if dbg else "MANGA_LIVE_DIR")
         or "").strip()
    if not d:
        return
    try:
        if isinstance(src, str):
            img = cv2.imread(src)
        elif isinstance(src, np.ndarray):
            img = src
        else:
            img = None
        if img is None:
            return
        os.makedirs(d, exist_ok=True)
        slot_new = False
        if slot is None and key is not None:
            with _LIVE_SLOT_LOCK:
                slot = _LIVE_SLOT_BY_KEY.get(key)
                if slot is None:
                    try:
                        with open(os.path.join(d, ".count"), encoding="utf-8") as f:
                            _n = int(f.read().strip() or "0")
                    except Exception:
                        _n = 0
                    slot = _n + 1
                    _LIVE_SLOT_BY_KEY[key] = slot
                    slot_new = True
        if slot is None:
            try:
                with open(os.path.join(d, ".count"), encoding="utf-8") as f:
                    n = int(f.read().strip() or "0")
            except Exception:
                n = 0
            n += 1
            slot = n
            slot_new = True
        st = _live_seq_state(d)
        with _LIVE_SEQ_LOCK:
            if int(slot) < int(st["next"]):
                _write_live_now(img, d, int(slot), key, slot_new, dbg)
            else:
                _slot = int(slot)
                _ovl_q = getattr(img, "ovl", None)
                _base_q = getattr(img, "base", None)
                if isinstance(src, str):
                    _pl = {"kind": "path", "data": src, "key": key,
                           "slot_new": slot_new, "dbg": dbg,
                           "ovl": _ovl_q}
                else:
                    try:
                        _ok, _buf = cv2.imencode(
                            ".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 86])
                        _pl = ({"kind": "bytes", "data": _buf, "key": key,
                                "slot_new": slot_new, "dbg": dbg,
                                "ovl": _ovl_q}
                               if _ok else None)
                    except Exception:
                        _pl = None
                if (_pl is not None and dbg and _ovl_q is not None
                        and _base_q is not None):
                    try:
                        _ok2, _bbuf = cv2.imencode(
                            ".jpg", _base_q, [cv2.IMWRITE_JPEG_QUALITY, 86])
                        if _ok2:
                            _pl["base_buf"] = _bbuf
                    except Exception:
                        pass
                if _pl is not None:
                    st["pending"][_slot] = _pl
                while st["next"] in st["pending"]:
                    _pl2 = st["pending"].pop(st["next"])
                    _img2 = _live_payload_load(_pl2)
                    if _img2 is not None:
                        if bool(_pl2.get("dbg")):
                            _ovl2 = _pl2.get("ovl")
                            _bb2 = _pl2.get("base_buf")
                            if _ovl2 is not None and _bb2 is not None:
                                try:
                                    _bs2 = cv2.imdecode(
                                        _bb2, cv2.IMREAD_COLOR)
                                    if _bs2 is not None:
                                        _v2 = _img2.view(_DebugPageVis)
                                        _v2.ovl = _ovl2
                                        _v2.base = _bs2
                                        _img2 = _v2
                                except Exception:
                                    pass
                        _write_live_now(_img2, d, st["next"],
                                        _pl2.get("key"),
                                        bool(_pl2.get("slot_new")),
                                        bool(_pl2.get("dbg")))
                    st["next"] += 1
    except Exception:
        pass

def _live_original(source: str, slot: int) -> None:
    """Keep the exact pre-OCR strip with the live run, including resumed pages."""
    live = (os.environ.get("MANGA_LIVE_DIR") or "").strip()
    if not live:
        return
    import shutil
    import uuid
    folder = os.path.join(live, ".originals")
    dest = os.path.join(folder, "%04d.src" % slot)
    tmp = dest + "." + uuid.uuid4().hex
    try:
        os.makedirs(folder, exist_ok=True)
        try:
            os.link(source, tmp)
        except (OSError, AttributeError):
            shutil.copyfile(source, tmp)
        os.replace(tmp, dest)
    except OSError as exc:
        print(f"[!] ذخیرهٔ اصل صفحهٔ {slot} برای مداد انجام نشد ({exc.errno})")
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def _live_page_dump(out_file: str, key: Optional[str] = None,
                    slot: Optional[int] = None) -> None:
    _live_dump(out_file, dbg=False, key=key, slot=slot)


def _live_total_write(n: int, queue=None) -> None:
    _live_seq_reset()
    for var in ("MANGA_LIVE_DIR", "MANGA_LIVE_DEBUG_DIR"):
        d = (os.environ.get(var) or "").strip()
        if not d:
            continue
        try:
            os.makedirs(d, exist_ok=True)
            path = os.path.join(d, "total.txt")
            with open(path + ".tmp", "w", encoding="utf-8") as f:
                f.write(str(int(n)))
                if queue:
                    f.write("\n%d/%d" % (queue["index"], queue["count"]))
            os.replace(path + ".tmp", path)
        except Exception:
            pass
