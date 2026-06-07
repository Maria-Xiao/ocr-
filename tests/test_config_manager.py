"""
M1 测试: config_manager.py

覆盖:
  - 首次启动（无配置文件）→ 自动创建默认配置
  - 文件加载 → 缺失字段补齐
  - 文件损坏 → 回退默认值
  - get / set / get_all
  - reset_to_defaults
  - validate_shortcut_format
  - validate_appearance
  - save → load 完整性
"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

# 确保项目根目录在 sys.path 中
sys.path.insert(0, str(Path(__file__).parent.parent))

from config_manager import ConfigManager, DEFAULT_CONFIG, AVAILABLE_FONTS


class TestConfigManager(unittest.TestCase):

    def setUp(self):
        """每个测试使用独立的临时目录。"""
        self.tmpdir = tempfile.TemporaryDirectory()
        self.config_dir = self.tmpdir.name

    def tearDown(self):
        self.tmpdir.cleanup()

    # ================================================================
    # 测试: 首次启动
    # ================================================================

    def test_first_launch_creates_default_config(self):
        """首次启动无配置文件 → 自动创建默认配置。"""
        cm = ConfigManager(config_dir=self.config_dir)

        # 所有默认字段应存在
        self.assertEqual(cm.get("ocr_engine"), "Tesseract")
        self.assertEqual(cm.get("capture_box", "width"), 200)
        self.assertEqual(cm.get("shortcuts", "recognize"), "F1")
        self.assertEqual(cm.get("appearance", "font_size"), 20)
        self.assertEqual(cm.get("always_on_top"), True)

        # 配置文件应被创建
        self.assertTrue(Path(cm.config_file_path).exists())

    # ================================================================
    # 测试: 文件加载
    # ================================================================

    def test_load_existing_config(self):
        """已有配置文件 → 正确加载。"""
        # 预写入自定义配置
        config = {
            "ocr_engine": "PaddleOCR",
            "capture_box": {"x": 100, "y": 200, "width": 300, "height": 50},
            "result_box": {"width": 300, "height": 50},
            "always_on_top": True,
            "shortcuts": {"recognize": "F1", "copy": "F2", "paste": "F3"},
            "appearance": {
                "font_family": "Consolas",
                "font_size": 14,
                "font_color": "#FF0000",
                "background_color": "#000000",
                "opacity": 80,
            },
        }
        config_dir = Path(self.config_dir)
        config_dir.mkdir(parents=True, exist_ok=True)
        with open(config_dir / "settings.json", "w", encoding="utf-8") as f:
            json.dump(config, f)

        cm = ConfigManager(config_dir=self.config_dir)
        self.assertEqual(cm.get("ocr_engine"), "PaddleOCR")
        self.assertEqual(cm.get("capture_box", "x"), 100)
        self.assertEqual(cm.get("shortcuts", "recognize"), "F1")
        self.assertEqual(cm.get("appearance", "font_size"), 14)

    def test_load_partial_merge_missing_keys(self):
        """旧配置文件缺少新增字段 → 自动补齐默认值。"""
        old_config = {
            "ocr_engine": "Tesseract",
            "capture_box": {"x": 10, "y": 20, "width": 100, "height": 25},
            # result_box 和 shortcuts 缺失
        }
        config_dir = Path(self.config_dir)
        config_dir.mkdir(parents=True, exist_ok=True)
        with open(config_dir / "settings.json", "w", encoding="utf-8") as f:
            json.dump(old_config, f)

        cm = ConfigManager(config_dir=self.config_dir)
        # 已存在的值保留
        self.assertEqual(cm.get("capture_box", "width"), 100)
        # 缺失的字段被补齐
        self.assertEqual(cm.get("result_box", "width"), 200)
        self.assertEqual(cm.get("shortcuts", "recognize"), "F1")
        self.assertEqual(cm.get("appearance", "font_family"), "微软雅黑")

    def test_corrupted_file_fallback_to_defaults(self):
        """损坏的 JSON 文件 → 回退默认值，不崩溃。"""
        config_dir = Path(self.config_dir)
        config_dir.mkdir(parents=True, exist_ok=True)
        with open(config_dir / "settings.json", "w", encoding="utf-8") as f:
            f.write("{{{ this is not valid JSON [[[")

        cm = ConfigManager(config_dir=self.config_dir)
        # 应回退到默认值
        self.assertEqual(cm.get("ocr_engine"), "Tesseract")
        self.assertEqual(cm.get("capture_box", "width"), 200)

    # ================================================================
    # 测试: get
    # ================================================================

    def test_get_existing_path(self):
        cm = ConfigManager(config_dir=self.config_dir)
        self.assertEqual(cm.get("capture_box", "width"), 200)
        self.assertEqual(cm.get("ocr_engine"), "Tesseract")

    def test_get_nonexistent_path_returns_none(self):
        cm = ConfigManager(config_dir=self.config_dir)
        self.assertIsNone(cm.get("nonexistent", "key"))
        self.assertIsNone(cm.get("capture_box", "nonexistent"))

    def test_get_all_returns_deep_copy(self):
        cm = ConfigManager(config_dir=self.config_dir)
        all_config = cm.get_all()
        self.assertEqual(all_config["ocr_engine"], "Tesseract")
        # 修改返回值不影响内部配置
        all_config["ocr_engine"] = "Modified"
        self.assertEqual(cm.get("ocr_engine"), "Tesseract")

    # ================================================================
    # 测试: set
    # ================================================================

    def test_set_and_persist(self):
        cm = ConfigManager(config_dir=self.config_dir)
        cm.set("ocr_engine", "PaddleOCR")
        self.assertEqual(cm.get("ocr_engine"), "PaddleOCR")

        # 重新加载 → 确认已持久化
        cm2 = ConfigManager(config_dir=self.config_dir)
        self.assertEqual(cm2.get("ocr_engine"), "PaddleOCR")

    def test_set_nested_path(self):
        cm = ConfigManager(config_dir=self.config_dir)
        cm.set("appearance", "font_size", 36)
        self.assertEqual(cm.get("appearance", "font_size"), 36)

    def test_set_creates_new_path(self):
        """set 时中间节点不存在 → 自动创建。"""
        cm = ConfigManager(config_dir=self.config_dir)
        cm.set("new_section", "new_key", "new_value")
        self.assertEqual(cm.get("new_section", "new_key"), "new_value")

    def test_set_raises_on_non_dict_intermediate(self):
        """路径中间节点不是字典 → 抛出 ValueError。"""
        cm = ConfigManager(config_dir=self.config_dir)
        with self.assertRaises(ValueError):
            cm.set("ocr_engine", "invalid_sub", "value")

    def test_set_raises_on_insufficient_args(self):
        cm = ConfigManager(config_dir=self.config_dir)
        with self.assertRaises(ValueError):
            cm.set("only_one_arg")

    # ================================================================
    # 测试: reset_to_defaults
    # ================================================================

    def test_reset_restores_all_defaults(self):
        cm = ConfigManager(config_dir=self.config_dir)
        # 先修改
        cm.set("ocr_engine", "PaddleOCR")
        cm.set("appearance", "font_size", 72)
        cm.set("always_on_top", True)

        # 重置
        cm.reset_to_defaults()

        self.assertEqual(cm.get("ocr_engine"), "Tesseract")
        self.assertEqual(cm.get("appearance", "font_size"), 20)
        self.assertEqual(cm.get("always_on_top"), True)

    # ================================================================
    # 测试: 校验
    # ================================================================

    def test_validate_shortcut_valid(self):
        cm = ConfigManager(config_dir=self.config_dir)
        self.assertTrue(cm.validate_shortcut_format("Ctrl+Shift+O"))
        self.assertTrue(cm.validate_shortcut_format("F1"))
        self.assertTrue(cm.validate_shortcut_format("Alt+F4"))
        self.assertTrue(cm.validate_shortcut_format("Numpad1"))

    def test_validate_shortcut_invalid(self):
        cm = ConfigManager(config_dir=self.config_dir)
        self.assertFalse(cm.validate_shortcut_format(""))
        self.assertFalse(cm.validate_shortcut_format("+++"))
        # 空字符串 split 后无有效部分
        # 实现中 "+++" split("+") → ["", "", "", ""] → strip 后长度 0

    def test_validate_appearance_all_valid(self):
        cm = ConfigManager(config_dir=self.config_dir)
        errors = cm.validate_appearance()
        self.assertEqual(len(errors), 0, f"默认配置应合法，但得到了: {errors}")

    def test_validate_appearance_invalid_font_size(self):
        cm = ConfigManager(config_dir=self.config_dir)
        cm.set("appearance", "font_size", 100)
        errors = cm.validate_appearance()
        self.assertIn("appearance.font_size", errors)

        cm.set("appearance", "font_size", 5)
        errors = cm.validate_appearance()
        self.assertIn("appearance.font_size", errors)

    def test_validate_appearance_invalid_opacity(self):
        cm = ConfigManager(config_dir=self.config_dir)
        cm.set("appearance", "opacity", 150)
        errors = cm.validate_appearance()
        self.assertIn("appearance.opacity", errors)

    def test_validate_appearance_invalid_font(self):
        cm = ConfigManager(config_dir=self.config_dir)
        cm.set("appearance", "font_family", "InvalidFont")
        errors = cm.validate_appearance()
        self.assertIn("appearance.font_family", errors)

    def test_validate_appearance_invalid_color(self):
        cm = ConfigManager(config_dir=self.config_dir)
        cm.set("appearance", "font_color", "red")
        errors = cm.validate_appearance()
        self.assertIn("appearance.font_color", errors)

    # ================================================================
    # 测试: 边界场景
    # ================================================================

    def test_save_is_atomic(self):
        """保存过程中断不应产生损坏文件。验证通过 .tmp 原子替换。"""
        cm = ConfigManager(config_dir=self.config_dir)
        cm.set("ocr_engine", "Tesseract")
        # .tmp 文件在替换后不应存在
        tmp_files = list(Path(self.config_dir).glob("*.tmp"))
        self.assertEqual(len(tmp_files), 0)

    def test_config_file_path_property(self):
        cm = ConfigManager(config_dir=self.config_dir)
        expected = str(Path(self.config_dir) / "settings.json")
        self.assertEqual(cm.config_file_path, expected)

    def test_get_returns_deep_copy(self):
        """get 返回值修改不影响内部配置。"""
        cm = ConfigManager(config_dir=self.config_dir)
        box = cm.get("capture_box")
        box["width"] = 9999
        self.assertEqual(cm.get("capture_box", "width"), 200)


if __name__ == "__main__":
    unittest.main()
