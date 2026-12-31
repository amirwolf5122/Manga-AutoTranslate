"""Language switching must not change source OCR, model protocol or other users."""
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from PIL import Image, ImageDraw

import manga as m
from manga_sections import languages as lang, locales, reader_review


class Languages(unittest.TestCase):
    def test_conflicting_output_is_rejected_before_provider_setup(self):
        for sources, target in [
            ("en", "en"), (None, "en-GB"), ("en", "English"), ("en", "en-US"),
            ("en", "English (US)"), ("zh", "Chinese (Traditional)"),
            ("zh", "zh"), ("zh", "zh-Hant"), ("zh", "Chinese"), ("zh", "中文"),
            ("zh", "简体中文"), (["cn"], "繁體中文"), ("ja", "日本語"), ("ko", "한국어"),
            ("en ja", "ja"), (["ja", "zh"], "zh-Hant"), ("multi", "ko"),
        ]:
            with self.subTest(sources=sources, target=target):
                with self.assertRaisesRegex(ValueError, "Choose a different"):
                    lang.check_pair(sources, target)
        for retouch in (False, True):
            with self.assertRaisesRegex(ValueError, "Choose a different"):
                m.MangaTranslator(api_key="", ocr_langs=["zh"], target_lang="zh-Hant",
                                  retouch_mode=retouch)

    def test_distinct_pairs_and_cleanup(self):
        for sources, target in [("en", "zh"), ("zh", "en"), ("ja ko", "zh"),
                                (["zh", "ja"], "en"), ("multi", "fa"), ("ko", "ar"),
                                ("en", "Tunisian Arabic"), ("en", "fr-CA")]:
            self.assertEqual(lang.check_pair(sources, target), target)
        self.assertEqual(lang.check_pair("en", "en", clean_only=True), "en")
        for _, ui in lang.choices(interface=True):
            with self.assertRaises(ValueError):
                lang.check_pair("zh", "zh", ui=ui)

    def test_language_table_tracks_language_options(self):
        root = Path(__file__).resolve().parents[1]
        for name in ("README.md", "README.en.md"):
            self.assertIn("(LANGUAGES.md)", (root / name).read_text(encoding="utf-8"))
        path = root / "LANGUAGES.md"
        table = path.read_text(encoding="utf-8").split("# Supported languages", 1)[1]
        rows = [line.split("|") for line in table.splitlines() if "| `" in line]
        codes = [row[3].strip(" `") for row in rows]
        self.assertCountEqual(codes, locales.LANGUAGES.keys())
        self.assertEqual({code for code, row in zip(codes, rows) if row[4].strip() == "Yes"},
                         {"en", "zh", "ja", "ko"})
        self.assertEqual({code for code, row in zip(codes, rows) if row[5].strip() == "Yes"},
                         {code for _, code in lang.choices(interface=True)})

    def test_cloud_matches_interface_languages(self):
        path = Path(__file__).resolve().parents[1] / "cloud-apps/launcher/locales.json"
        catalog = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(catalog["options"], [
            {"code": code, "name": label, "dir": lang.direction(code)}
            for label, code in lang.choices(interface=True)
        ])
        messages = catalog["messages"]
        self.assertEqual(set(messages), {item["code"] for item in catalog["options"]})
        for code, labels in messages.items():
            self.assertTrue(labels.keys() <= messages["en"].keys(), code)
            self.assertTrue(all(isinstance(v, str) and v.strip() for v in labels.values()), code)
        self.assertEqual(messages["fa"].keys(), messages["en"].keys())

    def test_selectors(self):
        codes = {code for _, code in lang.choices()}
        self.assertTrue({"ar", "fa", "en", "ja", "zh-Hant", "ur", "hi", "fr", "ko"} <= codes)
        self.assertGreater(len(codes), 200)
        for label, code in lang.choices(True):
            self.assertTrue(label)
            if code != "fa":
                self.assertEqual(len(locales.LABELS[code]), len(locales.KEYS))
                self.assertTrue(all(locales.LABELS[code]))
        self.assertEqual(lang.normalize("العربية"), "ar")
        self.assertEqual(lang.normalize("Japanese"), "ja")
        self.assertEqual(lang.normalize(""), "fa")
        self.assertEqual(lang.normalize("  Tunisian   Arabic "), "Tunisian Arabic")
        with self.assertRaises(ValueError):
            lang.normalize("../test")

    def test_localized_preview_is_the_applied_style(self):
        for style, visible in lang.DIALOGUE_RULES.items():
            self.assertTrue(visible.strip())
            self.assertTrue(m.is_known_default_instruction(visible))
            for default in (visible, m.PROMPT_PRESETS[style], m.visible_prompt_presets()[style]):
                self.assertIn(visible, m.mt_user_prompt(default, [], target_lang="de"))
        self.assertEqual(m.localized_instruction("Custom voice"), "Custom voice")

    def test_prompt_and_schema_are_isolated(self):
        original = str(m.MT_JSON_SCHEMA)
        for code in ("ar", "ru", "ja", "Tunisian Arabic"):
            target = lang.target_name(code)
            self.assertIn(target, m.mt_plain_system_instruction(target_lang=code))
            self.assertIn(target, m.mt_system_instruction(target_lang=code))
            self.assertIn(target, str(lang.schema(m.MT_JSON_SCHEMA, code)))
            prompt = m.mt_user_prompt(m.PROMPT_PRESETS["professional"], [], target_lang=code)
            self.assertIn(target, prompt)
            self.assertNotIn("فارسی", prompt)
            self.assertIn("Use formal dialogue", m.mt_user_prompt("Use formal dialogue", [], target_lang=code))
        self.assertEqual(str(m.MT_JSON_SCHEMA), original)

    def test_translation_keeps_script(self):
        for code, text in [("ja", "今日は？"), ("en", "All good?"), ("ko", "네!"), ("zh", "你好吗？"),
                           ("fr", "Déjà vu ?"), ("ar", "أهلاً بك؟")]:
            self.assertEqual(m.MangaTranslator._cleanup_translation(text, code), text)
            self.assertFalse(reader_review.issues("Hello", text, target=code))

    def test_glossary_and_cache(self):
        tr = object.__new__(m.MangaTranslator)
        tr.glossary_path = None
        with TemporaryDirectory() as d:
            dirs = set()
            for code in ("fa", "fr", "ar", "Tunisian Arabic"):
                tr.target_lang = code
                tr.set_glossary_output_dir(d)
                dirs.add(tr._glossary_out_dir)
            self.assertEqual(len(dirs), 4)

    def test_bubble_bounds(self):
        font = str(Path(__file__).resolve().parents[1] / "fonts" / "Amiri-Regular.ttf")
        for code, text in [("ar", "كيف حالك اليوم؟"), ("en", "Really? All of them?")]:
            img = Image.new("RGB", (240, 150))
            size = lang.draw_text(ImageDraw.Draw(img), (20, 20, 200, 110), text, code, font, 46,
                                  "white", "white")
            x, y, r, b = img.getbbox()
            self.assertGreater(size, 10)
            self.assertTrue(20 <= x < r <= 220 and 20 <= y < b <= 130, img.getbbox())

    def test_non_spaced_clusters(self):
        self.assertEqual(lang._clusters("किताब"), ["कि", "ता", "ब"])
        self.assertEqual(lang._clusters("雨です"), ["雨", "で", "す"])

    def test_target_direction_independent_of_ui_and_first_word(self):
        for target in ("fa", "ar-EG", "he", "ur", "Tunisian Arabic", "ps", "ckb", "az-Arab"):
            self.assertEqual(lang.direction(target, "Alex 42"), "rtl", target)
        for target in ("en", "ja", "zh-Hant", "hi", "en-GB", "pt-BR", "ar-Latn"):
            self.assertEqual(lang.direction(target, "علی"), "ltr", target)
        self.assertEqual(lang.direction("custom", "2026 שלום"), "rtl")

    def test_full_locale_packs(self):
        for code in locales.LABELS:
            rows = locales.extra_labels(code)
            self.assertEqual(len(rows), len(locales.EXTRA_KEYS), code)
            self.assertTrue(all(x.strip() for x in rows), code)
            data = lang.interface_data({}, code)
            self.assertEqual(data["code"], code)
            for key in ("Drop File Here", "Click to Upload", "منابع", "کتابخانه",
                        "نکو", "حالت‌ها", "لباس", "تنظیمات", "بازبینی فصل"):
                self.assertTrue(data["strings"][key], (code, key))
        en = lang.interface_data({}, "en")["strings"]
        self.assertEqual(en["کتابخانه"], "Library")
        self.assertEqual(en["منوی نکو"], "Neko menu")
        self.assertEqual(lang.interface_data({}, "ar")["strings"]["منابع"], "المصادر")
        self.assertIn("آپلود", lang.interface_data({}, "fa")["strings"]["Click to Upload"])
        self.assertNotIn("</script><script>", lang.reader_script({"text": "</script><script>"}))

    def test_regular_script_selection(self):
        for ch, code, name in [("ह", "hi", "Devanagari"), ("س", "ar", "Arabic"),
                               ("漢", "zh-Hant", "CJK-TC"), ("語", "ja", "CJK-JP"),
                               ("汉", "zh", "CJK-SC"), ("한", "ko", "CJK-KR"),
                               ("ก", "th", "Thai"), ("অ", "bn", "Bengali")]:
            self.assertEqual(lang._script(ch, code), name)
        for name in set(lang._BLOCKS.values()) | {r[-1] for r in lang._RANGES}:
            self.assertIn(name, lang._NOTO)

    def test_verified_download_cache_and_offline(self):
        import hashlib
        import io
        import os
        from unittest.mock import patch
        content = b"sample regular font"
        spec = ("notofonts/test/Regular.ttf", hashlib.sha256(content).hexdigest())
        with TemporaryDirectory() as d, patch.dict(lang._NOTO, {"Test": spec}), \
                patch.dict(os.environ, MANGA_FONT_CACHE=d, MANGA_FONT_OFFLINE="0"), \
                patch("urllib.request.urlopen", return_value=io.BytesIO(content)) as fetch:
            path = Path(lang._regular("Test"))
            self.assertEqual(path.read_bytes(), content)
            self.assertEqual(lang._regular("Test"), str(path))
            fetch.assert_called_once()
            os.environ["MANGA_FONT_OFFLINE"] = "1"
            self.assertEqual(lang._regular("Test"), str(path))
            path.unlink()
            self.assertFalse(lang._regular("Test"))
            fetch.assert_called_once()
            os.environ["MANGA_FONT_OFFLINE"] = "0"
            fetch.return_value = io.BytesIO(b"wrong file")
            self.assertFalse(lang._regular("Test"))
            self.assertFalse(path.exists())

    def test_mixed_script_fallback_keeps_both_runs(self):
        from unittest.mock import patch
        font = str(Path(__file__).resolve().parents[1] / "fonts" / "Amiri-Regular.ttf")

        def choose(preferred, code, letters, main):
            if any(c.isascii() for c in letters) and any(not c.isascii() for c in letters):
                raise ValueError("No single font contains both scripts")
            # Two distinct paths to the fixture simulate separate font faces.
            return (font if letters.isascii() else str(Path(font).parent) + "/./Amiri-Regular.ttf", 0)

        img = Image.new("L", (380, 160))
        draw = ImageDraw.Draw(img)
        with patch.object(lang, "_choose_font", side_effect=choose), \
                patch.object(draw, "text", wraps=draw.text) as render:
            lang.draw_text(draw, (10, 10, 360, 140), "مرحبا Alex", "ar", None, 36, 255, 255)
        self.assertEqual(len(render.call_args_list), 2)
        self.assertIn("Alex", render.call_args_list[0].args[1])
        x, y, r, b = img.getbbox()
        self.assertTrue(10 <= x < r <= 370 and 10 <= y < b <= 150)

    def test_browser_locale_does_not_determine_upload_and_log_language(self):
        for code in ("en", "ar", "de", "ja"):
            strings = lang.interface_data({}, code)["strings"]
            self.assertEqual(strings["فایل را اینجا رها کنید"], strings["Drop File Here"])
            self.assertEqual(strings["برای آپلود کلیک کنید"], strings["Click to Upload"])
            self.assertEqual(strings["یا"], strings["or"])
            self.assertEqual(strings["— لاگ بعد از شروع ترجمه اینجا می‌آید —"],
                             locales.LABELS[code][locales.KEYS.index("log_ph")])

    def test_dropdown_values_survive_locale_changes(self):
        for code in ["fa", *locales.LABELS]:
            tokens, devices = lang.option_labels(code, "T4")
            self.assertEqual([v for _, v in tokens], ["auto", "8192", "16384", "32768", "65536", "custom"])
            self.assertEqual([v for _, v in devices], ["auto", "cpu", "gpu"])
        self.assertEqual(lang.option_labels("en")[0][0], ("Automatic", "auto"))
        self.assertEqual(lang.option_labels("fa")[0][0], ("خودکار (پیش‌فرض)", "auto"))
