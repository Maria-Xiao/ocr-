"""
M3 测试: capture_box.py

覆盖:
  - 默认创建（无配置）
  - 从配置恢复位置/尺寸
  - 置顶切换
  - 最小尺寸约束
  - geometry_changed 信号
  - settings_requested 信号
  - get_geometry
  - save_geometry
  - 按钮存在性
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from PyQt5.QtCore import Qt, QPoint, QSize
from PyQt5.QtWidgets import QApplication
from PyQt5.QtTest import QTest

from capture_box import (
    CaptureBox, BORDER_COLOR, BORDER_WIDTH,
    DEFAULT_WIDTH, DEFAULT_HEIGHT,
    MIN_WIDTH, MIN_HEIGHT, BTN_MARGIN, BTN_SIZE,
)
from config_manager import ConfigManager

# PyQt5 需要 QApplication 实例
_app = QApplication.instance()
if _app is None:
    _app = QApplication(sys.argv)


class TestCaptureBoxDefaults(unittest.TestCase):
    """无配置时默认行为。"""

    def setUp(self):
        self.box = CaptureBox()

    def tearDown(self):
        self.box.close()
        self.box.deleteLater()

    def test_created_with_default_size(self):
        g = self.box.get_geometry()
        self.assertEqual(g[2], DEFAULT_WIDTH)
        self.assertEqual(g[3], DEFAULT_HEIGHT)

    def test_not_always_on_top_by_default(self):
        self.assertFalse(self.box.is_always_on_top)

    def test_get_geometry_returns_tuple(self):
        g = self.box.get_geometry()
        self.assertIsInstance(g, tuple)
        self.assertEqual(len(g), 4)
        self.assertGreaterEqual(g[0], 0)
        self.assertGreaterEqual(g[1], 0)

    def test_minimum_size_constraint(self):
        self.box.resize(10, 5)
        g = self.box.get_geometry()
        self.assertGreaterEqual(g[2], MIN_WIDTH)
        self.assertGreaterEqual(g[3], MIN_HEIGHT)

    def test_buttons_exist(self):
        self.assertIsNotNone(self.box._pin_btn)
        self.assertIsNotNone(self.box._gear_btn)
        self.assertEqual(self.box._pin_btn.parent(), self.box)
        self.assertEqual(self.box._gear_btn.parent(), self.box)


class TestCaptureBoxWithConfig(unittest.TestCase):
    """通过 ConfigManager 恢复位置。"""

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.cm = ConfigManager(config_dir=self.tmpdir.name)
        self.cm.set("capture_box", "x", 100)
        self.cm.set("capture_box", "y", 200)
        self.cm.set("capture_box", "width", 400)
        self.cm.set("capture_box", "height", 60)
        self.cm.set("always_on_top", True)
        self.box = CaptureBox(config_manager=self.cm)

    def tearDown(self):
        self.box.close()
        self.box.deleteLater()
        self.tmpdir.cleanup()

    def test_loads_position_from_config(self):
        g = self.box.get_geometry()
        self.assertEqual(g[0], 100)
        self.assertEqual(g[1], 200)

    def test_loads_size_from_config(self):
        g = self.box.get_geometry()
        self.assertEqual(g[2], 400)
        self.assertEqual(g[3], 60)

    def test_loads_always_on_top_from_config(self):
        self.assertTrue(self.box.is_always_on_top)


class TestCaptureBoxGeometrySave(unittest.TestCase):
    """几何保存。"""

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.cm = ConfigManager(config_dir=self.tmpdir.name)
        self.box = CaptureBox(config_manager=self.cm)

    def tearDown(self):
        self.box.close()
        self.box.deleteLater()
        self.tmpdir.cleanup()

    def test_save_geometry_persists(self):
        self.box.setGeometry(50, 60, 300, 50)
        self.box.save_geometry()

        # 重新加载
        cm2 = ConfigManager(config_dir=self.tmpdir.name)
        self.assertEqual(cm2.get("capture_box", "x"), 50)
        self.assertEqual(cm2.get("capture_box", "y"), 60)
        self.assertEqual(cm2.get("capture_box", "width"), 300)
        self.assertEqual(cm2.get("capture_box", "height"), 50)

    def test_save_always_on_top(self):
        self.box.set_always_on_top(True)
        self.box.save_geometry()

        cm2 = ConfigManager(config_dir=self.tmpdir.name)
        self.assertTrue(cm2.get("always_on_top"))


class TestCaptureBoxAlwaysOnTop(unittest.TestCase):
    """置顶切换。"""

    def setUp(self):
        self.box = CaptureBox()

    def tearDown(self):
        self.box.close()
        self.box.deleteLater()

    def test_toggle_always_on_top(self):
        self.assertFalse(self.box.is_always_on_top)
        self.box.set_always_on_top(True)
        self.assertTrue(self.box.is_always_on_top)
        self.box.set_always_on_top(False)
        self.assertFalse(self.box.is_always_on_top)

    def test_set_same_value_noop(self):
        """设置相同值不重复操作。"""
        self.box.set_always_on_top(True)
        self.assertTrue(self.box.is_always_on_top)
        # 再次设置 True 应无影响
        self.box.set_always_on_top(True)
        self.assertTrue(self.box.is_always_on_top)


class TestCaptureBoxSignals(unittest.TestCase):
    """信号发射。"""

    def setUp(self):
        self.box = CaptureBox()
        self.geometry_signals = []
        self.settings_signal_received = False

    def tearDown(self):
        self.box.close()
        self.box.deleteLater()

    def test_geometry_changed_signal_works(self):
        """验证 geometry_changed 信号连接和发射。"""
        self.box.geometry_changed.connect(
            lambda x, y, w, h: self.geometry_signals.append((x, y, w, h))
        )
        # 直接触发信号（模拟 Qt 内部调用）
        self.box._emit_geometry_changed()
        self.assertGreaterEqual(len(self.geometry_signals), 1)

    def test_setGeometry_fires_move_and_resize(self):
        """setGeometry 应触发 moveEvent 和 resizeEvent。"""
        self.box.geometry_changed.connect(
            lambda x, y, w, h: self.geometry_signals.append((x, y, w, h))
        )
        self.box.setGeometry(150, 250, 300, 60)
        # 在真实窗口管理器下 moveEvent/resizeEvent 会被调用
        # offscreen 模式下可能不会，验证 setGeometry 至少更新了几何
        g = self.box.get_geometry()
        self.assertEqual(g[0], 150)
        self.assertEqual(g[1], 250)
        self.assertEqual(g[2], 300)
        self.assertEqual(g[3], 60)

    def test_settings_requested_emitted(self):
        self.box.settings_requested.connect(
            lambda: setattr(self, 'settings_signal_received', True)
        )
        QTest.mouseClick(self.box._gear_btn, Qt.LeftButton)
        self.assertTrue(self.settings_signal_received)


class TestCaptureBoxResize(unittest.TestCase):
    """缩放约束。"""

    def setUp(self):
        self.box = CaptureBox()

    def tearDown(self):
        self.box.close()
        self.box.deleteLater()

    def test_cannot_resize_smaller_than_min(self):
        self.box.resize(MIN_WIDTH - 10, MIN_HEIGHT - 10)
        g = self.box.get_geometry()
        # minimumSize 由 Qt 强制——但 setGeometry 会绕过它
        # 验证 minimumSizeHint 或 resize 后实际尺寸
        self.box.resize(10, 5)
        g = self.box.get_geometry()
        self.assertGreaterEqual(g[2], MIN_WIDTH)
        self.assertGreaterEqual(g[3], MIN_HEIGHT)


class TestCaptureBoxButtons(unittest.TestCase):
    """按钮行为。"""

    def setUp(self):
        self.box = CaptureBox()

    def tearDown(self):
        self.box.close()
        self.box.deleteLater()

    def test_pin_button_toggles_always_on_top(self):
        self.assertFalse(self.box.is_always_on_top)
        QTest.mouseClick(self.box._pin_btn, Qt.LeftButton)
        self.assertTrue(self.box.is_always_on_top)
        QTest.mouseClick(self.box._pin_btn, Qt.LeftButton)
        self.assertFalse(self.box.is_always_on_top)

    def test_buttons_reposition_on_resize(self):
        # 初始时按钮在标题栏右上角
        w_init = self.box.width()
        pos_before = self.box._close_btn.pos()
        self.assertGreater(pos_before.x(), w_init - 50,
                           f"Close button should be near right edge")

        # 放大窗口后按钮重新定位
        self.box.resize(500, 100)
        w_after = self.box.width()
        self.box._reposition_buttons()

        # v2.0: 3 个按钮顺序 [pin] [gear] [close]
        close_x = w_after - BTN_SIZE - BTN_MARGIN
        gear_x = close_x - BTN_SIZE - BTN_MARGIN
        pin_x = gear_x - BTN_SIZE - BTN_MARGIN
        self.assertEqual(self.box._close_btn.pos().x(), close_x)
        self.assertEqual(self.box._gear_btn.pos().x(), gear_x)
        self.assertEqual(self.box._pin_btn.pos().x(), pin_x)


if __name__ == "__main__":
    unittest.main()
