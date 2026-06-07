"""
M7 测试: clipboard_manager.py

覆盖:
  - copy_to_clipboard / get_clipboard_text
  - copy_to_clipboard 空文本
  - simulate_paste（验证不崩溃）
  - ClipboardManager 创建
  - ClipboardManager.copy_text 从 result_box
  - ClipboardManager.copy_text 直接传文本
  - 集成: copy → clipboard 内容验证
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from PyQt5.QtWidgets import QApplication

from clipboard_manager import (
    ClipboardManager,
    copy_to_clipboard,
    get_clipboard_text,
    simulate_paste,
)
from result_box import ResultBox

_app = QApplication.instance()
if _app is None:
    _app = QApplication(sys.argv)


class TestCopyToClipboard(unittest.TestCase):
    """copy_to_clipboard / get_clipboard_text。"""

    def test_copy_and_read(self):
        ok = copy_to_clipboard("hello-world-42")
        self.assertTrue(ok)
        txt = get_clipboard_text()
        self.assertEqual(txt, "hello-world-42")

    def test_copy_empty_text_returns_false(self):
        ok = copy_to_clipboard("")
        self.assertFalse(ok)

    def test_copy_special_chars(self):
        ok = copy_to_clipboard("123.45 - $99.99")
        self.assertTrue(ok)
        self.assertEqual(get_clipboard_text(), "123.45 - $99.99")

    def test_copy_multiline(self):
        ok = copy_to_clipboard("line1\nline2\nline3")
        self.assertTrue(ok)
        self.assertIn("line1", get_clipboard_text())


class TestSimulatePaste(unittest.TestCase):
    """模拟粘贴 — 验证不崩溃。"""

    def test_simulate_paste_no_error(self):
        result = simulate_paste(delay_ms=0)
        # 即使在无焦点窗口时也应及时返回
        self.assertIsInstance(result, bool)


class TestClipboardManagerBasics(unittest.TestCase):
    """ClipboardManager 基本操作。"""

    def setUp(self):
        self.box = ResultBox()
        self.cm = ClipboardManager(self.box)

    def tearDown(self):
        self.box.close()
        self.box.deleteLater()

    def test_create(self):
        self.assertIsInstance(self.cm, ClipboardManager)

    def test_copy_with_result_box(self):
        self.box.set_text("99.99")
        ok = self.cm.copy_text()
        self.assertTrue(ok)
        self.assertEqual(get_clipboard_text(), "99.99")

    def test_copy_empty_text_from_box(self):
        self.box.set_text("")  # 空文本
        ok = self.cm.copy_text()
        self.assertFalse(ok)

    def test_copy_with_explicit_text(self):
        ok = self.cm.copy_text("42")
        self.assertTrue(ok)
        self.assertEqual(get_clipboard_text(), "42")

    def test_copy_triggers_copied_hint(self):
        self.box.set_text("123.45")
        self.cm.copy_text()
        self.assertTrue(self.box._toast_timer.isActive())

    def test_paste_no_error(self):
        result = self.cm.paste()
        self.assertIsInstance(result, bool)

    def test_copy_and_paste_no_error(self):
        self.box.set_text("123")
        result = self.cm.copy_and_paste()
        self.assertIsInstance(result, bool)


class TestClipboardManagerNoResultBox(unittest.TestCase):
    """无 ResultBox 时。"""

    def test_copy_without_source_and_no_text(self):
        cm = ClipboardManager()  # 无 result_box
        ok = cm.copy_text()      # 无文本源 → false
        self.assertFalse(ok)

    def test_copy_with_explicit_text_no_box(self):
        cm = ClipboardManager()
        ok = cm.copy_text("direct-text")
        self.assertTrue(ok)
        self.assertEqual(get_clipboard_text(), "direct-text")

    def test_paste_no_box(self):
        cm = ClipboardManager()
        result = cm.paste()
        self.assertIsInstance(result, bool)


if __name__ == "__main__":
    unittest.main()
