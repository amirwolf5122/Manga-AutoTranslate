"""Offline checks for long chapter prompts and interrupted translations."""
import json
import unittest
from types import SimpleNamespace

import manga as m


class SpokenChapter(unittest.TestCase):
    def setUp(self):
        self.tr = object.__new__(m.MangaTranslator)

    def test_long_chapter_is_one_payload_with_original_ids(self):
        pages = [{"filename": f"p{i}", "dialogues": [[1, "A"], [2, "B"]]}
                 for i in range(1, 101)]
        pages[40]["dialogues"] = []
        for model in ("gemini-3.1-flash-lite", "gemini-3.5-flash-lite"):
            for mode in ("lite", "professional"):
                rules = m.prompt_preset_text(mode, "gemini", model)
                prompt = m.mt_user_prompt(rules, pages)
                payload = prompt.split("PAGES (JSON):", 1)[1].lstrip()
                decoded, end = json.JSONDecoder().raw_decode(payload)
                self.assertEqual(decoded, [[p["filename"], p["dialogues"]] for p in pages])
                self.assertIn(m.HIDDEN_ID_RULE_TEXT, prompt)
                self.assertIn(m._MT_TAIL_GUARD.strip(), payload[end:])
                self.assertEqual(prompt.count("PAGES (JSON):"), 1)

    def test_old_presets_migrate_but_user_edits_stay(self):
        for old in (m._PREVIOUS_PRO, m._PREVIOUS_LITE):
            self.assertTrue(m.is_known_default_instruction(old))
            self.assertFalse(m.is_known_default_instruction(old + " extra"))
        self.assertIn("my custom rule", m.mt_user_prompt("my custom rule", []))

    def test_continuation_keeps_opening_and_recent_real_lines(self):
        def sample(i):
            return SimpleNamespace(source_text=f'line "{i}"', translated_text=f"این هم متن شماره {i}")
        rows = [sample(i) for i in range(35)]
        for batch in (rows[:8], rows[8:], rows):
            self.tr._note_style_samples(batch)
        refs = self.tr._style_ref_samples()
        self.assertEqual([a for a, _ in refs], [rows[i].source_text for i in (0, 1, 2, 32, 33, 34)])
        prompt = m.mt_user_prompt("rules", [], style_ref=refs, context="glossary")
        self.assertIn('line \\"0\\"', prompt)
        self.assertIn("glossary", prompt)
        self.assertEqual(self.tr._style_ref_samples(), refs)

    def test_skip_missing_and_irrelevant_examples(self):
        rows = [SimpleNamespace(source_text="line", translated_text=x)
                for x in ("", "[CENSORED]", "123 456 789 012", "line")]
        self.tr._note_style_samples(rows)
        self.assertEqual(self.tr._style_ref_samples(), [])

    def test_japanese_and_plain_prompts_keep_their_contract(self):
        self.assertIn(m.MT_JP_SYSTEM_RULE, m.mt_system_instruction(japanese=True))
        self.assertIn("PLAIN TEXT OUTPUT ONLY", m.mt_plain_system_instruction())
        self.assertEqual(m.MT_JSON_SCHEMA["items"]["required"], ["filename", "translations"])
        self.assertIn(m._MT_VOICE, m.mt_system_instruction())
