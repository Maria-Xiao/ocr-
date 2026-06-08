"""
M8: 主程序模块（Main Application Entry）v2.0

财务数字离线 OCR 工具 — 主入口。
组装所有模块并启动应用。

v2.0 变更:
  - 识别框关闭按钮 → 退出应用
  - 置顶同步：识别框置顶时显示框同步置顶
  - 宽度同步：识别框左右宽度调整时显示框同步
  - OCR 截图：排除标题栏，仅截取捕捉区域

用法:
    python main.py
"""

import sys
import os
import logging
from pathlib import Path

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication

from config_manager import ConfigManager
from ocr_engine import OCREngine
from capture_box import CaptureBox, TITLE_BAR_HEIGHT
from result_box import ResultBox
from hotkey_manager import HotkeyManager
from settings_menu import SettingsDialog
from clipboard_manager import ClipboardManager


# ============================================================
# 日志配置
# ============================================================
def setup_logging():
    """配置日志输出到文件。"""
    log_dir = Path(os.environ.get("APPDATA", "")) / "FinancialOCR"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "app.log"

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(str(log_file), encoding="utf-8"),
        ],
    )
    logging.getLogger().info("=" * 50)
    logging.getLogger().info("Financial OCR Tool v2.0 starting...")


# ============================================================
# 主控制器
# ============================================================

class AppController:
    """应用主控制器，组装并连接所有模块。"""

    def __init__(self):
        self._config = ConfigManager()
        self._ocr_engine = OCREngine(config_manager=self._config)
        self._hotkey_manager = HotkeyManager(config_manager=self._config)
        self._capture_box = CaptureBox(config_manager=self._config)
        self._capture_box._hotkey_manager = self._hotkey_manager  # 构造函数传参会崩溃
        self._result_box = ResultBox(config_manager=self._config)
        self._clipboard_manager = ClipboardManager(self._result_box)
        self._settings_dialog: SettingsDialog = None  # lazy init

        self._connect_signals()
        self._show_windows()

        # 安装热键
        self._hotkey_manager.register_all()

    # ================================================================
    # 信号连接
    # ================================================================

    def _connect_signals(self) -> None:
        """连接所有模块之间的信号。"""
        # 显示框跟随识别框移动 + 宽度同步
        self._capture_box.geometry_changed.connect(self._on_capture_box_moved)

        # 置顶同步
        self._capture_box.always_on_top_changed.connect(
            self._result_box.set_always_on_top
        )

        # 关闭按钮 → 退出应用
        self._capture_box.close_requested.connect(QApplication.instance().quit)

        # 设置菜单
        self._capture_box.settings_requested.connect(self._show_settings)

        # 用户手动编辑 → 清空剪贴板
        self._result_box.text_changed.connect(self._on_user_edit)

        # 热键
        self._hotkey_manager.hotkey_pressed.connect(self._on_hotkey)

    # ================================================================
    # 窗口显示
    # ================================================================

    def _show_windows(self) -> None:
        """显示所有窗口并建立初始位置关系。"""
        cx, cy, cw, ch = self._capture_box.get_geometry()
        self._result_box.follow(cx, cy, cw, ch)
        self._capture_box.show()
        self._result_box.set_always_on_top(True)
        self._result_box.show()
        # 窗口显示后再设置热键句柄（确保 HWND 稳定）
        self._hotkey_manager.set_window_handle(int(self._capture_box.winId()))

    # ================================================================
    # 槽: 识别框移动 → 显示框跟随 + 宽度同步
    # ================================================================

    def _on_user_edit(self, text: str) -> None:
        """用户手动编辑显示框 → 清空剪贴板。"""
        # 只在识别完成后（非 OCR 设置文本时）清空
        if getattr(self, '_ocr_setting_text', False):
            return
        self._clipboard_manager._clear_clipboard()

    def _on_capture_box_moved(self, x: int, y: int, w: int, h: int) -> None:
        """识别框位置变化 → 显示框仅跟随位置，宽高独立。"""
        self._result_box.follow(x, y, w, h)

    # ================================================================
    # 槽: 设置
    # ================================================================

    def _show_settings(self) -> None:
        """显示设置对话框。"""
        if self._settings_dialog is None:
            self._settings_dialog = SettingsDialog(self._config)
            self._settings_dialog.settings_changed.connect(self._on_settings_changed)
        self._settings_dialog.show()
        self._settings_dialog.raise_()
        self._settings_dialog.activateWindow()

    def _on_settings_changed(self) -> None:
        """设置变更 → 应用外观 + 重新注册热键。"""
        # 更新显示框外观
        appearance = self._config.get("appearance") or {}
        self._result_box.apply_appearance(
            family=appearance.get("font_family", "微软雅黑"),
            size=appearance.get("font_size", 20),
            fg_color=appearance.get("font_color", "#000000"),
            bg_color=appearance.get("background_color", "#FFFFFF"),
            opacity=appearance.get("opacity", 100),
        )
        self._result_box.set_fit_to_box(
            appearance.get("fit_to_box", False)
        )
        # 重新注册热键
        self._hotkey_manager.unregister_all()
        self._hotkey_manager.register_all()

    # ================================================================
    # 槽: 热键
    # ================================================================

    def _on_hotkey(self, action: str) -> None:
        """热键触发。"""
        logging.getLogger().info("Hotkey pressed: %s", action)

        if action == "recognize":
            self._do_recognize()
        elif action == "copy":
            self._do_copy()
        elif action == "paste":
            self._do_paste()
        elif action == "move_to_cursor":
            self._do_move_to_cursor()

    # ================================================================
    # 操作: 识别
    # ================================================================

    def _do_recognize(self) -> None:
        """截取识别框捕捉区域并 OCR 识别，自动复制结果到剪贴板。
        识别前后锁定识别框几何，防止过程中窗口尺寸意外变动。"""
        # 保存识别框几何，防止识别过程中窗口尺寸变动
        cap_geo = self._capture_box.geometry()

        x, y, w, h = self._capture_box.get_capture_rect()
        result = self._ocr_engine.capture_and_recognize(x, y, w, h)

        if result.has_text:
            self._ocr_setting_text = True
            self._result_box.set_text(result.text)
            self._ocr_setting_text = False
            # 识别成功后自动复制到剪贴板
            self._clipboard_manager.copy_text()
            logging.getLogger().info("OCR result: %r (confidence: %.0f%%)",
                                     result.text, result.confidence * 100)
        else:
            self._result_box.clear()
            self._result_box.show_no_text_hint()
            logging.getLogger().info("OCR: no text found.")

        # 恢复识别框几何，防止识别过程中窗口尺寸变动
        current_geo = self._capture_box.geometry()
        if current_geo != cap_geo:
            logging.getLogger().info(
                "Capture box geometry changed during OCR, restoring: "
                "%s -> %s", current_geo, cap_geo
            )
            self._capture_box.setGeometry(cap_geo)

    # ================================================================
    # 操作: 复制
    # ================================================================

    def _do_copy(self) -> None:
        """将显示框文本复制到剪贴板。"""
        self._clipboard_manager.copy_text()

    # ================================================================
    # 操作: 粘贴
    # ================================================================

    def _do_paste(self) -> None:
        """模拟 Ctrl+V 粘贴到焦点窗口。"""
        self._clipboard_manager.paste()

    def _do_move_to_cursor(self) -> None:
        """移动识别框，使捕捉区域中心位于鼠标下方。"""
        import ctypes
        from ctypes import wintypes

        pt = wintypes.POINT()
        ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))

        w = self._capture_box.width()
        h = self._capture_box.height()
        new_x = pt.x - w // 2
        # 让捕捉区域（标题栏以下）的中心对齐鼠标
        new_y = pt.y - TITLE_BAR_HEIGHT - (h - TITLE_BAR_HEIGHT) // 2

        self._capture_box.move(new_x, new_y)
        logging.getLogger().info("Moved capture box to cursor: (%d, %d)", pt.x, pt.y)

    # ================================================================
    # 关闭
    # ================================================================

    def shutdown(self) -> None:
        """保存状态并关闭。"""
        self._capture_box.save_geometry()
        self._hotkey_manager.unregister_all()
        logging.getLogger().info("Financial OCR Tool shutting down.")


# ============================================================
# 入口
# ============================================================

def main():
    """应用入口。"""
    setup_logging()

    app = QApplication(sys.argv)
    app.setApplicationName("FinancialOCR")
    # v2.0: 关闭窗口时退出应用
    app.setQuitOnLastWindowClosed(True)

    controller = AppController()
    app.aboutToQuit.connect(controller.shutdown)

    logging.getLogger().info("App v2.0 started. OCR available: %s",
                             controller._ocr_engine.is_available)

    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
