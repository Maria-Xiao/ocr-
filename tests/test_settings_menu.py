"""
M6 测试: settings_menu.py

覆盖:
  - SettingsDialog 创建
  - 从配置加载所有设置
  - 引擎切换保存
  - 快捷键编辑保存
  - 字体/字号保存
  - 颜色变更保存
  - 不透明度变更保存
  - 重置设置（确认对话框）
  - ColorPaletteWidget / ColorPickerButton
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication, QMessageBox
from PyQt5.QtTest import QTest

from settings_menu import (
    SettingsDialog, ColorPaletteWidget, ColorPickerButton,
    COLOR_PALETTE, AVAILABLE_FONTS, AVAILABLE_ENGINES, VERSION,
)
from config_manager import ConfigManager

_app = QApplication.instance()
if _app is None:
    _app = QApplication(sys.argv)


class TestConstants(unittest.TestCase):

    def test_color_palette_size(self):
        self.assertGreaterEqual(len(COLOR_PALETTE), 12)

    def test_available_fonts(self):
        self.assertIn("微软雅黑", AVAILABLE_FONTS)
        self.assertIn("Arial", AVAILABLE_FONTS)

    def test_available_engines(self):
        self.assertIn("Tesseract", AVAILABLE_ENGINES)
        self.assertIn("PaddleOCR", AVAILABLE_ENGINES)

    def test_version_format(self):
        self.assertRegex(VERSION, r"\d+\.\d+\.\d+")


class TestSettingsDialogCreate(unittest.TestCase):
    """对话框创建。"""

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.cm = ConfigManager(config_dir=self.tmpdir.name)
        self.dlg = SettingsDialog(self.cm)

    def tearDown(self):
        self.dlg.close()
        self.dlg.deleteLater()
        self.tmpdir.cleanup()

    def test_created(self):
        self.assertIsInstance(self.dlg, SettingsDialog)
        self.assertEqual(self.dlg.windowTitle(), "设置")

    def test_engine_combo_exists(self):
        self.assertIsNotNone(self.dlg._engine_combo)
        self.assertEqual(self.dlg._engine_combo.count(), 2)

    def test_shortcut_inputs_exist(self):
        for action in ["recognize", "copy", "paste"]:
            self.assertIn(action, self.dlg._shortcut_inputs)
            self.assertIsInstance(self.dlg._shortcut_inputs[action], type(
                __import__('PyQt5.QtWidgets', fromlist=['QLineEdit']).QLineEdit()))

    def test_font_combo_exists(self):
        self.assertIsNotNone(self.dlg._font_combo)

    def test_font_size_spin_exists(self):
        self.assertIsNotNone(self.dlg._font_size_spin)
        self.assertEqual(self.dlg._font_size_spin.minimum(), 10)
        self.assertEqual(self.dlg._font_size_spin.maximum(), 72)

    def test_opacity_slider_exists(self):
        self.assertIsNotNone(self.dlg._opacity_slider)
        self.assertEqual(self.dlg._opacity_slider.minimum(), 0)
        self.assertEqual(self.dlg._opacity_slider.maximum(), 100)

    def test_about_label(self):
        # 最后一个 QLabel 应包含版本信息
        found = False
        for child in self.dlg.findChildren(__import__(
                'PyQt5.QtWidgets', fromlist=['QLabel']).QLabel):
            if VERSION in (child.text() or ""):
                found = True
                break
        self.assertTrue(found, "About label should contain version")


class TestSettingsDialogLoad(unittest.TestCase):
    """从配置加载。"""

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.cm = ConfigManager(config_dir=self.tmpdir.name)
        # 预设配置
        self.cm.set("ocr_engine", "Tesseract")
        self.cm.set("shortcuts", "recognize", "F1")
        self.cm.set("appearance", "font_family", "Consolas")
        self.cm.set("appearance", "font_size", 24)
        self.cm.set("appearance", "font_color", "#FF0000")
        self.cm.set("appearance", "background_color", "#00FF00")
        self.cm.set("appearance", "opacity", 80)
        self.dlg = SettingsDialog(self.cm)

    def tearDown(self):
        self.dlg.close()
        self.dlg.deleteLater()
        self.tmpdir.cleanup()

    def test_loads_engine(self):
        self.assertEqual(self.dlg._engine_combo.currentText(), "Tesseract")

    def test_loads_shortcuts(self):
        self.assertEqual(
            self.dlg._shortcut_inputs["recognize"].text(), "F1"
        )

    def test_loads_font(self):
        self.assertEqual(self.dlg._font_combo.currentText(), "Consolas")

    def test_loads_font_size(self):
        self.assertEqual(self.dlg._font_size_spin.value(), 24)

    def test_loads_opacity(self):
        self.assertEqual(self.dlg._opacity_slider.value(), 80)


class TestSettingsDialogSave(unittest.TestCase):
    """设置即时保存。"""

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.cm = ConfigManager(config_dir=self.tmpdir.name)
        self.dlg = SettingsDialog(self.cm)

    def tearDown(self):
        self.dlg.close()
        self.dlg.deleteLater()
        self.tmpdir.cleanup()

    def test_save_engine(self):
        idx = self.dlg._engine_combo.findText("PaddleOCR")
        self.dlg._engine_combo.setCurrentIndex(idx)
        # _on_engine_changed 已连接 currentTextChanged
        self.assertEqual(self.cm.get("ocr_engine"), "PaddleOCR")

    def test_save_font_size(self):
        self.dlg._font_size_spin.setValue(36)
        self.assertEqual(self.cm.get("appearance", "font_size"), 36)

    def test_save_opacity(self):
        self.dlg._opacity_slider.setValue(50)
        self.assertEqual(self.cm.get("appearance", "opacity"), 50)

    def test_save_color(self):
        self.dlg._font_color_palette._select("#ABCDEF")
        self.assertEqual(self.cm.get("appearance", "font_color"), "#ABCDEF")

    def test_settings_changed_signal(self):
        signals = []
        self.dlg.settings_changed.connect(lambda: signals.append(True))
        self.dlg._font_size_spin.setValue(48)
        self.assertGreaterEqual(len(signals), 1)


class TestSettingsDialogReset(unittest.TestCase):
    """重置设置。"""

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.cm = ConfigManager(config_dir=self.tmpdir.name)
        # 先修改再重置
        self.cm.set("ocr_engine", "PaddleOCR")
        self.cm.set("appearance", "font_size", 72)
        self.dlg = SettingsDialog(self.cm)

    def tearDown(self):
        self.dlg.close()
        self.dlg.deleteLater()
        self.tmpdir.cleanup()

    def test_reset_dialog_yes(self):
        """确认重置 → 恢复默认值。"""
        # Mock QMessageBox.question to return Yes
        original = QMessageBox.question
        QMessageBox.question = lambda *a, **kw: QMessageBox.Yes
        try:
            self.dlg._on_reset()
            self.assertEqual(self.cm.get("ocr_engine"), "Tesseract")
            self.assertEqual(self.cm.get("appearance", "font_size"), 20)
        finally:
            QMessageBox.question = original

    def test_reset_dialog_no(self):
        """取消重置 → 保持不变。"""
        original = QMessageBox.question
        QMessageBox.question = lambda *a, **kw: QMessageBox.No
        try:
            self.cm.set("ocr_engine", "PaddleOCR")
            self.dlg._on_reset()
            self.assertEqual(self.cm.get("ocr_engine"), "PaddleOCR")
        finally:
            QMessageBox.question = original


class TestColorPickerButton(unittest.TestCase):
    """颜色选择按钮。"""

    def test_create(self):
        btn = ColorPickerButton("#FF0000")
        self.assertEqual(btn.current_color, "#FF0000")

    def test_set_color(self):
        btn = ColorPickerButton("#000000")
        btn.set_color("#ABCDEF")
        self.assertEqual(btn.current_color, "#ABCDEF")


class TestColorPaletteWidget(unittest.TestCase):
    """颜色调色板。"""

    def test_create(self):
        widget = ColorPaletteWidget("#FF0000")
        self.assertEqual(widget.current_color, "#FF0000")

    def test_select_color(self):
        widget = ColorPaletteWidget("#000000")
        widget._select("#ABCDEF")
        self.assertEqual(widget.current_color, "#ABCDEF")

    def test_color_changed_signal(self):
        widget = ColorPaletteWidget("#000000")
        signals = []
        widget.color_changed.connect(lambda c: signals.append(c))
        widget._select("#123456")
        self.assertIn("#123456", signals)


if __name__ == "__main__":
    unittest.main()
