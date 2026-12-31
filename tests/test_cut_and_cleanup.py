"""CPU-only regression cases. No network, OCR weights or API key needed."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import cv2
import numpy as np

from manga import MangaTranslator, RTDetrV2ONNXDetector


def dialogue(rim=True):
    page = np.full((2600, 720, 3), 255, np.uint8)
    if rim:
        cv2.ellipse(page, (360, 900), (190, 155), 0, 0, 360, (0, 0, 0), 3)
    for text, y in (("Hi", 843), ("Good?", 900), ("Bye", 958)):
        w = cv2.getTextSize(text, 0, 1, 2)[0][0]
        cv2.putText(page, text, (360 - w // 2, y), 0, 1, (0, 0, 0), 2, cv2.LINE_AA)
    return page


class PageBoundaries(unittest.TestCase):
    def setUp(self):
        self.tr = object.__new__(MangaTranslator)
        self.tr.repair_page_seams = True
        self.tr.det = SimpleNamespace(detect_boundary=lambda band: [
            {"rect": (170, 270, 550, 595)}, {"rect": (300, 10, 410, 40)}])

    def test_preserves_inputs_and_finds_last_line(self):
        page = dialogue()
        for seam in (890, 920, 946):
            with self.subTest(seam=seam), tempfile.TemporaryDirectory() as folder:
                files = [str(Path(folder)/name) for name in ("a.png", "b.png")]
                for f, img in zip(files, (page[:seam], page[seam:])):
                    self.assertTrue(cv2.imwrite(f, img))
                edges = self.tr._boundary_context(files, set())
                self.assertEqual(len(edges[0]), 1)
                self.assertGreaterEqual(edges[0][0][3], 958-seam)
                self.assertEqual(len(list(Path(folder).iterdir())), 2)
                for f, img in zip(files, (page[:seam], page[seam:])):
                    np.testing.assert_array_equal(cv2.imread(f), img)
                self.assertEqual(self.tr._boundary_context(files, {files[1]}), {})
                self.tr.repair_page_seams = False
                self.assertEqual(self.tr._boundary_context(files, set()), {})
                self.tr.repair_page_seams = True

    def test_empty_edges_skip_detector(self):
        white = np.full((300, 720, 3), 255, np.uint8)
        with patch.object(self.tr, "_imread_any", return_value=white), \
                patch.object(self.tr.det, "detect_boundary", side_effect=AssertionError) as detect:
            self.assertEqual(self.tr._boundary_context(["a", "b"], set()), {})
            detect.assert_not_called()

    def test_fragment_only_suppressed_inside_previous_balloon(self):
        regs = [SimpleNamespace(rect=r) for r in (
            (92, 0, 100, 50), (330, 0, 100, 50), (95, 183, 120, 45),
            (90, 900, 110, 150), (110, 1010, 140, 50))]
        self.assertEqual(self.tr._edge_owner(regs, 1000, [(80, 0, 260, 110)]), regs[1:4])

    def test_two_ocr_blocks_in_one_balloon_and_an_unrelated_neighbor(self):
        def region(text, rect):
            return SimpleNamespace(kind="dialogue", source_text=text, rect=rect,
                                   boxes=[text], ocr_polys=[text])

        upper = region("Hi Good?", (40, 840, 130, 72))
        lower = region("Bye", (77, 948, 60, 32))
        other = region("Wait!", (480, 950, 100, 40))
        shared = [(20, -100, 200, 80)]
        first = self.tr._edge_owner([upper, lower, other], 920, [], shared)
        self.assertEqual([r.source_text for r in first], ["Hi Good? Bye"])
        self.assertEqual(first[0].ocr_polys, ["Hi Good?", "Bye"])
        self.assertEqual(first[0].rect, (40, 840, 130, 140))
        below = [region("Bye", (77, 28, 60, 32)), region("Wait!", (480, 30, 100, 40))]
        second = self.tr._edge_owner(below, 900, shared)
        self.assertEqual([r.source_text for r in second], ["Wait!"])

    def test_cut_through_the_last_line_of_touching_balloons(self):
        def line(text, rect):
            return SimpleNamespace(rect=rect, kind="dialogue", source_text=text,
                                   boxes=[], ocr_polys=[])
        regions = [line("Wait!", (142, 965, 252, 118)),
                   line("Hi", (319, 1174, 303, 32)),
                   line("Good?", (317, 1200, 308, 31)),
                   line("Bye", (353, 1225, 238, 35))]
        first = self.tr._edge_owner(regions, 1242, [], [(97, -372, 679, 145)])
        self.assertEqual([r.source_text for r in first], ["Wait!", "Hi Good? Bye"])

    def test_detector_keeps_low_confidence_outer_rim_for_boundaries_only(self):
        detector = object.__new__(RTDetrV2ONNXDetector)
        detector.iou_thresh = .5
        raw = [np.array([[0, 1]]), np.array([[[40, 20, 360, 410], [60, 40, 340, 376]]]),
               np.array([[.26, .95]])]
        normal = detector._parse_outputs(raw, 500, 400, .15)
        guard = detector._parse_outputs(raw, 500, 400, .15, include_outlines=True)
        self.assertEqual([x['class_id'] for x in normal], [1])
        self.assertEqual([x['class_id'] for x in guard], [0, 1])


class Cleanup(unittest.TestCase):
    def test_halo_fills_only_inside_verified_paper(self):
        for paper, ink, glow in ((255, 65, 195), (0, 255, 38)):
            page = np.full((200, 370, 3), paper, np.uint8)
            cv2.rectangle(page, (12, 12), (358, 188), (ink,)*3, 3)
            expected = page.copy()
            cv2.putText(page, "TEST", (83, 120), 0, 2.2, (glow,)*3, 17)
            cv2.putText(page, "TEST", (83, 120), 0, 2.2, (ink,)*3, 5)
            job = dict(x1=10, y1=10, x2=360, y2=191, has_ocr=True,
                       det_class="text_bubble",
                       polys=[np.array([[75, 66], [260, 66], [260, 130], [75, 130]], np.float32)])
            t = object.__new__(MangaTranslator)
            t.clean_method, t.use_lama = "lama-manga", True
            with patch.dict("os.environ", {"MANGA_LAMA_ALL": "1"}), \
                    patch.object(t, "_cc_lama_call", return_value=np.full_like(page, 123)) as lama:
                self.assertEqual(t._cc_clean_job(page, job), "lama")
                lama.assert_called_once()
            self.assertLessEqual(cv2.absdiff(page, expected).max(), 1)

    def test_paper_guard_rejects_crossing_rim(self):
        page = np.full((160, 310, 3), 255, np.uint8)
        page[18:140, 100:120] = 0
        core = np.zeros(page.shape[:2], np.uint8)
        core[50:115, 45:240] = 255
        self.assertIsNone(MangaTranslator._cc_bubble_paper(
            page, page[:, :, 0], core, (0, 0, 310, 160)))

    def test_outline_extends_outside_recognized_line(self):
        gray = np.full((140, 300), 35, np.uint8)
        strokes = np.zeros_like(gray)
        cv2.putText(strokes, "HELLO", (35, 93), 0, 2, 255, 5)
        gray[cv2.dilate(strokes, np.ones((11, 11), np.uint8)) > 90] = 255
        gray[strokes > 90] = 0
        core = np.zeros_like(gray)
        core[65:109, 28:255] = 255
        gray[:, 278:] = 255
        m = MangaTranslator._cc_outlined_words(gray, core, (0, 0, 300, 140))
        self.assertIsNotNone(m)
        self.assertTrue((m[gray == 0] == 255).all())
        self.assertFalse(m[:, 270:].any())

    def test_translucent_panel_divider_is_continuous(self):
        page = np.full((240, 430, 3), 231, np.uint8)
        page[125:] = 255
        page[117:125] = 208
        expected = page.copy()
        polys = []
        for y in (77, 121, 165):
            strokes = np.zeros(page.shape[:2], np.uint8)
            cv2.putText(strokes, "WORDS", (118, y), 0, 1.4, 255, 4)
            page[cv2.dilate(strokes, np.ones((9, 9), np.uint8)) > 90] = 255
            page[strokes > 90] = 0
            polys.append(np.array([[110,y-38],[295,y-38],[295,y+7],[110,y+7]],np.float32))
        job = dict(x1=0, y1=0, x2=430, y2=240, has_ocr=True, det_class="text_bubble", polys=polys)
        t = object.__new__(MangaTranslator)
        t.clean_method, t.use_lama = "lama-manga", True
        with patch.object(t, "_cc_lama_call", return_value=np.full_like(page, 253)):
            self.assertEqual(t._cc_clean_job(page, job), "lama")
        self.assertLessEqual(cv2.absdiff(page, expected).max(), 2)

    def test_mottled_prediction_on_paper_but_not_gradient(self):
        paper = np.full((120, 160, 3), (194, 208, 214), np.uint8)
        core = np.zeros(paper.shape[:2], np.uint8)
        core[20:100, 30:130] = 255
        page = paper.copy()
        page[38:83, 67:82] = 0
        tone = MangaTranslator._cc_paper_tone(page, core)
        np.testing.assert_array_equal(tone, paper[0, 0])
        page[:, 80:] += 30
        self.assertIsNone(MangaTranslator._cc_paper_tone(page, core))

    def test_whole_bubble_ocr_preserves_small_rim_on_colored_art(self):
        page = np.full((130, 170, 3), (170, 202, 221), np.uint8)
        cv2.ellipse(page, (85, 65), (36, 27), 0, 0, 360, (255, 255, 255), -1)
        cv2.ellipse(page, (85, 65), (36, 27), 0, 0, 360, (0, 0, 0), 2)
        expected = page.copy()
        cv2.putText(page, "YEP!", (65, 71), 0, .54, (0, 0, 0), 1)
        polys = [np.array([[52, 41], [118, 41], [118, 89], [52, 89]], np.float32)]
        job = dict(x1=42, y1=30, x2=128, y2=100, rx1=48, ry1=38, rx2=122, ry2=92,
                   polys=polys, has_ocr=True, det_class="text_bubble")
        t = object.__new__(MangaTranslator)
        t.clean_method = "lama-manga"
        t.use_lama = True
        with patch.dict("os.environ", {"MANGA_LAMA_ALL": "1"}), \
                patch.object(t, "_cc_lama_call", side_effect=lambda c, m: np.full_like(c, 255)):
            self.assertEqual(t._cc_clean_job(page, job), "lama")
        np.testing.assert_array_equal(page, expected)

    def test_white_compression_halo_disappears_without_erasing_outline(self):
        page = np.full((200, 320, 3), 255, np.uint8)
        cv2.ellipse(page, (160, 100), (148, 88), 0, 0, 360, (0, 0, 0), 3)
        expected = page.copy()
        cv2.putText(page, "HELLO", (67, 124), 0, 1.8, (0, 0, 0), 4)
        band = cv2.dilate(255-page[:, :, 0], np.ones((17,17), np.uint8))
        faint = (band > 0) & (page[:, :, 0] == 255)
        faint[:72] = faint[130:] = False
        faint[:, :60] = faint[:, 270:] = False
        page[faint] = 241
        job = dict(x1=42, y1=40, x2=276, y2=160,
                   polys=[np.array([[61, 70], [264, 70], [264, 133], [61, 133]], np.float32)],
                   has_ocr=True, det_class="text_bubble")
        t = object.__new__(MangaTranslator)
        t.clean_method = "lama-manga"
        t.use_lama = True
        t._cc_clean_job(page, job)
        np.testing.assert_array_equal(page, expected)

    def test_tinted_lama_cannot_leave_dark_letters_on_solid_white(self):
        page = np.full((210, 380, 3), 255, np.uint8)
        cv2.putText(page, "HELLO", (81, 137), 0, 2, (0, 0, 0), 4)
        polys = [np.array([[80, 84], [298, 84], [298, 145], [80, 145]], np.float32)]
        job = dict(x1=42, y1=12, x2=369, y2=195, polys=polys,
                   has_ocr=True, det_class="text_bubble")
        t = object.__new__(MangaTranslator)
        t.clean_method = "lama-manga"
        t.use_lama = True
        def predict(crop, mask):
            cleaned = crop.copy()
            cleaned[mask != 0] = (193, 224, 206)
            return cleaned
        with patch.dict("os.environ", {"MANGA_LAMA_ALL": "1"}), \
                patch.object(t, "_cc_lama_call", side_effect=predict) as lama:
            self.assertEqual(t._cc_clean_job(page, job), "lama")
            lama.assert_called_once()
        self.assertGreaterEqual(page.min(), 253)

    def test_bright_top_and_dark_bottom_removed_without_erasing_rim(self):
        page = np.full((300, 420, 3), 255, np.uint8)
        cv2.ellipse(page, (210, 150), (146, 115), 0, 0, 360, (0, 0, 0), 3)
        expected = page.copy()
        cv2.putText(page, "HELLO", (81, 137), 0, 2, (240, 182, 101), 7)
        cv2.putText(page, "BYE", (125, 202), 0, 2, (26, 19, 13), 7)
        polys = [np.array([[80, 84], [298, 84], [298, 145], [80, 145]], np.float32),
                 np.array([[120, 151], [260, 151], [260, 212], [120, 212]], np.float32)]
        job = dict(x1=42, y1=12, x2=369, y2=278, polys=polys, has_ocr=True, det_class="text_bubble")
        t = object.__new__(MangaTranslator)
        t.clean_method = "lama-manga"
        t.use_lama = True
        def predict(crop, mask):
            cleaned = crop.copy()
            cleaned[mask != 0] = 255
            return cleaned
        with patch.object(t, "_cc_lama_call", side_effect=predict) as lama:
            self.assertEqual(t._cc_clean_job(page, job), "lama")
            lama.assert_called_once()
        np.testing.assert_array_equal(page, expected)


if __name__ == "__main__":
    unittest.main()
