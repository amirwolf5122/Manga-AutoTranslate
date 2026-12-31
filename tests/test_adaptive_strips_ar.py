"""No downloads required. Check strip ownership and the optional recognizer."""
import os
import hashlib
import tempfile
from pathlib import Path
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import cv2
import numpy as np
import manga as m


class Strips(unittest.TestCase):
    def setUp(self):
        self.tr = object.__new__(m.MangaTranslator)
        self.tr.repair_page_seams = True
        self.tr.det = SimpleNamespace(detect_boundary=Mock(return_value=[]))
        self.img = np.full((3300, 480, 3), 255, np.uint8)

    def test_move_cut_before_or_after_multipart_dialogue(self):
        for rim in (True, False):
            page = self.img.copy()
            if rim:
                cv2.ellipse(page, (240, 1200), (158, 135), 0, 0, 360, (0,0,0), 3)
            for y, text in ((1160, 'Hi'), (1200, 'Good?'), (1240, 'Bye')):
                cv2.putText(page, text, (190, y), 0, 1, (0,0,0), 2)
            for i in (1150, 1196, 1214, 1235):
                chunks = list(self.tr._chapter_strips([page[:i], page[i:]], 1200))
                cut = len(chunks[0][0])
                self.assertFalse(1060 <= cut <= 1340 if rim else 1130 <= cut <= 1245)
                np.testing.assert_array_equal(np.concatenate([c for c, _ in chunks]), page)
        self.tr.det.detect_boundary.assert_not_called()

    def test_textured_background_protects_overlapping_boxes(self):
        self.img[:, ::7] = 50
        self.tr.det.detect_boundary.return_value = [
            {"rect": (40, 100, 200, 245)}, {"rect": (160, 220, 380, 360)}]
        y, safe = self.tr._strip_cut(self.img[:480], 240)
        self.assertFalse(safe)
        self.assertFalse(90 <= y <= 370)

    def test_large_bubble_looks_farther_back(self):
        self.img[950:1500, ::5] = 0
        self.tr.det.detect_boundary.return_value = [{"rect": (40, 0, 400, 480)}]
        first, safe = next(self.tr._chapter_strips([self.img], 1200))
        self.assertLess(len(first), 950)
        self.assertTrue(safe)

    def test_strip_height(self):
        for android, pref, expected in ((True, "8000", 4000), (False, "", 8000),
                                        (False, "4000", 4000)):
            with patch.object(m, "_on_android", return_value=android), \
                    patch.dict(os.environ, MANGA_STRIP_HEIGHT=pref):
                self.assertEqual(self.tr._strip_target_height(), expected)

    def test_width_change_and_legacy_mode(self):
        self.tr.repair_page_seams = False
        chunks = list(self.tr._chapter_strips([self.img, self.img[:400,:200]], 1200))
        self.assertEqual([len(c) for c, _ in chunks], [1200, 1200, 900, 400])
        self.assertEqual(chunks[-1][0].shape[1], 200)

    def test_boundary_scan_reads_only_adjacent_pages(self):
        files = list("abcdef")
        with patch.object(self.tr, "_imread_any", return_value=self.img) as read:
            self.tr._boundary_context(files, set(files) - {"c"})
            self.assertEqual([c.args[0] for c in read.call_args_list], ["b", "c"])

    def test_cancellation(self):
        self.img[:, ::7] = 20
        self.tr.det.detect_boundary.side_effect = m.JobCancelled()
        with self.assertRaises(m.JobCancelled):
            list(self.tr._chapter_strips([self.img], 1200))


class OptionalAR(unittest.TestCase):
    def test_preserve_result_slots_and_rgb(self):
        engine = object.__new__(m._Ov2ArOcrEngine)
        engine._local = threading.local()
        engine._ar = Mock(return_value=[("ab", .9), ("木", .7)])
        crop = np.full((5, 6, 3), [1,2,3], dtype=np.uint8)
        self.assertEqual(engine._rec_crops([None, crop, crop[:0], crop+1]),
                         (["", "ab", "", "木"], [0., .9, 0., .7]))
        self.assertEqual(engine._ar.call_args.args[0][0][0,0].tolist(), [3,2,1])
        self.assertEqual(engine._rec_crops([crop.copy(), crop]), (["ab", "ab"], [.9, .9]))
        engine._ar.assert_called_once()
        engine._ar.return_value = []
        with self.assertRaises(ValueError):
            engine._rec_crops([crop+2])

    def test_no_silent_use_of_corrupt_weights(self):
        with tempfile.TemporaryDirectory() as root, \
                patch.dict(os.environ, MANGA_OV2_AR_DIR=root), \
                patch.object(m, "_dl_to") as download:
            bad = Path(root) / m._AR_FILES[0][0]
            bad.write_bytes(b"invalid")
            with self.assertRaisesRegex(ValueError, "checksum mismatch"):
                m._ov2_ar_files()
            download.assert_not_called()
            self.assertEqual(bad.read_bytes(), b"invalid")

    def test_mirror_retry_and_verified_cache(self):
        data = b"good"
        files = [("ar.onnx", "ar/int8/recognizer.onnx", hashlib.sha256(data).hexdigest())]
        values = iter([b"corrupt", data])

        def fetch(url, dst, **kwargs):
            Path(dst).write_bytes(next(values))

        with tempfile.TemporaryDirectory() as root, \
                patch.dict(os.environ, MANGA_OV2_AR_DIR=""), \
                patch.object(m, "_AR_FILES", files), \
                patch.object(m, "_dl_to", side_effect=fetch) as download:
            for _ in range(2):
                paths = m._ov2_ar_files(root)
                self.assertEqual(Path(paths[0]).read_bytes(), data)
            self.assertEqual(download.call_count, 2)

    def test_release_recipe_matches_runtime(self):
        recipe = (Path(__file__).resolve().parents[1] /
                  ".github/workflows/fetch_models.yml").read_text(encoding="utf-8")
        self.assertIn(m._AR_REV, recipe)
        for asset, path, digest in m._AR_FILES + m._AR_GPU_FILES:
            self.assertIn(digest + "  models/" + asset, recipe)
            self.assertIn('models/' + asset + ' "$ar/' + path[3:] + '"', recipe)

    def test_auto_languages_and_opt_out(self):
        with patch.object(m.sys, "version_info", (3, 11)), \
                patch.dict(os.environ, MANGA_OV2_AR="auto"):
            for lang in ("en", "ja", "ko", "zh", "ja+en", "multi"):
                self.assertTrue(m._ov2_ar_wanted(lang))
            self.assertFalse(m._ov2_ar_wanted("fa"))
            os.environ["MANGA_OV2_AR"] = "0"
            self.assertFalse(m._ov2_ar_wanted("en"))

    def test_ar_cpu_opt_in(self):
        with patch.object(m, "_ov2_ctc_wanted", return_value=True), \
                patch.object(m, "_build_ov2_ar_engine") as build, \
                patch.dict(os.environ, MANGA_OV2_AR="1"):
            self.assertIs(m._build_ov2_ctc_engine("dir", "en"), build.return_value)
            build.assert_called_once_with("dir", "en", None)

    def test_gpu_preference_and_recovery(self):
        for name in ("CUDA", "DirectML"):
            candidate = (name, [], 8, name == "DirectML")
            with patch.object(m, "_ov2_ctc_wanted", return_value=True), \
                    patch.object(m, "_ov2_ar_wanted", return_value=True), \
                    patch.object(m, "_ov2_gpu_candidates", return_value=[candidate]), \
                    patch.object(m, "_build_ov2_ar_engine") as build:
                m._build_ov2_ctc_engine("dir", "en", prefer_gpu=True)
                build.assert_called_once_with("dir", "en", None, gpu=candidate)
                build.reset_mock()
                build.side_effect = [RuntimeError(), "cpu"]
                self.assertEqual(m._build_ov2_ctc_engine("dir", "en", prefer_gpu=True), "cpu")
                self.assertEqual(build.call_count, 2)
                build.assert_called_with("dir", "en", None)

    def test_silent_fallback_is_rejected(self):
        with patch.object(m.ort, "InferenceSession") as session:
            session.return_value.get_providers.return_value = ["CPUExecutionProvider"]
            with self.assertRaises(RuntimeError):
                m._ov2_gpu_sessions("a", "b", ["CUDAExecutionProvider"], False)


class Dialogue(unittest.TestCase):
    def test_layout(self):
        tr = object.__new__(m.MangaTranslator)
        r = SimpleNamespace(kind="dialogue", det_class="text_bubble", angle=-90,
                            line_angs=[0, 0, -90], translated_text="سلام، خوبی؟\n۱۲۳ تست")
        self.assertTrue(tr._level_dialogue(r))
        tr._resolve_font_path = lambda style: str(Path(m.__file__).parent / "fonts/Gandom.ttf")
        font, sw, rows = tr._fit_dialogue(r, 145, 96, "", 17)
        self.assertGreater(font.size, 17)
        last = 0
        for line, x, y in rows:
            a, b, c, d = font.getbbox(line, stroke_width=sw)
            self.assertGreaterEqual(y + b, last)
            self.assertLessEqual(y + d, 96)
            self.assertLessEqual(c - a, 145)
            self.assertLessEqual(abs(2*x+a+c-145), 1)
            last = y + d
        r.kind = "sfx"
        self.assertFalse(tr._level_dialogue(r))
        self.assertTrue(tr._shape_farsi("\u2066ABC 123\u2069 سلام").endswith("ABC 123"))

    def test_edge_stroke_is_not_a_digit_inside_dialogue(self):
        def poly(x, y, w):
            return np.int32([[x, y], [x+w, y], [x+w, y+20], [x, y+20]])
        r = SimpleNamespace(kind="dialogue", det_class="text_bubble",
                            line_texts=["1", "this", "is", "1", "line"],
                            source_text="1 this is 1 line", angle=90,
                            ocr_polys=[poly(3,0,8), poly(20,0,105), poly(20,24,90),
                                       poly(65,48,8), poly(20,72,100)])
        m.MangaTranslator._filter_bubble_rims([r])
        self.assertEqual(r.source_text, "this is 1 line")
        self.assertEqual(len(r.ocr_polys), 4)


class JapaneseAR(unittest.TestCase):
    @staticmethod
    def box(x, y, w, h):
        return np.int32([[x, y], [x+w-1, y], [x+w-1, y+h-1], [x, y+h-1]])

    def test_require_two_consistent_readings(self):
        e = object.__new__(m._Ov2ArOcrEngine)
        im = np.zeros((40, 120, 3), np.uint8)
        rows = [("新字", .78), ("文字", .96)]
        e._ar = Mock(return_value=[("漢字", .88), ("漢字", .82), ("字", .95)])
        self.assertEqual(e._retry_kanji([im, im], rows), [("漢字", .82), rows[1]])
        self.assertEqual(len(e._ar.call_args.args[0]), 3)
        e._ar.return_value = [("漢字", .88), ("漢字", .50), ("字", .95)]
        self.assertEqual(e._retry_kanji([im, im], rows), rows)

    def test_ruby_keeps_masks_and_independent_columns(self):
        r = m.TextRegion(0, [], source_text="かんじ 漢字 だよ",
                         ocr_polys=[self.box(76, 8, 12, 45), self.box(50, 5, 30, 95),
                                    self.box(12, 5, 29, 90)])
        r.line_texts = r.source_text.split()
        m.MangaTranslator._separate_ruby(r)
        self.assertEqual(r.source_text, "漢字 だよ")
        self.assertEqual(len(r.ocr_polys), 3)

    def test_detached_end_must_align(self):
        r = m.TextRegion(0, [], source_text="何が あっ", det_class="text_bubble",
                         ocr_polys=[self.box(110, 0, 40, 190), self.box(60, 0, 40, 180)])
        tail = m.TextRegion(1, [], source_text="た?", det_class="text_free",
                            ocr_polys=[self.box(65, 178, 30, 60)])
        other = m.TextRegion(2, [], source_text="か?", det_class="text_free",
                             ocr_polys=[self.box(130, 178, 30, 60)])
        result = m.MangaTranslator._join_japanese_tails([r, other, tail])
        self.assertEqual([x.source_text for x in result], ["何が あった?", "か?"])
        self.assertEqual(len(r.ocr_polys), 3)

    def test_recover_column_with_consistent_pitch(self):
        tr = object.__new__(m.MangaTranslator)
        tr.ocr = Mock()
        tr.ocr.rec_batch.return_value = [("です", .96)]
        im = np.full((120, 125, 3), 255, np.uint8)
        for y in (18, 38, 58):
            im[y:y+9, 20:36] = 0
        r = m.TextRegion(0, [], source_text="これは 本", rect=(10, 10, 106, 95),
                         ocr_polys=[self.box(86, 10, 24, 85), self.box(51, 10, 24, 80)])
        tr._recover_vertical_japanese(im, [r])
        self.assertEqual(r.source_text, "これは 本です")
        self.assertEqual(len(r.ocr_polys), 3)
        tr.ocr.rec_batch.assert_called_once()

    def test_leave_low_contrast_dialogue_in_bubbles(self):
        im = np.full((100, 100, 3), 245, np.uint8)
        r = m.TextRegion(0, [], source_text="話", det_class="text_bubble",
                         ocr_polys=[self.box(10, 5, 19, 17)])
        m.MangaTranslator._protect_cjk_art(im, [r])
        self.assertEqual(r.kind, "dialogue")

    def test_isolated_reaction_requires_two_votes(self):
        tr = object.__new__(m.MangaTranslator)
        tr.ocr = Mock()
        r = m.TextRegion(0, [], source_text="之", det_class="text_bubble",
                         ocr_polys=[self.box(5, 5, 32, 32)])
        r.ocr_score = .6
        im = np.full((50, 50, 3), 255, np.uint8)
        tr.ocr.rec_batch.return_value = [("え", .90), ("之", .94)]
        tr._recover_vertical_japanese(im, [r])
        self.assertEqual(r.source_text, "之")
        tr.ocr.rec_batch.return_value = [("え", .90), ("え", .95)]
        tr._recover_vertical_japanese(im, [r])
        self.assertEqual(r.source_text, "え")
