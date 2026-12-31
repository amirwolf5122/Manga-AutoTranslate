"""Extraction must preserve every pixel and release native tensors on errors."""
import importlib.util
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import cv2
import numpy as np

from manga import MangaTranslator, PaddleAndroidOCR, RTDetrV2ONNXDetector


class FastPath(unittest.TestCase):
    def setUp(self):
        self.image = np.random.default_rng(42).integers(
            0, 256, (100, 203, 3), dtype=np.uint8)[:, ::2]
        self.engine = object.__new__(PaddleAndroidOCR)
        self.engine._bridge = Mock()
        self.engine._raw_bgr = True
        self.engine.lang = "ja"

    def test_detector_tensor_matches_rgb(self):
        det = object.__new__(RTDetrV2ONNXDetector)
        data, sizes, h, w = det._preprocess(self.image)
        resized = cv2.resize(self.image, (det.INPUT_SIZE, det.INPUT_SIZE))
        expected = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.
        np.testing.assert_array_equal(data[0], expected.transpose(2, 0, 1))
        self.assertTrue(data.flags.c_contiguous)
        np.testing.assert_array_equal(sizes, [[w, h]])

    def test_raw_mobile_paths(self):
        bridge = self.engine._bridge
        line = "0|0.93|1,1,18,1,18,18,1,18|文字|0"
        bridge.recognizeBgr.return_value = ["META|ja|1", line]
        bridge.recognizeDetBgr.return_value = ["1,1,18,1,18,18,1,18"]
        bridge.recognizeRecBgr.return_value = [line]
        data = self.image.tobytes()
        with patch.object(cv2, 'imencode', side_effect=AssertionError):
            self.assertEqual(self.engine.ocr(self.image)[0][0][1], ("文字", .93))
            self.assertEqual(len(self.engine.det_only(self.image)), 1)
            self.assertEqual(self.engine.rec_only(self.image), ("文字", .93))
        bridge.recognizeBgr.assert_called_once_with(data, "ja", 102, 100)
        bridge.recognizeDetBgr.assert_called_once_with(data, 102, 100)
        bridge.recognizeRecBgr.assert_called_once_with(data, 102, 100)

    def test_encoded_fallback_is_lossless(self):
        for raw, image in [(False, self.image), (True, np.zeros((1600, 900, 3), np.uint8))]:
            self.engine._raw_bgr = raw
            data, w, h = self.engine._pack(image)
            self.assertEqual((w, h), (0, 0))
            np.testing.assert_array_equal(
                cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR), image)

    def test_angle_ignores_border_and_specks(self):
        ink = np.zeros((168, 320), np.uint8)
        cv2.putText(ink, "SAMPLE", (35, 101), 0, 1.7, 1, 4)
        matrix = cv2.getRotationMatrix2D((160, 84), -20, 1)
        ink = cv2.warpAffine(ink, matrix, (320, 168), flags=cv2.INTER_NEAREST)
        measure = MangaTranslator._ink_slant_core
        expected = measure(ink, *ink.shape)
        self.assertIsNotNone(expected)
        ink[:3, :] = 1
        ink[-6, ::7] = 1
        self.assertEqual(measure(ink, *ink.shape), expected)

    def test_native_tensor_lifetime(self):
        path = Path(__file__).resolve().parents[1] / 'android/app/src/main/python/onnxruntime/__init__.py'
        spec = importlib.util.spec_from_file_location('shim', path)
        shim = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(shim)
        shim._HashMap = Mock()
        shim._tensor_create = Mock()
        shim._result_value = Mock()
        shim._tensor_out_to_numpy = Mock(return_value=123)
        session = object.__new__(shim.InferenceSession)
        session._sess = Mock()
        reader = session._sess.run
        self.assertEqual(session.run(['out'], {'in': 1}), [123])
        reader.return_value.close.assert_called_once()
        shim._tensor_create.return_value.close.assert_called_once()
        reader.side_effect = ValueError
        with self.assertRaises(ValueError):
            session.run(['out'], {'in': 2})
        self.assertEqual(shim._tensor_create.return_value.close.call_count, 2)

    def test_mobile_and_low_memory_skip_cpu_arena(self):
        import manga
        with patch.object(manga, '_on_android', return_value=True):
            self.assertFalse(manga._ocr_reuse_cpu_memory())
        with patch.dict('os.environ', MANGA_LOW_MEM='1'):
            self.assertFalse(manga._ocr_reuse_cpu_memory())
        with patch.object(MangaTranslator, '_available_ram_gb', return_value=2.0):
            self.assertFalse(manga._ocr_reuse_cpu_memory())
