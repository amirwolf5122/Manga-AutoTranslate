import ast
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

import manga


ROOT = Path(__file__).resolve().parents[1]


def web_functions():
    # Extract the actual launcher helpers without starting Gradio.
    src = ast.parse((ROOT / 'manga_app.py').read_text(encoding='utf-8'))
    names = {'_start_translation_worker', '_web_host', '_keys_disk_allowed'}
    src.body = [f for f in src.body if isinstance(f, ast.FunctionDef) and f.name in names]
    ns = dict(json=json, os=os, subprocess=subprocess, HERE=str(ROOT), threading=threading,
              _remote_browser_seen=lambda: False)
    exec(compile(src, 'manga_app.py', 'exec'), ns)
    return ns


class PrivateProfile(unittest.TestCase):
    def test_actions_uses_local_preferences(self):
        with patch.dict(os.environ, {'GITHUB_ACTIONS': 'true'}, clear=True):
            self.assertFalse(web_functions()['_keys_disk_allowed']())

    def test_web_worker_profile_and_model_switch(self):
        start = web_functions()['_start_translation_worker']
        profile = {'instruction': 'متن' * 17000, 'glossary': {'word': 'واژه'}}
        child = """
import sys, manga
class Worker:
    _auto_output_path = staticmethod(lambda src, out: out)
    def __init__(self, **kw):
        self._name_glossary = {}
        assert kw['instruction_text'] == 'متن' * 17000
        assert kw['api_key'] == ['sample-' + kw['model_name']]
        assert not kw['glossary_path']
    def set_glossary_output_dir(self, path):
        assert self._private_web_profile
        assert self._name_glossary == {'word': 'واژه'}
        sys.exit(0)
manga.MangaTranslator = Worker
manga.main()
"""
        for model in ('first', 'second'):
            cmd = [sys.executable, '-c', child, '-i', 'img.png', '-o', 'out.pdf',
                   '--api-key', 'sample-' + model, '--model', model]
            env = {k:v for k,v in os.environ.items() if 'API_KEY' not in k}
            env['MANGA_SKIP_INSTALL'] = '1'
            with start(cmd, env, profile) as proc:
                self.assertNotIn('sample-' + model, proc.args)
                self.assertNotIn('--api-key', proc.args)
                output = proc.stdout.read()
                self.assertEqual(proc.wait(), 0, output[-900:])
            self.assertNotIn('key', profile)
            self.assertIn('--api-key', cmd)

    def test_web_glossary_never_reads_or_overwrites_neighbor(self):
        translator = manga.MangaTranslator.__new__(manga.MangaTranslator)
        translator._private_web_profile = True
        translator._name_glossary = {'own': 'value'}
        translator._glossary_dirty = True
        translator.glossary_path = None
        with tempfile.TemporaryDirectory() as directory:
            neighbor = Path(directory) / 'glossary.json'
            neighbor.write_text('{"other":"value"}')
            translator.set_glossary_output_dir(directory)
            translator.save_glossary()
            self.assertEqual(translator._name_glossary, {'own': 'value'})
            self.assertEqual(json.loads(neighbor.read_text()), {'other': 'value'})
