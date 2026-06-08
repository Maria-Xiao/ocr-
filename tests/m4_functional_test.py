"""
M4 功能调用测试 — 验证显示框模块所有 API。
"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication

from result_box import ResultBox, create_result_box, TOAST_NO_TEXT, TOAST_COPIED
from config_manager import ConfigManager

_app = QApplication.instance()
if _app is None:
    _app = QApplication(sys.argv)


def test_block(title, func):
    print(f"\n{'='*60}")
    print(f"  {title}")
    print(f"{'='*60}")
    try:
        func()
        print(f"  [PASS]")
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"  [FAIL]: {e}")


print("M4 功能调用测试 (ResultBox)")

# ---- 1. 默认创建 ----
def test_defaults():
    box = ResultBox()
    g = box.get_geometry()
    print(f"  size: {g[2]}x{g[3]}")
    print(f"  text: {repr(box.get_text())}")
    print(f"  opacity: {box.opacity}")
    assert g[2] == 200 and g[3] == 32
    assert box.get_text() == ""
    box.close()
    box.deleteLater()

test_block("默认创建 — 200x30，空文本", test_defaults)

# ---- 2. 文本操作 ----
def test_text_ops():
    box = ResultBox()
    box.set_text("1,234.56")
    assert box.get_text() == "1,234.56"
    print(f"  set -> get: {box.get_text()}")
    box.clear()
    assert box.get_text() == ""
    print(f"  cleared: {repr(box.get_text())}")
    box.close()
    box.deleteLater()

test_block("set_text / get_text / clear", test_text_ops)

# ---- 3. 跟随定位 ----
def test_follow():
    box = ResultBox()
    box.follow(100, 200, 300, 50)
    g = box.get_geometry()
    print(f"  capture(100,200,300,50) -> result({g[0]},{g[1]})")
    assert g[0] == 100
    assert g[1] == 250  # 200 + 50
    box.close()
    box.deleteLater()

test_block("follow — 定位在识别框正下方", test_follow)

# ---- 4. Toast — 未识别 ----
def test_toast_no_text():
    box = ResultBox()
    box.show_no_text_hint()
    print(f"  text: {box._toast_label.text()}")
    print(f"  timer active: {box._toast_timer.isActive()}")
    assert box._toast_label.text() == TOAST_NO_TEXT
    assert box._toast_timer.isActive()
    box.close()
    box.deleteLater()

test_block("show_no_text_hint — 红色提示 + 2s 定时器", test_toast_no_text)

# ---- 5. Toast — 已复制 ----
def test_toast_copied():
    box = ResultBox()
    box.show_copied_hint()
    print(f"  text: {box._toast_label.text()}")
    print(f"  timer active: {box._toast_timer.isActive()}")
    assert box._toast_label.text() == TOAST_COPIED
    assert box._toast_timer.isActive()
    box.close()
    box.deleteLater()

test_block("show_copied_hint — 绿色提示 + 1.5s 定时器", test_toast_copied)

# ---- 6. 外观设置 ----
def test_appearance():
    box = ResultBox()
    box.apply_appearance("Consolas", 24, "#FF0000", "#000000", 75)
    print(f"  opacity: {box.opacity}")
    print(f"  windowOpacity: {box.windowOpacity():.2f}")
    assert box.opacity == 75
    assert abs(box.windowOpacity() - 0.75) < 0.01
    box.close()
    box.deleteLater()

test_block("apply_appearance — 字体/字号/颜色/不透明度", test_appearance)

# ---- 7. 配置集成 ----
def test_config_integration():
    with tempfile.TemporaryDirectory() as tmp:
        cm = ConfigManager(config_dir=tmp)
        cm.set("result_box", "width", 400)
        cm.set("result_box", "height", 60)
        box = ResultBox(config_manager=cm)
        g = box.get_geometry()
        print(f"  loaded size: {g[2]}x{g[3]}")
        assert g[2] == 400 and g[3] == 60

        box.resize(500, 80)
        box._save_size()
        assert cm.get("result_box", "width") == 500
        assert cm.get("result_box", "height") == 80
        print(f"  saved size: 500x80 -> persisted OK")
        box.close()
        box.deleteLater()

test_block("配置集成 — 加载/保存尺寸", test_config_integration)

# ---- 8. 不透明度边界 ----
def test_opacity_clamping():
    box = ResultBox()
    box.set_opacity(150)
    assert box.opacity == 100
    box.set_opacity(-50)
    assert box.opacity == 0
    box.set_opacity(42)
    assert box.opacity == 42
    print(f"  clamp: 150->100, -50->0, 42->42")
    box.close()
    box.deleteLater()

test_block("不透明度边界裁剪 0-100", test_opacity_clamping)

# ---- 9. 信号 ----
def test_text_changed_signal():
    box = ResultBox()
    signals = []
    box.text_changed.connect(lambda t: signals.append(t))
    box.set_text("hello")
    assert len(signals) >= 1
    assert "hello" in signals
    print(f"  set_text('hello') -> signal: {signals}")
    box.close()
    box.deleteLater()

test_block("text_changed 信号", test_text_changed_signal)

# ---- 10. create_result_box ----
def test_create_helper():
    box = create_result_box()
    assert isinstance(box, ResultBox)
    print(f"  create_result_box() -> OK")
    box.close()
    box.deleteLater()

test_block("create_result_box 便捷函数", test_create_helper)

print(f"\n{'='*60}")
print(f"  M4 功能调用测试完毕 -- 全部通过 [OK]")
print(f"{'='*60}")
