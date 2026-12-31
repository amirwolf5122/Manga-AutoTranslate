import gzip
import importlib
import unittest
from unittest.mock import patch

lib = importlib.import_module("manga_sections.47_library")


def varint(n):
    return bytes([n]) if n < 128 else bytes([128 | (n & 127)]) + varint(n >> 7)


def field(tag, data):
    if isinstance(data, int):
        return varint(tag << 3) + varint(data)
    return varint(tag << 3 | 2) + varint(len(data)) + data


class SourceUpdates(unittest.TestCase):
    def test_compressed_multilingual_directory_preserves_large_ids_and_ratings(self):
        sid = 7654321098765432101
        entry = field(2, b"eu.kanade.tachiyomi.extension.all.test") + field(3, b"") + field(7, 3)
        for i, lang in enumerate((b"en", b"ja", b"ko")):
            url = b"https://test.example" if i < 2 else b"http://127.0.0.1"
            entry += field(8, field(1, sid + i) + field(2, b"Test") + field(3, lang) + field(4, url))
        data = field(1, b"Keiyoushi") + field(101, field(1, entry))
        rows = lib._ky_parse_directory(gzip.compress(data))
        self.assertEqual(list(rows), [str(sid), str(sid + 1)])
        self.assertEqual(rows[str(sid + 1)][2], "ja")
        self.assertEqual(rows[str(sid)][5], "NSFW")
        with self.assertRaises(ValueError):
            lib._ky_parse_directory(data[:-1])

    def test_offline_keeps_catalog_and_retries_later(self):
        original = lib._ky_catalog()
        with patch.object(lib, "_ky_next_directory", 0), patch.object(lib, "_ky_fetch_directory", side_effect=OSError) as get:
            lib._ky_refresh_directory()
            lib._ky_refresh_directory()
            get.assert_called_once()
            self.assertIs(lib._ky_catalog(), original)

    def test_only_requested_package_is_updated_and_rechecked(self):
        row = next(iter(lib._ky_catalog().values()))
        engine = lib._KYEngine()
        engine.start = lambda: None
        actions = []

        def query(text, **params):
            if "extensionStores" in text:
                return {"nodes": [{"indexUrl": lib._KY_STORE}]}
            if "fetchExtensions" in text:
                return {"extensions": [{"pkgName": row[4], "isInstalled": bool(actions), "hasUpdate": bool(actions)}]}
            self.assertEqual(params["p"], row[4])
            actions.append("update" if "update:true" in text else "install")
            return {"extension": {"isInstalled": True}}

        engine.query = query
        engine.install(row[3])
        engine.install(row[3])
        engine.next_check = 0
        engine.install(row[3])
        engine.install(row[3])
        self.assertEqual(actions, ["install", "update"])

    def test_manual_check_revalidates_older_memory_and_disk_results(self):
        row = next(iter(lib._ky_catalog().values()))
        old = {"chapters": [{"number": 8}]}
        fresh = {"chapters": [{"number": n, "name": str(n)} for n in range(1, 10)]}
        with patch.object(lib, "_KY_INFO", {(row[3], 12): (lib._ky_time.time()-60, old)}), \
                patch.object(lib, "_ky_disk_cache_get", return_value=None) as disk, \
                patch.object(lib, "_ky_disk_cache_set"), \
                patch.object(lib, "_ky_details_once", return_value=fresh):
            self.assertIs(lib._ky_details(row, 12), old)
            result = lib._ky_details(row, 12, fresh=True)
            self.assertEqual(disk.call_args.kwargs["ttl"], 15)
            self.assertEqual(result["latest"]["number"], 9)

    def test_android_reader_library_and_chapter_numbers(self):
        from types import SimpleNamespace
        row = next(r for r in lib._ky_catalog().values() if r[0] == "Assorted Scans")
        listing = """<section class="series">
        <h2 class="series-title"><a href="/reader/test/">Test series</a></h2>
        <img class="cover" src="/cover.jpg">
        <div class="series-chapter"><a href="/reader/test/2/13/">Vol. 2, Ch. 13</a>
        <time datetime="2025-03-01"></time></div></section>"""
        detail = """<a href="/reader/">Library</a>
        <div id="series-chapters"><div class="chapter"><a href="/reader/test/2/13/">Vol. 2, Ch. 13</a></div>
        <div class="chapter"><a href="/reader/test/0/0/">One-Shot</a></div>
        <div class="chapter"><a href="https://other.example/reader/test/0/8/">Wrong site</a></div></div>"""
        with patch.object(lib, "_ky_resilient", side_effect=[SimpleNamespace(text=t) for t in (listing, detail)]) as get, \
                patch.object(lib, "_ky_load_state"), patch.object(lib, "_ky_save_state"), \
                patch.dict(lib._KY_KNOWN), patch.dict(lib._KY_CHAPTERS):
            data = lib._generic_cms_browse(row, {"type": "LATEST", "query": "TEST", "page": 1})
            self.assertEqual(get.call_args.args[0], row[1] + "/reader/")
            card, = data["cards"]
            self.assertEqual(card["last"]["number"], 13)
            self.assertEqual(card["cover"], row[1] + "/cover.jpg")
            chapters = lib._generic_cms_chapters(row, card["id"])["chapters"]
            self.assertEqual([x["number"] for x in chapters], [13, 0])

    def test_generic_home_without_cards_tries_catalogue(self):
        from types import SimpleNamespace
        pages = ["<p>Home</p>", '<a href="/projects/demo" title="Demo">Demo</a>']
        with patch.object(lib, "_ky_resilient", side_effect=[SimpleNamespace(text=p) for p in pages]), \
                patch.object(lib, "_ky_load_state"), patch.object(lib, "_ky_save_state"), patch.dict(lib._KY_KNOWN):
            data = lib._generic_cms_browse(["Test", "https://example.org", "en", "1"], {"page": 1})
            self.assertEqual([c["title"] for c in data["cards"]], ["Demo"])


class ChapterPageTests(unittest.TestCase):
    def test_paginated_series_excludes_recommendations(self):
        from types import SimpleNamespace
        work = "https://example.org/series/test"
        row = ["Test", "https://example.org", "en", "sample"]
        first = '<a href="/series/test/chapter/1">Chapter 1</a><a href="/series/other/chapter/9">Chapter 9</a><a rel="next" href="?page=2">Next</a>'
        last = '<a href="/series/test/chapter/2">Chapter 2</a><a rel="next" href="https://other.example/series/test?page=3">Next</a>'
        with patch.object(lib, "_ky_resilient", side_effect=[SimpleNamespace(text=t) for t in (first,last)]) as get, \
                patch.dict(lib._KY_KNOWN, {("sample", 4): work}), patch.dict(lib._KY_CHAPTERS):
            data = lib._generic_cms_chapters(row, 4)
            self.assertEqual([x["number"] for x in data["chapters"]], [2, 1])
            self.assertEqual([x.args[0] for x in get.call_args_list], [work, work + "?page=2"])

    def test_asura_chapter_and_age(self):
        from types import SimpleNamespace
        work = "https://asurascans.com/comics/demo"
        row = ["Asura", "https://asurascans.com", "en", "sample"]
        page = '<a href="/comics/demo/chapter/12"><span>Chapter 12</span><span>12 hours ago</span></a><a href="/comics/other/chapter/18">Chapter 18</a>'
        with patch.object(lib, "_ky_resilient", return_value=SimpleNamespace(text=page)), \
                patch.dict(lib._KY_KNOWN, {("sample", 4): work}), patch.dict(lib._KY_CHAPTERS):
            ch, = lib._asura_chapters(row, 4)["chapters"]
            self.assertEqual(ch["number"], 12)
            self.assertEqual(ch["name"], "Chapter 12")

class LocalizedChapterTests(unittest.TestCase):
    def test_scoped_localized_links_and_incomplete_list(self):
        from types import SimpleNamespace
        work = "https://example.org/series/test"
        row = ["Test", "https://example.org", "en", "sample"]
        html = """
        <button>Capítulos 232</button>
        <a href="/series/test/1178-1-bolum-oku">1178.1</a>
        <a href="/series/test/leer/30522/">Leer cap. 10.2</a>
        <a href="/capitulo/test-capitulo-9/">Capítulo 9</a>
        <a href="/series/test/chuong-7">7</a>
        <a href="/series/test/bolum/0">Oku</a>
        <a href="/series/other/capitulo-8">Capítulo 8</a>
        <a href="https://other.example/series/test/capitulo-6">Capítulo 6</a>
        """
        with patch.object(lib, "_ky_resilient", return_value=SimpleNamespace(text=html)), \
                patch.dict(lib._KY_KNOWN, {("sample", 4): work}), patch.dict(lib._KY_CHAPTERS):
            data = lib._generic_cms_chapters(row, 4)
            self.assertEqual([x["number"] for x in data["chapters"]], [1178.1, 10.2, 9, 7, 0])
            self.assertTrue(data["partial"])

    def test_sibling_chapters_do_not_share_upload_dates(self):
        from types import SimpleNamespace
        work = "https://example.org/series/test"
        row = ["Test", "https://example.org", "en", "sample"]
        html = """<section>
        <a href="/series/test/bolum/3">Bölüm 3<time datetime="2026-03-04"></time></a>
        <a href="/series/test/bolum/2">Bölüm 2<time datetime="2026-01-05"></time></a>
        <a href="/series/test/bolum/1">Bölüm 1</a></section>"""
        with patch.object(lib, "_ky_resilient", return_value=SimpleNamespace(text=html)), \
                patch.dict(lib._KY_KNOWN, {("sample", 4): work}), patch.dict(lib._KY_CHAPTERS):
            rows = lib._generic_cms_chapters(row, 4)["chapters"]
            self.assertEqual([x["uploaded"] for x in rows],
                             [lib._ky_parse_ts("2026-03-04"), lib._ky_parse_ts("2026-01-05"), 0])

class FeedLanguageTests(unittest.TestCase):
    def test_api_language_names(self):
        for lang, expected in [('zh-Hans','zh'), ('zh-Hant','zh-hk'), ('pt-BR','pt-br'),
                               ('es-419','es-la'), ('fil','tl'), ('all','all'), ('en','en')]:
            self.assertEqual(lib._md_language(lang), expected)

    def test_xcomic_reads_edition_pages_and_excludes_other_languages(self):
        from types import SimpleNamespace
        base = 'https://xcomic.me'
        pages = {
            '/title/demo': '<div class="border border-base-300">🇬🇧 <a href="/source/test">Book</a> 2 chapters</div>'
                           '<div class="border border-base-300">🇫🇷 <a href="/source/other">Book</a> 65 chapters</div>',
            '/source/test': '<a href="/chapter/two">Chapter 2</a><a href="/source/test?page=2">2</a>',
            '/source/test?page=2': '<a href="/chapter/one">Chapter 1</a>',
        }
        def read(url, **kwargs):
            if '/rss/' in url:
                return None
            self.assertTrue(url.startswith(base))
            return SimpleNamespace(text=pages[url[len(base):]], status_code=200)

        with patch.object(lib, "_ky_resilient", read), patch.dict(lib._KY_CHAPTERS), \
                patch.dict(lib._KY_KNOWN, {('x', 4): base+'/title/demo'}):
            data = lib._xcomic_chapters(['XCOMIC', base, 'en', 'x'], 4)
            self.assertEqual([x['number'] for x in data['chapters']], [2, 1])
            self.assertFalse(data['partial'])

class SourceMetadataRegressionTests(unittest.TestCase):
    def test_numeric_slug_is_not_a_chapter_number(self):
        from types import SimpleNamespace
        work = "https://1manga.co/manga/demo"
        row = ["1Manga.co", "https://1manga.co", "en", "sample"]
        html = '<a href="/chapter/demo/chapter-1913895"><span>#<!-- -->105</span><small>10-28-2026</small></a>'
        with patch.object(lib, "_ky_resilient", return_value=SimpleNamespace(text=html)), \
                patch.dict(lib._KY_KNOWN, {("sample", 4): work}), patch.dict(lib._KY_CHAPTERS):
            data = lib._generic_cms_chapters(row, 4)
            self.assertEqual([(x["number"], x["uploaded"]) for x in data["chapters"]],
                             [(105, lib._ky_parse_ts("2026-10-28"))])

    def test_short_relative_date(self):
        for value in ("22 hours ago", "22 hrs", "22h"):
            self.assertAlmostEqual(lib._ky_parse_ts("now") - lib._ky_parse_ts(value), 22*3600000, delta=1000)
