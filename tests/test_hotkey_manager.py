"""
M5 测试: hotkey_manager.py

覆盖:
  - parse_shortcut — 各种格式
  - validate_shortcut_format
  - HotkeyManager 创建
  - get_shortcut 默认值/配置
  - set_hotkey 配置写入
  - 修饰键映射正确性
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from hotkey_manager import (
    parse_shortcut,
    validate_shortcut_format,
    HotkeyManager,
    MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN,
)
from config_manager import ConfigManager


class TestParseShortcut(unittest.TestCase):
    """快捷键解析。"""

    def test_simple_combo(self):
        mods, vk = parse_shortcut("Ctrl+Shift+O")
        self.assertEqual(mods, MOD_CONTROL | MOD_SHIFT)
        self.assertEqual(vk, 0x4F)  # 'O'

    def test_single_function_key(self):
        mods, vk = parse_shortcut("F1")
        self.assertEqual(mods, 0)
        self.assertEqual(vk, 0x70)

    def test_alt_combo(self):
        mods, vk = parse_shortcut("Alt+F4")
        self.assertEqual(mods, MOD_ALT)
        self.assertEqual(vk, 0x73)  # F4

    def test_win_combo(self):
        mods, vk = parse_shortcut("Win+R")
        self.assertEqual(mods, MOD_WIN)
        self.assertEqual(vk, 0x52)  # 'R'

    def test_numpad(self):
        mods, vk = parse_shortcut("Numpad1")
        self.assertEqual(mods, 0)
        self.assertEqual(vk, 0x61)

    def test_case_insensitive(self):
        mods1, vk1 = parse_shortcut("ctrl+shift+o")
        mods2, vk2 = parse_shortcut("Ctrl+Shift+O")
        self.assertEqual(mods1, mods2)
        self.assertEqual(vk1, vk2)

    def test_various_modifiers(self):
        """所有修饰键变体。"""
        test_cases = [
            ("Ctrl+X", MOD_CONTROL, 0x58),
            ("Control+X", MOD_CONTROL, 0x58),
            ("Shift+X", MOD_SHIFT, 0x58),
            ("Alt+X", MOD_ALT, 0x58),
            ("Win+X", MOD_WIN, 0x58),
            ("Cmd+X", MOD_WIN, 0x58),  # Cmd -> Win
        ]
        for shortcut, exp_mods, exp_vk in test_cases:
            mods, vk = parse_shortcut(shortcut)
            self.assertEqual(mods, exp_mods, f"Modifiers mismatch for '{shortcut}'")
            self.assertEqual(vk, exp_vk, f"VK mismatch for '{shortcut}'")

    def test_space_key(self):
        mods, vk = parse_shortcut("Space")
        self.assertEqual(vk, 0x20)

    def test_enter_key(self):
        mods, vk = parse_shortcut("Enter")
        self.assertEqual(vk, 0x0D)

    def test_tab_key(self):
        mods, vk = parse_shortcut("Tab")
        self.assertEqual(vk, 0x09)

    def test_delete_key(self):
        mods, vk = parse_shortcut("Delete")
        self.assertEqual(vk, 0x2E)


class TestParseShortcutInvalid(unittest.TestCase):
    """快捷键解析 — 非法输入。"""

    def test_empty_string_raises(self):
        with self.assertRaises(ValueError):
            parse_shortcut("")

    def test_whitespace_only_raises(self):
        with self.assertRaises(ValueError):
            parse_shortcut("   ")

    def test_only_modifiers_raises(self):
        """只有修饰键没有主键。"""
        with self.assertRaises(ValueError):
            parse_shortcut("Ctrl+Shift")

    def test_none_raises(self):
        with self.assertRaises(ValueError):
            parse_shortcut(None)

    def test_nonsense_string_raises(self):
        with self.assertRaises(ValueError):
            parse_shortcut("+++")


class TestValidateShortcutFormat(unittest.TestCase):
    """格式校验。"""

    def test_valid_shortcuts(self):
        for s in ["Ctrl+Shift+O", "F1", "Alt+F4", "Ctrl+A", "Numpad1",
                   "Win+E", "Ctrl+Alt+Delete", "Space", "Escape"]:
            self.assertTrue(validate_shortcut_format(s), f"Should be valid: {s}")

    def test_invalid_shortcuts(self):
        for s in ["", "   ", "+++", "Ctrl+Shift", None]:
            self.assertFalse(validate_shortcut_format(s), f"Should be invalid: {s}")


class TestHotkeyManagerBasics(unittest.TestCase):
    """HotkeyManager 基本操作。"""

    def test_create(self):
        hm = HotkeyManager()
        self.assertIsInstance(hm, HotkeyManager)

    def test_default_shortcuts(self):
        hm = HotkeyManager()
        self.assertEqual(hm.get_shortcut("recognize"), "F1")
        self.assertEqual(hm.get_shortcut("copy"), "F2")
        self.assertEqual(hm.get_shortcut("paste"), "F3")

    def test_get_unknown_action(self):
        hm = HotkeyManager()
        self.assertEqual(hm.get_shortcut("unknown"), "")


class TestHotkeyManagerWithConfig(unittest.TestCase):
    """配置集成。"""

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.cm = ConfigManager(config_dir=self.tmpdir.name)

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_read_from_config(self):
        self.cm.set("shortcuts", "recognize", "F1")
        self.cm.set("shortcuts", "copy", "F2")
        hm = HotkeyManager(config_manager=self.cm)
        self.assertEqual(hm.get_shortcut("recognize"), "F1")
        self.assertEqual(hm.get_shortcut("copy"), "F2")
        # paste 未设置 → 回退默认
        self.assertEqual(hm.get_shortcut("paste"), "F3")

    def test_set_hotkey_writes_config(self):
        hm = HotkeyManager(config_manager=self.cm)
        # set_hotkey 需要 _hwid，但不设置时只检查配置保存
        hm._hwid = None  # 无窗口句柄 → register 会 return False
        result = hm.set_hotkey("recognize", "F5")
        # 即使注册失败（无 hwid），配置应已保存
        self.assertEqual(self.cm.get("shortcuts", "recognize"), "F5")

    def test_set_hotkey_unknown_action(self):
        hm = HotkeyManager(config_manager=self.cm)
        result = hm.set_hotkey("nonexistent", "F1")
        self.assertFalse(result)


if __name__ == "__main__":
    unittest.main()
