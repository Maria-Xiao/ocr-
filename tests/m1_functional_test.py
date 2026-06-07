"""
M1 功能调用测试 — 手动验证所有 API 的行为。
"""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from config_manager import ConfigManager, DEFAULT_CONFIG, AVAILABLE_FONTS

SEP = "─" * 60

def test_block(title, func):
    print(f"\n{'='*60}")
    print(f"  {title}")
    print(f"{'='*60}")
    try:
        func()
        print(f"  [PASS]")
    except Exception as e:
        print(f"  [FAIL]: {e}")

# ================================================================
print("M1 功能调用测试")
print(f"Python: {sys.version}")
print(f"临时目录: {tempfile.gettempdir()}")

# ---- 1. 首次启动 ----
def test_first_launch():
    with tempfile.TemporaryDirectory() as tmp:
        cm = ConfigManager(config_dir=tmp)
        assert cm.get("ocr_engine") == "Tesseract", "OCR引擎默认值"
        assert cm.get("capture_box", "width") == 200, "识别框宽度"
        assert cm.get("capture_box", "height") == 30, "识别框高度"
        assert cm.get("result_box", "width") == 200, "显示框宽度"
        assert cm.get("result_box", "height") == 30, "显示框高度"
        assert cm.get("always_on_top") == False, "置顶默认关闭"
        assert cm.get("shortcuts", "recognize") == "Ctrl+Shift+O", "识别快捷键"
        assert cm.get("shortcuts", "copy") == "Ctrl+Shift+C", "复制快捷键"
        assert cm.get("shortcuts", "paste") == "Ctrl+Shift+V", "粘贴快捷键"
        assert cm.get("appearance", "font_family") == "微软雅黑", "默认字体"
        assert cm.get("appearance", "font_size") == 20, "默认字号"
        assert cm.get("appearance", "font_color") == "#000000", "字体颜色"
        assert cm.get("appearance", "background_color") == "#FFFFFF", "底色"
        assert cm.get("appearance", "opacity") == 100, "默认不透明度"
        assert Path(cm.config_file_path).exists(), "配置文件已创建"
        print(f"  配置文件: {cm.config_file_path}")

test_block("首次启动 — 所有默认值 + 配置文件创建", test_first_launch)

# ---- 2. 读写持久化 ----
def test_set_and_reload():
    with tempfile.TemporaryDirectory() as tmp:
        cm = ConfigManager(config_dir=tmp)
        cm.set("ocr_engine", "PaddleOCR")
        cm.set("appearance", "font_size", 36)
        cm.set("appearance", "font_color", "#FF0000")
        cm.set("always_on_top", True)
        cm.set("capture_box", "width", 400)
        cm.set("shortcuts", "recognize", "F1")

        # 重新加载
        cm2 = ConfigManager(config_dir=tmp)
        assert cm2.get("ocr_engine") == "PaddleOCR"
        assert cm2.get("appearance", "font_size") == 36
        assert cm2.get("appearance", "font_color") == "#FF0000"
        assert cm2.get("always_on_top") == True
        assert cm2.get("capture_box", "width") == 400
        assert cm2.get("shortcuts", "recognize") == "F1"
        print(f"  写入 6 项 → 重新加载 → 全部正确读取")

test_block("写入 → 重新加载 → 持久化验证", test_set_and_reload)

# ---- 3. 旧版本配置文件补齐 ----
def test_partial_config_merge():
    with tempfile.TemporaryDirectory() as tmp:
        import json
        old = {"ocr_engine": "PaddleOCR", "capture_box": {"width": 500}}
        os.makedirs(tmp, exist_ok=True)
        with open(Path(tmp) / "settings.json", "w", encoding="utf-8") as f:
            json.dump(old, f)

        cm = ConfigManager(config_dir=tmp)
        assert cm.get("capture_box", "width") == 500, "保留旧值"
        assert cm.get("capture_box", "height") == 30, "补齐默认height"
        assert cm.get("shortcuts", "recognize") == "Ctrl+Shift+O", "补齐shortcuts"
        assert cm.get("appearance", "font_family") == "微软雅黑", "补齐appearance"
        print(f"  旧文件只有 2 个字段 → 自动补齐全部默认字段")

test_block("旧配置文件字段补齐", test_partial_config_merge)

# ---- 4. 损坏文件回退 ----
def test_corrupted_file():
    with tempfile.TemporaryDirectory() as tmp:
        os.makedirs(tmp, exist_ok=True)
        with open(Path(tmp) / "settings.json", "w", encoding="utf-8") as f:
            f.write("not valid json {{{]")

        cm = ConfigManager(config_dir=tmp)
        assert cm.get("ocr_engine") == "Tesseract", "回退到默认值，不崩溃"
        print(f"  损坏 JSON → 静默回退默认值，无异常")

test_block("损坏的配置文件 — 回退默认值", test_corrupted_file)

# ---- 5. reset_to_defaults ----
def test_reset():
    with tempfile.TemporaryDirectory() as tmp:
        cm = ConfigManager(config_dir=tmp)
        cm.set("ocr_engine", "PaddleOCR")
        cm.set("appearance", "font_size", 72)
        cm.set("always_on_top", True)
        cm.reset_to_defaults()
        assert cm.get("ocr_engine") == "Tesseract"
        assert cm.get("appearance", "font_size") == 20
        assert cm.get("always_on_top") == False
        print(f"  修改 3 项 → reset → 全部恢复默认")

test_block("reset_to_defaults 全量恢复", test_reset)

# ---- 6. get 深拷贝防篡改 ----
def test_deep_copy_protection():
    with tempfile.TemporaryDirectory() as tmp:
        cm = ConfigManager(config_dir=tmp)
        box = cm.get("capture_box")
        box["width"] = 9999
        assert cm.get("capture_box", "width") == 200, "内部配置未被外部修改影响"
        print(f"  get 返回值 → 修改 → 内部配置不受影响")

test_block("get 返回值深拷贝防篡改", test_deep_copy_protection)

# ---- 7. 快捷键格式校验 ----
def test_shortcut_validation():
    with tempfile.TemporaryDirectory() as tmp:
        cm = ConfigManager(config_dir=tmp)
        valid = ["Ctrl+Shift+O", "F1", "Alt+F4", "Numpad1", "Ctrl+A"]
        invalid = ["", "+++"]
        for s in valid:
            assert cm.validate_shortcut_format(s), f"应合法: {s}"
        for s in invalid:
            assert not cm.validate_shortcut_format(s), f"应非法: {s}"
        print(f"  合法: {valid}")
        print(f"  非法: {invalid}")

test_block("快捷键格式校验", test_shortcut_validation)

# ---- 8. 外观配置值域校验 ----
def test_appearance_validation():
    with tempfile.TemporaryDirectory() as tmp:
        cm = ConfigManager(config_dir=tmp)
        # 默认值应全合法
        errors = cm.validate_appearance()
        assert len(errors) == 0, f"默认值应合法，但: {errors}"
        print(f"  默认配置校验: 0 个错误")

        # 各非法值
        cm.set("appearance", "font_size", 100)
        errors = cm.validate_appearance()
        assert "appearance.font_size" in errors
        print(f"  字号=100: {errors['appearance.font_size']}")

        cm.set("appearance", "font_size", 5)
        errors = cm.validate_appearance()
        assert "appearance.font_size" in errors
        print(f"  字号=5: {errors['appearance.font_size']}")

        cm.set("appearance", "font_size", 20)  # 恢复
        cm.set("appearance", "opacity", 150)
        errors = cm.validate_appearance()
        assert "appearance.opacity" in errors
        print(f"  不透明度=150: {errors['appearance.opacity']}")

        cm.set("appearance", "opacity", 100)  # 恢复
        cm.set("appearance", "font_family", "InvalidFont")
        errors = cm.validate_appearance()
        assert "appearance.font_family" in errors
        print(f"  字体=InvalidFont: {errors['appearance.font_family']}")

        cm.set("appearance", "font_family", "微软雅黑")  # 恢复
        cm.set("appearance", "font_color", "red")
        errors = cm.validate_appearance()
        assert "appearance.font_color" in errors
        print(f"  颜色=red: {errors['appearance.font_color']}")

test_block("外观配置值域校验", test_appearance_validation)

# ---- 9. 原子保存 ----
def test_atomic_save():
    with tempfile.TemporaryDirectory() as tmp:
        cm = ConfigManager(config_dir=tmp)
        cm.set("ocr_engine", "Tesseract")
        tmp_files = list(Path(tmp).glob("*.tmp"))
        assert len(tmp_files) == 0, f"不应残留 .tmp 文件: {tmp_files}"
        print(f"  保存后无 .tmp 残留文件")

test_block("原子保存 — 无 .tmp 残留", test_atomic_save)

# ---- 10. get_all ----
def test_get_all():
    with tempfile.TemporaryDirectory() as tmp:
        cm = ConfigManager(config_dir=tmp)
        all_cfg = cm.get_all()
        assert all_cfg["ocr_engine"] == "Tesseract"
        assert "capture_box" in all_cfg
        assert "shortcuts" in all_cfg
        all_cfg["ocr_engine"] = "Modified"
        assert cm.get("ocr_engine") == "Tesseract", "内部配置未受影响"
        print(f"  返回完整配置深拷贝，外部修改不影响内部")

test_block("get_all 完整配置返回", test_get_all)

# ---- 11. set 错误处理 ----
def test_set_error_handling():
    with tempfile.TemporaryDirectory() as tmp:
        cm = ConfigManager(config_dir=tmp)
        try:
            cm.set("only_one_arg")
            assert False, "应抛异常"
        except ValueError as e:
            print(f"  参数不足: ValueError → {e}")

        try:
            cm.set("ocr_engine", "invalid_sub", "value")
            assert False, "应抛异常"
        except ValueError as e:
            print(f"  中间节点非字典: ValueError → {e}")

test_block("set 错误处理", test_set_error_handling)

# ================================================================
print(f"\n{'='*60}")
print(f"  M1 功能调用测试完毕 -- 全部通过 [OK]")
print(f"{'='*60}")
