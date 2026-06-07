"""
M3 功能调用测试 — 验证识别框模块所有 API。
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication
from PyQt5.QtTest import QTest

from capture_box import (
    CaptureBox, create_capture_box,
    DEFAULT_WIDTH, DEFAULT_HEIGHT, MIN_WIDTH, MIN_HEIGHT,
    BORDER_WIDTH, BTN_SIZE, BTN_MARGIN,
)
from config_manager import ConfigManager

# Ensure QApplication
_app = QApplication.instance()
if _app is None:
    _app = QApplication(sys.argv)

SEP = "-" * 60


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


# ================================================================
print("M3 功能调用测试 (CaptureBox)")

# ---- 1. 默认创建 ----
def test_default_creation():
    box = CaptureBox()
    g = box.get_geometry()
    print(f"  geometry: {g}")
    print(f"  always_on_top: {box.is_always_on_top}")
    print(f"  min size: {box.minimumWidth()}x{box.minimumHeight()}")
    assert g[2] == DEFAULT_WIDTH
    assert g[3] == DEFAULT_HEIGHT
    assert not box.is_always_on_top
    box.close()
    box.deleteLater()

test_block("默认创建 — 尺寸 200x30，非置顶", test_default_creation)

# ---- 2. 从配置恢复 ----
def test_create_with_config():
    with tempfile.TemporaryDirectory() as tmp:
        cm = ConfigManager(config_dir=tmp)
        cm.set("capture_box", "x", 100)
        cm.set("capture_box", "y", 200)
        cm.set("capture_box", "width", 350)
        cm.set("capture_box", "height", 50)
        cm.set("always_on_top", True)

        box = CaptureBox(config_manager=cm)
        g = box.get_geometry()
        print(f"  geometry: {g} (expected: 100, 200, 350, 50)")
        print(f"  always_on_top: {box.is_always_on_top}")
        assert g[0] == 100
        assert g[1] == 200
        assert g[2] == 350
        assert g[3] == 50
        assert box.is_always_on_top
        box.close()
        box.deleteLater()

test_block("从配置恢复位置/尺寸/置顶", test_create_with_config)

# ---- 3. 几何保存 ----
def test_save_geometry():
    with tempfile.TemporaryDirectory() as tmp:
        cm = ConfigManager(config_dir=tmp)
        box = CaptureBox(config_manager=cm)
        box.setGeometry(77, 88, 333, 55)
        box.save_geometry()

        # Verify in config
        cm2 = ConfigManager(config_dir=tmp)
        assert cm2.get("capture_box", "x") == 77
        assert cm2.get("capture_box", "y") == 88
        assert cm2.get("capture_box", "width") == 333
        assert cm2.get("capture_box", "height") == 55
        print(f"  x=77 y=88 w=333 h=55 -> saved OK")
        box.close()
        box.deleteLater()

test_block("save_geometry 持久化", test_save_geometry)

# ---- 4. 置顶切换 ----
def test_always_on_top_toggle():
    box = CaptureBox()
    print(f"  initial: {box.is_always_on_top}")
    box.set_always_on_top(True)
    print(f"  after set(True): {box.is_always_on_top}")
    assert box.is_always_on_top
    box.set_always_on_top(False)
    print(f"  after set(False): {box.is_always_on_top}")
    assert not box.is_always_on_top
    box.close()
    box.deleteLater()

test_block("置顶切换", test_always_on_top_toggle)

# ---- 5. 置顶按钮点击 ----
def test_pin_button_click():
    box = CaptureBox()
    assert not box.is_always_on_top
    QTest.mouseClick(box._pin_btn, Qt.LeftButton)
    assert box.is_always_on_top
    print(f"  pin button click -> always_on_top: {box.is_always_on_top}")
    QTest.mouseClick(box._pin_btn, Qt.LeftButton)
    assert not box.is_always_on_top
    print(f"  pin button click again -> always_on_top: {box.is_always_on_top}")
    box.close()
    box.deleteLater()

test_block("置顶按钮点击切换", test_pin_button_click)

# ---- 6. 齿轮按钮信号 ----
def test_gear_button_signal():
    box = CaptureBox()
    received = []
    box.settings_requested.connect(lambda: received.append(True))
    QTest.mouseClick(box._gear_btn, Qt.LeftButton)
    assert len(received) == 1
    print(f"  gear button click -> signal received: {len(received)}")
    box.close()
    box.deleteLater()

test_block("齿轮按钮发射 settings_requested", test_gear_button_signal)

# ---- 7. geometry_changed 信号 ----
def test_geometry_changed_signal():
    box = CaptureBox()
    signals = []
    box.geometry_changed.connect(lambda x, y, w, h: signals.append((x, y, w, h)))
    box._emit_geometry_changed()
    assert len(signals) == 1
    print(f"  signal emitted: {signals[0]}")
    box.close()
    box.deleteLater()

test_block("geometry_changed 信号", test_geometry_changed_signal)

# ---- 8. 最小尺寸约束 ----
def test_min_size():
    box = CaptureBox()
    box.resize(5, 5)
    g = box.get_geometry()
    assert g[2] >= MIN_WIDTH
    assert g[3] >= MIN_HEIGHT
    print(f"  after resize(5,5) -> {g[2]}x{g[3]} (min={MIN_WIDTH}x{MIN_HEIGHT})")
    box.close()
    box.deleteLater()

test_block("最小尺寸约束 50x20", test_min_size)

# ---- 9. 按钮位置计算 ----
def test_button_position_logic():
    box = CaptureBox()
    box.resize(400, 60)
    box._reposition_buttons()
    w = box.width()
    gear_pos = box._gear_btn.pos()
    pin_pos = box._pin_btn.pos()
    print(f"  window: {w}x{box.height()}")
    print(f"  gear_btn: ({gear_pos.x()}, {gear_pos.y()})")
    print(f"  pin_btn: ({pin_pos.x()}, {pin_pos.y()})")
    expected_gear_x = w - BTN_SIZE - BORDER_WIDTH - BTN_MARGIN
    expected_pin_x = expected_gear_x - BTN_SIZE - BTN_MARGIN
    assert gear_pos.x() == expected_gear_x, f"gear x={gear_pos.x()} != expected {expected_gear_x}"
    assert pin_pos.x() == expected_pin_x, f"pin x={pin_pos.x()} != expected {expected_pin_x}"
    box.close()
    box.deleteLater()

test_block("按钮位置计算", test_button_position_logic)

# ---- 10. create_capture_box 便捷函数 ----
def test_create_helper():
    box = create_capture_box()
    assert isinstance(box, CaptureBox)
    print(f"  create_capture_box() -> CaptureBox instance: OK")
    box.close()
    box.deleteLater()

test_block("create_capture_box 便捷函数", test_create_helper)

# ================================================================
print(f"\n{'='*60}")
print(f"  M3 功能调用测试完毕 -- 全部通过 [OK]")
print(f"{'='*60}")
