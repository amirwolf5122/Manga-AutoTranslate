"""Small, offline checks for artwork, pale paper and interrupted translation."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import cv2
import numpy as np

from manga import MangaTranslator as MT


def region(text, x, y, w, h):
    p = np.int32([[x,y], [x+w,y], [x+w,y+h], [x,y+h]])
    return SimpleNamespace(kind="dialogue", source_text=text, translated_text="",
                           rect=(x,y,w,h), angle=0, det_class="text_bubble",
                           ocr_polys=[p], line_texts=[text], line_angs=[0])


class Artwork(unittest.TestCase):
    def test_corner_prediction_vs_real_word(self):
        main = region("VISIT THE STORE", 40, 35, 205, 79)
        main.ocr_polys = [region("", 90, 35, 100, 34).ocr_polys[0],
                          region("", 40, 76, 205, 38).ocr_polys[0]]
        main.line_texts = ["VISIT", "THE STORE"]
        corner = region("STORE", 33, 30, 20, 19)
        corner.angle_src = "para"
        real = region("STORE", 34, 178, 150, 40)
        self.assertEqual(MT._filter_bubble_rims([corner, main, real]), [main, real])
        self.assertEqual(main.source_text, "VISIT THE STORE")

    def test_title_requires_context(self):
        image = np.full((800,600,3), (120,10,75), np.uint8)
        logo = region("Hero", 20, 70, 530, 180)
        credits = region("Original story A Art B Storyboards C", 200, 320, 190, 50)
        credits.ocr_polys *= 2
        MT._protect_title_art(image, [logo])
        self.assertEqual(logo.kind, "dialogue")
        MT._protect_title_art(image, [logo, credits])
        self.assertTrue(logo.no_touch and credits.no_touch)

    def test_translucent_blue_not_white_or_ghosted(self):
        t = object.__new__(MT)
        t.clean_method, t.use_lama = "lama-manga", True
        img = np.full((196, 384, 3), (255,245,222), np.uint8)
        cv2.ellipse(img, (192,98), (170,95), 0, 0, 360, (1,1,1), 3)
        expected = img.copy()
        polys = []
        for y in (88,136):
            cv2.putText(img, "WORDS", (113,y), 0, 1.25, (255,255,255), 11)
            cv2.putText(img, "WORDS", (113,y), 0, 1.25, (0,0,0), 4)
            polys.extend(region("", 110, y-35, 155, 41).ocr_polys)
        job = dict(x1=102, y1=45, x2=276, y2=154, has_ocr=True,
                   det_class="text_bubble", polys=polys)
        with patch.object(t, "_cc_lama_call", side_effect=lambda c, m: c.copy()):
            t._cc_clean_job(img, job)
        self.assertLessEqual(cv2.absdiff(img, expected).max(), 2)

    def test_incomplete_stream_preserves_artwork(self):
        t = object.__new__(MT)
        t.debug = False
        t.chapter_one_request = True
        page = np.full((80, 140, 3), 120, np.uint8)
        r = region("SOME TEXT", 40, 12, 72, 30)
        with patch.object(t, "translate_regions") as request, patch.object(t, "render_translations") as render:
            result, _ = t.finish_page_phase(page, [r], final=True, skip_translate=True,
                                            precleaned=np.full_like(page, 255))
            request.assert_not_called()
            render.assert_not_called()
            np.testing.assert_array_equal(result, page)

    def test_outlined_art_across_colored_rim_is_not_filled(self):
        image = np.full((410, 720, 3), 255, np.uint8)
        image[150:, :290] = (240,160,50)
        image[150:, 433:] = (240,160,50)
        effect = region("WHOOSH", 192, 68, 340, 255)
        MT._protect_title_art(image, [effect])
        self.assertEqual(effect.kind, "sfx")
        self.assertTrue(effect.no_touch)
        mask = np.zeros(image.shape[:2], np.uint8)
        mask[68:323,192:532] = 255
        self.assertIsNone(MT._cc_flat_fill(image, mask, (186,62,538,329)))

    def test_colored_vertical_ink_includes_white_outline(self):
        image = np.full((300, 160, 3), (246,238,230), np.uint8)
        core = np.zeros(image.shape[:2], np.uint8)
        core[43:248,55:103] = 255
        for y in (70,136,208):
            cv2.circle(image, (80,y), 23, (255,255,255), -1)
            cv2.circle(image, (80,y), 16, (85,38,27), -1)
        cv2.line(image, (120,0), (120,299), (65,25,26), 3)
        mask, paper = MT._cc_vertical_halo(
            image, cv2.cvtColor(image, cv2.COLOR_BGR2GRAY), core, (28,15,140,285))
        self.assertTrue(np.all(mask[image.min(axis=2) == 255]))
        self.assertFalse(mask[:,120].any())
        self.assertTrue(np.allclose(paper[mask != 0], [246,238,230], atol=1))
