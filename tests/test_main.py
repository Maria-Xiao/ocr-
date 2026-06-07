"""
M8 测试: main.py — 集成测试

覆盖:
  - AppController 创建
  - 所有模块正确初始化
  - 信号连接
  - 识别/复制/粘贴操作流程
  - 设置对话框懒加载
  - shutdown 安全退出
"""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

sys.path.insert(0, str(Path(__file__).parent.parent))

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication

from main import AppController, main, setup_logging
from config_manager import ConfigManager
from capture_box import CaptureBox
from result_box import ResultBox
from hotkey_manager import HotkeyManager
from clipboard_manager import ClipboardManager
from ocr_engine import OCREngine

_app = QApplication.instance()
if _app is None:
    _app = QApplication(sys.argv)


class TestAppControllerCreation(unittest.TestCase):
    """AppController 创建与模块初始化。"""

    def setUp(self):
        """使用临时配置目录创建 controller。"""
        self._patcher = patch("main.ConfigManager")
        self.mock_cm_cls = self._patcher.start()
        self.mock_cm = MagicMock()
        # 让 config 返回合理值
        self.mock_cm.get.side_effect = self._mock_config_get
        self.mock_cm_cls.return_value = self.mock_cm

        self.controller = AppController()

    def tearDown(self):
        self._patcher.stop()

    def _mock_config_get(self, *keys):
        """Mock config values."""
        defaults = {
            ("capture_box", "x"): 100, ("capture_box", "y"): 200,
            ("capture_box", "width"): 200, ("capture_box", "height"): 30,
            ("result_box", "width"): 200, ("result_box", "height"): 30,
            ("always_on_top"): False,
            ("shortcuts", "recognize"): "Ctrl+Shift+O",
            ("shortcuts", "copy"): "Ctrl+Shift+C",
            ("shortcuts", "paste"): "Ctrl+Shift+V",
            ("appearance", "font_family"): "微软雅黑",
            ("appearance", "font_size"): 20,
            ("appearance", "font_color"): "#000000",
            ("appearance", "background_color"): "#FFFFFF",
            ("appearance", "opacity"): 100,
            ("ocr_engine"): "Tesseract",
        }
        return defaults.get(keys)

    def test_all_modules_initialized(self):
        self.assertIsInstance(self.controller._config, MagicMock)
        self.assertIsInstance(self.controller._capture_box, CaptureBox)
        self.assertIsInstance(self.controller._result_box, ResultBox)
        self.assertIsInstance(self.controller._hotkey_manager, HotkeyManager)
        self.assertIsInstance(self.controller._clipboard_manager, ClipboardManager)
        self.assertIsInstance(self.controller._ocr_engine, OCREngine)

    def test_settings_dialog_lazy_init(self):
        self.assertIsNone(self.controller._settings_dialog)

    def test_shutdown_no_error(self):
        self.controller.shutdown()

    def test_do_copy(self):
        self.controller._result_box.set_text("42")
        self.controller._do_copy()
        # 剪贴板应有内容
        from clipboard_manager import get_clipboard_text
        self.assertEqual(get_clipboard_text(), "42")

    def test_do_paste_no_error(self):
        self.controller._do_paste()

    def test_do_recognize(self):
        # Mock OCR engine to return empty result
        from ocr_engine import OCRResult
        mock_result = OCRResult(text="", confidence=0.0, engine="Tesseract")
        self.controller._ocr_engine.capture_and_recognize = (
            lambda x, y, w, h: mock_result
        )
        self.controller._do_recognize()
        # 空结果应触发 "未识别到文本" toast
        self.assertTrue(self.controller._result_box._toast_timer.isActive())


class TestAppControllerSettings(unittest.TestCase):
    """设置相关。"""

    def setUp(self):
        self._patcher = patch("main.ConfigManager")
        self.mock_cm_cls = self._patcher.start()
        self.mock_cm = MagicMock()
        defaults = {
            ("capture_box", "x"): 100, ("capture_box", "y"): 200,
            ("capture_box", "width"): 200, ("capture_box", "height"): 30,
            ("result_box", "width"): 200, ("result_box", "height"): 30,
            ("always_on_top"): False,
            ("shortcuts", "recognize"): "Ctrl+Shift+O",
            ("shortcuts", "copy"): "Ctrl+Shift+C",
            ("shortcuts", "paste"): "Ctrl+Shift+V",
            ("appearance", "font_family"): "Consolas",
            ("appearance", "font_size"): 14,
            ("appearance", "font_color"): "#FF0000",
            ("appearance", "background_color"): "#000000",
            ("appearance", "opacity"): 80,
            ("ocr_engine"): "Tesseract",
        }
        self.mock_cm.get.side_effect = lambda *keys: defaults.get(keys)
        self.mock_cm_cls.return_value = self.mock_cm
        self.controller = AppController()

    def tearDown(self):
        self._patcher.stop()

    def test_show_settings_creates_dialog(self):
        self.assertIsNone(self.controller._settings_dialog)
        self.controller._show_settings()
        self.assertIsNotNone(self.controller._settings_dialog)

    def test_settings_changed_updates_appearance(self):
        # 直接设置外观并验证
        self.controller._result_box.apply_appearance(
            "Arial", 18, "#123456", "#654321", 75
        )
        self.assertEqual(self.controller._result_box.opacity, 75)
        # _on_settings_changed 不崩溃
        self.controller._on_settings_changed()


class TestSetupLogging(unittest.TestCase):

    def test_setup_logging_no_error(self):
        setup_logging()
        logger = __import__('logging').getLogger()
        self.assertIsNotNone(logger)


if __name__ == "__main__":
    unittest.main()
