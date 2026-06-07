"""
M2 测试: ocr_engine.py

覆盖:
  - OCR 引擎初始化（含 Tesseract 不可用时的降级）
  - OCRResult 属性
  - ImagePreprocessor 图像预处理流水线（合成图像验证）
  - 引擎切换
  - 引擎状态报告
  - 屏幕坐标校验
  - uncapture_and_recognize 参数校验
  - 无 Tesseract 时 recognize 行为
"""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

sys.path.insert(0, str(Path(__file__).parent.parent))

from PIL import Image, ImageDraw, ImageFont
from ocr_engine import (
    OCREngine,
    OCRResult,
    ImagePreprocessor,
    ImageGrabber,
    is_tesseract_available,
    get_tesseract_info,
)


# ================================================================
# 辅助: 生成合成测试图像
# ================================================================

def _make_text_image(text: str, size=(300, 60), bg=255, fg=0) -> Image.Image:
    """生成一个包含指定文本的合成图像。"""
    img = Image.new("L", size, bg)
    draw = ImageDraw.Draw(img)
    # 使用默认字体
    try:
        font = ImageFont.truetype("arial.ttf", 24)
    except (OSError, IOError):
        font = ImageFont.load_default()
    draw.text((10, 10), text, fill=fg, font=font)
    return img


def _make_blank_image(size=(200, 30)) -> Image.Image:
    """生成一个纯白图像（模拟无文本区域）。"""
    return Image.new("L", size, 255)


# ================================================================
# OCRResult 测试
# ================================================================

class TestOCRResult(unittest.TestCase):

    def test_default_result(self):
        r = OCRResult(text="")
        self.assertFalse(r.has_text)
        self.assertEqual(r.text, "")
        self.assertEqual(r.confidence, 0.0)

    def test_has_text_with_content(self):
        r = OCRResult(text="123.45")
        self.assertTrue(r.has_text)
        self.assertEqual(r.text, "123.45")

    def test_text_stripped(self):
        r = OCRResult(text="  42  \n")
        self.assertEqual(r.text, "42")

    def test_repr(self):
        r = OCRResult(text="99", confidence=0.95, engine="Tesseract")
        repr_str = repr(r)
        self.assertIn("99", repr_str)
        self.assertIn("Tesseract", repr_str)

    def test_timing_fields(self):
        r = OCRResult(text="1", preprocess_time_ms=15.0, ocr_time_ms=42.0)
        self.assertEqual(r.preprocess_time_ms, 15.0)
        self.assertEqual(r.ocr_time_ms, 42.0)
        self.assertEqual(r.total_time_ms, 57.0)


# ================================================================
# ImagePreprocessor 测试
# ================================================================

class TestImagePreprocessor(unittest.TestCase):

    def setUp(self):
        self.pp = ImagePreprocessor()

    # ---- 基本处理 ----

    def test_process_does_not_crash(self):
        """预处理不崩溃。"""
        img = _make_text_image("1234.56")
        result = self.pp.process(img)
        self.assertIsInstance(result, Image.Image)
        self.assertEqual(result.mode, "L")  # 输出为灰度

    def test_process_grayscale_input(self):
        """灰度输入正常处理。"""
        img = Image.new("L", (100, 30), 255)
        result = self.pp.process(img)
        self.assertEqual(result.mode, "L")

    def test_process_rgb_input_converted(self):
        """RGB 输入被转为灰度。"""
        img = Image.new("RGB", (100, 30), (200, 200, 200))
        result = self.pp.process(img)
        self.assertEqual(result.mode, "L")

    def test_process_rgba_input_converted(self):
        """RGBA 输入被转为灰度。"""
        img = Image.new("RGBA", (100, 30), (200, 200, 200, 255))
        result = self.pp.process(img)
        self.assertEqual(result.mode, "L")

    # ---- 缩放 ----

    def test_process_scales_up(self):
        """放大倍数 > 1 时图像尺寸增加。"""
        img = Image.new("L", (100, 30), 255)
        pp = ImagePreprocessor(scale_factor=2.5)
        result = pp.process(img)
        self.assertEqual(result.size, (250, 75))  # 100*2.5, 30*2.5

    def test_process_no_scale(self):
        """scale_factor=1 时尺寸不变。"""
        img = Image.new("L", (100, 30), 255)
        pp = ImagePreprocessor(scale_factor=1.0)
        result = pp.process(img)
        self.assertEqual(result.size, (100, 30))

    # ---- 对比度 ----

    def test_process_contrast_normal(self):
        """默认对比度增强正常。"""
        img = _make_text_image("42")
        pp = ImagePreprocessor(contrast_factor=2.0)
        result = pp.process(img)
        self.assertIsInstance(result, Image.Image)

    # ---- 二值化 ----

    def test_process_binarize_output_is_black_white(self):
        """二值化后只含 0 和 255。"""
        img = _make_text_image("999")
        pp = ImagePreprocessor(binarize=True, threshold=127)
        result = pp.process(img)
        pixels = set(result.getdata())
        self.assertTrue(pixels.issubset({0, 255}), f"Unexpected pixels: {pixels}")

    def test_process_no_binarize(self):
        """关闭二值化后保留灰度。"""
        img = _make_text_image("42")
        pp = ImagePreprocessor(binarize=False)
        result = pp.process(img)
        pixels = set(result.getdata())
        # 不应只有纯黑白
        self.assertTrue(len(pixels) > 2, f"Expected grayscale, got: {len(pixels)} values")

    # ---- 锐化 ----

    def test_process_sharpen(self):
        """锐化后正常输出。"""
        img = _make_text_image("123")
        pp = ImagePreprocessor(sharpen=True)
        result = pp.process(img)
        self.assertIsInstance(result, Image.Image)

    # ---- clean_financial_text ----

    def test_clean_normal_text(self):
        self.assertEqual(ImagePreprocessor.clean_financial_text("123.45"), "123.45")

    def test_clean_empty_text(self):
        self.assertEqual(ImagePreprocessor.clean_financial_text(""), "")

    def test_clean_whitespace(self):
        self.assertEqual(ImagePreprocessor.clean_financial_text("  42  "), "42")


# ================================================================
# OCREngine 测试（无 Tesseract）
# ================================================================

class TestOCREngineWithoutTesseract(unittest.TestCase):

    def setUp(self):
        # 确保 mock 掉 _auto_configure_tesseract 让引擎进入不可用状态
        patcher = patch("ocr_engine._auto_configure_tesseract", return_value=False)
        self.mock_auto_cfg = patcher.start()
        self.addCleanup(patcher.stop)
        self.engine = OCREngine()

    # ---- 创建与状态 ----

    def test_engine_created(self):
        self.assertIsInstance(self.engine, OCREngine)
        self.assertFalse(self.engine.is_available)
        self.assertEqual(self.engine.engine_name, "Tesseract")

    def test_get_status_unavailable(self):
        status = self.engine.get_status()
        self.assertEqual(status["engine"], "Tesseract")
        self.assertFalse(status["available"])

    # ---- 识别 — 引擎不可用时 ----

    def test_recognize_from_image_unavailable(self):
        img = _make_text_image("123.45")
        result = self.engine.recognize_from_image(img)
        self.assertFalse(result.has_text)
        self.assertEqual(result.text, "")

    def test_capture_and_recognize_unavailable(self):
        result = self.engine.capture_and_recognize(0, 0, 100, 30)
        self.assertFalse(result.has_text)

    # ---- 引擎切换 ----

    def test_switch_to_tesseract(self):
        result = self.engine.switch_engine("Tesseract")
        self.assertFalse(result)  # Tesseract 不可用

    def test_switch_to_paddleocr_not_implemented(self):
        result = self.engine.switch_engine("PaddleOCR")
        self.assertFalse(result)

    def test_switch_to_unknown_engine(self):
        result = self.engine.switch_engine("UnknownEngine")
        self.assertFalse(result)


# ================================================================
# OCREngine 测试（Mock Tesseract）
# ================================================================

class TestOCREngineWithMockTesseract(unittest.TestCase):

    def setUp(self):
        patcher1 = patch("ocr_engine._auto_configure_tesseract", return_value=True)
        self.mock_auto_cfg = patcher1.start()
        self.addCleanup(patcher1.stop)

        # Mock pytesseract to return fake OCR data
        patcher2 = patch("ocr_engine.pytesseract")
        self.mock_pt = patcher2.start()
        self.addCleanup(patcher2.stop)

        self.engine = OCREngine()

    def test_engine_available_with_mock(self):
        self.assertTrue(self.engine.is_available)

    def test_recognize_returns_result(self):
        """Mock Tesseract 返回识别结果。"""
        self.mock_pt.image_to_data.return_value = {
            "text": ["123.45", "", ""],
            "conf": ["95", "-1", "-1"],
        }

        img = _make_text_image("123.45")
        result = self.engine.recognize_from_image(img)

        self.assertTrue(result.has_text)
        self.assertIn("123.45", result.text)
        self.assertEqual(result.engine, "Tesseract")
        self.assertGreater(result.total_time_ms, 0)

    def test_recognize_empty_result(self):
        """Tesseract 返回空文本。"""
        self.mock_pt.image_to_data.return_value = {
            "text": [""],
            "conf": ["-1"],
        }

        img = _make_blank_image()
        result = self.engine.recognize_from_image(img)

        self.assertFalse(result.has_text)

    def test_recognize_handles_tesseract_exception(self):
        """Tesseract 抛出异常时不崩溃。"""
        self.mock_pt.image_to_data.side_effect = RuntimeError("Tesseract crashed")

        img = _make_text_image("42")
        result = self.engine.recognize_from_image(img)

        self.assertFalse(result.has_text)

    def test_get_status_available(self):
        self.mock_pt.get_tesseract_version.return_value = "5.4.0"
        status = self.engine.get_status()
        self.assertTrue(status["available"])
        self.assertIn("5.4.0", status["tesseract_version"])


# ================================================================
# ImageGrabber 测试
# ================================================================

class TestImageGrabber(unittest.TestCase):

    def test_invalid_dimensions_raises(self):
        with self.assertRaises(ValueError):
            ImageGrabber.grab(0, 0, 0, 0)
        with self.assertRaises(ValueError):
            ImageGrabber.grab(0, 0, -10, 100)
        with self.assertRaises(ValueError):
            ImageGrabber.grab(0, 0, 100, -10)


# ================================================================
# 模块级函数测试
# ================================================================

class TestModuleFunctions(unittest.TestCase):

    def test_is_tesseract_available_returns_bool(self):
        result = is_tesseract_available()
        self.assertIsInstance(result, bool)

    def test_get_tesseract_info_returns_dict(self):
        info = get_tesseract_info()
        self.assertIsInstance(info, dict)
        self.assertIn("found", info)
        self.assertIn("path", info)
        self.assertIn("version", info)


# ================================================================
# ImagePreprocessor 自定义参数测试
# ================================================================

class TestImagePreprocessorCustomParams(unittest.TestCase):

    def test_custom_scale_factor(self):
        img = Image.new("L", (50, 20), 255)
        pp = ImagePreprocessor(scale_factor=3.0)
        result = pp.process(img)
        self.assertEqual(result.size, (150, 60))

    def test_custom_contrast_factor(self):
        img = _make_text_image("123")
        pp = ImagePreprocessor(contrast_factor=0.5)  # 降低对比度
        result = pp.process(img)
        self.assertIsInstance(result, Image.Image)

    def test_custom_threshold(self):
        img = _make_text_image("42")
        pp = ImagePreprocessor(binarize=True, threshold=200)
        result = pp.process(img)
        pixels = set(result.getdata())
        self.assertTrue(pixels.issubset({0, 255}))

    def test_no_sharpen(self):
        img = _make_text_image("42")
        pp = ImagePreprocessor(sharpen=False)
        result = pp.process(img)
        self.assertIsInstance(result, Image.Image)


if __name__ == "__main__":
    unittest.main()
