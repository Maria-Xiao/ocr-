"""
M5: 快捷键模块（Global Hotkey Manager）

通过 Windows API RegisterHotKey 注册全局快捷键。
即使应用不在焦点也能响应热键。

快捷键格式:
  - 组合键: "Ctrl+Shift+O", "Alt+F4", "Ctrl+Alt+Delete"
  - 单键: "F1", "Numpad1", "Delete"
  - 修饰键: Ctrl, Shift, Alt, Win

依赖: ctypes (Python 标准库), PyQt5 (QAbstractNativeEventFilter)
"""

import ctypes
import ctypes.wintypes
import logging
from typing import Callable, Dict, Optional, Tuple

from PyQt5.QtCore import QAbstractNativeEventFilter, QByteArray, QObject, pyqtSignal

logger = logging.getLogger(__name__)

# ============================================================
# Windows API 常量
# ============================================================
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

WM_HOTKEY = 0x0312

# ============================================================
# 修饰键名称映射
# ============================================================
_MODIFIER_MAP: Dict[str, int] = {
    "ctrl": MOD_CONTROL,
    "control": MOD_CONTROL,
    "shift": MOD_SHIFT,
    "alt": MOD_ALT,
    "win": MOD_WIN,
    "windows": MOD_WIN,
    "cmd": MOD_WIN,
}

# ============================================================
# 虚拟键码映射
# ============================================================
# 参考: https://docs.microsoft.com/en-us/windows/win32/inputdev/virtual-key-codes
_VK_MAP: Dict[str, int] = {
    # 字母
    "a": 0x41, "b": 0x42, "c": 0x43, "d": 0x44, "e": 0x45,
    "f": 0x46, "g": 0x47, "h": 0x48, "i": 0x49, "j": 0x4A,
    "k": 0x4B, "l": 0x4C, "m": 0x4D, "n": 0x4E, "o": 0x4F,
    "p": 0x50, "q": 0x51, "r": 0x52, "s": 0x53, "t": 0x54,
    "u": 0x55, "v": 0x56, "w": 0x57, "x": 0x58, "y": 0x59,
    "z": 0x5A,
    # 数字（主键盘）
    "0": 0x30, "1": 0x31, "2": 0x32, "3": 0x33, "4": 0x34,
    "5": 0x35, "6": 0x36, "7": 0x37, "8": 0x38, "9": 0x39,
    # 功能键
    "f1": 0x70, "f2": 0x71, "f3": 0x72, "f4": 0x73,
    "f5": 0x74, "f6": 0x75, "f7": 0x76, "f8": 0x77,
    "f9": 0x78, "f10": 0x79, "f11": 0x7A, "f12": 0x7B,
    "f13": 0x7C, "f14": 0x7D, "f15": 0x7E, "f16": 0x7F,
    # 数字键盘
    "numpad0": 0x60, "numpad1": 0x61, "numpad2": 0x62,
    "numpad3": 0x63, "numpad4": 0x64, "numpad5": 0x65,
    "numpad6": 0x66, "numpad7": 0x67, "numpad8": 0x68,
    "numpad9": 0x69,
    "numpad*": 0x6A, "numpad+": 0x6B, "numpad-": 0x6D,
    "numpad.": 0x6E, "numpad/": 0x6F,
    # 特殊键
    "backspace": 0x08, "tab": 0x09, "enter": 0x0D,
    "space": 0x20, "pageup": 0x21, "pagedown": 0x22,
    "end": 0x23, "home": 0x24, "left": 0x25, "up": 0x26,
    "right": 0x27, "down": 0x28,
    "printscreen": 0x2C, "insert": 0x2D, "delete": 0x2E,
    "escape": 0x1B, "esc": 0x1B,
    # 符号（需要 Shift 时在解析时处理）
    "`": 0xC0, "-": 0xBD, "=": 0xBB, "[": 0xDB, "]": 0xDD,
    "\\": 0xDC, ";": 0xBA, "'": 0xDE, ",": 0xBC, ".": 0xBE,
    "/": 0xBF,
    # 媒体/浏览器键
    "volumemute": 0xAD, "volumedown": 0xAE, "volumeup": 0xAF,
    "medianext": 0xB0, "mediaprev": 0xB1, "mediastop": 0xB2,
    "mediaplay": 0xB3,
}


# ============================================================
# 快捷键解析
# ============================================================

def parse_shortcut(shortcut: str) -> Tuple[int, int]:
    """解析快捷键字符串为 (modifiers, vk_code)。

    Args:
        shortcut: 如 "Ctrl+Shift+O", "F1", "Alt+F4"。

    Returns:
        (modifiers_bitmask, virtual_key_code)。

    Raises:
        ValueError: 快捷键格式无效。
    """
    if not shortcut or not isinstance(shortcut, str):
        raise ValueError("Shortcut must be a non-empty string.")

    parts = [p.strip() for p in shortcut.split("+") if p.strip()]
    if not parts:
        raise ValueError(f"Invalid shortcut: '{shortcut}'")

    modifiers = 0
    vk_code = 0

    for part in parts:
        lower = part.lower()
        if lower in _MODIFIER_MAP:
            modifiers |= _MODIFIER_MAP[lower]
        elif len(part) == 1:
            # 单字符键
            vk_code = _VK_MAP.get(lower, ord(part.upper()))
        else:
            # 键名
            vk_code = _VK_MAP.get(lower)
            if vk_code is None:
                raise ValueError(f"Unknown key: '{part}'")

    if vk_code == 0:
        raise ValueError(
            f"Shortcut '{shortcut}' must include at least one non-modifier key."
        )

    return modifiers, vk_code


def validate_shortcut_format(shortcut: str) -> bool:
    """校验快捷键格式是否合法。

    Returns:
        True 如果格式合法。
    """
    try:
        parse_shortcut(shortcut)
        return True
    except ValueError:
        return False


# ============================================================
# 快捷键管理器
# ============================================================

class HotkeyManager(QObject, QAbstractNativeEventFilter):
    """全局快捷键管理器。

    通过 Windows API RegisterHotKey/UnregisterHotKey 实现。
    安装 nativeEventFilter 到 QApplication 以捕获 WM_HOTKEY。

    用法:
        manager = HotkeyManager(config_manager)
        manager.install(app)                          # 安装事件过滤
        manager.register_all()                        # 注册所有热键
        manager.hotkey_pressed.connect(handler)       # 连接信号
    """

    hotkey_pressed = pyqtSignal(str)

    # 每个 action 分配一个唯一 ID
    _ACTION_IDS = {
        "recognize": 1,
        "copy": 2,
        "paste": 3,
        "move_to_cursor": 4,
    }

    def __init__(self, config_manager=None):
        """
        Args:
            config_manager: ConfigManager 实例（可选）。
        """
        QObject.__init__(self)
        QAbstractNativeEventFilter.__init__(self)
        self._config = config_manager
        self._hwid = None  # int: 用于 RegisterHotKey 的窗口句柄
        self._registered: Dict[str, bool] = {}  # action -> registered

    # ================================================================
    # 安装 / 卸载
    # ================================================================

    def install(self, app):
        """安装 nativeEventFilter 到事件分发器。

        Args:
            app: QApplication 实例（保留参数兼容性）。
        """
        QAbstractEventDispatcher.instance().installNativeEventFilter(self)
        logger.info("HotkeyManager installed on event dispatcher.")

    def uninstall(self, app):
        """卸载 nativeEventFilter。"""
        self.unregister_all()
        QAbstractEventDispatcher.instance().removeNativeEventFilter(self)
        logger.info("HotkeyManager uninstalled.")

    def set_window_handle(self, hwid: int) -> None:
        """设置用于注册热键的窗口句柄。

        Args:
            hwid: 窗口句柄（int），通常来自 QWidget.winId()。
        """
        self._hwid = hwid

    # ================================================================
    # 注册 / 取消注册
    # ================================================================

    def register_all(self) -> Dict[str, bool]:
        """注册所有快捷键。

        Returns:
            {action: success} 字典。
        """
        results = {}
        for action in self._ACTION_IDS:
            shortcut = self._get_shortcut(action)
            results[action] = self._register_hotkey(action, shortcut)
        return results

    def unregister_all(self) -> None:
        """取消所有已注册的快捷键。"""
        for action in self._ACTION_IDS:
            self._unregister_hotkey(action)
        self._registered.clear()

    def set_hotkey(self, action: str, shortcut: str) -> bool:
        """修改并重新注册单个快捷键。

        Args:
            action: "recognize", "copy", "paste"。
            shortcut: 快捷键字符串。

        Returns:
            True 如果注册成功。
        """
        if action not in self._ACTION_IDS:
            logger.error("Unknown action: %s", action)
            return False

        # 先取消已有注册
        self._unregister_hotkey(action)

        # 保存到配置
        if self._config:
            self._config.set("shortcuts", action, shortcut)

        # 注册新快捷键
        return self._register_hotkey(action, shortcut)

    def get_shortcut(self, action: str) -> str:
        """获取当前快捷键字符串。"""
        return self._get_shortcut(action)

    # ================================================================
    # 内部: Windows API 调用
    # ================================================================

    def _register_hotkey(self, action: str, shortcut: str) -> bool:
        """注册单个全局热键。

        Args:
            action: action 名。
            shortcut: 快捷键字符串。

        Returns:
            True 成功。
        """
        if not self._hwid:
            logger.warning("No window handle set. Call set_window_handle() first.")
            return False

        try:
            modifiers, vk = parse_shortcut(shortcut)
        except ValueError as e:
            logger.error("Invalid shortcut '%s': %s", shortcut, e)
            return False

        hotkey_id = self._ACTION_IDS[action]

        # RegisterHotKey(hWnd, id, fsModifiers, vk)
        result = ctypes.windll.user32.RegisterHotKey(
            ctypes.wintypes.HWND(self._hwid),
            hotkey_id,
            modifiers | MOD_NOREPEAT,
            vk,
        )

        if result:
            self._registered[action] = True
            logger.info("Registered hotkey '%s' for %s (id=%d)", shortcut, action, hotkey_id)
            return True
        else:
            error = ctypes.get_last_error()
            logger.warning(
                "Failed to register hotkey '%s' for %s: error %d", shortcut, action, error
            )
            return False

    def _unregister_hotkey(self, action: str) -> None:
        """取消注册单个热键。"""
        if not self._hwid:
            return

        hotkey_id = self._ACTION_IDS[action]
        ctypes.windll.user32.UnregisterHotKey(
            ctypes.wintypes.HWND(self._hwid),
            hotkey_id,
        )
        self._registered[action] = False

    # ================================================================
    # 内部: 事件过滤
    # ================================================================

    def nativeEventFilter(self, event_type: QByteArray, message: int) -> Tuple[bool, int]:
        """捕获 WM_HOTKEY 消息（64位 Windows）。

        message 是 void* 指向 Windows MSG 结构体。
        MSG 64位布局: hwnd(8) message(4) _pad(4) wParam(8) lParam(8)
        """
        # 将 event_type 统一转为 bytes 比较
        et = bytes(event_type) if not isinstance(event_type, bytes) else event_type

        # 将 message (void* 值存储在 Python int 中) 还原为指针
        msg_ptr = ctypes.cast(message, ctypes.c_void_p)

        # 读取 MSG.message (偏移量 +8)
        msg_id = ctypes.c_uint.from_address(msg_ptr.value + 8).value

        # 记录前几次事件用于诊断
        if not hasattr(self, '_event_count'):
            self._event_count = 0
        self._event_count += 1
        if self._event_count <= 5:
            logger.info("nativeEventFilter #%d: type=%s msg_id=%s ptr=%s",
                        self._event_count, et, hex(msg_id), hex(msg_ptr.value))

        if msg_id == WM_HOTKEY:
            # 读取 wParam (偏移量 +16, 8 字节)
            hotkey_id = ctypes.c_ulonglong.from_address(msg_ptr.value + 16).value
            logger.info("WM_HOTKEY received! wParam(raw)=%s id=%s",
                        hex(hotkey_id), hotkey_id & 0xFFFFFFFF)

            for action, aid in self._ACTION_IDS.items():
                if aid == hotkey_id:
                    self.hotkey_pressed.emit(action)
                    logger.info("Hotkey triggered: %s (id=%d)", action, hotkey_id)
                    return True, 0

        return False, 0

    # ================================================================
    # 内部: 配置
    # ================================================================

    def _get_shortcut(self, action: str) -> str:
        """从配置读取快捷键，回退到默认值。"""
        defaults = {
            "recognize": "F1",
            "copy": "F2",
            "paste": "F3",
            "move_to_cursor": "F4",
        }
        if self._config:
            value = self._config.get("shortcuts", action)
            if value:
                return value
        return defaults.get(action, "")
