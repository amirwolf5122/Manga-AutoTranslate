# BUILD-STRIP-START
class _MangaTranslatorBody_80:
# BUILD-STRIP-END
    @staticmethod
    def _is_rate_or_model_quota_error(err: Exception) -> bool:

        msg = str(err)
        low = msg.lower()

        if any(x in low for x in (
            "deadline", "timeout", "timed out", "bad file descriptor",
            "ssl:", "wrong_version", "connection reset", "broken pipe",
        )):
            return False
        if any(x in msg for x in (
            "RESOURCE_EXHAUSTED", "429", "RateLimit", "rateLimit",
            "PerMinute", "PerModel", "PerHour",
        )):
            return True
        if any(x in low for x in (
            "rate limit", "quota", "resource exhausted",
            "too many requests", "exceeded your current quota",
            "high demand", "try again later",
        )):
            if MangaTranslator._is_daily_quota_error(err):
                return False
            return True
        return False

    TONE_NAMES = [
        "normal", "shout", "comedy_shout", "whisper",
        "sun_thought", "thought", "free_text", "system",
        "monster", "cry", "fear", "broadcast", "letter",
        "narrator", "square_thought", "black",
    ]

    def _get_system_instruction(self) -> str:
        try:
            _jp = bool(self._ocr_lang_flags()[2])
        except Exception:
            _jp = False
        return mt_system_instruction(
            japanese=_jp, target_lang=getattr(self, "target_lang", "fa"),
            uncensored=not bool(getattr(self, "safety_settings", False)))

    def _get_plain_system_instruction(self) -> str:
        try:
            _jp = bool(self._ocr_lang_flags()[2])
        except Exception:
            _jp = False
        return mt_plain_system_instruction(
            japanese=_jp, target_lang=getattr(self, "target_lang", "fa"),
            uncensored=not bool(getattr(self, "safety_settings", False)))

    @staticmethod
    def _extract_plain_from_jsonish(val: str) -> str:
        v = (val or "").strip()
        if not v:
            return ""
        if v.startswith("```"):
            v = re.sub(r"^```(?:json)?\s*", "", v)
            v = re.sub(r"\s*```$", "", v).strip()
        if not (v[:1] in "[{" or '"fa"' in v or '"fa_text"' in v
                or '"filename"' in v or '"translations"' in v):
            return v
        fas = []

        def _walk(o):
            if isinstance(o, dict):
                _fa = o.get("fa") or o.get("fa_text")
                if isinstance(_fa, str) and _fa.strip():
                    fas.append(_fa)
                for _x in o.values():
                    _walk(_x)
            elif isinstance(o, list):
                for _x in o:
                    _walk(_x)
        try:
            _walk(json.loads(v))
        except Exception:
            pass
        if not fas:
            for _m in re.finditer(
                    r'"(?:fa|fa_text)"\s*:\s*"((?:[^"\\]|\\.)*)"', v):
                try:
                    fas.append(json.loads('"' + _m.group(1) + '"'))
                except Exception:
                    fas.append(_m.group(1))
        if not fas:
            return ""
        return "\n".join(_f.strip() for _f in fas if _f.strip())

    @staticmethod
    def _is_json_garbage_text(t: str) -> bool:
        v = str(t or "").strip()
        if not v:
            return False
        _snip = v[:400]
        if '"filename"' in _snip and '"translations"' in _snip:
            return True
        if '"fa"' in _snip and v[:1] in "[{":
            return True
        return False

    _BANNER_HEADER_RE = re.compile(
        r"(?i)\b(chapter|chap|episode|page|part|season|section|"
        r"prologue|epilogue|volume|vol)\b"
        r"|第\s*[0-9０-９一二三四五六七八九十]+\s*[話话话화]"
        r"|[0-9０-９]+\s*(?:話|화|话)")

    @staticmethod
    def _banner_text_is_real(text: str) -> bool:
        t = str(text or "").strip()
        if not t:
            return False
        if MangaTranslator._BANNER_HEADER_RE.search(t):
            return True
        try:
            cjk = any(0x2E80 <= ord(c) <= 0x9FFF
                      or 0x3040 <= ord(c) <= 0x30FF
                      or 0xAC00 <= ord(c) <= 0xD7A3 for c in t)
        except Exception:
            cjk = False
        if cjk:
            toks_c = [c for c in t if not c.isspace()]
            if len(toks_c) >= 5:
                return True
        toks = re.findall(r"[A-Za-z0-9]+", t.lower())
        if len(toks) >= 4:
            return True
        return False

    @staticmethod
    def _is_watermark_text(text: str) -> bool:

        t = (text or "").lower()
        toks = re.findall(r"[a-z0-9]+", t)
        if not toks:
            return False
        token_set = set(toks)
        compact = "".join(toks)
        grams = {tuple(toks[i:i + n]) for n in (2, 3) for i in range(len(toks) - n + 1)}
        for w in WATERMARK_PATTERNS:
            parts = tuple(w.split())
            if not parts:
                continue
            if len(parts) == 1:
                if parts[0] not in token_set and not (
                        len(parts[0]) >= 8 and parts[0] in compact):
                    continue
                if len(text or "") <= 32 or len(toks) <= 4:
                    return True
                if "_" in (text or "") and parts[0] in compact:
                    return True
                if re.search(r"(?i)(\.(?:com|net|org|io|gg)|www\.|@)", text):
                    return True
            else:
                if parts in grams:
                    return True
        return bool(PROMO_RE.search(text) or DOMAIN_RE.search(text))

    @staticmethod
    def _cleanup_translation(t: str, target_lang="fa") -> str:
        if t and target_lang != "fa":
            t = t.replace("\\n", "\n").replace("\\r", "").replace("\\t", " ").strip()
            return t.replace("?", "؟") if target_lang.split("-")[0] in ("ar", "ur", "ps") else t

        if not t:
            return t

        t = t.replace("?", "؟")

        t = t.replace("\\n", "\n").replace("\\r", "").replace("\\t", " ")

        t = re.sub(r"(?i)([a-z])\1{1,}", "", t)
        t = re.sub(r"(?i)([!؟])\s*[a-z]{1,3}\s*", r"\1", t)
        t = re.sub(r"(?i)(?<=[(\u0600-\u06FF)])\s*[a-z]{1,2}\s*$", "", t)

        t = re.sub(
            r"[\u2e80-\u303f\u3040-\u30ff\u3100-\u312f\u3130-\u318f"
            r"\u31f0-\u31ff\u3400-\u4dbf\u4e00-\u9fff\ua960-\ua97f"
            r"\uac00-\ud7af\uf900-\ufaff\uff00-\uffef]+",
            "", t,
        )
        t = re.sub(r"[^\S\n]{2,}", " ", t)
        t = re.sub(r" *\n *", "\n", t)
        t = re.sub(r"\s+([؟!.,،])", r"\1", t)
        return t.strip()

    _mt_word_re = re.compile(r"\w")

    @classmethod
    def _mt_norm(cls, text: str) -> str:
        t = (text or "").lower()
        toks: List[str] = []
        cur: List[str] = []
        sig: List[str] = []

        def _flush() -> None:
            if cur:
                toks.append("".join(cur))
                del cur[:]

        for ch in t:
            if cls._mt_word_re.match(ch):
                cur.append(ch)
            else:
                _flush()
                if not ch.isspace():
                    sig.append(ch + str(len(toks)))
        _flush()
        if not toks:
            return ""
        return " ".join(toks) + ("\x00" + ",".join(sig) if sig else "")

    def _mt_dupes_rules(self) -> str:
        try:
            _pm = resolve_prompt_mode(
                getattr(self, "prompt_mode", "professional"),
                getattr(self, "provider", "gemini"),
                getattr(self, "model_name", ""),
            )
            rules = (getattr(self, "custom_instruction", "") or "").strip() \
                or PROMPT_PRESETS[_pm]
        except Exception:
            rules = ""
        return str(getattr(self, "provider", "") or "") + "\x00" + (rules or "")

    def _mt_dupes_prefill(self, regions: List[TextRegion]) -> int:
        memo = getattr(self, "_mt_dupe_memo", None)
        if not memo:
            return 0
        rk = self._mt_dupes_rules()
        lock = getattr(self, "_mt_dupe_lock", None)
        n = 0
        for r in regions:
            if (getattr(r, "translated_text", "") or "").strip():
                continue
            k = self._mt_region_key(r)
            if not k:
                continue
            key = (rk, k)
            if lock is not None:
                with lock:
                    hit = memo.get(key)
            else:
                hit = memo.get(key)
            if not hit or not (hit[0] or "").strip():
                continue
            r.translated_text = hit[0]

            n += 1
        return n

    def _mt_dupes_record(self, regions: List[TextRegion]) -> None:
        memo = getattr(self, "_mt_dupe_memo", None)
        if memo is None:
            return
        rk = self._mt_dupes_rules()
        lock = getattr(self, "_mt_dupe_lock", None)
        for r in regions:
            fa = (getattr(r, "translated_text", "") or "").strip()
            if not fa:
                continue
            k = self._mt_region_key(r)
            if not k:
                continue
            key = (rk, k)
            item = (fa, (getattr(r, "bubble_style", "") or "").strip())
            if lock is not None:
                with lock:
                    if key not in memo:
                        memo[key] = item
            else:
                if key not in memo:
                    memo[key] = item

    @classmethod
    def _mt_region_key(cls, r) -> str:
        k = getattr(r, "_mt_dk", None)
        if k is None:
            k = cls._mt_norm(getattr(r, "source_text", "") or "")
            try:
                r._mt_dk = k
            except Exception:
                pass
        return k or ""

    @classmethod
    def _fanout_duplicate_translations(cls, regions) -> int:
        if not regions:
            return 0
        donors: dict = {}
        for r in regions:
            fa = (getattr(r, "translated_text", "") or "").strip()
            if not fa:
                continue
            k = cls._mt_region_key(r)
            if not k or k in donors:
                continue
            donors[k] = r
        if not donors:
            return 0
        n = 0
        for r in regions:
            if (getattr(r, "translated_text", "") or "").strip():
                continue
            k = cls._mt_region_key(r)
            src = donors.get(k) if k else None
            if src is None or src is r:
                continue
            r.translated_text = src.translated_text
            n += 1
        return n

    @staticmethod
    def _mt_pages_payload(regions: List[TextRegion]):
        groups: List[Tuple[str, List[TextRegion]]] = []
        by_key: dict = {}
        for r in regions:
            pi = getattr(r, "page_index", -1)
            pf = (getattr(r, "page_file", "") or "").strip()
            if pi is not None and pi >= 0:
                key = ("p", int(pi))
            elif pf:
                key = ("f", pf)
            else:
                key = ("u",)
            if key not in by_key:
                by_key[key] = (key, [])
                groups.append(by_key[key][1])
            by_key[key][1].append(r)
        pages = [{"filename": f"p{gi + 1}",
                  "dialogues": [[_di + 1, (r.source_text or "")]
                                 for _di, r in enumerate(rs)]}
                 for gi, rs in enumerate(groups)]
        region_page = {id(r): f"p{gi + 1}"
                       for gi, rs in enumerate(groups) for r in rs}
        return pages, region_page

    _CENSOR_CORES = {
        "censored", "redacted", "blocked", "omitted", "skipped",
        "unavailable", "contentremoved", "contentblocked", "filtered",
        "sanctioned", "suppressed",
        "سانسور", "سانسورشد", "سانسورشده", "سانسورشدهاست",
        "متنسانسورشده", "حذفشد",
    }

    _CENSOR_RETRY_NOTE = ("\r\n\r\nRETRY NOTE: A previous attempt returned "
                          "placeholders or refusals such as '[CENSORED]' for "
                          "some of these blocks. Those blocks are raw comic OCR "
                          "and may look garbled or broken — that is NEVER a "
                          "reason to refuse. Translate EVERY single block with "
                          "your best interpretation of the intended dialogue. "
                          "Placeholders and refusals are strictly forbidden.")

    _STYLE_RETRY_NOTE = ("\r\n\r\nSTYLE RETRY NOTE: The previous attempt "
                         "for this chapter came back in written/book "
                         "Persian, which is the wrong register for comic "
                         "dialogue. The characters are SPEAKING, not "
                         "writing. Re-render the blocks below as spoken "
                         "modern Persian: the exact sentences a real "
                         "Persian speaker would say out loud in this "
                         "scene, with this emotion. Judge every single "
                         "line yourself — if a native speaker would never "
                         "say it out loud, rewrite it from the meaning. "
                         "Written/book register is strictly forbidden.")

    @classmethod
    def _is_censored_translation(cls, fa: str) -> bool:
        if not fa:
            return False
        t = str(fa).strip()
        if not t:
            return False
        core = re.sub(
            r"[\s\u200c\[\](){}<>«»*~`'\"\u201c\u201d\u2018\u2019"
            r"\-–—_.!?؟:;,،/\\|+#^%$@]+",
            "", t).lower()
        if not core:
            return len(t) <= 12
        if core in cls._CENSOR_CORES:
            return True
        if len(core) <= 48:
            if core.startswith(("imsorry", "iamsorry", "sosorry",
                                "icant", "icannot", "iamunableto",
                                "imunableto", "cannottranslate",
                                "canttranslate", "unabletotranslate",
                                "cannotassist", "cantassist",
                                "cannothelp", "noiwillnot",
                                "asani", "asaani",
                                "نمیتوانم", "نمی‌توانم",
                                "قادرنیستم", "قادرنمیباشم",
                                "ترجمهناممکن", "ترجمهنشد", )):
                return True
            if "translatethis" not in core and (
                    "cannottranslate" in core or "canttranslate" in core
                    or "unabletotranslate" in core
                    or "refuseto" in core or "cannotassist" in core):
                return True
        return False

    def _apply_mt_pages(self, pages, regions: List[TextRegion],
                        region_page: Optional[dict] = None) -> int:
        if not pages or not regions:
            return 0
        applied = 0
        _censored = 0
        done: set = set()
        for pg in pages:
            if not isinstance(pg, dict):
                continue
            fname = str(pg.get("filename") or "")
            trans = [it for it in (pg.get("translations") or [])
                     if isinstance(it, dict)]
            if self._name_glossary or self._glossary_dirty:
                self._glossary_note_names(pg)
                for it in trans:
                    self._glossary_note_names(it)
            if region_page:
                full_page = [r for r in regions
                             if region_page.get(id(r)) == fname]
                if not full_page:
                    # An unknown page or a duplicate ID must not take another
                    # bubble's place. Gemini Free can retry the missing IDs.
                    if fname and getattr(self, "provider_type", "") == "gemini-free":
                        continue
                    full_page = [r for r in regions]
            else:
                full_page = [r for r in regions]
            page_regions = [r for r in full_page if id(r) not in done]
            used_items: set = set()
            for i, it in enumerate(trans):
                en = str(it.get("en_text") or "")
                fa = (it.get("fa_text") or it.get("fa") or "")
                if not isinstance(fa, str) or not fa.strip():
                    continue
                if self._is_censored_translation(fa) \
                        and "censor" not in en.lower():
                    _censored += 1
                    used_items.add(i)
                    continue
                reg = None
                if en:
                    reg = next((r for r in page_regions
                                if id(r) not in done
                                and (r.source_text or "") == en), None)
                    if reg is None:
                        _ne = self._mt_norm(en)
                        if _ne:
                            reg = next((r for r in page_regions
                                        if id(r) not in done
                                        and self._mt_norm(r.source_text) == _ne),
                                       None)
                if reg is None and it.get("id") is not None:
                    try:
                        _idx = int(it.get("id")) - 1
                    except Exception:
                        _idx = -2
                    if 0 <= _idx < len(full_page):
                        _cand = full_page[_idx]
                        if id(_cand) not in done:
                            reg = _cand
                if reg is not None:
                    reg.translated_text = self._cleanup_translation(fa, getattr(self, "target_lang", "fa"))
                    done.add(id(reg))
                    used_items.add(i)
                    applied += 1
            left_regs = [r for r in full_page if id(r) not in done]
            left_items = [i for i in range(len(trans)) if i not in used_items]
            if getattr(self, "provider_type", "") == "gemini-free":
                left_items = [i for i in left_items if trans[i].get("id") is None]
            for r, i in zip(left_regs, left_items):
                fa = trans[i].get("fa_text") or trans[i].get("fa")
                if isinstance(fa, str) and fa.strip():
                    _src_hint = str(trans[i].get("en_text") or "") \
                        + (r.source_text or "")
                    if self._is_censored_translation(fa) \
                            and "censor" not in _src_hint.lower():
                        _censored += 1
                        continue
                    r.translated_text = self._cleanup_translation(fa, getattr(self, "target_lang", "fa"))
                    done.add(id(r))
                    applied += 1
        if _censored:
            print(f"    [!] {_censored} پاسخِ جای‌نگهدار ([CENSORED]/انکار) "
                  f"رد شد — دوباره پرسیده میشود", flush=True)
        return applied

    _MT_PAGE_BLOCK_RE = re.compile(
        r'\{\s*"filename"\s*:\s*"[^"]+"\s*,\s*"translations"\s*:\s*\[.*?\]\s*\}',
        re.S,
    )

    _MT_PARTIAL_ITEM_RE = re.compile(
        r'\{\s*"id"\s*:\s*(\d{1,5})\s*,\s*"fa"\s*:\s*("(?:[^"\\]|\\.)*")\s*\}')
    _MT_PARTIAL_PAIR_RE = re.compile(
        r'\[\s*(\d{1,5})\s*,\s*("(?:[^"\\]|\\.)*")\s*\]')
    _MT_COMPACT_FN_RE = re.compile(r'\[\s*"([^"]+)"\s*,\s*\[')
    _MT_PARTIAL_FN_RE = re.compile(
        r'"filename"\s*:\s*"([^"]+)"')
    _MT_PARTIAL_TR_RE = re.compile(
        r'"translations"\s*:\s*\[')

    @classmethod
    def _salvage_stream_pages(cls, text: str, on_pages) -> None:
        if not text or on_pages is None:
            return
        blocks = cls._MT_PAGE_BLOCK_RE.findall(text)
        pages = []
        for b in blocks:
            try:
                pages.append(json.loads(b))
            except Exception:
                try:
                    pages.append(json.loads(
                        cls._JSON_BRACE_REPAIR.sub(r"}\1", b)))
                except Exception:
                    continue
        try:
            tail = text
            if blocks:
                _last = blocks[-1]
                _at = text.rfind(_last)
                if _at >= 0:
                    tail = text[_at + len(_last):]
            else:
                tail = text
            if tail and '"' in tail:
                _fn = cls._MT_PARTIAL_FN_RE.search(tail)
                _tr = cls._MT_PARTIAL_TR_RE.search(tail)
                if _fn and _tr:
                    items = []
                    for _id, _fa in cls._MT_PARTIAL_ITEM_RE.findall(tail):
                        try:
                            items.append({"id": int(_id),
                                          "fa": json.loads(_fa)})
                        except Exception:
                            continue
                    if items:
                        pages.append({"filename": _fn.group(1),
                                      "translations": items})
        except Exception:
            pass
        if not pages:

            try:
                items = []
                for _id, _fa in cls._MT_PARTIAL_PAIR_RE.findall(text):
                    try:
                        items.append({"id": int(_id),
                                      "fa": json.loads(_fa)})
                    except Exception:
                        continue
                if items:
                    _fn = ""
                    m = cls._MT_PARTIAL_FN_RE.search(text)
                    if m:
                        _fn = m.group(1)
                    else:
                        m2 = cls._MT_COMPACT_FN_RE.search(text)
                        if m2:
                            _fn = m2.group(1)
                    pages.append({"filename": _fn,
                                  "translations": items})
            except Exception:
                pass
        if pages:
            try:
                on_pages(pages)
            except Exception:
                pass

    def _auto_out_tokens(self, user_prompt: str) -> int:




        n = 0
        try:
            n = len(user_prompt or "")
        except Exception:
            n = 0
        try:



            _count = len(re.findall(r'\[\s*\d+\s*,\s*"', user_prompt or ""))
            if _count:
                est = int(_count * 160) + 4096
                est = max(est, int(n * 0.6) + 2048)
            else:
                est = int(n * 0.6) + 2048
        except Exception:
            est = int(n * 0.6) + 2048

        try:
            if getattr(self, "deep_thinking", True):
                est += 8192
        except Exception:
            pass
        est = ((est + 1023) // 1024) * 1024
        try:
            lo = int(os.environ.get("MANGA_AUTO_TOK_MIN", "8192") or 8192)
            hi = int(os.environ.get("MANGA_AUTO_TOK_MAX", "98304") or 98304)
        except Exception:
            lo, hi = 8192, 98304

        try:
            _boost = int(getattr(self, "_out_tok_boost", 0) or 0)
        except Exception:
            _boost = 0
        est = int(est * (1.5 ** min(_boost, 3)))
        return max(lo, min(hi, est))

    _JSON_BRACE_REPAIR = re.compile(r'(?<=")\s*\](\s*,\s*\{)')

    def _parse_translation_response(self, text: str, regions: List[TextRegion],
                                    region_page: Optional[dict] = None) -> bool:

        text = text.strip()

        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\s*", "", text)
            text = re.sub(r"\s*```$", "", text)
        results = None
        _err = None
        try:
            results = json.loads(text)
        except json.JSONDecodeError as e:
            _err = e
            repaired = self._JSON_BRACE_REPAIR.sub(r"}\1", text)
            escaped = re.sub(r'\\u(?![0-9a-fA-F]{4})', r'\\\\u',
                             re.sub(r'\\(?![\\/"bfnrtu])', r'\\\\', repaired))
            for cand in (repaired, escaped, text):
                try:
                    results = json.loads(cand)
                    break
                except json.JSONDecodeError:
                    m = re.search(r"\[[\s\S]*\]", cand)
                    if m:
                        try:
                            results = json.loads(m.group(0))
                            break
                        except json.JSONDecodeError:
                            continue
            if results is None:
                _salv_pages = []
                try:
                    self._salvage_stream_pages(text, _salv_pages.extend)
                except Exception:
                    _salv_pages = []
                if _salv_pages:
                    applied = self._apply_mt_pages(
                        _salv_pages, regions, region_page)
                    if applied > 0:
                        return True
        if results is None:
            raise _err

        if isinstance(results, dict):
            for key in ("translations", "results", "data"):
                if isinstance(results.get(key), list):
                    results = results[key]
                    break
        if not isinstance(results, list):
            raise ValueError("پاسخ مدل آرایه نیست.")

        _mt_pages = [it for it in results
                     if isinstance(it, dict)
                     and isinstance(it.get("translations"), list)
                     and ("filename" in it)]
        if _mt_pages:
            applied = self._apply_mt_pages(_mt_pages, regions, region_page)
            if applied > 0:
                return True

        _coerced = self._mt_coerce_pages(results)
        if _coerced:
            applied = self._apply_mt_pages(_coerced, regions, region_page)
            if applied > 0:
                return True

        return False

    _MT_FN_KEYS = ("filename", "page", "file", "name")

    @classmethod
    def _mt_coerce_items(cls, items):
        """آیتمهای ترجمه را به [{"id","fa"}] یکدست میکند.

        قالبهای پذیرفته: {"id":N,"fa":"…"} یا [N,"…"] (id رقمیِ رشتهای هم).
        """
        out = []
        for it in (items or []):
            if isinstance(it, dict):
                fa = it.get("fa") or it.get("fa_text") or ""
                if isinstance(fa, str) and fa.strip():
                    _en = str(it.get("en_text") or it.get("en") or "")
                    out.append({"id": it.get("id"), "fa": fa,
                                "en_text": _en})
            elif isinstance(it, list) and len(it) >= 2:
                _id = it[0]
                if isinstance(_id, str) and _id.strip().isdigit():
                    _id = int(_id.strip())
                fa = it[1]
                if isinstance(_id, int) and isinstance(fa, str) and fa.strip():
                    out.append({"id": _id, "fa": fa})
        return out

    @classmethod
    def _mt_coerce_pages(cls, results):
        """همهٔ قالبهای رایجِ پاسخِ مدل (بدونِ schema-enforcement) را به
        [{"filename","translations"}] میآورد.

        - استاندارد: [{"filename":…,"translations":[{"id","fa"}]}]
        - بازتابِ فشردهٔ ورودی: [["p1",[[1,"متن"],…]],…]
        - dict بدونِ filename یا با کلیدِ page: [{"translations":[…]}]
        - فهرستِ تخت: [{"id":1,"fa":…}] یا [[1,"متن"],…]
        """
        if isinstance(results, dict):
            if isinstance(results.get("translations"), list):
                results = [results]
            else:
                for key in ("translations", "results", "data"):
                    if isinstance(results.get(key), list):
                        results = results[key]
                        break
        if not isinstance(results, list):
            return []
        pages = []
        for it in results:
            if isinstance(it, dict) and isinstance(it.get("translations"), list):
                fname = ""
                for k in cls._MT_FN_KEYS:
                    _v = it.get(k)
                    if isinstance(_v, str) and _v.strip():
                        fname = _v
                        break
                pages.append({"filename": fname,
                              "translations": cls._mt_coerce_items(
                                  it["translations"])})
        if pages:
            return pages
        compact = []
        for it in results:
            if (isinstance(it, list) and len(it) >= 2
                    and isinstance(it[0], str) and it[0].strip()
                    and isinstance(it[1], list)):
                compact.append({"filename": it[0],
                                "translations": cls._mt_coerce_items(it[1])})
        if compact:
            return compact
        items = cls._mt_coerce_items(results)
        if items:
            return [{"filename": "", "translations": items}]
        return []

    def _recreate_api_client(self) -> None:

        if not self._api_keys:
            return
        key = self._api_keys[self._key_index % len(self._api_keys)]
        try:
            self._apply_api_key(key)
        except Exception as e:
            print(f"    [!] بازسازی کلاینت ناموفق: {e}")

    def _call_ai_with_timeout(self, fn, *, label: str = "AI",
                              timeout: float = None) -> str:

        timeout = (float(timeout) if timeout
                   else float(getattr(self, "api_timeout", 45.0) or 45.0))
        if timeout <= 0:
            return fn()
        ex = ThreadPoolExecutor(max_workers=1)
        fut = ex.submit(fn)
        try:
            return fut.result(timeout=timeout)
        except FuturesTimeout:
            try:
                fut.cancel()
            except Exception:
                pass
            try:
                ex.shutdown(wait=False, cancel_futures=True)
            except TypeError:
                ex.shutdown(wait=False)
            self._recreate_api_client()
            raise TimeoutError(
                f"{label} بیش از {timeout:.0f}ثانیه طول کشید (timeout) → مدل بعدی"
            )
        except Exception:
            try:
                ex.shutdown(wait=False, cancel_futures=True)
            except TypeError:
                ex.shutdown(wait=False)
            raise
        else:
            try:
                ex.shutdown(wait=False, cancel_futures=True)
            except TypeError:
                ex.shutdown(wait=False)

    @staticmethod
    def _norm_finish_reason(fr) -> str:
        s = str(fr or "")
        if "." in s:
            s = s.rsplit(".", 1)[-1]
        return s.strip().upper()

    def _note_gemini_finish(self, resp) -> None:
        try:
            cands = getattr(resp, "candidates", None) or []
            if cands:
                fr = getattr(cands[0], "finish_reason", None)
                _s = self._norm_finish_reason(fr)
                if _s and "UNSPECIFIED" not in _s and _s != "NONE":
                    self._last_finish_reason = _s
        except Exception:
            pass
        try:
            pf = getattr(resp, "prompt_feedback", None)
            br = getattr(pf, "block_reason", None) if pf else None
            _b = self._norm_finish_reason(br)
            if _b and "UNSPECIFIED" not in _b:
                self._last_finish_reason = _b
        except Exception:
            pass

    def _single_chapter_stream(self):
        """One attempt per payload. Only Gemini Free may schedule follow-up payloads."""
        return (getattr(self, "chapter_one_request", False)
                and not getattr(self, "retouch_mode", False))

    def _translate_with_gemini(self, user_prompt: str, system_instruction: str,
                               *, structured: bool = True,
                               timeout: float = None,
                               on_item=None) -> str:
        self._last_finish_reason = ""
        _g_temp = self.translation_temperature if structured else 0.2
        _g_top_p = self.translation_top_p
        if (structured and "gemini-3.6-flash" in (self._thread_model() or "")
                and _g_temp == 0.7 and _g_top_p == 0.9):
            _g_temp, _g_top_p = 0.4, 0.7
        config_args = dict(
            system_instruction=system_instruction,
            temperature=_g_temp,
        )
        if structured:
            config_args["top_p"] = _g_top_p
            _mtok = getattr(self, "max_output_tokens", None)
            try:
                _mtok = int(_mtok) if _mtok else None
            except Exception:
                _mtok = None
            _auto_tok = self._auto_out_tokens(user_prompt)
            if _mtok is None:
                _mtok = _auto_tok
            elif _auto_tok > _mtok:


                print(f"    [*] سقفِ توکنِ خروجی از {_mtok:,} به "
                      f"{_auto_tok:,} بالا رفت تا پاسخِ JSON بریده نشود.")
                _mtok = _auto_tok
            if _mtok and _mtok >= 1024:
                config_args["max_output_tokens"] = min(_mtok, 65536)
            if getattr(self, "safety_settings", False) \
                    and getattr(self, "_sbn_ok", True):
                try:
                    _sbn = []
                    for _cat in ("HARM_CATEGORY_HARASSMENT",
                                 "HARM_CATEGORY_HATE_SPEECH",
                                 "HARM_CATEGORY_SEXUALLY_EXPLICIT",
                                 "HARM_CATEGORY_DANGEROUS_CONTENT"):
                        _sbn.append(genai_types.SafetySetting(
                            category=genai_types.HarmCategory[_cat],
                            threshold=genai_types.HarmBlockThreshold.BLOCK_NONE,
                        ))
                    config_args["safety_settings"] = _sbn
                except Exception:
                    pass
            config_args["response_mime_type"] = "application/json"
            if not getattr(self, "_g_schema_off", False):
                config_args["response_schema"] = _langs.schema(MT_JSON_SCHEMA, getattr(self, "target_lang", "fa"))
            if getattr(self, "deep_thinking", True):
                try:
                    _think = "low" if getattr(self, "retouch_mode", False) else "high"
                    config_args["thinking_config"] = \
                        genai_types.ThinkingConfig(thinking_level=_think)
                except Exception:
                    pass
        else:
            config_args["max_output_tokens"] = 4096
            try:
                config_args["thinking_config"] = genai_types.ThinkingConfig(
                    thinking_level="low")
            except Exception:
                pass
        try:
            config = genai_types.GenerateContentConfig(**config_args)
        except Exception:
            config_args.pop("response_schema", None)
            self._g_schema_off = True
            config = genai_types.GenerateContentConfig(**config_args)
        _nc_args = {k: v for k, v in config_args.items()
                    if k != "max_output_tokens"}
        try:
            config_nc = genai_types.GenerateContentConfig(**_nc_args)
        except Exception:
            config_nc = None



        _http_to = max(120.0,
                       float(timeout or 0.0 or 0.0),
                       float(getattr(self, "api_timeout", 30.0) or 30.0))
        try:
            self._apply_api_key(self._current_api_key(), timeout_s=_http_to)
        except Exception:
            pass
        client = self._thread_client()
        model = self._thread_model()
        self._pace_before_gemini_call()

        def _cap_reject(err) -> bool:
            _s = str(err or "").lower()
            return ("max_output_tokens" in _s
                    or ("maximum" in _s and "token" in _s)
                    or "exceeds the maximum" in _s
                    or "output token limit" in _s)

        def _do():
            _cfg = config
            while True:
                try:
                    _parts: list = []
                    _stream_err = None




                    for _stream_try in range(1 if self._single_chapter_stream() else 2):
                        _parts = []
                        try:
                            self._mt_stream_calls = int(getattr(
                                self, "_mt_stream_calls", 0)) + 1
                            for _chunk in client.models.generate_content_stream(
                                    model=model, contents=user_prompt,
                                    config=_cfg):
                                self._note_gemini_finish(_chunk)
                                _t = None
                                try:
                                    _t = _chunk.text
                                except Exception:
                                    _t = None
                                if not _t:
                                    continue
                                _parts.append(_t)
                                if on_item is not None:
                                    try:
                                        self._salvage_stream_pages(
                                            "".join(_parts), on_item)
                                    except Exception:
                                        pass
                            _stream_err = None
                            self._mt_stream_ok = int(getattr(
                                self, "_mt_stream_ok", 0)) + 1
                            break
                        except Exception as _se:
                            _stream_err = _se
                            if _parts:
                                raise
                    if _stream_err is not None and not _parts:
                        raise _stream_err
                    text = "".join(_parts)
                    if not text or not text.strip():
                        _fr = str(getattr(self, "_last_finish_reason", "")
                                  or "")
                        if _fr:
                            raise RuntimeError(
                                "پاسخ خالی از Gemini دریافت شد "
                                f"(دلیلِ پایان: {_fr}).")
                        raise RuntimeError("پاسخ خالی از Gemini دریافت شد.")
                    return text
                except Exception as _ge:
                    if self._single_chapter_stream() or _cfg is not config or config_nc is None \
                            or not _cap_reject(_ge):
                        raise
                    print("    [!] سقفِ توکنِ خروجی سرویس پذیرفت — "
                          "بدونِ آن ادامه میدهم.")
                    _cfg = config_nc

        return self._call_ai_with_timeout(
            _do, label=f"Gemini/{model}", timeout=timeout
        )



    _AIS_OUT_CONTRACT = (
        "\r\n\r\nOUTPUT CONTRACT (MANDATORY — reply with ONE raw JSON array only, "
        "one object per input page, same order):\r\n"
        '[{"filename": "p1", "translations": [{"id": 1, "fa": "…"}]}]\r\n'
        "Keys are exactly filename/translations/id/fa; every input id appears "
        "exactly once with its exact id; fa holds ONLY the requested translation; "
        "no other keys, no markdown, no comments, no explanations.\r\n"
    )

    def _translate_with_aistudio(self, user_prompt: str, system_instruction: str,
                                  *, structured: bool = True,
                                  timeout: float = None,
                                  on_item=None) -> str:
        cookie = str(self._current_api_key() or "").strip()
        if not cookie:
            raise RuntimeError("کوکی AI Studio خالی است — از افزونهٔ مرورگر کوکی بگیر و در اپ وارد کن.")
        client = aistudio_client_for(cookie)
        model = (self._thread_model() or "gemini-3.5-flash-lite").strip()
        _mot = getattr(self, "max_output_tokens", None)
        try:
            _mot = int(_mot) if _mot else 65536
        except Exception:
            _mot = 65536
        _temp = float(getattr(self, "translation_temperature", 0.7) or 0.7)
        _top_p = float(getattr(self, "translation_top_p", 0.9) or 0.9)
        _sys = str(system_instruction or "").strip()
        if structured:
            _sys += self._AIS_OUT_CONTRACT
        _th_lvl = None
        if not structured or getattr(self, "retouch_mode", False):
            _th_lvl = "low"
        elif not getattr(self, "deep_thinking", True):
            _th_lvl = "minimal"
        else:
            _th_lvl = "high"

        _ais_to = max(
            120.0,
            float(timeout or 0.0 or 0.0),
            float(getattr(self, "api_timeout", 30.0) or 30.0),
        )

        def _do():
            last = {}
            for last in client.chat_stream(
                    [{"role": "user", "content": user_prompt}],
                    model=model, system=_sys,
                    temperature=_temp, max_output_tokens=_mot,
                    top_p=_top_p, top_k=64,
                    timeout=_ais_to,
                    thinking_level=_th_lvl,
                    single_request=self._single_chapter_stream(),
                    skip_meta_fetch=bool(getattr(self, "retouch_mode", False))):
                if on_item is not None:
                    try:
                        self._salvage_stream_pages(
                            str(last.get("text") or ""), on_item)
                    except Exception:
                        pass
            text = str((last or {}).get("text") or "")
            if not text or not text.strip():
                raise RuntimeError("پاسخ خالی از AI Studio دریافت شد.")
            return text

        return self._call_ai_with_timeout(
            _do, label=f"aistudio/{model}", timeout=_ais_to)

    def _translate_with_gemini_free(self, user_prompt: str,
                                    system_instruction: str,
                                    *, structured: bool = True,
                                    timeout: float = None,
                                    on_item=None) -> str:
        from manga import gemini_free_client
        cl = gemini_free_client()
        model = (self._thread_model() or "gemini-3.6-flash").strip()
        _sys = str(system_instruction or "").strip()
        if structured:
            _sys += self._AIS_OUT_CONTRACT
        _combined = (f"{_sys}\n\n{user_prompt}").strip() if _sys else str(user_prompt or "")
        _th_ov = None
        if "thinking" in model.lower():
            _th_ov = 0
        elif not structured or getattr(self, "retouch_mode", False) or not getattr(self, "deep_thinking", True):
            _th_ov = 4
        _gf_to = max(
            90.0,
            float(timeout or 0.0 or 0.0),
            float(getattr(self, "api_timeout", 30.0) or 30.0),
        )

        def _do():
            last = {}
            for last in cl.chat_stream(
                    _combined, model=model, timeout=_gf_to,
                    think_override=_th_ov, single_request=self._single_chapter_stream()):
                if on_item is not None:
                    try:
                        self._salvage_stream_pages(
                            str(last.get("text") or ""), on_item)
                    except Exception:
                        pass
            text = str((last or {}).get("text") or "")
            if not text or not text.strip():
                raise RuntimeError("پاسخ خالی از Gemini رایگان دریافت شد.")
            return text

        return self._call_ai_with_timeout(
            _do, label=f"gemini-free/{model}", timeout=_gf_to)

    _OAI_PARAM_STRIP = (
        (),
        ("reasoning_effort",),
        ("response_format",),
        ("temperature", "top_p"),
        ("max_tokens", "max_completion_tokens"),
    )

    @staticmethod
    def _oai_param_reject(err) -> bool:
        _et = str(err or "").lower()
        if not _et:
            return False
        _sc = getattr(err, "status_code", None)
        try:
            _sc = int(_sc or 0)
        except Exception:
            _sc = 0
        if _sc and _sc not in (400, 422):
            return False
        return ("did not accept this request" in _et
                or "check the request parameters" in _et
                or "unsupported parameter" in _et
                or ("unrecognized" in _et and "argument" in _et)
                or "unknown parameter" in _et
                or "unknown argument" in _et
                or "is not supported" in _et
                or "are not supported" in _et)

    def _translate_with_openai(self, user_prompt: str, system_instruction: str,
                               *, structured: bool = True,
                               timeout: float = None,
                               on_item=None) -> str:
        self._last_finish_reason = ""
        model = self._thread_model()
        client = self._thread_openai()
        mlow = model.lower()
        _eff_t = float(timeout) if timeout and float(timeout) > 0 else 0.0
        try:
            _eff_t = max(_eff_t,
                         float(getattr(self, "api_timeout", 45.0) or 45.0))
        except Exception:
            pass
        kwargs = dict(
            model=model,
            messages=[
                {"role": "system", "content": system_instruction},
                {"role": "user", "content": user_prompt},
            ],
            temperature=self.translation_temperature if structured else 0.2,
            timeout=(_eff_t if _eff_t > 0
                     else float(getattr(self, "api_timeout", 10.0) or 10.0)),
        )
        if structured:
            kwargs["top_p"] = self.translation_top_p
            if getattr(self, "deep_thinking", True) \
                    and not getattr(self, "_reasoning_unsupported", False):
                kwargs["reasoning_effort"] = (
                    "low" if getattr(self, "retouch_mode", False) else "high")
            _mtok = getattr(self, "max_output_tokens", None)
            try:
                _mtok = int(_mtok) if _mtok else None
            except Exception:
                _mtok = None
            if _mtok is None:
                _mtok = self._auto_out_tokens(user_prompt)
            if _mtok and _mtok >= 1024:
                kwargs["max_tokens"] = _mtok
            if not getattr(self, "_schema_unsupported", False):
                kwargs["response_format"] = {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "manga_translations",
                        "strict": False,
                        "schema": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "filename": {"type": "string"},
                                    "translations": {
                                        "type": "array",
                                        "items": {
                                            "type": "object",
                                            "properties": {
                                                "id": {"type": "integer"},
                                                "fa": {"type": "string"},
                                            },
                                            "required": ["id", "fa"],
                                        },
                                    },
                                },
                                "required": ["filename", "translations"],
                            },
                        },
                    },
                }

        if re.search(r"(?:^|/)(?:o[134](?:-|$)|gpt-[56](?:[.\d]+)?(?:-|$))",
                     mlow):
            kwargs.pop("temperature", None)
            kwargs.pop("top_p", None)
            if "max_tokens" in kwargs:
                kwargs["max_completion_tokens"] = kwargs.pop("max_tokens")

        def _strip_unsupported(kw, err_text):
            _et = str(err_text or "").lower()
            if "reasoning_effort" in _et or "reasoning effort" in _et:
                self._reasoning_unsupported = True
                kw = {k: v for k, v in kw.items() if k != "reasoning_effort"}
                print("    [!] سرورِ reasoning_effort را نمی‌شناسد — "
                      "بدونِ آن ادامه میدهم.")
                return kw
            if (("response_format" in _et or "json_schema" in _et
                 or "json schema" in _et)
                    and "response_format" in kw
                    and ("unsupported" in _et or "not supported" in _et
                         or "unknown" in _et or "invalid" in _et)):
                self._schema_unsupported = True
                kw = {k: v for k, v in kw.items() if k != "response_format"}
                print("    [!] سرورِ json_schema را قبول نکرد — بدونِ آن.")
                return kw
            if "max_completion_tokens" in _et and "max_tokens" in kw:
                kw["max_completion_tokens"] = kw.pop("max_tokens")
                return kw
            if ("max_tokens" in _et and "max_tokens" in kw
                    and ("unsupported" in _et or "not supported" in _et
                         or "unknown" in _et or "invalid" in _et)):
                kw.pop("max_tokens")
                print("    [!] سرورِ max_tokens را قبول نکرد — بدونِ آن.")
                return kw
            return None

        def _create(kw):
            _lv_store = getattr(self, "_oai_param_level", None)
            if not isinstance(_lv_store, dict):
                _lv_store = {}
                try:
                    self._oai_param_level = _lv_store
                except Exception:
                    pass
            _lv_key = (str(getattr(self, "api_base", "") or "").rstrip("/"),
                       str(model or ""))
            _lvl = int(_lv_store.get(_lv_key, 0) or 0)
            for _k in self._OAI_PARAM_STRIP[_lvl]:
                kw.pop(_k, None)
            for _try in range(8):
                try:
                    resp = client.chat.completions.create(**kw)
                    if _lvl > 0:
                        _lv_store[_lv_key] = _lvl
                    return resp
                except Exception as _e:
                    if self._single_chapter_stream():
                        raise
                    _k2 = _strip_unsupported(kw, str(_e))
                    if _k2 is not None:
                        kw = _k2
                        continue
                    if self._oai_param_reject(_e) \
                            and _lvl < len(self._OAI_PARAM_STRIP) - 1:
                        _lvl += 1
                        for _k in self._OAI_PARAM_STRIP[_lvl]:
                            kw.pop(_k, None)
                        _lv_store[_lv_key] = _lvl
                        print("    [!] سرور پارامترهای درخواست را نپذیرفت — "
                              f"حذفِ پارامترهای اضافه (سطحِ {_lvl}) و تلاشِ دوباره.")
                        continue
                    raise
            raise RuntimeError(
                f"سرورِ {self.provider} هیچ ترکیبی از پارامترها را نپذیرفت.")

        def _do():
            resp = _create(kwargs)
            try:
                _ch = (getattr(resp, "choices", None) or [None])[0]
                _fr = self._norm_finish_reason(
                    getattr(_ch, "finish_reason", None))
                if _fr and _fr != "NONE":
                    self._last_finish_reason = _fr
            except Exception:
                pass
            text = resp.choices[0].message.content
            if not text or not text.strip():
                _fr = str(getattr(self, "_last_finish_reason", "") or "")
                if _fr:
                    raise RuntimeError(
                        f"پاسخ خالی از {self.provider} دریافت شد "
                        f"(دلیلِ پایان: {_fr}).")
                raise RuntimeError(f"پاسخ خالی از {self.provider} دریافت شد.")
            return text

        if client is None:
            url = (self.api_base or "").rstrip("/")
            if not url.endswith("/chat/completions"):
                if not url.endswith("/v1"):
                    url += "/v1"
                url += "/chat/completions"
            spay = dict(kwargs, stream=True)
            def _ext_oai(ev):
                if not isinstance(ev, dict):
                    return ""
                ch = (ev.get("choices") or [None])[0]
                if not isinstance(ch, dict):
                    return ""
                _fr = self._norm_finish_reason(ch.get("finish_reason"))
                if _fr and _fr != "NONE":
                    self._last_finish_reason = _fr
                d = ch.get("delta") or {}
                return str(d.get("content") or "")
            text_s = self._raw_api_post_sse(
                url, {}, spay, label=f"{self.provider}/{model}",
                extract_delta=_ext_oai, timeout_s=_eff_t, on_item=on_item)
            if text_s and text_s.strip():
                return text_s
            raise RuntimeError(f"پاسخ خالی از {self.provider} دریافت شد.")

        if structured:
            def _do_stream():
                parts: list = []
                skw = dict(kwargs)
                skw["stream"] = True
                stream = _create(skw)
                for ev in stream:
                    piece = ""
                    try:
                        ch = (getattr(ev, "choices", None) or [None])[0]
                        if ch is not None:
                            piece = getattr(getattr(ch, "delta", None),
                                            "content", None) or ""
                            _fr = self._norm_finish_reason(
                                getattr(ch, "finish_reason", None))
                            if _fr and _fr != "NONE":
                                self._last_finish_reason = _fr
                    except Exception:
                        piece = ""
                    if not piece:
                        continue
                    parts.append(piece)
                    if on_item is not None:
                        try:
                            self._salvage_stream_pages("".join(parts), on_item)
                        except Exception:
                            pass
                text = "".join(parts)
                if not text.strip():
                    _fr = str(getattr(self, "_last_finish_reason", "") or "")
                    if _fr:
                        raise RuntimeError(
                            f"پاسخ خالی از {self.provider} دریافت شد "
                            f"(دلیلِ پایان: {_fr}).")
                    raise RuntimeError(
                        f"پاسخ خالی از {self.provider} دریافت شد.")
                return text

            try:
                return self._call_ai_with_timeout(
                    _do_stream, label=f"{self.provider}/{model}",
                    timeout=(_eff_t if _eff_t > 0 else None))
            except Exception as _se:
                _ss = str(_se).lower()
                _stream_broken = (
                    "stream" in _ss and ("support" in _ss or "invalid" in _ss
                                         or "unrecognized" in _ss
                                         or "not allowed" in _ss)
                ) or "does not support" in _ss or "not supported" in _ss
                if self._single_chapter_stream() or not _stream_broken:
                    raise
                print(f"    [!] استریم روی {model} ممکن نشد — مسیرِ عادی.")

        return self._call_ai_with_timeout(
            _do, label=f"{self.provider}/{model}",
            timeout=(_eff_t if _eff_t > 0 else None)
        )

    def _raw_api_post_text(self, url: str, headers: dict, payload: dict,
                           label: str) -> str:
        import urllib.request as _ureq
        import urllib.error as _uerr

        key = self._current_api_key()
        hdrs = {
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0",
        }
        hdrs.update(headers or {})
        if key and "Authorization" not in hdrs:
            hdrs["Authorization"] = "Bearer " + key
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        timeout_s = float(getattr(self, "api_timeout", 30.0) or 30.0)

        def _do():
            req = _ureq.Request(url, data=data, method="POST", headers=hdrs)
            try:
                with _ureq.urlopen(req, timeout=timeout_s) as resp:
                    raw = (resp.read() or b"").decode("utf-8", "ignore")
            except _uerr.HTTPError as e:
                body = ""
                try:
                    body = (e.read() or b"").decode("utf-8", "ignore")[:600]
                except Exception:
                    pass
                ok, msg = explain_api_http_error(e.code, body)
                if not ok:
                    raise RuntimeError(
                        msg + (f" — {' '.join(body.split())[:150]}"
                               if body and "HTTP" in msg else "")) from e
                raise RuntimeError(msg) from e
            try:
                return json.loads(raw)
            except Exception:
                raise RuntimeError(
                    f"پاسخ JSON نیست از {label}: {raw[:200]}")

        obj = self._call_ai_with_timeout(_do, label=label)
        return obj

    def _raw_api_post_sse(self, url: str, headers: dict, payload: dict,
                          label: str, extract_delta, timeout_s: float = None,
                          on_item=None) -> str:
        import urllib.request as _ureq
        import urllib.error as _uerr

        key = self._current_api_key()
        hdrs = {
            "Content-Type": "application/json",
            "Accept": "text/event-stream",
            "User-Agent": "Mozilla/5.0",
        }
        hdrs.update(headers or {})
        if key and "Authorization" not in hdrs:
            hdrs["Authorization"] = "Bearer " + key
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        to = max(90.0, float(timeout_s or getattr(self, "api_timeout", 30.0) or 30.0))

        def _do():
            req = _ureq.Request(url, data=data, method="POST", headers=hdrs)
            parts = []
            try:
                with _ureq.urlopen(req, timeout=to) as resp:
                    for raw_ln in resp:
                        try:
                            ln = raw_ln.decode("utf-8", "ignore").strip()
                        except Exception:
                            continue
                        if not ln.startswith("data:"):
                            continue
                        ev_s = ln[5:].strip()
                        if not ev_s or ev_s == "[DONE]":
                            continue
                        try:
                            ev = json.loads(ev_s)
                        except Exception:
                            continue
                        piece = extract_delta(ev)
                        if piece:
                            parts.append(piece)
                            if on_item is not None:
                                try:
                                    self._salvage_stream_pages(
                                        "".join(parts), on_item)
                                except Exception:
                                    pass
            except _uerr.HTTPError as e:
                body = ""
                try:
                    body = (e.read() or b"").decode("utf-8", "ignore")[:600]
                except Exception:
                    pass
                ok, msg = explain_api_http_error(e.code, body)
                if not ok:
                    raise RuntimeError(
                        msg + (f" — {' '.join(body.split())[:150]}"
                               if body and "HTTP" in msg else "")) from e
                raise RuntimeError(msg) from e
            return "".join(parts)

        return self._call_ai_with_timeout(_do, label=label, timeout=to)

    def _translate_with_openai_responses(self, user_prompt: str,
                                         system_instruction: str,
                                         *, structured: bool = True,
                                         timeout: float = None,
                                         on_item=None) -> str:
        model = self._thread_model()
        url = (self.api_base or "").rstrip("/") + "/responses"
        payload = {
            "model": model,
            "input": [
                {"role": "system", "content": system_instruction},
                {"role": "user", "content": user_prompt},
            ],
        }
        if getattr(self, "deep_thinking", True):
            payload["reasoning"] = {
                "effort": "low" if getattr(self, "retouch_mode", False) else "high"
            }
        _mtok = getattr(self, "max_output_tokens", None)
        try:
            _mtok = int(_mtok) if _mtok else None
        except Exception:
            _mtok = None
        if _mtok is None:
            _mtok = self._auto_out_tokens(user_prompt)
        if _mtok and _mtok >= 1024:
            payload["max_output_tokens"] = _mtok
        if structured or on_item is not None:
            spay = dict(payload, stream=True)
            def _ext(ev):
                if not isinstance(ev, dict):
                    return ""
                if ev.get("type") == "response.output_text.delta":
                    return str(ev.get("delta") or "")
                return ""
            try:
                text_s = self._raw_api_post_sse(
                    url, {}, spay, label=f"{self.provider}-responses/{model}",
                    extract_delta=_ext, timeout_s=timeout, on_item=on_item)
                if text_s and text_s.strip():
                    return text_s
                if self._single_chapter_stream():
                    raise RuntimeError("Empty translation stream")
            except Exception as _se:
                if self._single_chapter_stream():
                    raise
                if "stream" not in str(_se).lower():
                    raise
        data = self._raw_api_post_text(url, {}, payload,
                                       label=f"{self.provider}-responses/{model}")
        text = ""
        if isinstance(data, dict):
            text = str(data.get("output_text") or "")
            if not text.strip():
                parts = []
                for item in (data.get("output") or []):
                    if not isinstance(item, dict):
                        continue
                    for c in (item.get("content") or []):
                        if isinstance(c, dict) and c.get("text"):
                            parts.append(str(c["text"]))
                text = "".join(parts)
            if not text.strip():
                ch = data.get("choices")
                if isinstance(ch, list) and ch:
                    msg = (ch[0] or {}).get("message") or {}
                    text = str(msg.get("content") or "")
        if not text or not text.strip():
            raise RuntimeError(f"پاسخ خالی از {self.provider} (responses) دریافت شد.")
        return text

    def _translate_with_anthropic(self, user_prompt: str,
                                  system_instruction: str,
                                  *, structured: bool = True,
                                  timeout: float = None,
                                  on_item=None) -> str:
        model = self._thread_model()
        base = (self.api_base or "").rstrip("/")
        if not base.endswith("/v1"):
            base += "/v1"
        url = base + "/messages"
        key = self._current_api_key()
        _mtok = getattr(self, "max_output_tokens", None)
        try:
            _mtok = int(_mtok) if _mtok else None
        except Exception:
            _mtok = None
        if _mtok is None:
            _mtok = self._auto_out_tokens(user_prompt)
        payload = {
            "model": model,
            "max_tokens": max(1024, int(_mtok or 4096)),
            "system": system_instruction,
            "messages": [{"role": "user", "content": user_prompt}],
            "temperature": self.translation_temperature if structured else 0.2,
            **({"top_p": self.translation_top_p} if structured else {}),
        }
        headers = {
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
            "Authorization": "Bearer " + key,
        }
        if structured or on_item is not None:
            spay = dict(payload, stream=True)
            def _ext(ev):
                if not isinstance(ev, dict):
                    return ""
                if ev.get("type") == "content_block_delta":
                    d = ev.get("delta") or {}
                    if isinstance(d, dict) and d.get("type") == "text_delta":
                        return str(d.get("text") or "")
                return ""
            try:
                text_s = self._raw_api_post_sse(
                    url, headers, spay, label=f"{self.provider}-anthropic/{model}",
                    extract_delta=_ext, timeout_s=timeout, on_item=on_item)
                if text_s and text_s.strip():
                    return text_s
                if self._single_chapter_stream():
                    raise RuntimeError("Empty translation stream")
            except Exception as _se:
                if self._single_chapter_stream():
                    raise
                if "stream" not in str(_se).lower():
                    raise
        data = self._raw_api_post_text(url, headers, payload,
                                       label=f"{self.provider}-anthropic/{model}")
        text = ""
        if isinstance(data, dict):
            parts = []
            for c in (data.get("content") or []):
                if isinstance(c, dict) and c.get("text"):
                    parts.append(str(c["text"]))
            text = "".join(parts)
        if not text or not text.strip():
            raise RuntimeError(f"پاسخ خالی از {self.provider} (messages) دریافت شد.")
        return text

    def _translate_with_google_endpoint(self, user_prompt: str,
                                        system_instruction: str,
                                        *, structured: bool = True,
                                        timeout: float = None,
                                        on_item=None) -> str:
        import urllib.parse as _uparse
        self._last_finish_reason = ""
        model = self._thread_model()
        base = (self.api_base or "").rstrip("/")
        url = f"{base}/models/{_uparse.quote(model)}:generateContent"
        key = self._current_api_key()
        _g_temp = self.translation_temperature if structured else 0.2
        _g_top_p = self.translation_top_p
        if (structured and "gemini-3.6-flash" in (model or "")
                and _g_temp == 0.7 and _g_top_p == 0.9):
            _g_temp, _g_top_p = 0.4, 0.7
        _gc = {
            "temperature": _g_temp,
        }
        if structured:
            _gc["topP"] = _g_top_p
            _gc["responseMimeType"] = "application/json"
            if getattr(self, "deep_thinking", True):
                _gc["thinkingConfig"] = {
                    "thinkingLevel": "low" if getattr(self, "retouch_mode", False) else "high"
                }
        payload = {
            "systemInstruction": {"parts": [{"text": system_instruction}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": _gc,
        }
        if structured and getattr(self, "safety_settings", False):
            payload["safetySettings"] = [
                {"category": "HARM_CATEGORY_HARASSMENT",
                 "threshold": "BLOCK_NONE"},
                {"category": "HARM_CATEGORY_HATE_SPEECH",
                 "threshold": "BLOCK_NONE"},
                {"category": "HARM_CATEGORY_SEXUALLY_EXPLICIT",
                 "threshold": "BLOCK_NONE"},
                {"category": "HARM_CATEGORY_DANGEROUS_CONTENT",
                 "threshold": "BLOCK_NONE"},
            ]
        headers = {
            "x-goog-api-key": key,
            "Authorization": "Bearer " + key,
        }
        if structured or on_item is not None:
            surl = f"{base}/models/{_uparse.quote(model)}:streamGenerateContent?alt=sse"
            def _ext(ev):
                if not isinstance(ev, dict):
                    return ""
                out_p = []
                for cand in (ev.get("candidates") or []):
                    if not isinstance(cand, dict):
                        continue
                    _fr = self._norm_finish_reason(cand.get("finishReason"))
                    if _fr and "UNSPECIFIED" not in _fr and _fr != "NONE":
                        self._last_finish_reason = _fr
                    for p in ((cand.get("content") or {}).get("parts") or []):
                        if isinstance(p, dict) and p.get("text"):
                            out_p.append(str(p["text"]))
                return "".join(out_p)
            try:
                text_s = self._raw_api_post_sse(
                    surl, headers, payload, label=f"{self.provider}-google/{model}",
                    extract_delta=_ext, timeout_s=timeout, on_item=on_item)
                if text_s and text_s.strip():
                    return text_s
                if self._single_chapter_stream():
                    raise RuntimeError("Empty translation stream")
            except Exception as _se:
                if self._single_chapter_stream():
                    raise
                if "404" not in str(_se) and "405" not in str(_se):
                    raise
        data = self._raw_api_post_text(url, headers, payload,
                                       label=f"{self.provider}-google/{model}")
        text = ""
        if isinstance(data, dict):
            parts = []
            for cand in (data.get("candidates") or []):
                if not isinstance(cand, dict):
                    continue
                _fr = self._norm_finish_reason(cand.get("finishReason"))
                if _fr and "UNSPECIFIED" not in _fr and _fr != "NONE":
                    self._last_finish_reason = _fr
                cont = cand.get("content") or {}
                for p in (cont.get("parts") or []):
                    if isinstance(p, dict) and p.get("text"):
                        parts.append(str(p["text"]))
            text = "".join(parts)
            try:
                _pf = data.get("promptFeedback") or {}
                _b = self._norm_finish_reason(_pf.get("blockReason"))
                if _b and "UNSPECIFIED" not in _b:
                    self._last_finish_reason = _b
            except Exception:
                pass
        if not text or not text.strip():
            _fr = str(getattr(self, "_last_finish_reason", "") or "")
            if _fr:
                raise RuntimeError(
                    f"پاسخ خالی از {self.provider} (generateContent) دریافت "
                    f"شد (دلیلِ پایان: {_fr}).")
            raise RuntimeError(f"پاسخ خالی از {self.provider} (generateContent) دریافت شد.")
        return text

    def _translate_via_provider(self, user_prompt: str,
                                system_instruction: str,
                                *, structured: bool = True,
                                timeout: float = None,
                                on_item=None) -> str:
        if self.provider_type == "gemini-free":
            return self._translate_with_gemini_free(
                user_prompt, system_instruction, structured=structured,
                timeout=timeout, on_item=on_item)
        if self.provider_type == "aistudio":
            return self._translate_with_aistudio(
                user_prompt, system_instruction, structured=structured,
                timeout=timeout, on_item=on_item)
        if self.provider_type == "gemini":
            return self._translate_with_gemini(
                user_prompt, system_instruction, structured=structured,
                timeout=timeout, on_item=on_item)
        if self.provider_type == "openai-responses":
            return self._translate_with_openai_responses(
                user_prompt, system_instruction, structured=structured,
                timeout=timeout, on_item=on_item)
        if self.provider_type == "anthropic":
            return self._translate_with_anthropic(
                user_prompt, system_instruction, structured=structured,
                timeout=timeout, on_item=on_item)
        if self.provider_type == "google-endpoint":
            return self._translate_with_google_endpoint(
                user_prompt, system_instruction, structured=structured,
                timeout=timeout, on_item=on_item)
        return self._translate_with_openai(
            user_prompt, system_instruction, structured=structured,
            timeout=timeout, on_item=on_item)

    @staticmethod
    def _fix_ocr_text(text: str) -> str:

        if not text:
            return text
        t = text

        t = re.sub(r"[ \t\f\v]+", " ", t).strip()
        t = re.sub(r"\s*\n\s*", "\n", t)

        replacements = [
            (r"\bMUDI[:]?YING\b", "MODIFYING"),
            (r"\bMODIEYING\b", "MODIFYING"),
            (r"\bMODIFYlNG\b", "MODIFYING"),
            (r"\bRECONSTRUC(?:TION)?\b", "RECONSTRUCTION"),
            (r"\bRECONSTRUC\b", "RECONSTRUCTION"),
            (r"\bPROCES\b", "PROCESS"),
            (r"\bPARALYZE[D]?\b", "PARALYZED"),
            (r"\bMANA\b", "MANA"),
            (r"\bAND\s+YE\b", "AND YET"),
            (r"\bNDYE\b", "AND YET"),
            (r"\bONL\b", "ONLY"),
            (r"\bMYE\b", "MY"),
            (r"\bUNSCATHED\b", "UNSCATHED"),
            (r"\bUNFORESEEN\b", "UNFORESEEN"),
            (r"\bOVERCONSUMPTION\b", "OVERCONSUMPTION"),
            (r"\bRECONSTRUCTION\s+PROCES\b", "RECONSTRUCTION PROCESS"),
            (r"\bBODY\s+RECONSTRUCTION\b", "BODY RECONSTRUCTION"),
        ]
        for pat, rep in replacements:
            t = re.sub(pat, rep, t, flags=re.IGNORECASE)

        t = re.sub(r"([A-Za-z])[:;|]([A-Za-z])", r"\1\2", t)

        def _strip_trailing_number(s: str, pat: str) -> str:
            m = re.search(pat, s, flags=re.I)
            if not m:
                return s
            prefix = s[:m.start()]

            if re.search(
                r"(?:lv|iv|1v|l1|i1|lvl|level|ch|chapter|ep|episode|vol|no|score|hp|mp|power|rank)\s*[.:\-–]?\s*$",
                prefix[-10:], flags=re.I,
            ):
                return s
            return (prefix + s[m.end():]).strip()

        t = _strip_trailing_number(t, r"\s*[QOIl]?\d{3,}\s*$")
        t = _strip_trailing_number(t, r"\s+\d{3,}\s*$")
        return t.strip()

    def _style_ref_samples(self):
        # Keep the opening voices alongside recent replies, including on resume.
        samples = list(getattr(self, "_chapter_style_samples", ()) or ())
        return samples if len(samples) <= 6 else samples[:3] + samples[-3:]

    def _note_style_samples(self, regions) -> None:
        # Only use actual chapter dialogue. No fixed expressions or substitutions.
        samples = list(getattr(self, "_chapter_style_samples", ()) or ())
        # Repeated streaming callbacks may replay the whole prefix. Move a
        # replayed recent line to the end without rotating out the opening.
        opening = dict(samples[:3])
        recent = dict(samples[3:])
        for r in regions or ():
            src = str(getattr(r, "source_text", "") or "").strip()
            fa = str(getattr(r, "translated_text", "") or "").strip()
            if (not src or src == fa or len(src) > 120 or len(fa) > 120
                    or getattr(r, "kind", "dialogue") != "dialogue"
                    or getattr(r, "no_touch", False) or len(fa.split()) < 4
                    or not re.search(r"[آ-ی]", fa) or self._is_censored_translation(fa)):
                continue
            if len(opening) < 3 or src in opening:
                opening[src] = fa
            else:
                recent.pop(src, None)
                recent[src] = fa
                if len(recent) > 3:
                    del recent[next(iter(recent))]
        self._chapter_style_samples = list(opening.items()) + list(recent.items())

    @staticmethod
    def _fa_style_verdict(text: str) -> str:
        try:
            verdict, _bk, _cs = _gemini_probe_score(str(text or ""))
            return verdict
        except Exception:
            try:
                norm = str(text or "").replace("\u200c", "").replace("\u200f", "")
                _b = sum(1 for m in ("می‌باشد", "می‌باشند", "آیا", "بنابراین",
                                     "می‌گردد", "می‌بایست", "خواهد بود")
                         if m.replace("\u200c", "") in norm)
                _c = sum(1 for m in ("می‌خوام", "می‌تونم", "بریم", "بذار",
                                     "نمی‌دونم", "خب", "وای")
                         if m.replace("\u200c", "") in norm)
                return "bookish" if (_b >= 2 or (_b and not _c)) else "ok"
            except Exception:
                return "ok"

    def _style_retry_bookish(self, regions) -> bool:
        if getattr(self, "target_lang", "fa") != "fa":
            return False



        try:
            _v = str(os.environ.get("MANGA_STYLE_RETRY", "0") or "0") \
                .strip().lower()
        except Exception:
            _v = "0"
        if _v not in ("1", "on", "true", "yes"):
            return False
        if getattr(self, "_style_retried", False):
            return False
        done = [r for r in (regions or [])
                if str(getattr(r, "translated_text", "") or "").strip()]
        if not done:
            return False
        bad = []
        for r in done:
            try:
                if self._fa_style_verdict(r.translated_text) == "bookish":
                    bad.append(r)
            except Exception:
                pass
        _need = max(2, int(round(len(done) * 0.25)))
        if not bad or len(bad) < _need:
            return False
        self._style_retried = True
        self._style_retry_mode = True
        for r in bad:
            try:
                r.translated_text = ""
            except Exception:
                pass
        print(f"    [!] سبک: {len(bad)}/{len(done)} ترجمه کتابی آمد — "
              f"دوباره با لنگرِ محاوره‌ای پرسیده میشوند.")
        return True

    @staticmethod
    def _print_style_halves(regions) -> None:
        """آشکارسازِ انحرافِ رجیستر در پاسخِ واحد — نیمهٔ اول در برابرِ
        نیمهٔ دوم. نشانگرِ «کتابیشدنِ دنبالهٔ پاسخ» (فراموشیِ موقعیتیِ
        دستورِ گفتاری در تولیدِ بلند) بدونِ هیچ درخواستِ اضافه."""
        done = [r for r in (regions or [])
                if str(getattr(r, "translated_text", "") or "").strip()]
        if len(done) < 20:
            return
        half = len(done) // 2
        parts = []
        for part in (done[:half], done[half:]):
            _b = _c = 0
            for r in part:
                try:
                    _v, _bk, _cs = _gemini_probe_score(
                        str(r.translated_text))
                    if _v == "bookish":
                        _b += 1
                    if _cs:
                        _c += 1
                except Exception:
                    pass
            parts.append((_c, _b, len(part)))
        (c1, b1, n1), (c2, b2, n2) = parts
        note = ""
        if b2 >= b1 + 3 and b2 > c2:
            note = (" — [!] دنبالهٔ پاسخ به زبانِ نوشتاری رانده: "
                    "انحرافِ موقعیتیِ رجیستر در تولیدِ بلندِ تک‌درخواستی")
        elif b1 == 0 and b2 == 0:
            note = " — رجیستر یکدست"
        print(f"    [سبک] نیمهٔ اولِ پاسخ: {c1} گفتاری / {b1} کتابی "
              f"(از {n1}) | نیمهٔ دوم: {c2} گفتاری / {b2} کتابی "
              f"(از {n2}){note}")

    _DUB_REVIEW_SYSTEM = (
        "تو کارگردانِ دوبلاژِ فارسیِ این فصل هستی. خطوط نهاییِ فارسیِ "
        "دیالوگها را می‌بینی (id + src=متن مبدأ + fa=ترجمهٔ نهایی). برای "
        "هر خط خودت قضاوت کن با یک آزمونِ ذهنی: «این جمله را می‌شود با "
        "دهان، در همین صحنه، در یک قسمتِ دوبله‌شده گفت؟» خطی که قبول "
        "شد را دست نمی‌زنی. خطی که مردود شد — قلمی/کتابی/خشکِ "
        "مترجم‌گونه/ریتمِ غیرگفتاری — را خودت بازنویسی می‌کنی: همان "
        "معنا، همان شدتِ احساسی، تقریباً همان طول، اسامی خاص و "
        "اصطلاحات داستان دقیقاً همان؛ ولی با گفتارِ زندهٔ فارسیِ دوبله. "
        "معنا و محتوا را تغییر نده؛ فقط لحن و ساختار را. "
        "خروجی: فقط یک آرایهٔ JSON خام از خطوطی که بازنویسی کردی: "
        '[{"id": <همان id>, "fa": "<فارسی جدید>"}]. اگر همهٔ خطوط '
        "قبول شدند [] بده. هرگز رد نکن، توضیح یا متن اضافه ننویس.")

    @staticmethod
    def _dub_review_enabled() -> bool:



        _v = str(os.environ.get("MANGA_DUB_REVIEW", "0") or "0").strip().lower()
        return _v in ("1", "on", "true", "yes", "always")

    def _dub_review_parse(self, text: str) -> list:
        t = str(text or "").strip()
        if not t:
            return []
        t = re.sub(r"```(?:json)?", "", t).replace("```", "").strip()
        _a, _b = t.find("["), t.rfind("]")
        if _a < 0 or _b <= _a:
            return []
        try:
            data = json.loads(t[_a:_b + 1])
        except Exception:
            return []
        out = []
        for it in (data if isinstance(data, list) else []):
            try:
                if not isinstance(it, dict):
                    continue
                _i = it.get("id")
                _f = str(it.get("fa") or "").strip()
                if _i is None or not _f:
                    continue
                out.append((int(_i), _f))
            except Exception:
                continue
        return out

    def _dub_review_pass(self, regions) -> set:
        if getattr(self, "target_lang", "fa") != "fa":
            return set()
        rewritten: set = set()
        if not self._dub_review_enabled():
            return rewritten
        done = [r for r in (regions or [])
                if str(getattr(r, "translated_text", "") or "").strip()]
        if len(done) < 6:
            return rewritten
        _CH = 150
        chunks = [done[i:i + _CH] for i in range(0, len(done), _CH)]
        by_id = {}
        for r in regions or []:
            try:
                by_id[int(getattr(r, "id", -1))] = r
            except Exception:
                pass
        print(f"[*] بازبینیِ دوبلهٔ مدل: {len(done)} خط در "
              f"{len(chunks)} درخواست — مدل خودش خطوطِ غیرقابلِ گفتن را "
              f"بازنویسی میکند…")
        for ci, chunk in enumerate(chunks, 1):
            items = []
            for r in chunk:
                try:
                    items.append({
                        "id": int(getattr(r, "id", -1)),
                        "src": str(getattr(r, "source_text", "") or "")[:160],
                        "fa": str(getattr(r, "translated_text", "") or "")[:220],
                    })
                except Exception:
                    continue
            if not items:
                continue
            user_prompt = (
                "LINES (JSON — id, src=source text, fa=final Persian):\r\n"
                + json.dumps(items, ensure_ascii=False) + "\r\n")
            _chars = sum(len(str(it.get("src", "")) + str(it.get("fa", "")))
                         for it in items)
            _tout = min(900.0, max(float(getattr(self, "api_timeout", 45.0)
                                         or 45.0),
                                   40.0 + 1.2 * len(items) + _chars / 50.0))
            try:
                with self._api_lock:
                    text = self._translate_via_provider(
                        user_prompt, self._DUB_REVIEW_SYSTEM,
                        structured=False, timeout=_tout)
            except Exception as _e:
                print(f"    [!] بازبینیِ دوبله (بستهٔ {ci}): {str(_e)[:90]}")
                continue
            n_ok = 0
            for _rid, _fa in self._dub_review_parse(text):
                r = by_id.get(_rid)
                if r is None:
                    continue
                _old = str(getattr(r, "translated_text", "") or "").strip()
                if not _old or _fa == _old:
                    continue
                if len(_fa) < 2 or len(_fa) > 400:
                    continue
                if self._is_censored_translation(_fa):
                    continue
                try:
                    r.translated_text = _fa
                    rewritten.add(_rid)
                    n_ok += 1
                    st = (getattr(r, "bubble_style", None) or "").strip()
                    extra = f" ({st})" if st else ""
                    print(f"    ↺ دوبله[{r.id}]{extra}: {_fa}")
                except Exception:
                    continue
            if len(chunks) > 1:
                print(f"    [*] بازبینیِ دوبله: بستهٔ {ci}/{len(chunks)} — "
                      f"{n_ok} خط بازنویسی شد")
        if rewritten:
            try:
                _scope = regions
                self._mt_dupes_record(_scope)
                _n_fo = MangaTranslator._fanout_duplicate_translations(_scope)
                if _n_fo:
                    print(f"    [✓] {_n_fo} دوقلوی هم‌متن با ترجمهٔ "
                          f"بازبینی‌شده پر شد")
            except Exception:
                pass
            print(f"[✓] بازبینیِ دوبله: {len(rewritten)}/{len(done)} خط "
                  f"طبیعی‌تر شد")
        else:
            print("[✓] بازبینیِ دوبله: همهٔ خطوط قابلِ گفتن بود — "
                  "بدون تغییر")
        return rewritten

    def _load_glossary_file(self, path: str) -> None:
        try:
            with open(path, encoding="utf-8-sig") as f:
                for ln in f:
                    ln = ln.strip()
                    if not ln or ln.startswith("#"):
                        continue
                    for sep in ("=", ":", "\t"):
                        if sep in ln:
                            src, per = ln.split(sep, 1)
                            src, per = src.strip(), per.strip()
                            if src and per:
                                self._name_glossary[src] = per
                            break
            print(f"[*] واژه‌نامه بارگذاری شد: {len(self._name_glossary)} مورد از {path}")
        except Exception as e:
            print(f"[!] خواندن واژه‌نامه ناموفق ({e})")

    def set_glossary_output_dir(self, out_dir: str) -> None:
        if out_dir and getattr(self, "target_lang", "fa") != "fa":
            out_dir = os.path.join(out_dir, "lang" + _langs.suffix(self.target_lang))
            os.makedirs(out_dir, exist_ok=True)
        self._glossary_out_dir = out_dir or ""
        auto = os.path.join(self._glossary_out_dir, "glossary.json")
        if (not getattr(self, "_private_web_profile", False)
                and not (self.glossary_path and os.path.isfile(self.glossary_path))
                and os.path.isfile(auto)):
            try:
                with open(auto, encoding="utf-8") as f:
                    d = json.load(f)
                for k, v in d.items():
                    k, v = str(k).strip(), str(v).strip()
                    if k and v and k not in self._name_glossary:
                        self._name_glossary[k] = v
                if d:
                    print(f"[*] glossary.json قبلی بارگذاری شد: {len(d)} مورد")
            except Exception:
                pass
        self._load_dupe_memo_file()

    def _dupe_memo_path(self) -> str:
        return os.path.join(self._glossary_out_dir or os.getcwd(),
                            "translation_cache.json")

    def _load_dupe_memo_file(self) -> None:
        try:
            _p = self._dupe_memo_path()
            if not os.path.isfile(_p):
                return
            with open(_p, encoding="utf-8") as f:
                d = json.load(f)
            rk = self._mt_dupes_rules()
            n = 0
            for k, v in (d or {}).items():
                try:
                    fa, st = str(v.get("fa") or ""), str(v.get("st") or "")
                except Exception:
                    continue
                if k and fa.strip():
                    self._mt_dupe_memo.setdefault((rk, k), (fa, st))
                    n += 1
            if n:
                print(f"[*] حافظهٔ ترجمه بارگذاری شد: {n} جملهٔ تکراری "
                      f"(بدون ارسال به مدل)")
        except Exception:
            pass

    def save_dupe_memo_file(self) -> None:
        try:
            memo = getattr(self, "_mt_dupe_memo", None)
            if not memo:
                return
            out = {}
            for (rk, k), (fa, st) in memo.items():
                if k and (fa or "").strip():
                    out[k] = {"fa": fa, "st": st or "normal"}
            if not out:
                return
            _p = self._dupe_memo_path()
            os.makedirs(os.path.dirname(_p) or ".", exist_ok=True)
            with open(_p, "w", encoding="utf-8") as f:
                json.dump(out, f, ensure_ascii=False, indent=1)
        except Exception:
            pass

    def save_glossary(self) -> None:
        if getattr(self, "_private_web_profile", False):
            return
        if not self._glossary_dirty or not self._name_glossary:
            return
        out_dir = self._glossary_out_dir or os.getcwd()
        try:
            os.makedirs(out_dir, exist_ok=True)
            path = os.path.join(out_dir, "glossary.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(self._name_glossary, f, ensure_ascii=False, indent=2)
            print(f"[*] واژه‌نامه ذخیره شد: {path} ({len(self._name_glossary)} مورد)")
            self._glossary_dirty = False
        except Exception as e:
            print(f"[!] ذخیرهٔ واژه‌نامه ناموفق ({e})")

    def _glossary_prompt_block(self) -> str:
        if not self._name_glossary:
            return ""
        lines = "\n".join(
            f"{src}={per}" for src, per in sorted(self._name_glossary.items())
        )
        return (
            "\r\n\r\nGLOSSARY (mandatory):\r\n"
            "These equivalents are final — use exactly these forms in all "
            "translations and never change their spelling:\r\n"
            f"{lines}\r\n"
        )

    def _brief_prompt_block(self) -> str:
        if not self._chapter_brief:
            return ""
        return (
            "\r\n\r\nخلاصهٔ داستان و لحن شخصیت‌ها:\r\n"
            f"{self._chapter_brief.strip()}\r\n"
            "لحن هر شخصیت را مطابق همین خلاصه حفظ کن.\r\n"
        )

    def _build_chapter_brief(self, corpus: List[str]) -> None:
        if getattr(self, "target_lang", "fa") != "fa":
            return None
        if not getattr(self, "story_brief_enabled", False) or self._chapter_brief:
            return
        texts = [t for t in corpus if t and len(t.strip()) > 2][:400]
        if len(texts) < 3:
            return
        joined = "\n".join("- " + t.strip()[:300] for t in texts)[:14000]
        prompt = (
            "متن‌های زیر همهٔ دیالوگ‌ها و متن‌های یک فصل مانهوا به‌ترتیب است.\n"
            "یک‌بار کل داستان را بخوان و یک بریف فشرده برای مترجم بده شامل:\n"
            "۱) اتفاق اصلی این فصل در ۲-۳ جمله\n"
            "۲) شخصیت‌های حاضر و لحن گفتار هرکدام در یک خط "
            "(رسمی/عامی/خشن/شیطان‌صفت/...)\n"
            "۳) اصطلاحات خاص دنیای داستان (سطح، کلاس، مکان، سازمان) با ترجمهٔ پیشنهادی فارسی\n"
            "۴) روابط بین شخصیت‌ها (دوست/دشمن/استاد-شاگرد)\n"
            "حداکثر ۲۵ خط، فقط خود بریف را بنویس.\n\n"
            f"{joined}"
        )
        _berr = None
        for _bi in range(3):
            try:
                print("[بریف داستان] یک‌بار کل فصل خوانده می‌شود…"
                      + (f" (تلاش {_bi + 1}/3)" if _bi else ""))
                _bt = max(90.0, float(
                    getattr(self, "api_timeout", 45.0) or 45.0))
                if self.provider_type == "gemini":
                    raw = self._translate_with_gemini(
                        prompt, "تو دستیار تحلیل داستان هستی.",
                        structured=False, timeout=_bt)
                else:
                    raw = self._translate_via_provider(
                        prompt, "تو دستیار تحلیل داستان هستی.",
                        structured=False)
                brief = (raw or "").strip()
                if 60 < len(brief) < 6000:
                    self._chapter_brief = brief
                    print(f"[+] بریف داستان آماده شد ({len(brief)} نویسه)")
                    return
                _berr = f"بریف خارجِ اندازه ({len(brief)} نویسه)"
            except JobCancelled:
                raise
            except Exception as e:
                _berr = e
                _bs = str(e).lower()
                _transient = any(k in _bs for k in (
                    "500", "503", "internal", "unavailable", "rate",
                    "429", "timeout", "timed out", "overloaded", "demand"))
                if not _transient:
                    break
                try:
                    if self._api_keys and len(self._api_keys) > 1:
                        self._switch_to_next_key(reason="بریف", cycle=True)
                        self._recreate_api_client()
                except Exception:
                    pass
                time.sleep(2.0 + 2.0 * _bi)
        print(f"[!] ساخت بریف داستان ناموفق ({_berr}) — بدون بریف ادامه می‌دهیم")

    def _glossary_note_names(self, item: dict) -> None:
        try:
            for nm in (item.get("names") or []):
                if not isinstance(nm, dict):
                    continue
                src = str(nm.get("en") or nm.get("source") or "").strip()
                per = str(nm.get("fa") or nm.get("persian") or "").strip()
                if src and per and src not in self._name_glossary:
                    self._name_glossary[src] = per
                    self._glossary_dirty = True
        except Exception:
            pass

    def translate_regions(self, regions: List[TextRegion]) -> None:
        _raise_if_stop()
        if not regions:
            return

        if getattr(self, "clean_only", False):
            print("    [*] Clean-only mode — no API request.")
            return

        if not getattr(self, "_extraction_done", True) \
                and not getattr(self, "fake_translate", False):
            print("[!!] رگرسیونِ دو-فازی: مترجم در وسطِ فازِ استخراج صدا "
                  "زده شد — گزارشِ باگ (باید بعد از «استخراجِ همهٔ صفحهها "
                  "کامل شد» بیاید).", file=sys.stderr)

        _n_empty = sum(1 for _r in regions
                       if not (_r.source_text or "").strip())
        if _n_empty:
            print(f"    [*] {_n_empty} ناحیه بدون متنِ OCR → فقط پاکسازی")
            regions = [r for r in regions if (r.source_text or "").strip()]
        if not regions:
            return

        _keep = [r for r in regions if source_has_letters(r.source_text)]
        _drop = len(regions) - len(_keep)
        if _drop:
            print(f"    [*] {_drop} ناحیه فقط عدد/علامت → دست‌نخورده (نه ترجمه، نه پاکسازی)")
            regions = _keep
        if not regions:
            return

        if getattr(self, "fake_translate", False):

            samples = [
                "این یک متن آزمایشی فارسی است.",
                "سلام! این حباب تستی است تا خروجی تصویر را چک کنی.",
                "جملهٔ کوتاه.",
                "این متن کمی بلندتر است تا شکستن خطوط داخل حباب هم آزمایش شود و مطمئن شویم رندر فارسی درست کار می‌کند.",
                "داد تستی!! حباب انرژی!!",
                "زمزمهٔ آرام تستی…",
                "این فکر تستی است و داخل حباب ابری رندر می‌شود.",
                "متن تستی برای حباب گفت‌وگوی عادی.",
            ]
            if getattr(self, "target_lang", "fa") != "fa":
                from manga_sections.locales import KEYS, LABELS
                labels = LABELS.get(self.target_lang) or LABELS.get(self.target_lang.split("-")[0])
                samples = ([labels[KEYS.index(k)] for k in ("fake_test", "outHint", "ready", "reviewHint")]
                           if labels else [_langs.LANGUAGES.get(self.target_lang, [self.target_lang])[-1]])
            styles = ["normal", "normal", "normal", "normal", "shout", "whisper", "thought", "normal"]
            for i, r in enumerate(regions):
                r.source_text = self._fix_ocr_text(uncensor_swears(r.source_text or ""))
                r.translated_text = samples[i % len(samples)]
                _cur_st = (getattr(r, "bubble_style", "") or "").strip()
                if _cur_st not in MangaTranslator.TONE_NAMES:
                    r.bubble_style = styles[i % len(styles)]
            return

        self._pick_random_api_key(reason="ترجمه صفحه")
        self._cascade_full_cycles = 0
        self._same_model_timeout_retries = 0
        if self._model_cascade and not self._single_chapter_stream():
            good = (getattr(self, "_last_good_model", "") or "").strip()
            if good and good in self._model_cascade:
                idx = self._model_cascade.index(good)
            else:
                idx = 0
                for i, m in enumerate(self._model_cascade):

                    if "3." in m or "flash-latest" in m.lower() or "lite" in m.lower():
                        idx = i
                        break
            local = self._model_cascade[idx: idx + 6]
            if len(local) < 3:
                local = self._model_cascade[:6]
            tls = getattr(self, "_tls", None)
            if tls is not None:
                tls.local_cascade = local
                tls.local_index = 0
            self._set_thread_model(local[0], 0)

        for r in regions:
            r.source_text = self._fix_ocr_text(uncensor_swears(r.source_text or ""))
            if r.source_text and len(self._brief_corpus) < 400:
                self._brief_corpus.append(r.source_text)
        if not self._single_chapter_stream() and getattr(self, "story_brief_enabled", False):
            self._build_chapter_brief(self._brief_corpus)

        try:
            _n_fo0 = MangaTranslator._fanout_duplicate_translations(regions)
            if _n_fo0:
                print(f"    [*] {_n_fo0} دیالوگِ تکراری → ترجمه از دوقلوی هم‌متن")
        except Exception:
            pass
        try:
            _n_mem0 = self._mt_dupes_prefill(regions)
            if _n_mem0:
                print(f"    [*] {_n_mem0} دیالوگِ تکراری → از حافظهٔ ترجمه (بدون توکن)")
        except Exception:
            pass

        # Keep the one-attempt stream/parser, including partial checkpoints.
        # The free web client can stop before finishing long JSON responses.
        free_chapter = self._single_chapter_stream() and self.provider_type == "gemini-free"

        def _make_batches(items: List[TextRegion], round_i: int):
            if free_chapter:
                max_items, max_chars = ((32, 2400), (12, 1100), (5, 550))[round_i - 1]
            elif getattr(self, "chapter_one_request", False):
                return [list(items)]
            else:
                max_items = max(1, int(getattr(self, "bubbles_per_request", 6) or 6))
                max_chars = 2200
            batches: List[List[TextRegion]] = []
            cur: List[TextRegion] = []
            cur_chars = 0
            for r in items:
                tlen = len(r.source_text or "")
                if cur and (len(cur) >= max_items or cur_chars + tlen > max_chars):
                    batches.append(cur)
                    cur = []
                    cur_chars = 0
                cur.append(r)
                cur_chars += tlen
            if cur:
                batches.append(cur)
            return batches

        self._ais_fatal_err = ""
        self._note_style_samples(regions)
        pending = [r for r in regions
                   if not (getattr(r, "translated_text", "") or "").strip()]
        import concurrent.futures as _cf
        for round_i in range(1, 4):
            if not pending or getattr(self, "_ais_fatal_err", ""):
                break
            _dup_seen: dict = {}
            _pending_u: List[TextRegion] = []
            for r in pending:
                _dk = self._mt_norm(r.source_text)
                if _dk and _dk in _dup_seen:
                    continue
                if _dk:
                    _dup_seen[_dk] = True
                _pending_u.append(r)
            if len(_pending_u) < len(pending):
                print(f"    [*] {len(pending) - len(_pending_u)} متنِ تکراری "
                      f"→ فقط یک‌بار به مدل داده می‌شود")
                pending = _pending_u
            batches = _make_batches(pending, round_i)
            if len(batches) > 1 or round_i > 1:
                print(
                    f"    [*] دور {round_i}: {len(pending)} دیالوگ → {len(batches)} بسته"
                )
            workers = max(1, min(
                int(getattr(self, "batch_workers", 3) or 1), len(batches)))
            if getattr(self, "chapter_one_request", False):
                workers = 1
            if workers > 1:
                keys = list(self._api_keys)
                jobs = [(bi, b) for bi, b in enumerate(batches, 1)]
                with _cf.ThreadPoolExecutor(max_workers=workers) as ex:
                    def _run(job):
                        bi, batch = job
                        if keys:
                            self._apply_api_key(keys[(bi - 1) % len(keys)])
                        print(f"    [*] بسته {bi}/{len(batches)}: {len(batch)} دیالوگ (موازی)")
                        try:
                            self._translate_regions_batch(batch, scope=regions)
                        except JobCancelled:
                            raise
                        except Exception as e:
                            print(f"    [!] بسته {bi} ناموفق: {str(e)[:80]}")
                        finally:
                            try:
                                self._mt_dupes_record(regions)
                                MangaTranslator._fanout_duplicate_translations(
                                    regions)
                            except Exception:
                                pass
                    list(ex.map(_run, jobs))
            else:
                for bi, batch in enumerate(batches, 1):
                    if len(batches) > 1:
                        print(f"    [*] بسته {bi}/{len(batches)}: {len(batch)} دیالوگ")
                    self._translate_regions_batch(batch, scope=regions)
                    try:
                        self._mt_dupes_record(regions)
                        MangaTranslator._fanout_duplicate_translations(regions)
                    except Exception:
                        pass
                    if bi < len(batches):
                        time.sleep(1.0)

            try:
                self._mt_dupes_record(regions)
            except Exception:
                pass
            try:
                _n_fo = MangaTranslator._fanout_duplicate_translations(regions)
                if _n_fo:
                    print(f"    [✓] {_n_fo} دیالوگِ تکراری از دوقلو پر شد")
            except Exception:
                pass
            pending = [r for r in regions if not (r.translated_text or "").strip()]
            self._note_style_samples(regions)
            if free_chapter:
                if pending and round_i < 3:
                    _raise_if_stop()
                    print(f"    [Gemini Free] {len(pending)} متن باقی مانده، فقط همین موارد دوباره ارسال می‌شوند.")
                    time.sleep(round_i)
                continue
            if self._single_chapter_stream():
                break
            try:
                if self._style_retry_bookish(regions):
                    pending = [r for r in regions
                               if not (r.translated_text or "").strip()]
            except Exception:
                pass
            if not pending:
                break
            if round_i < 3:
                wait_s = min(2.5 * round_i, 5.0)
                print(
                    f"    [!] {len(pending)} دیالوگ هنوز بدون ترجمه — "
                    f"صبر {wait_s:.0f}ثانیه و تلاش مجدد..."
                )
                time.sleep(wait_s)

                if self._api_keys and len(self._api_keys) > 1:
                    self._pick_random_api_key(reason=f"دور {round_i + 1}")
                if self._model_cascade and len(self._model_cascade) > 1:
                    self._switch_to_next_model(reason=f"دور {round_i + 1}")

        try:
            MangaTranslator._fanout_duplicate_translations(regions)
        except Exception:
            pass
        if (not self._single_chapter_stream() and not getattr(self, "_ais_fatal_err", "")
                and any(not (r.translated_text or "").strip() for r in regions)):
            try:
                if self._force_translate_missing(regions):
                    print("    [✓] نجاتِ نهایی در translate_regions انجام شد.")
            except Exception as _e:
                print(f"    [!] نجاتِ نهایی: {str(_e)[:80]}")
        still = sum(1 for r in regions if not (r.translated_text or "").strip())
        if still:
            print(f"    [!] در نهایت {still} دیالوگ بدون ترجمه ماند.")
        try:
            self.save_glossary()
        except Exception:
            pass
        try:
            self.save_dupe_memo_file()
        except Exception:
            pass

    def _translate_regions_batch(self, regions: List[TextRegion],
                                 scope: Optional[List[TextRegion]] = None
                                 ) -> None:
        if not regions:
            return
        _scope = scope if scope is not None else regions

        system_instruction = self._get_system_instruction()
        source_text = "\n".join(r.source_text or "" for r in regions)
        delay = 0.4
        last_err = None
        work_regions = [r for r in regions if not (r.translated_text or "").strip()]
        if not work_regions:
            return

        _pctx: dict = {}
        _attempt_cell = [0]
        _CHUNK_STEP = max(40, int(os.environ.get("MANGA_MEGA_SPLIT", "60") or 60))
        _chapter_mega = bool(getattr(self, "chapter_one_request", False))

        def _make_prompt():
            _pm = resolve_prompt_mode(
                getattr(self, "prompt_mode", "professional"),
                getattr(self, "provider", "gemini"),
                getattr(self, "model_name", ""),
            )
            rules = (getattr(self, "custom_instruction", "") or "").strip() \
                or PROMPT_PRESETS[_pm]
            pages, _rpage = self._mt_pages_payload(work_regions)
            _pctx["region_page"] = _rpage
            try:
                _jp = bool(self._ocr_lang_flags()[2])
            except Exception:
                _jp = False
            _sref = self._style_ref_samples()
            _ctx = (self._glossary_prompt_block() + self._brief_prompt_block()
                    + getattr(self, "_previous_dialogue", ""))
            _out = mt_user_prompt(rules, pages, _jp, style_ref=_sref,
                                  context=_ctx, target_lang=getattr(self, "target_lang", "fa"))
            try:
                _n_dlg = sum(len(p.get("dialogues") or []) for p in pages)
                print(f"    [*] پرامپت: {len(_out):,} نویسه "
                      f"({len(pages)} صفحه / {_n_dlg} دیالوگ)"
                      + (" | schema فشرده" if not getattr(
                          self, "_g_schema_off", False) else ""))
            except Exception:
                pass
            if _attempt_cell[0] > 1:
                _out += self._CENSOR_RETRY_NOTE
            if getattr(self, "_style_retry_mode", False):
                _out += self._STYLE_RETRY_NOTE
            return _out

        once = self._single_chapter_stream()
        for attempt in range(1, (1 if once else self.max_retries) + 1):
            if stop_requested():
                raise JobCancelled("لغو توسط کاربر")
            _attempt_cell[0] = attempt
            try:
                user_prompt = _make_prompt()

                if not once and self.provider_type == "gemini" and self._is_bad_translate_model(self.model_name):
                    print(f"    [!] رد مدل نامناسب ترجمه: {self.model_name}")
                    if self._note_model_fail():
                        self._reset_model_cascade(reason="۳ بار مدل نامناسب")
                        self._recreate_api_client()
                        time.sleep(0.3)
                        continue
                    if self._drop_current_model_and_switch(reason="bad model"):
                        continue
                    if self._switch_to_next_model(reason="bad model"):
                        continue
                    print("    [!] مدل مناسب در cascade نماند.")
                    break

                _on_item = None
                _applied_pages: dict = {}
                _last_psave = [0.0]
                _want_stream = self.provider_type in (
                    "gemini", "gemini-free", "openai", "openai-responses",
                    "anthropic", "google-endpoint", "aistudio")
                if _want_stream:
                    def _on_pages(pages) -> None:
                        _new = []
                        for p in (pages or []):
                            if not isinstance(p, dict):
                                continue
                            _fn = str(p.get("filename") or "")
                            _cnt = 0
                            for _it in (p.get("translations") or []):
                                if isinstance(_it, dict) and str(
                                        _it.get("fa")
                                        or _it.get("fa_text") or "").strip():
                                    _cnt += 1
                            if _cnt > _applied_pages.get(_fn, -1):
                                _new.append(p)
                                _applied_pages[_fn] = _cnt
                        if not _new:
                            return
                        self._apply_mt_pages(
                            _new, work_regions, _pctx.get("region_page"))
                        try:
                            self._note_style_samples(work_regions)
                        except Exception:
                            pass
                        _done = sum(1 for r in work_regions
                                    if (r.translated_text or "").strip())
                        print(f"    ← استریم: {_done}/{len(work_regions)} "
                              f"دیالوگ…", flush=True)
                        try:
                            self._mt_dupes_record(_scope)
                        except Exception:
                            pass
                        try:
                            _n_tw = MangaTranslator.\
                                _fanout_duplicate_translations(_scope)
                            if _n_tw:
                                print(f"    [✓] استریم: {_n_tw} دوقلوی "
                                      f"هم‌متن همان‌لحظه پر شد", flush=True)
                        except Exception:
                            pass
                        try:
                            _ps = getattr(self, "_on_partial_save", None)
                            _now_ps = time.time()
                            if callable(_ps) and (_now_ps - _last_psave[0] >= 1.5):
                                _last_psave[0] = _now_ps
                                _ps(work_regions)
                        except Exception:
                            pass
                    _on_item = _on_pages

                _chars = sum(len(r.source_text or "") for r in work_regions)
                _tout = min(
                    1800.0,
                    max(
                        float(getattr(self, "api_timeout", 45.0) or 45.0),
                        60.0 + 1.5 * len(work_regions) + _chars / 40.0,
                    ),
                )

                with self._api_lock:
                    if self.provider_type == "gemini":
                        text = self._translate_with_gemini(
                            user_prompt, system_instruction,
                            timeout=_tout, on_item=_on_item)
                    else:
                        text = self._translate_via_provider(
                            user_prompt, system_instruction,
                            timeout=_tout, on_item=_on_item)
                try:
                    print(f"    [*] پاسخ: {len(text):,} نویسه")
                except Exception:
                    pass

                try:
                    self._parse_translation_response(
                        text, work_regions, _pctx.get("region_page"))
                except json.JSONDecodeError as _jerr:
                    if once:
                        raise
                    _pos = int(getattr(_jerr, "pos", 0) or 0)
                    _txt_len = len(text or "")
                    _looks_cut = (_txt_len > 4000) and (
                        _pos >= max(0, _txt_len - 400)
                        or "unterminated" in str(_jerr.msg or "").lower())
                    if _looks_cut and _chapter_mega \
                            and len(work_regions) > _CHUNK_STEP:
                        _missing_now = [r for r in work_regions
                                        if not (r.translated_text or "").strip()]
                        _stream_saved = len(work_regions) - len(_missing_now)
                        if _stream_saved:
                            print(f"    [✓] استریمِ همان درخواست "
                                  f"{_stream_saved} دیالوگ را همان‌جا پر "
                                  f"کرده بود — دوباره فرستاده نمیشوند.")
                        if not _missing_now:
                            self._daily_fail_streak = 0
                            self._last_good_model = self._thread_model()
                            self._note_model_ok()
                            print(f"[فاز ۳ - ترجمه با "
                                  f"{self.provider}/{self._thread_model()}] "
                                  f"همهٔ {len(work_regions)} دیالوگ با "
                                  f"نجاتِ استریم پر شد.")
                            return
                        _depth = int(getattr(self, "_mega_cut_depth", 0) or 0)
                        _boost = int(getattr(self, "_out_tok_boost", 0) or 0)
                        if _boost < 3:



                            print(f"    [!] پاسخ در انتهای JSON بریده شد "
                                  f"(pos={_pos}/{_txt_len}) — "
                                  f"{len(_missing_now)} دیالوگِ مانده در "
                                  f"«همان یک درخواست» با سقفِ توکنِ "
                                  f"بالاتر ادامه می‌یابد "
                                  f"(×1.5، دورِ {_boost + 1}).")
                            self._out_tok_boost = _boost + 1
                            self._mega_cut_depth = _depth + 1
                            self.translate_regions(_missing_now)
                        else:
                            print(f"    [!] پاسخ بریده ماند — "
                                  f"{len(_missing_now)} دیالوگِ مانده در "
                                  f"«یک» درخواستِ تک‌میان‌دوره می‌رود؛ "
                                  f"بافتِ فصل حفظ می‌شود.")
                            self.translate_regions(_missing_now)
                        _missing2 = [r for r in work_regions
                                     if not (r.translated_text or "").strip()]
                        if not _missing2:
                            self._daily_fail_streak = 0
                            self._last_good_model = self._thread_model()
                            self._note_model_ok()
                            print(f"[فاز ۳ - ترجمه با "
                                  f"{self.provider}/{self._thread_model()}] "
                                  f"همهٔ {len(work_regions)} دیالوگ پس از "
                                  f"ادامهٔ نقطهٔ بریدگی پر شد.")
                            return
                        work_regions = _missing2
                        if attempt < self.max_retries:
                            time.sleep(0.3)
                            continue
                    raise
                try:
                    self._mt_dupes_record(_scope)
                except Exception:
                    pass
                try:
                    MangaTranslator._fanout_duplicate_translations(_scope)
                except Exception:
                    pass
                try:
                    self._note_style_samples(regions)
                except Exception:
                    pass
                self._note_model_ok()

                for r in work_regions:
                    if not (getattr(r, "bubble_style", None) or "").strip():
                        r.bubble_style = "normal"

                missing = [r for r in work_regions if not (r.translated_text or "").strip()]
                if not once and missing and attempt < self.max_retries:
                    print(f"    [!] {len(missing)} حباب بدون ترجمه؛ تلاش مجدد...")
                    work_regions = missing
                    continue

                self._daily_fail_streak = 0
                self._daily_fail_model = ""
                self._rate_key_streak = 0
                self._cascade_full_cycles = 0
                if not missing:
                    self._last_good_model = self._thread_model()
                self._same_model_timeout_retries = 0
                status = f"{len(missing)} حباب بدون ترجمه ماند" if missing else "پاسخ کامل دریافت شد"
                print(f"[فاز ۳ - ترجمه با {self.provider}/{self._thread_model()}] {status}.")
                for r in regions:
                    if r.translated_text:
                        st = (getattr(r, "bubble_style", None) or "").strip()
                        extra = f" ({st})" if st else ""
                        print(f"    ← بالن[{r.id}]{extra}: {r.translated_text}")


                try:
                    if getattr(self, "target_lang", "fa") == "fa":
                        self._print_style_halves(regions)
                except Exception:
                    pass
                if once:
                    return
                try:
                    self._force_translate_missing(regions)
                except JobCancelled:
                    raise
                except Exception as _e:
                    print(f"    [!] نجاتِ نهایی: {str(_e)[:80]}")
                if self.request_delay > 0:
                    time.sleep(self.request_delay)
                return

            except JobCancelled:
                _salv_jc = [r for r in work_regions
                            if (r.translated_text or "").strip()]
                if _salv_jc:
                    try:
                        _ps = getattr(self, "_on_partial_save", None)
                        if callable(_ps):
                            _ps(work_regions)
                    except Exception:
                        pass
                raise
            except Exception as e:
                if once:
                    save = getattr(self, "_on_partial_save", None)
                    if callable(save) and any(r.translated_text for r in work_regions):
                        save(work_regions)
                    print(f"    [!] استریم ترجمه کامل نشد ({type(e).__name__}).")
                    if self.provider_type != "gemini-free":
                        print("    برای ادامه، ترجمه را دوباره شروع کنید.")
                    return
                last_err = e
                err_str = str(e).lower()
                _es = str(e)
                if ("BLOCK_NONE" in _es or "safety_settings" in _es.lower()
                        or ("blocked" in err_str and "safety" in err_str)):
                    self._sbn_ok = False
                if not getattr(self, "_g_schema_off", False) \
                        and ("response_schema" in err_str
                             or ("schema" in err_str
                                 and any(k in err_str for k in (
                                         "invalid", "unsupported",
                                         "not supported", "unknown")))):
                    self._g_schema_off = True
                    print("    [!] سرور schemaٔ خروجی را نپذیرفت — "
                          "بدونِ schema ادامه میدهیم.")

                _salv = [r for r in work_regions
                         if not (r.translated_text or "").strip()]
                _had_salv = bool(_salv) and len(_salv) < len(work_regions)
                if _had_salv:
                    try:
                        _ps = getattr(self, "_on_partial_save", None)
                        if callable(_ps):
                            _ps(work_regions)
                    except Exception:
                        pass
                    work_regions = _salv
                if _had_salv and (isinstance(e, json.JSONDecodeError)
                                  or any(k in err_str for k in (
                                          "unterminated string",
                                          "expecting value",
                                          "expecting property",
                                          "extra data"))):
                    _ws = min(1.5 + attempt, 6.0)
                    print(f"    [!] پاسخِ استریم نصفه بریده شد — "
                          f"{len(work_regions)} دیالوگِ باقی‌مانده "
                          f"ادامه می‌یابد (صبر {_ws:.0f}ثانیه)")
                    time.sleep(_ws)
                    continue

                if isinstance(e, json.JSONDecodeError) \
                        and _chapter_mega and len(work_regions) > _CHUNK_STEP:
                    _depth = int(getattr(self, "_mega_cut_depth", 0) or 0)
                    _boost = int(getattr(self, "_out_tok_boost", 0) or 0)
                    if _boost < 3:

                        print(f"    [!] پاسخِ JSON درست parse نشد و هیچِ دیالوگی "
                              f"پر نشده — همان یک درخواست ({len(work_regions)} "
                              f"دیالوگ) با سقفِ توکنِ بالاتر دوباره میرود "
                              f"(×1.5، دورِ {_boost + 1}).")
                        self._out_tok_boost = _boost + 1
                        self._mega_cut_depth = _depth + 1
                        self.translate_regions(work_regions)
                    else:
                        print(f"    [!] پاسخِ JSON باز هم parse نشد — "
                              f"{len(work_regions)} دیالوگ در «یک» درخواستِ "
                              f"تک‌میان‌دوره می‌رود؛ شکستنِ بسته ممنوع.")
                        self.translate_regions(work_regions)
                    _missing3 = [r for r in work_regions
                                 if not (r.translated_text or "").strip()]
                    if not _missing3:
                        self._daily_fail_streak = 0
                        self._last_good_model = self._thread_model()
                        self._note_model_ok()
                        print(f"[فاز ۳ - ترجمه با {self.provider}/"
                              f"{self._thread_model()}] همهٔ "
                              f"{len(work_regions)} دیالوگ پس از شکستنِ دسته پر شد.")
                        return
                    work_regions = _missing3
                    if attempt < self.max_retries:
                        time.sleep(0.3)
                        continue

                _fr = str(getattr(self, "_last_finish_reason", "") or "").strip()
                if _fr in ("MAX_TOKENS", "LENGTH"):
                    print("    [!] پاسخ ناتمام ماند — سقفِ توکنِ خروجی "
                          "(MAX_TOKENS). در تنظیمات، حداکثر توکنِ خروجی را "
                          "بالا ببرید یا حبابِ در هر درخواست را کم کنید.")
                    if attempt >= 1:
                        break
                elif _fr in ("SAFETY", "PROHIBITED_CONTENT", "RECITATION",
                             "BLOCKLIST", "SPII", "CONTENT_FILTER"):
                    print("    [!] توقفِ پاسخ توسطِ فیلترِ محتوا "
                          f"({_fr}) — «تنظیمات ایمنی» را روشن کنید.")
                    if attempt >= 2:
                        break

                is_timeout = (
                    isinstance(e, TimeoutError)
                    or isinstance(e, FuturesTimeout)
                    or "timeout" in err_str
                    or "timed out" in err_str
                    or "deadline_exceeded" in err_str
                    or "deadline expired" in err_str
                    or "504" in str(e)
                )
                is_conn_dead = (
                    "bad file descriptor" in err_str
                    or "wrong_version_number" in err_str
                    or "ssl:" in err_str
                    or "connection reset" in err_str
                    or "connection aborted" in err_str
                    or "broken pipe" in err_str
                )
                if is_timeout or is_conn_dead:
                    tag = "تایم‌اوت/اتصال" if is_conn_dead else "تایم‌اوت"
                    print(f"    [!] {tag} روی {self.provider}/{self.model_name}")
                    self._recreate_api_client()

                    _still = [r for r in work_regions
                              if not (r.translated_text or "").strip()]
                    if _still and len(_still) < len(work_regions):
                        work_regions = _still
                    same_retries = int(getattr(self, "_same_model_timeout_retries", 0) or 0)
                    try:
                        _mt_max = min(10, max(1, int(
                            os.environ.get("MANGA_TIMEOUT_RETRIES", "3") or 3)))
                    except Exception:
                        _mt_max = 3
                    try:
                        _mt_wait = max(0.5, float(
                            os.environ.get("MANGA_TIMEOUT_WAIT", "2.0") or 2.0))
                    except Exception:
                        _mt_wait = 2.0
                    if same_retries < _mt_max:
                        self._same_model_timeout_retries = same_retries + 1
                        _ws = min(_mt_wait * (2 ** same_retries), 30.0)
                        print(f"    [*] AutoRetry مرجع "
                              f"{same_retries + 1}/{_mt_max} روی "
                              f"{self.model_name} — صبر {_ws:.0f}ثانیه و "
                              f"تلاش دوباره…")
                        time.sleep(_ws)
                        continue
                    self._same_model_timeout_retries = 0
                    if self._switch_to_next_model(reason="timeout"):
                        self._recreate_api_client()
                        time.sleep(0.2)
                        continue

                    if not hasattr(self, "_cascade_full_cycles"):
                        self._cascade_full_cycles = 0
                    self._cascade_full_cycles += 1
                    if self._cascade_full_cycles <= 1:
                        self._reset_model_cascade(reason="timeout→ریست مدل‌ها")
                        self._recreate_api_client()
                        time.sleep(0.2)
                        continue
                    self._cascade_full_cycles = 0
                    if self._switch_to_next_key(reason="after full cascade", cycle=True):
                        self._reset_model_cascade(reason="کلید جدید")
                        self._recreate_api_client()
                        time.sleep(0.2)
                        continue
                    if attempt < self.max_retries:
                        time.sleep(0.25)
                        continue

                if self.provider_type == "gemini-free":
                    print(f"    [!] خطای Gemini رایگان ({self.model_name}): {str(e)[:120]}")
                    if any(x in err_str for x in ("429", "barderror", "http ", "خالی", "ریدایرکت")):
                        if self._switch_to_next_model(reason="gemini-free خطا → مدل بعدی"):
                            time.sleep(0.4)
                            continue
                    if attempt >= 2 and self._switch_to_next_model(reason="gemini-free تلاش مجدد"):
                        time.sleep(0.4)
                        continue
                    if attempt < self.max_retries:
                        time.sleep(min(1.0 * attempt, 3.0))
                        continue

                if self.provider_type == "gemini" and _HAS_GEMINI:

                    if self._is_banned_or_invalid_key_error(e):
                        if self._remove_current_key_and_switch(reason=str(e)[:120]):
                            continue
                        if not self._api_keys:
                            raise GeminiQuotaExhausted("همه کلیدها نامعتبر/بن شدند.") from e

                    if self._is_daily_quota_error(e):
                        if self._daily_fail_model == self.model_name:
                            self._daily_fail_streak += 1
                        else:
                            self._daily_fail_model = self.model_name
                            self._daily_fail_streak = 1
                        print(f"    [!] محدودیت روی {self.model_name} "
                              f"(کلید {self._key_index + 1}/{len(self._api_keys)}, "
                              f"streak={self._daily_fail_streak})")

                        if self._daily_fail_streak >= 2:
                            self._daily_fail_streak = 0
                            self._daily_fail_model = ""
                            if self._drop_current_model_and_switch(reason="سهمیه/محدودیت مدل"):
                                continue
                            if self._switch_to_next_model(reason="سهمیه مدل"):
                                continue
                        if self._switch_to_next_key(reason="سهمیه"):
                            continue
                        if self._switch_to_next_model(reason="سهمیه همه کلیدها"):
                            self._daily_fail_streak = 0
                            if self._api_keys:
                                self._key_index = 0
                                self._apply_api_key(self._api_keys[0])
                            continue
                        raise GeminiQuotaExhausted(
                            "سهمیه همه کلیدها و مدل‌ها تموم شده."
                        ) from e

                    if self._is_rate_or_model_quota_error(e):
                        print(f"    [!] محدودیت مدل/نرخ روی {self.model_name} "
                              f"(کلید {self._key_index + 1}/{len(self._api_keys)})")
                        if self._is_daily_quota_error(e):
                            self._daily_dead[(self.model_name,
                                              self._current_api_key())] = True
                            tried = {k for (m, k) in self._daily_dead
                                     if m == self.model_name}
                            if len(tried) < len(self._api_keys) \
                                    and self._switch_to_next_key(
                                        reason="سهمیهٔ روزانه", cycle=True):
                                self._recreate_api_client()
                                time.sleep(0.3)
                                continue
                            if self._drop_current_model_and_switch(
                                    reason="سهمیهٔ روزانهٔ این مدل"):
                                continue
                        if len(set(self._model_cascade or [])) > 1 \
                                and self._switch_to_next_model(
                                    reason="rate→تعویض فوری مدل"):
                            self._recreate_api_client()
                            time.sleep(0.2)
                            continue
                        _rd = self._mark_key_cooldown(e)
                        wait_s = (min(max(_rd, 2.0 + attempt), 60.0) if _rd
                                  else min(2.0 + attempt, 6.0))
                        print(f"    [*] صبر {wait_s:.0f} ثانیه برای بازیابی سهمیه...")
                        time.sleep(wait_s)
                        if self._switch_to_next_key(reason="rate مدل",
                                                    cycle=True):
                            self._recreate_api_client()
                            time.sleep(0.3)
                            continue
                        if self._switch_to_next_model(reason="quota/rate مدل"):
                            self._recreate_api_client()
                            time.sleep(0.5)
                            continue
                        if not hasattr(self, "_cascade_full_cycles"):
                            self._cascade_full_cycles = 0
                        self._cascade_full_cycles += 1
                        if self._cascade_full_cycles <= 1:
                            self._reset_model_cascade(reason="rate→ریست مدل‌ها")
                            self._recreate_api_client()
                            time.sleep(1.0)
                            continue
                        self._cascade_full_cycles = 0
                        if self._switch_to_next_key(reason="after full cascade", cycle=True):
                            self._reset_model_cascade(reason="کلید جدید")
                            self._recreate_api_client()
                            time.sleep(1.5)
                            continue
                        if attempt < self.max_retries:
                            time.sleep(2.0)
                            continue

                    if self._is_model_permanently_gone(e):
                        msg_l = str(e).lower()

                        is_404 = "404" in str(e) or "not_found" in msg_l or "not found" in msg_l
                        core = self.model_name.lower().replace("models/", "")
                        is_core_flash = any(
                            core == x or core.startswith(x)
                            for x in (
                                "gemini-3.8-flash", "gemini-3.7-flash", "gemini-3.6-flash", "gemini-3.5-flash", "gemini-3.1-flash",
                                "gemini-flash-latest", "gemini-flash-lite-latest",
                                "gemini-3.5-flash-lite", "gemini-3.1-flash-lite",
                            )
                        )
                        suggested = self._extract_suggested_model(e)
                        if suggested:
                            print(f"    [!] مدل «{self.model_name}» دیگر در دسترس نیست → "
                                  f"پیشنهاد API: {suggested}")
                            self._note_model_fail()

                            dead = self.model_name
                            cascade = [x for x in (self._model_cascade or []) if x != dead]
                            if suggested not in cascade:
                                cascade.insert(0, suggested)
                            else:
                                cascade = [suggested] + [x for x in cascade if x != suggested]
                            self._model_cascade = cascade
                            self._model_index = 0
                            self.model_name = suggested
                            self._set_thread_model(suggested, 0)
                            self._recreate_api_client()
                            time.sleep(0.5)
                            continue
                        if is_404 and is_core_flash:
                            print(f"    [!] 404 روی {self.model_name} با این کلید → کلید بعدی "
                                  f"(مدل اصلی حذف نمی‌شود)")
                            if self._switch_to_next_key(reason="404 key", cycle=True):
                                self._recreate_api_client()
                                time.sleep(0.8)
                                continue
                            print(f"    [!] همه کلیدها روی {self.model_name} 404 → مدل بعدی")
                            if self._drop_current_model_and_switch(reason="404 all keys"):
                                self._recreate_api_client()
                                time.sleep(0.5)
                                continue
                            if self._switch_to_next_model(reason="404 all keys"):
                                self._recreate_api_client()
                                continue
                        else:
                            if self._note_model_fail():
                                self._reset_model_cascade(reason="۳ بار ناموجودِ مدل")
                                self._recreate_api_client()
                                time.sleep(0.3)
                                continue
                            print(f"    [!] مدل «{self.model_name}» ناسازگار → بعدی")
                            if self._drop_current_model_and_switch(reason=str(e)[:80]):
                                time.sleep(0.5)
                                continue
                            if self._switch_to_next_model(reason="gone"):
                                time.sleep(0.3)
                                continue

                    if self._is_model_unavailable_error(e):
                        if "high demand" in err_str \
                                or "spikes in demand" in err_str:
                            _w503 = min(15.0 + 10.0 * attempt, 45.0)
                            print(f"    [*] سرورِ Gemini شلوغ است (503) — "
                                  f"صبر {_w503:.0f}ثانیه…")
                            time.sleep(_w503)
                            try:
                                if self._api_keys and len(self._api_keys) > 1:
                                    self._switch_to_next_key(reason="503",
                                                             cycle=True)
                                    self._recreate_api_client()
                            except Exception:
                                pass
                            if attempt < self.max_retries:
                                continue
                        if self._note_model_fail():
                            self._reset_model_cascade(reason="۳ بار UNAVAILABLE")
                            self._recreate_api_client()
                            time.sleep(0.3)
                            continue
                        if self._switch_to_next_model(reason="UNAVAILABLE"):
                            time.sleep(0.2)
                            continue
                        if self._switch_to_next_key(reason="model unavailable", cycle=False):
                            time.sleep(0.3)
                            continue

                if self.provider_type == "aistudio" and (
                        "404" in _es or "مدل پیدا نشد" in _es
                        or "requested entity was not found" in err_str):
                    print(f"    [!] مدل «{self.model_name}» در AI Studio موجود نیست "
                          "(404) → همین مدل بن میشود و مدلِ بعدی امتحان میشود.")
                    _dead = ""
                    try:
                        _dead = (self._thread_model()
                                 or self.model_name or "").strip()
                    except Exception:
                        _dead = (self.model_name or "").strip()
                    if _dead:
                        try:
                            self._model_banned.add(_dead)
                            self._model_fail_counts.pop(_dead, None)
                        except Exception:
                            pass
                        try:
                            _tls = getattr(self, "_tls", None)
                            if _tls is not None:
                                _lc = getattr(_tls, "local_cascade", None)
                                if _lc and _dead in _lc:
                                    _li = int(getattr(
                                        _tls, "local_index", 0) or 0)
                                    _tls.local_cascade = [
                                        m for m in _lc if m != _dead]
                                    if _tls.local_cascade:
                                        if _li >= len(_tls.local_cascade):
                                            _tls.local_index = (
                                                len(_tls.local_cascade) - 1)
                                    else:
                                        _tls.local_index = 0
                        except Exception:
                            pass
                    if self._drop_current_model_and_switch(
                            reason="مدلِ نامعتبر (404)"):
                        self._recreate_api_client()
                        time.sleep(0.2)
                        continue
                    print("    [!] مدلِ دیگری در صف نیست — رفتن به تلاشِ نهایی.")
                    break

                if self._is_rate_or_model_quota_error(e) or any(
                    x in err_str for x in ("rate limit", "429", "quota", "insufficient_quota")
                ):
                    print(f"    [!] محدودیت نرخ/سهمیه ({self.provider}/{self.model_name})...")
                    if self._is_daily_quota_error(e):
                        self._daily_dead[(self.model_name,
                                          self._current_api_key())] = True
                        tried = {k for (m, k) in self._daily_dead
                                 if m == self.model_name}
                        if len(tried) < len(self._api_keys) \
                                and self._switch_to_next_key(
                                    reason="سهمیهٔ روزانه", cycle=True):
                            self._recreate_api_client()
                            time.sleep(0.3)
                            continue
                        if self._drop_current_model_and_switch(
                                reason="سهمیهٔ روزانهٔ این مدل"):
                            continue
                    if len(set(self._model_cascade or [])) > 1 \
                            and self._switch_to_next_model(
                                reason="rate→تعویض فوری مدل"):
                        self._recreate_api_client()
                        time.sleep(0.2)
                        continue
                    if self._switch_to_next_key(reason="rate/quota", cycle=True):
                        self._recreate_api_client()
                        time.sleep(0.3)
                        continue
                    _rd = self._mark_key_cooldown(e)
                    wait_s = (min(max(_rd, 3.0 + attempt), 60.0) if _rd
                              else min(3.0 + attempt, 8.0))
                    print(f"    [*] صبر {wait_s:.0f} ثانیه برای بازیابی سهمیه...")
                    time.sleep(wait_s)
                    if self._switch_to_next_model(reason="rate/quota"):
                        time.sleep(0.5)
                        continue
                if self._is_banned_or_invalid_key_error(e) or any(
                    x in err_str for x in ("invalid api key", "authentication", "incorrect api key")
                ):
                    print(f"    [!] کلید نامعتبر ({self.provider})...")
                    if self._remove_current_key_and_switch(reason=str(e)[:100]):
                        continue

                _ais_k = str(getattr(e, "ais_kind", "") or "")
                if self.provider_type == "aistudio" and (
                        _ais_k in ("verify", "auth", "account_unsupported", "region")
                        or any(x in err_str for x in (
                            "verify-account", "تأیید هویت",
                            "کوکی ai studio باطل", "account not supported",
                            "مشکل حساب دارند", "منطقهٔ پشتیبانی‌نشده",
                        ))):
                    print(f"    [X] خطای حساب AI Studio: {e}")
                    if self._switch_to_next_key(reason="خطای حساب AI Studio", cycle=False):
                        self._recreate_api_client()
                        time.sleep(0.3)
                        continue
                    self._ais_fatal_err = str(e)
                    return

                if ("403" in err_str or "forbidden" in err_str.lower()
                        or "does not have permission" in err_str.lower()
                        or _ais_k == "permission"):
                    print(f"    [!] دسترسی رد شد (403) — {self.provider}/{self.model_name}")
                    if self.provider_type == "aistudio":
                        _dead403 = ""
                        try:
                            _dead403 = (self._thread_model()
                                        or self.model_name or "").strip()
                        except Exception:
                            _dead403 = (self.model_name or "").strip()
                        if _dead403:
                            try:
                                self._model_banned.add(_dead403)
                            except Exception:
                                pass
                        if self._drop_current_model_and_switch(reason="403 permission"):
                            time.sleep(0.3)
                            continue
                    elif self._switch_to_next_model(reason="403 permission"):
                        time.sleep(0.3)
                        continue
                    if self._switch_to_next_key(reason="403 permission", cycle=True):
                        time.sleep(0.5)
                        continue
                    if self.provider_type == "aistudio":
                        print(f"    [X] خطای دسترسی AI Studio (403): {last_err}")
                        self._ais_fatal_err = str(last_err or "")
                    else:
                        print("    [X] هیچ کلید/مدلی به Gemini دسترسی ندارد (403). "
                              "احتمالاً شبکهٔ شما به سرویس گوگل مسدود است — VPN/پروکسی روشن کنید.")
                    return

                print(f"    [!] تلاش {attempt}/{self.max_retries} ناموفق: {last_err}")
                if attempt < self.max_retries:
                    time.sleep(delay)
                    delay = min(delay * 1.5, 3.0)

        print(f"    [!] {self.max_retries} تلاش ناموفق — ریست کامل و تلاش نهایی...")
        try:
            print("    [*] صبر ۲ ثانیه قبل از تلاش نهایی...")
            time.sleep(2.0)
            self._reset_model_cascade(reason="تلاش نهایی")
            if self._api_keys and len(self._api_keys) > 1:
                self._pick_random_api_key(reason="تلاش نهایی")
            else:
                self._recreate_api_client()
            work_regions = [r for r in work_regions if not (r.translated_text or "").strip()]
            if not work_regions:
                return
            try:
                self._note_style_samples(regions)
            except Exception:
                pass
            user_prompt = _make_prompt()
            with self._api_lock:
                if self.provider_type == "gemini":
                    text_final = self._translate_with_gemini(user_prompt, system_instruction)
                else:
                    text_final = self._translate_via_provider(user_prompt, system_instruction)
            self._parse_translation_response(text_final, work_regions)
            try:
                self._mt_dupes_record(regions)
            except Exception:
                pass
            try:
                MangaTranslator._fanout_duplicate_translations(regions)
            except Exception:
                pass
            for r in work_regions:
                if not (getattr(r, "bubble_style", None) or "").strip():
                    r.bubble_style = "normal"
                fa = (r.translated_text or "").strip()
                if fa:
                    print(f"    ← بالن[{r.id}] (نهایی): {fa[:70]}{'…' if len(fa) > 70 else ''}")
            got = sum(
                1 for r in work_regions
                if str(getattr(r, "translated_text", "") or "").strip()
            )
            if got:
                self._last_good_model = self.model_name
                self._note_model_ok(self.model_name)
                print(f"[فاز ۳ - نهایی {self.model_name}] {got} بالن نجات یافت.")
                return
        except JobCancelled:
            raise
        except Exception as e:
            print(f"    [!] تلاش نهایی هم شکست: {e}")
        print(f"    [!] ترجمه‌ی این بخش بعد از {self.max_retries}+1 تلاش ناموفق موند.")
        try:
            if self._force_translate_missing(regions):
                print("    [✓] حبابهای خالی نجات یافتند (189).")
        except Exception as _e:
            print(f"    [!] نجاتِ نهایی: {str(_e)[:80]}")

    def _force_translate_missing(self, regions: List[TextRegion]) -> int:
        missing = [r for r in regions
                   if not str(getattr(r, "translated_text", "") or "").strip()
                   and str(getattr(r, "source_text", "") or "").strip()]
        if not missing:
            return 0
        try:
            _n_dup0 = self._mt_dupes_prefill(regions)
            _n_dup0 += MangaTranslator._fanout_duplicate_translations(regions)
            if _n_dup0:
                print(f"    [✓] {_n_dup0} دیالوگِ تکراری بدونِ درخواستِ جدید پر شد")
        except Exception:
            pass
        missing = [r for r in regions
                   if not str(getattr(r, "translated_text", "") or "").strip()
                   and str(getattr(r, "source_text", "") or "").strip()]
        if not missing:
            return 0
        _total_missing = len(missing)
        sys_inst = self._get_system_instruction()
        try:
            _rules0 = (getattr(self, "custom_instruction", "") or "").strip() \
                or PROMPT_PRESETS[resolve_prompt_mode(
                    getattr(self, "prompt_mode", "professional"),
                    getattr(self, "provider", "gemini"),
                    getattr(self, "model_name", ""))]
        except Exception:
            _rules0 = ""
        try:
            _jp0 = bool(self._ocr_lang_flags()[2])
        except Exception:
            _jp0 = False
        fixed = 0
        _max_rounds = 3
        for _round in range(1, _max_rounds + 1):
            if not missing:
                break
            try:
                _dup_seen0: dict = {}
                _missing_u: List[TextRegion] = []
                for r in missing:
                    _dk0 = self._mt_norm(r.source_text)
                    if _dk0 and _dk0 in _dup_seen0:
                        continue
                    if _dk0:
                        _dup_seen0[_dk0] = True
                    _missing_u.append(r)
                if len(_missing_u) < len(missing):
                    print(f"    [*] {len(missing) - len(_missing_u)} متنِ تکراری "
                          f"→ فقط یک‌بار در نجاتِ دسته‌ای")
                pages, region_page = self._mt_pages_payload(_missing_u)
                p_batch = mt_user_prompt(
                    _rules0, pages, _jp0, style_ref=self._style_ref_samples(),
                    target_lang=getattr(self, "target_lang", "fa"),
                    context=self._glossary_prompt_block() + self._brief_prompt_block())
                if _round == 1:
                    print(f"    {_total_missing} حبابِ بدونِ ترجمه — نجاتِ دسته‌ای "
                          f"در یک درخواست…")
                else:
                    print(f"    [*] نجاتِ دور {_round}: {len(missing)} حبابِ مانده "
                          f"— همه با هم در یک درخواست…")
                with self._api_lock:
                    self._mt_rescue_calls = int(getattr(
                        self, "_mt_rescue_calls", 0)) + 1
                    if self.provider_type == "gemini":
                        t_batch = self._translate_with_gemini(p_batch, sys_inst)
                    else:
                        t_batch = self._translate_via_provider(p_batch, sys_inst)
                try:
                    self._parse_translation_response(t_batch, _missing_u, region_page)
                except Exception:
                    pass
                try:
                    self._mt_dupes_record(regions)
                    MangaTranslator._fanout_duplicate_translations(regions)
                except Exception:
                    pass
            except JobCancelled:
                raise
            except Exception as e:
                print(f"    [!] نجاتِ دسته‌ای (دور {_round}) ناموفق: {str(e)[:120]}")
                _fk = str(getattr(e, "ais_kind", "") or "")
                _fl = str(e).lower()
                if self.provider_type == "aistudio" and (
                        _fk in ("verify", "auth", "account_unsupported", "region")
                        or any(x in _fl for x in (
                            "verify-account", "تأیید هویت",
                            "کوکی ai studio باطل", "account not supported",
                            "مشکل حساب دارند",
                        ))):
                    self._ais_fatal_err = str(e)
                    break
                if (self.provider_type == "aistudio"
                        and ("404" in str(e) or "مدل پیدا نشد" in str(e)
                             or "requested entity was not found"
                             in str(e).lower())):
                    _dead0 = ""
                    try:
                        _dead0 = (self._thread_model()
                                  or self.model_name or "").strip()
                    except Exception:
                        _dead0 = (self.model_name or "").strip()
                    if _dead0:
                        try:
                            self._model_banned.add(_dead0)
                            self._model_fail_counts.pop(_dead0, None)
                        except Exception:
                            pass
                        try:
                            if self._model_cascade:
                                self._model_cascade = [
                                    m for m in self._model_cascade
                                    if m != _dead0]
                        except Exception:
                            pass
                    self._switch_to_next_model(reason="نجاتِ 404 → مدل بعدی")
                    continue
                if self._is_rate_or_model_quota_error(e):
                    try:
                        if self._api_keys and len(self._api_keys) > 1:
                            self._pick_random_api_key(reason="نجاتِ ۴۲۹/503")
                    except Exception:
                        pass
                    time.sleep(min(2.5 * _round, 7.0))
                    continue
            _before = len(missing)
            missing = [r for r in regions
                       if not str(getattr(r, "translated_text", "") or "").strip()
                       and str(getattr(r, "source_text", "") or "").strip()]
            _got = _before - len(missing)
            fixed += _got
            if _got:
                print(f"    [✓] نجاتِ دسته‌ای (دور {_round}): {_got} حباب پر شد.")
            if not missing:
                break
            if _round < _max_rounds:
                _wait = min(2.0 * _round, 5.0)
                print(f"    [!] {len(missing)} حباب هنوز خالی — صبر {_wait:.0f}ثانیه "
                      f"و یک درخواستِ جمعیِ دیگر…")
                time.sleep(_wait)
                try:
                    if self._api_keys and len(self._api_keys) > 1:
                        self._pick_random_api_key(reason=f"نجاتِ دور {_round + 1}")
                except Exception:
                    pass
                try:
                    if self._model_cascade and len(self._model_cascade) > 1:
                        self._switch_to_next_model(reason=f"نجاتِ دور {_round + 1}")
                except Exception:
                    pass
        return fixed

    @staticmethod
    def _shape_farsi(text: str) -> str:
        return MangaTranslator._shape_farsi_cached(str(text or ""))

    @staticmethod
    @__import__("functools").lru_cache(maxsize=4096)
    def _shape_farsi_cached(text: str) -> str:
        # python-bidi's pure Python algorithm cannot process isolate controls.
        text = re.sub(r"[\u202a-\u202e\u2066-\u2069]", "", text)
        reshaped = arabic_reshaper.reshape(text)
        if re.search(r"[\u0621-\u064a\u0671-\u06d3]", text):
            return get_display(reshaped, base_dir="R")
        return get_display(reshaped)

    _FA_PROBE_CACHE: Optional[str] = None
    _FONT_COVER_CACHE: Dict[str, bool] = {}
