"""
M7: 剪贴板与模拟粘贴模块（Clipboard Manager）

功能:
  - 将文本复制到系统剪贴板
  - 向当前焦点窗口模拟 Ctrl+V 粘贴
  - 反馈提示文字（供显示框展示）

依赖: PyQt5 (QClipboard), ctypes (Windows API)
"""

import ctypes
import logging
import time
from typing import Optional

from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import QTimer

logger = logging.getLogger(__name__)

# Windows 虚拟键码
VK_CONTROL = 0x11
VK_V = 0x56
KEYEVENTF_KEYUP = 0x0002

# 粘贴前的短暂延迟（ms），确保焦点已切换到目标窗口
PASTE_DELAY_MS = 50


# ============================================================
# 剪贴板操作
# ============================================================

def copy_to_clipboard(text: str) -> bool:
    """将文本复制到系统剪贴板。

    Args:
        text: 要复制的文本。

    Returns:
        True 如果成功。
    """
    if not text:
        logger.warning("copy_to_clipboard: empty text, skipping.")
        return False

    try:
        clipboard = QApplication.clipboard()
        clipboard.setText(text)
        logger.info("Copied to clipboard: %r", text[:50])
        return True
    except Exception as e:
        logger.error("Failed to copy to clipboard: %s", e)
        return False


def get_clipboard_text() -> str:
    """获取系统剪贴板文本。

    Returns:
        剪贴板中的文本。
    """
    clipboard = QApplication.clipboard()
    return clipboard.text()


# ============================================================
# 模拟粘贴
# ============================================================

def simulate_paste(delay_ms: int = PASTE_DELAY_MS) -> bool:
    """向当前焦点窗口模拟 Ctrl+V 粘贴。

    使用 Windows keybd_event API 模拟键盘输入。
    调用者应确保已将光标置于目标输入位置。

    Args:
        delay_ms: 粘贴前的等待时间（ms）。

    Returns:
        True 如果操作发送。
    """
    try:
        # 短暂延迟让焦点窗口切换生效
        if delay_ms > 0:
            time.sleep(delay_ms / 1000.0)

        user32 = ctypes.windll.user32

        # 按下 Ctrl
        user32.keybd_event(VK_CONTROL, 0, 0, 0)
        # 按下 V
        user32.keybd_event(VK_V, 0, 0, 0)
        # 释放 V
        user32.keybd_event(VK_V, 0, KEYEVENTF_KEYUP, 0)
        # 释放 Ctrl
        user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)

        logger.info("Simulated Ctrl+V paste.")
        return True
    except Exception as e:
        logger.error("Failed to simulate paste: %s", e)
        return False


def copy_and_paste(text: str, delay_ms: int = PASTE_DELAY_MS) -> bool:
    """复制文本到剪贴板并模拟粘贴。

    Args:
        text: 要复制和粘贴的文本。
        delay_ms: 粘贴前的等待时间。

    Returns:
        True 如果操作成功。
    """
    if not copy_to_clipboard(text):
        return False
    return simulate_paste(delay_ms=delay_ms)


# ============================================================
# ClipboardManager — 集成类
# ============================================================

class ClipboardManager:
    """剪贴板管理器。

    配合 ResultBox 使用:
      - copy → 设置剪贴板 + 触发 ResultBox.show_copied_hint()
      - paste → 模拟 Ctrl+V

    用法:
        cm = ClipboardManager(result_box)
        cm.copy_text()       # 复制显示框中的文本
        cm.paste()           # 模拟粘贴到焦点窗口
    """

    def __init__(self, result_box=None):
        """
        Args:
            result_box: ResultBox 实例（可选），用于获取文本和显示反馈。
        """
        self._result_box = result_box

    def copy_text(self, text: Optional[str] = None) -> bool:
        """复制文本到剪贴板。

        Args:
            text: 要复制的文本。为 None 时从 result_box 获取。

        Returns:
            True 成功。
        """
        if text is None:
            if self._result_box:
                text = self._result_box.get_text()
            else:
                logger.warning("No text source available.")
                return False

        if not text:
            return False

        success = copy_to_clipboard(text)
        if success and self._result_box:
            self._result_box.show_copied_hint()
        return success

    def paste(self) -> bool:
        """模拟 Ctrl+V 粘贴。"""
        return simulate_paste()

    def copy_and_paste(self, text: Optional[str] = None) -> bool:
        """复制并粘贴。"""
        if not self.copy_text(text):
            return False
        return self.paste()

    def _clear_clipboard(self) -> None:
        """清空剪贴板。"""
        QApplication.clipboard().clear()
