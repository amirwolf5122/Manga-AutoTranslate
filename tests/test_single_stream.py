"""Count actual SDK requests against a loopback SSE endpoint."""
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from unittest.mock import Mock, patch

import manga as m


@unittest.skipUnless(getattr(m, 'genai', None), 'google-genai not installed')
class SingleStream(unittest.TestCase):
    def setUp(self):
        requests = self.requests = []
        self.reply = []
        test = self

        class Endpoint(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                requests.append((self.path, body))
                if test.reply is None:
                    self.send_response(503)
                    self.send_header('Content-Type', 'application/json')
                    self.end_headers()
                    self.wfile.write(b'{"error":{"code":503,"message":"offline"}}')
                    return
                self.send_response(200)
                self.send_header('Content-Type', 'text/event-stream')
                self.end_headers()
                for text in test.reply:
                    content = {'role': 'model', 'parts': [{'text': text}]}
                    event = json.dumps({'candidates': [{'content': content}]})
                    self.wfile.write(('data: ' + event + '\n\n').encode())
                    self.wfile.flush()

        server = ThreadingHTTPServer(('127.0.0.1', 0), Endpoint)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        real = m.genai.Client

        def local(api_key, http_options):
            http_options.base_url = f'http://127.0.0.1:{server.server_port}'
            client = real(api_key=api_key, http_options=http_options)
            self.addCleanup(client.close)
            return client

        self.enterContext(patch.object(m.genai, 'Client', side_effect=local))
        t = self.tr = object.__new__(m.MangaTranslator)
        t.provider = t.provider_type = 'gemini'
        t.chapter_one_request = t.story_brief_enabled = t.deep_thinking = True
        t.model_name = 'gemini-test'
        t._model_cascade = ['other']
        t._api_keys = ['local-test']
        t._key_index = 0
        t._tls = threading.local()
        t._api_lock = threading.Lock()
        t._brief_corpus = []
        t._name_glossary = {}
        t._chapter_brief = ''
        t._glossary_dirty = False
        t.max_retries = 8
        t.request_delay = 0
        for method in ('_pace_before_gemini_call', '_note_model_ok', '_on_partial_save',
                       '_build_chapter_brief', '_style_retry_bookish', '_force_translate_missing'):
            setattr(t, method, Mock())
        self.rows = [SimpleNamespace(id=i, page_index=i, source_text=f"Where is page {i}?",
                                     translated_text='', bubble_style='') for i in range(100)]

    def tearDown(self):
        self.tr._build_chapter_brief.assert_not_called()
        self.tr._style_retry_bookish.assert_not_called()
        self.tr._force_translate_missing.assert_not_called()

    @staticmethod
    def page(i):
        return json.dumps({'filename': f'p{i+1}', 'translations': [{'id': 1, 'fa': f'صفحه {i} کجاست؟'}]})

    def test_language_is_part_of_the_same_stream(self):
        for code, language, text in [("ja", "Japanese", "次のページは？"),
                                     ("ar", "Arabic", "أين الصفحة؟"),
                                     ("en", "English", "All good?")]:
            self.requests.clear()
            self.tr.target_lang = code
            self.rows[0].translated_text = ""
            self.reply = [json.dumps([{"filename": "p1", "translations": [{"id": 1, "fa": text}]}])]
            self.tr.translate_regions(self.rows[:1])
            self.assertEqual(len(self.requests), 1)
            path, body = self.requests[0]
            self.assertIn("streamGenerateContent", path)
            self.assertIn(language, str(body["systemInstruction"]))
            self.assertIn(language, str(body["contents"]))
            self.assertNotIn("فارسی", str(body))
            self.assertEqual(self.rows[0].translated_text, text)

    def test_long_chapter_one_stream(self):
        self.reply = ['[' + self.page(0), ',' + ','.join(map(self.page, range(1,100))) + ']']
        self.tr.translate_regions(self.rows)
        self.assertEqual(len(self.requests), 1)
        path, body = self.requests[0]
        self.assertIn('gemini-test:streamGenerateContent', path)
        self.assertIn("HIGH", body["generationConfig"]["thinkingConfig"].values())
        self.assertTrue(all(r.translated_text for r in self.rows))
        self.assertTrue(self.tr._on_partial_save.called)

    def test_truncation_resumes_only_by_explicit_start(self):
        self.reply = ['[' + self.page(0) + ',{"filename":']
        self.tr.translate_regions(self.rows[:2])
        self.assertEqual(len(self.requests), 1)
        self.assertTrue(self.rows[0].translated_text)
        self.assertFalse(self.rows[1].translated_text)
        self.reply = ['[' + self.page(0) + ']']
        self.tr.translate_regions(self.rows[:2])
        self.assertEqual(len(self.requests), 2)
        prompt = self.requests[1][1]['contents'][0]['parts'][0]['text']
        payload = prompt.split('PAGES (JSON):')[1].lstrip()
        self.assertEqual(json.JSONDecoder().raw_decode(payload)[0], [['p1', [[1, 'Where is page 1?']]]])
        self.assertTrue(self.rows[1].translated_text)

    def test_no_retry_on_service_error(self):
        self.reply = None
        self.tr.translate_regions(self.rows[:2])
        self.assertEqual(len(self.requests), 1)
        self.assertFalse(any(r.translated_text for r in self.rows))

    def test_no_retry_on_empty_stream(self):
        self.tr.translate_regions(self.rows[:2])
        self.assertEqual(len(self.requests), 1)

    def test_free_only_recovers_missing_dialogue_after_cut_stream(self):
        self.tr.provider = self.tr.provider_type = 'gemini-free'
        self.rows[0].translated_text = 'آماده'
        payloads = []

        def stream(prompt, **kwargs):
            self.assertTrue(kwargs['single_request'])
            data = prompt.split('PAGES (JSON):')[1].lstrip()
            pages = json.JSONDecoder().raw_decode(data)[0]
            payloads.append([s for _, ds in pages for _, s in ds])
            result = [{'filename': name, 'translations': [
                {'id': k, 'fa': 'ترجمه شد ' + str(i)} for k, _ in ds]}
                for i, (name, ds) in enumerate(pages)]
            if len(payloads) == 1:
                yield {'text': json.dumps(result[:15])[:-1] + ',{"filename":'}
                raise TimeoutError('interrupted')
            yield {'text': json.dumps(result)}

        with patch.object(m, 'gemini_free_client', return_value=SimpleNamespace(chat_stream=stream)), \
                patch.object(m.time, 'sleep'):
            self.tr.translate_regions(self.rows)
        self.assertTrue(all(r.translated_text for r in self.rows))
        self.assertEqual(self.rows[0].translated_text, 'آماده')
        self.assertEqual([len(x) for x in payloads], [32, 32, 32, 3, 12, 5])
        self.assertEqual(payloads[4] + payloads[5], payloads[0][15:])

    def test_free_short_and_permanent_failure_are_bounded(self):
        self.tr.provider = self.tr.provider_type = 'gemini-free'
        self.tr._translate_via_provider = Mock(return_value='[' + self.page(0) + ']')
        with patch.object(m.time, 'sleep'):
            self.tr.translate_regions(self.rows[:1])
            self.assertEqual(self.tr._translate_via_provider.call_count, 1)
            self.tr._translate_via_provider = Mock(side_effect=TimeoutError())
            self.tr.translate_regions(self.rows[:2])
            self.assertEqual(self.tr._translate_via_provider.call_count, 3)
            self.assertFalse(self.rows[1].translated_text)

    def test_free_ignores_duplicate_and_unknown_ids(self):
        self.tr.provider_type = 'gemini-free'
        for r in self.rows[:2]:
            r.page_index = 0
        pages = [{'filename':'p5', 'translations':[{'id':2, 'fa':'اشتباه'}]},
                 {'filename':'p1', 'translations':[{'id':1, 'fa':'اول'},
                  {'id':1, 'fa':'تکراری'}, {'id':9,'fa':'اضافی'}]}]
        regions = self.rows[:2]
        _, mapping = self.tr._mt_pages_payload(regions)
        self.tr._apply_mt_pages(pages, regions, mapping)
        self.assertEqual([r.translated_text for r in regions], ['اول',''])
