import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
import unittest

import numpy as np
import manga
from manga_sections import reader_review


class LiveRecoveryTests(unittest.TestCase):
    def test_old_review_module_cannot_break_render(self):
        renderer = manga.MangaTranslator.__new__(manga.MangaTranslator)
        renderer.target_lang = 'fa'
        renderer._region_render_box = lambda r: r.rect
        renderer._render_one_region = lambda pil, draw, *a, **kw: draw.rectangle((20, 20, 30, 30), fill='black')
        page = np.full((90, 240, 3), 255, np.uint8)
        r = manga.TextRegion(0, [], "Hello", "سلام", (10, 10, 200, 60))
        with patch.dict('os.environ', MANGA_LIVE_DIR='on'):
            for name in ('review_bounds', 'lettering_overflow'):
                with patch.object(reader_review, name, side_effect=AttributeError):
                    out = renderer.render_translations(page.copy(), [r], page)
                    self.assertEqual(int(out[25,25,0]), 0)
            with patch.dict('sys.modules', {'manga_sections.reader_review': SimpleNamespace()}):
                out = renderer.render_translations(page.copy(), [r], page)
                self.assertEqual(int(out[25,25,0]), 0)

    def test_android_uses_only_native_log(self):
        root = Path(__file__).resolve().parents[1]
        spec = importlib.util.spec_from_file_location('extract_ui', root/'android/app/src/main/python/extract_ui.py')
        ui = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ui)
        form = ui.extract(str(root/'manga_app.py'))
        ids = {f['id'] for s in form['sections'] for f in s['fields']}
        self.assertIn('manga_provider', ids)
        self.assertFalse({'log_box','manga_live_log'} & ids)
        self.assertFalse(any('لاگ زنده' in s['title'] for s in form['sections']))

    def test_colored_panel_rescues_only_missing_rows(self):
        page = np.full((320, 480, 3), (185, 75, 22), np.uint8)
        for y in [50, 92, 134, 176, 218]:
            for x in range(84, 365, 17):
                page[y:y+27, x:x+9] = 251
        existing = [manga.TextRegion(0, [], 'Heading', rect=(75,y-5,310,38)) for y in (50,218)]
        t = manga.MangaTranslator.__new__(manga.MangaTranslator)
        rec = Mock(return_value=('Confirmed dialogue', .95))
        t._ocr_main = SimpleNamespace(det_only=Mock(), rec_only=rec)
        t.ocr_langs = ['en']
        t.debug = False
        with patch.object(manga, '_on_android', return_value=True), patch.dict('os.environ', MANGA_PAGE_DET_RESCUE='auto'):
            got = t._page_det_gap_pass(page, existing, [])
            self.assertEqual(len(got), 3)
            self.assertEqual(rec.call_count, 3)
            page[:]=(230,230,230)
            self.assertEqual(t._page_det_gap_pass(page,existing,[]),[])
            t._ocr_main.det_only.assert_not_called()
            self.assertEqual(rec.call_count,3)

    def test_android_rejects_mixed_review_download(self):
        import tempfile
        root = Path(__file__).resolve().parents[1]
        spec = importlib.util.spec_from_file_location('launcher', root/'android/app/src/main/python/launcher.py')
        launcher = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(launcher)
        with tempfile.TemporaryDirectory() as tmp:
            sec = Path(tmp)/'manga_sections'
            sec.mkdir()
            base = sec/'00_base.py'
            base.write_text('APP_VER = "1.14.650"')
            def fetch(name, **kwargs):
                if name.endswith('MANIFEST'):
                    return b'00_base.py\n'
                if name.endswith('00_base.py'):
                    return b'APP_VER = "1.14.651"'
                return b'def record(): pass'
            launcher._fetch_mirrors = fetch
            launcher._update_engine_sections(tmp, '1.14.651', '0')
            self.assertEqual(launcher._pyfile_ver(base), '1.14.650')
            self.assertFalse((sec/'reader_review.py').exists())
            self.assertTrue(launcher._review_compatible(root/'manga_sections', '1.14.652'))
