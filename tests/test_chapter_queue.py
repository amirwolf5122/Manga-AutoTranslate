"""Real chapter pipeline and archives with deterministic local OCR and translation."""
import io
import json
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from PIL import Image

import manga


class ContinuousReader(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.live = self.root / 'live'
        self.output = self.root / 'book_fa.zip'
        env = patch.dict(os.environ, MANGA_LIVE_DIR=str(self.live),
                         MANGA_LIVE_DEBUG_DIR='', MANGA_STRIP_HEIGHT='4000')
        env.start()
        self.addCleanup(env.stop)
        t = self.engine = manga.MangaTranslator.__new__(manga.MangaTranslator)
        t.__dict__.update(provider_type="gemini", provider="gemini", max_output_width=0,
                          debug=False, img_format='png', img_quality=95, clean_method='opencv',
                          use_lama=False, repair_page_seams=False, use_gpu=False, target_lang='fa',
                          _name_glossary={}, _api_keys=['dummy'], _model_cascade=[],
                          ocr=None, det=None, clean_only=False, ocr_langs=['en'], max_workers=1)
        t._boundary_context = lambda *a: {}
        t._ensure_ocr_cpu = lambda *a: None
        t._is_mostly_blank = lambda *a: False
        t.set_glossary_output_dir = lambda *a: None
        t.preload_lama_async = lambda *a: None
        t.extract_regions_phase = lambda im, **kw: (
            [manga.TextRegion(0, [], 'What happened?', rect=(12, 24, 150, 40))], None, {})
        t.clean_image = lambda im, *a, **kw: im
        t.finish_page_phase = lambda im, *a, **kw: (im, None)
        t._single_chapter_stream = lambda: True
        self.calls = []

        def translate(regions):
            self.calls.append((len(regions), sorted(p.name for p in self.live.glob('live_*.jpg')),
                               (self.live / 'total.txt').read_text()))
            for r in regions:
                r.translated_text = 'چی شد؟'
        t.translate_regions = translate

    @staticmethod
    def image(n):
        buf = io.BytesIO()
        Image.new('RGB', (250, 860), (100, n * 60, 10)).save(buf, 'PNG')
        return buf.getvalue()

    def test_loose_images_stay_together_even_across_strips(self):
        files = []
        for i in range(7):
            f = self.root / f'{i}.png'
            f.write_bytes(self.image(1))
            files.append(str(f))
        for n in (2, 3, 7):
            self.assertEqual(len(self.engine._chapter_inputs(files[:n])), 1)
        self.engine.run(','.join(files), str(self.output))
        self.assertEqual(len(self.calls), 1)
        self.assertGreater(self.calls[0][0], 1)
        self.assertNotIn('/', self.calls[0][2])

    def test_archives_append_before_next_translation_and_export_in_order(self):
        jobs = []
        for j in range(1, 4):
            path = self.root / f'ch{j}.zip'
            with zipfile.ZipFile(path, 'w') as archive:
                for i in range(4):
                    archive.writestr(f'{i}.png', self.image(j))
            jobs.append(str(path))
        self.engine.run(','.join(jobs), str(self.output))
        self.assertEqual(self.calls, [(1, [], '1\n1/3'), (1, ['live_0001.jpg'], '2\n2/3'),
                                      (1, ['live_0001.jpg','live_0002.jpg'], '3\n3/3')])
        self.assertEqual((self.live / 'total.txt').read_text(), '3')
        plan = json.loads((self.live / '.originals/chapter.json').read_text())
        with zipfile.ZipFile(self.output) as z:
            self.assertEqual(z.namelist(), [pair[1] for pair in plan['files']])
            self.assertEqual(len(z.namelist()), 3)
            for i, name in enumerate(z.namelist(), 1):
                with Image.open(io.BytesIO(z.read(name))) as im:
                    self.assertAlmostEqual(im.getpixel((99, 99))[1], i*60, delta=4)
                row = json.loads((self.live / f'.originals/{i:04d}.json').read_text())
                self.assertEqual(row['file'], plan['files'][i-1])

    def test_selected_links_are_sequential_and_deduplicated(self):
        downloads = []
        def fetch(url, folder):
            downloads.append((url, len(self.calls)))
            f = Path(folder) / 'page.png'
            f.write_bytes(self.image(len(downloads)))
            return [str(f)]
        self.engine._download_images_from_url = fetch
        links = ['https://example.org/chapter/1','https://example.org/chapter/2']
        with patch.object(manga, '_ky_cached', return_value=True):
            self.engine.run('\n'.join(links + links[:1]), str(self.output))
        self.assertEqual(downloads, [(links[0],0),(links[1],1)])
        self.assertEqual(len(self.calls), 2)

    def test_folder_chapters_inside_cbz_are_sorted_naturally(self):
        path = self.root / 'book.cbz'
        with zipfile.ZipFile(path, 'w') as archive:
            archive.writestr('chapter10/001.png', self.image(2))
            archive.writestr('chapter2/001.png', self.image(1))
            archive.writestr('__MACOSX/._001.png', self.image(3))
        self.engine.run(str(path), str(self.output))
        self.assertEqual(len(self.calls), 2)
        with Image.open(self.live / 'live_0001.jpg') as first:
            self.assertAlmostEqual(first.getpixel((40,40))[1], 60, delta=5)

    def test_no_second_chapter_after_cancellation(self):
        links = ['https://example.org/chapter/1','https://example.org/chapter/2']
        with patch.object(self.engine, '_run_impl', return_value=(['unused'], [], False)) as run, \
                patch.object(manga, 'stop_requested', side_effect=[False, True]):
            with self.assertRaises(manga.JobCancelled):
                self.engine._run_chapter_queue([(u, None) for u in links],
                                               str(self.output), str(self.root), False)
        self.assertEqual(run.call_count, 1)
