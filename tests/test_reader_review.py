"""Reader index, QA, history and archive safety without network or model downloads."""
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import cv2
import numpy as np
import manga
from manga_sections import reader_review as review, retouch_core as reader


class Review(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.live = self.root / "live"
        self.live.mkdir()
        self.cache = self.root / "chapter.cache"
        folder = self.cache / "out_test"
        folder.mkdir(parents=True)
        self.path = folder / "0001_page.png"
        self.img = np.full((150, 300, 3), 255, np.uint8)
        cv2.putText(self.img, "Amir", (30, 80), 0, 1, (0, 0, 0), 2)
        cv2.imwrite(str(self.path), self.img)
        cv2.imwrite(str(self.live/"live_0001.jpg"), self.img)
        with patch.dict(os.environ, MANGA_LIVE_DIR=str(self.live)):
            manga._live_original(str(self.path), 1)
        self.region = SimpleNamespace(source_text="Amir", translated_text="Amir",
            rect=(25, 45, 80, 45), kind="dialogue",
            ocr_polys=[np.int32([[25,45],[104,45],[104,89],[25,89]])])
        review.record(self.live, 1, self.path, [self.region], self.img.shape)
        self.dest = self.root/"chapter.zip"
        s = self.s = object.__new__(reader._Session)
        s.ctx = dict(platform="web", out_v=str(self.dest), live_dir=str(self.live))
        s.token, s.closed = "session", False
        s.undo, s.redo, s.hist = [], [], []
        s._emit = Mock()
        s._engine = lambda: self
        s._translate_turn = Mock()
        s._ocr_region = lambda *a, **k: [SimpleNamespace(source_text="Amir", translated_text="")]

    def _classify_balloon_tones(self, img, regs):
        pass

    def clean_image(self, image, regs):
        return image.copy()

    def render_translations(self, image, regs, orig):
        return np.full_like(image, 120)

    def _write_image(self, image, path, final):
        self.assertTrue(cv2.imwrite(path, image))

    def edit(self):
        s = self.s
        item = reader._normalize_add_item(s, dict(page=0, fx=.05, fy=.2, fw=.4, fh=.5,
                                                  sliced=False), "web")
        s._process([dict(item, manual="امیر", rid=1)])
        s._translate_turn.assert_not_called()
        self.assertTrue(s.undo)

    def test_quality_checks_are_local_and_non_destructive(self):
        self.assertIn("بدون ترجمه", review.issues("さようなら", ""))
        self.assertIn("متن اصلی", review.issues("amir hi wolf", "amir سلام wolf"))
        self.assertIn("فونت ریز", review.issues("hi", "سلام", 10, 900))
        self.assertFalse(review.issues("!", "!؟"))
        original = self.img.copy()
        review.mark_residue(self.img, self.img, [self.region])
        self.assertTrue(self.region._review_residue)
        review.mark_residue(self.img, np.full_like(self.img, 255), [self.region])
        self.assertFalse(self.region._review_residue)
        np.testing.assert_array_equal(self.img, original)

    def test_edit_undo_redo_and_reopen(self):
        before = self.path.read_bytes()
        self.edit()
        after = self.path.read_bytes()
        self.assertNotEqual(before, after)
        self.assertEqual(self.s._review()["rows"][0]["fa"], "امیر")
        self.s._tool(dict(tool="undo",rid=2))
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.s._review()["rows"][0]["fa"], "Amir")
        self.s._tool(dict(tool="redo",rid=3))
        self.assertEqual(self.path.read_bytes(), after)
        review.record(self.live, 1, self.path)
        self.assertEqual(self.s._review()["rows"][0]["fa"], "امیر")
        self.assertTrue(self.s._review()["undo"])
        self.assertFalse(self.s._review()["redo"])

    def test_history_does_not_overwrite_newer_work(self):
        self.edit()
        self.path.write_bytes(b"other session")
        with self.assertRaises(ValueError):
            self.s._tool(dict(tool="undo",rid=2))
        self.assertEqual(self.path.read_bytes(), b"other session")

    def test_android_live_edits_reach_archive_page(self):
        live_path = str(self.live/"live_0001.jpg")
        self.s.ctx = dict(platform="android", job=dict(live=str(self.live),
                          images=[], out_file_path=str(self.dest)))
        item = reader._normalize_add_item(self.s, dict(page=live_path, fx=.05, fy=.2,
                                         fw=.4, fh=.5), "android")
        self.assertTrue(self.path.samefile(item["page_path"]))
        self.s._process([dict(item, manual="امیر", rid=1)])
        self.assertEqual(int(cv2.imread(str(self.path))[50,50,0]),120)
        self.assertTrue(any(c.args[0].get("page_path")==live_path for c in self.s._emit.call_args_list))

    def test_zip_preserves_extras_and_refuses_changed_archive(self):
        with zipfile.ZipFile(self.dest, "w") as archive:
            archive.write(self.path, self.path.name)
            archive.writestr("note.txt", "keep")
        review.export_plan(self.live,self.dest,[self.path],self.path.parent,{},'')
        self.edit()
        self.s._tool(dict(tool="export",rid=2))
        with zipfile.ZipFile(self.dest) as archive:
            self.assertEqual(archive.read("note.txt"), b"keep")
            self.assertEqual(archive.read(self.path.name), self.path.read_bytes())
        os.utime(self.dest, (90,90))
        with self.assertRaises(ValueError):
            self.s._tool(dict(tool="export",rid=3))

    def test_pdf_and_html_refuse_missing_pages(self):
        for suffix in [".pdf",".html"]:
            dest = self.dest.with_suffix(suffix)
            dest.write_bytes(b"old")
            engine = object.__new__(manga.MangaTranslator)
            review.export_plan(self.live,dest,[self.path],self.path.parent,{},'')
            review.export(self.live,dest,self.cache,engine)
            saved = dest.read_bytes()
            self.assertGreater(len(saved), 250)
            review.export_plan(self.live,dest,[self.path,self.path.with_name("0002_x.png")],
                               self.path.parent,{},'')
            with self.assertRaises(ValueError):
                review.export(self.live,dest,self.cache,engine)
            self.assertEqual(saved, dest.read_bytes())

    def test_chapter_glossary_and_context_exclude_selected_line(self):
        engine = object.__new__(manga.MangaTranslator)
        self.s.cfg = {"glossary":"Amir=امیر"}
        self.s.selection_pages = [0]
        self.dest.touch()
        review.export_plan(self.live,self.dest,[self.path],self.path.parent,{"Amir":"قدیمی"},"ماجرا")
        refs = self.s._context(engine, [(1,self.region)])
        self.assertEqual(refs, [])
        self.assertIn("Amir=امیر", self.s.context)
        self.assertIn("ماجرا", self.s.context)

    def test_reader_script_matches_android(self):
        root = Path(__file__).resolve().parents[1]
        def script(path):
            src = (root/path).read_text(encoding="utf-8")
            start = src.index("window.MT_RT = (function")
            return src[start:src.index("\n})();",start)]
        self.assertEqual(script("manga_app.py"), script("android/app/src/main/assets/reader.html"))
