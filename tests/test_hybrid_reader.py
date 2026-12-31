import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import cv2
import numpy as np
from PIL import Image, ImageDraw

import manga
from manga_sections import reader_review as review


class HybridReader(unittest.TestCase):
    def setUp(self):
        self.image = np.full((300, 240, 3), 255, np.uint8)
        self.rects = [(10, 10, 210, 110), (10, 160, 210, 260)]
        for y in (10, 160):
            cv2.putText(self.image, "HELLO", (25, y+37), 0, 1, (0,0,0), 2)
            cv2.putText(self.image, "THERE", (25, y+79), 0, 1, (0,0,0), 2)

    def test_selective_fallback(self):
        tiles, _ = next(manga._mlkit_sheets(self.image, self.rects))
        def lines(tile, text, confidence=.99):
            _, x, y, *_ = tile
            return [[text, confidence, x+12, y+dy, x+140, y+dy,
                     x+140, y+dy+31, x+12, y+dy+31] for dy in (14, 56)]
        for script, text in [('latin', 'HELLO'), ('ja', 'こんにちは'),
                             ('ko', '안녕하세요'), ('zh', '你好')]:
            for missed in ([], lines(tiles[1], text)[:1], lines(tiles[1], text, .36)):
                bridge = Mock()
                bridge.recognize.return_value = json.dumps(lines(tiles[0], text) + missed)
                hits = manga._mlkit_read(bridge, self.image, self.rects, script)
                self.assertEqual(list(hits), [0])
                self.assertEqual(hits[0][3], [text, text])
                self.assertEqual(hits[0][1][0][0].tolist(), [18,20])
                bridge.recognize.assert_called_once()

    def test_script_and_sheet_limits(self):
        self.assertEqual(manga._mlkit_script('ja+en'), 'ja')
        self.assertEqual(manga._mlkit_script('zh'), 'zh')
        self.assertIsNone(manga._mlkit_script('ko+ja'))
        self.assertIsNone(manga._mlkit_script('ar'))
        tiles = list(manga._mlkit_sheets(self.image, self.rects*100))
        self.assertTrue(all(max(size)<=1024 for _, size in tiles))
        self.assertEqual([t[0] for group,_ in tiles for t in group], list(range(200)))

    def test_memory_is_local_and_forward_only(self):
        with tempfile.TemporaryDirectory() as root:
            def chapter(n, target='fa', title='story'):
                return review.series_chapter(f'https://example.org/comics/{title}/chapter/{n}?key=secret',
                                             target, Path(root)/'out.zip')
            review.remember_dialogue(chapter(5), [[SimpleNamespace(
                kind='dialogue', source_text='Wait!', translated_text='صبر کن!')]])
            self.assertIn('صبر کن!', review.previous_dialogue(chapter(6)))
            self.assertNotIn('secret', chapter(5)[0].read_text())
            for key in (chapter(5), chapter(3), chapter(6,'en'), chapter(6,title='other')):
                self.assertEqual(review.previous_dialogue(key), '')
            self.assertIsNone(review.series_chapter('https://mangadex.org/chapter/123', 'fa', 'out.zip'))

    def test_lettering_only(self):
        img = Image.new("RGB",(200,100), "white")
        draw = ImageDraw.Draw(img)
        draw.rectangle((0,0,199,99),outline='black')
        snapshot = review.review_bounds(img,(20,20,140,60))
        draw.rectangle((30,30,150,70),fill="black")
        self.assertFalse(review.lettering_overflow(img,snapshot))
        draw.rectangle((150,40,170,50),fill="black")
        self.assertTrue(review.lettering_overflow(img,snapshot))
