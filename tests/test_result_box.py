"""
M4 测试: result_box.py

覆盖:
  - 默认创建
  - 文本设置/获取/清空
  - 跟随识别框定位
  - Toast 提示
  - 外观应用
  - 缩放
  - text_changed 信号
  - 尺寸保存
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication

from result_box import (
    ResultBox, create_result_box,
    TOAST_NO_TEXT, TOAST_COPIED,
    TOAST_NO_TEXT_DURATION, TOAST_COPIED_DURATION,
)
from config_manager import ConfigManager

_app = QApplication.instance()
if _app is None:
    _app = QApplication(sys.argv)


class TestResultBoxDefaults(unittest.TestCase):
    """无配置默认行为。"""

    def setUp(self):
        self.box = ResultBox()

    def tearDown(self):
        self.box.close()
        self.box.deleteLater()

    def test_created_with_default_size(self):
        g = self.box.get_geometry()
        self.assertEqual(g[2], 200)
        self.assertEqual(g[3], 32)

    def test_default_text_empty(self):
        self.assertEqual(self.box.get_text(), "")

    def test_edit_widget_exists(self):
        self.assertIsNotNone(self.box._edit)
        self.assertEqual(self.box._edit.parent(), self.box)

    def test_toast_label_exists(self):
        self.assertIsNotNone(self.box._toast_label)

    def test_minimum_size(self):
        self.assertGreaterEqual(self.box.minimumWidth(), 50)
        self.assertGreaterEqual(self.box.minimumHeight(), 25)


class TestResultBoxText(unittest.TestCase):
    """文本操作。"""

    def setUp(self):
        self.box = ResultBox()

    def tearDown(self):
        self.box.close()
        self.box.deleteLater()

    def test_set_and_get_text(self):
        self.box.set_text("123.45")
        self.assertEqual(self.box.get_text(), "123.45")

    def test_clear_text(self):
        self.box.set_text("42.00")
        self.box.clear()
        self.assertEqual(self.box.get_text(), "")

    def test_set_empty_text(self):
        self.box.set_text("")
        self.assertEqual(self.box.get_text(), "")


class TestResultBoxFollow(unittest.TestCase):
    """跟随识别框定位。"""

    def setUp(self):
        self.box = ResultBox()

    def tearDown(self):
        self.box.close()
        self.box.deleteLater()

    def test_follow_positions_below_capture(self):
        self.box.follow(100, 200, 300, 50)
        g = self.box.get_geometry()
        self.assertEqual(g[0], 100)    # x aligned
        self.assertEqual(g[1], 250)    # y = 200 + 50

    def test_follow_zero_coordinates(self):
        self.box.follow(0, 0, 200, 30)
        g = self.box.get_geometry()
        self.assertEqual(g[0], 0)
        self.assertEqual(g[1], 30)


class TestResultBoxToast(unittest.TestCase):
    """Toast 提示。"""

    def setUp(self):
        self.box = ResultBox()

    def tearDown(self):
        self.box.close()
        self.box.deleteLater()

    def test_show_no_text_hint(self):
        self.box.show_no_text_hint()
        self.assertEqual(self.box._toast_label.text(), TOAST_NO_TEXT)
        self.assertTrue(self.box._toast_timer.isActive())

    def test_show_copied_hint(self):
        self.box.show_copied_hint()
        self.assertEqual(self.box._toast_label.text(), TOAST_COPIED)
        self.assertTrue(self.box._toast_timer.isActive())

    def test_toast_hides_after_no_text_duration(self):
        self.box.show_no_text_hint()
        self.assertTrue(self.box._toast_timer.isActive())
        # 模拟定时器触发 → hide_toast
        self.box._hide_toast()
        self.assertFalse(self.box._toast_timer.isActive())


class TestResultBoxAppearance(unittest.TestCase):
    """外观设置。"""

    def setUp(self):
        self.box = ResultBox()

    def tearDown(self):
        self.box.close()
        self.box.deleteLater()

    def test_apply_appearance_updates_opacity(self):
        self.box.apply_appearance("微软雅黑", 20, "#000000", "#FFFFFF", 80)
        self.assertEqual(self.box.opacity, 80)
        self.assertAlmostEqual(self.box.windowOpacity(), 0.8, places=1)

    def test_apply_appearance_clamps_opacity(self):
        self.box.apply_appearance("微软雅黑", 20, "#000000", "#FFFFFF", 150)
        self.assertEqual(self.box.opacity, 100)
        self.box.apply_appearance("微软雅黑", 20, "#000000", "#FFFFFF", -10)
        self.assertEqual(self.box.opacity, 0)

    def test_set_opacity(self):
        self.box.set_opacity(50)
        self.assertEqual(self.box.opacity, 50)
        self.assertAlmostEqual(self.box.windowOpacity(), 0.5, places=1)


class TestResultBoxWithConfig(unittest.TestCase):
    """配置集成。"""

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.cm = ConfigManager(config_dir=self.tmpdir.name)
        self.cm.set("result_box", "width", 350)
        self.cm.set("result_box", "height", 45)
        self.cm.set("appearance", "font_family", "Consolas")
        self.cm.set("appearance", "font_size", 14)
        self.cm.set("appearance", "font_color", "#FF0000")
        self.cm.set("appearance", "background_color", "#FFFF00")
        self.cm.set("appearance", "opacity", 90)
        self.box = ResultBox(config_manager=self.cm)

    def tearDown(self):
        self.box.close()
        self.box.deleteLater()
        self.tmpdir.cleanup()

    def test_loads_size_from_config(self):
        g = self.box.get_geometry()
        self.assertEqual(g[2], 350)
        self.assertEqual(g[3], 45)

    def test_save_size_to_config(self):
        self.box.resize(400, 60)
        self.box._save_size()  # offscreen 模式下 resizeEvent 可能不触发
        width = self.cm.get("result_box", "width")
        height = self.cm.get("result_box", "height")
        self.assertEqual(width, 400)
        self.assertEqual(height, 60)


class TestResultBoxSignals(unittest.TestCase):
    """信号。"""

    def setUp(self):
        self.box = ResultBox()

    def tearDown(self):
        self.box.close()
        self.box.deleteLater()

    def test_text_changed_emitted(self):
        signals = []
        self.box.text_changed.connect(lambda t: signals.append(t))
        self.box.set_text("42")
        self.assertIn("42", signals)


class TestResultBoxCreateHelper(unittest.TestCase):
    """便捷函数。"""

    def test_create_result_box(self):
        box = create_result_box()
        self.assertIsInstance(box, ResultBox)
        box.close()
        box.deleteLater()


if __name__ == "__main__":
    unittest.main()
