r"""
M1: 配置管理模块

管理应用配置文件 (JSON)，存储于 %APPDATA%\FinancialOCR\settings.json。
首次启动时使用出厂默认值创建配置文件。
"""

import json
import os
import copy
from pathlib import Path
from typing import Any, Dict, Optional


# ============================================================
# 出厂默认配置
# ============================================================
DEFAULT_CONFIG: Dict[str, Any] = {
    "capture_box": {
        "x": None,      # None 表示首次启动时由主程序居中计算
        "y": None,
        "width": 200,
        "height": 30,
    },
    "result_box": {
        "width": 200,
        "height": 30,
    },
    "always_on_top": True,  # v2.2: 初始启动时为置顶
    "shortcuts": {
        "recognize": "F1",
        "copy": "F2",
        "paste": "F3",
        "move_to_cursor": "F4",
    },
    "appearance": {
        "font_family": "Consolas",
        "font_size": 20,
        "font_color": "#d4d4d4",       # VS Code 文字色
        "background_color": "#1e1e1e",  # VS Code 编辑器背景
        "opacity": 98,                  # 近乎不透明
        "fit_to_box": True,             # 贴合显示框：默认启用
    },
    "ocr_engine": "Tesseract",
}

# 可用的 OCR 引擎列表
AVAILABLE_OCR_ENGINES = ["Tesseract", "PaddleOCR"]

# 可选字体列表
AVAILABLE_FONTS = [
    "微软雅黑", "宋体", "仿宋", "黑体",
    "Arial", "Consolas", "Courier New",
]


def _deep_merge(base: Dict, override: Dict) -> Dict:
    """深度合并两个字典：override 中的值覆盖 base，base 中缺失的键被补齐。"""
    result = copy.deepcopy(base)
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


class ConfigManager:
    """应用配置管理器。

    负责配置的加载、保存、读取、写入和重置。

    用法:
        cm = ConfigManager()
        font_size = cm.get("appearance", "font_size")
        cm.set("appearance", "font_size", 24)
        cm.save()
    """

    def __init__(self, config_dir: Optional[str] = None):
        """
        初始化配置管理器。

        Args:
            config_dir: 配置文件目录。为 None 时使用 %APPDATA%\\FinancialOCR。
        """
        if config_dir is None:
            appdata = os.environ.get("APPDATA", "")
            if not appdata:
                # 极端情况：APPDATA 不存在，回退到用户目录
                appdata = str(Path.home() / "AppData" / "Roaming")
            config_dir = str(Path(appdata) / "FinancialOCR")

        self.config_dir = Path(config_dir)
        self.config_path = self.config_dir / "settings.json"
        self._config: Dict[str, Any] = {}
        self.load()

    # ---- 文件 I/O ----

    def load(self) -> None:
        """从文件加载配置。文件不存在或损坏时使用默认值。"""
        if self.config_path.exists():
            try:
                with open(self.config_path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                # 深度合并以补齐可能缺失的新增字段
                self._config = _deep_merge(DEFAULT_CONFIG, loaded)
            except (json.JSONDecodeError, IOError, TypeError):
                # 文件损坏 → 回退到默认值，但不立即覆盖损坏的文件
                # 让用户下次调用 save() 时再写入
                self._config = copy.deepcopy(DEFAULT_CONFIG)
        else:
            self._config = copy.deepcopy(DEFAULT_CONFIG)
            self.save()  # 首次启动 → 创建配置文件

    def save(self) -> None:
        """将当前配置写入文件。自动创建目录。"""
        self.config_dir.mkdir(parents=True, exist_ok=True)
        tmp_path = self.config_path.with_suffix(".tmp")
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(self._config, f, ensure_ascii=False, indent=2)
        # 原子替换：先写临时文件再重命名，防止写入中断导致配置损坏
        tmp_path.replace(self.config_path)

    # ---- 读取 ----

    def get(self, *keys: str) -> Any:
        """按路径读取配置值。

        Args:
            keys: 配置路径，如 ("appearance", "font_size")。

        Returns:
            配置值。路径不存在时返回 None。

        Example:
            cm.get("capture_box", "width")  # → 200
        """
        node = self._config
        for key in keys:
            if isinstance(node, dict) and key in node:
                node = node[key]
            else:
                return None
        return copy.deepcopy(node)

    def get_all(self) -> Dict[str, Any]:
        """返回完整配置的深拷贝。"""
        return copy.deepcopy(self._config)

    # ---- 写入 ----

    def set(self, *keys_and_value: str) -> None:
        """按路径写入配置值（自动即时保存）。

        Args:
            keys_and_value: 最后一个是值，前面是路径。
                set("ocr_engine", "Tesseract")
                set("appearance", "font_size", 24)

        Raises:
            ValueError: 路径中间节点不是字典。
        """
        if len(keys_and_value) < 2:
            raise ValueError("set() 至少需要 2 个参数: 路径 + 值")

        *keys, value = keys_and_value
        node = self._config
        for i, key in enumerate(keys[:-1]):
            if key not in node:
                node[key] = {}
            elif not isinstance(node[key], dict):
                raise ValueError(
                    f"路径节点 '{key}' 不是字典，无法进入: {keys}"
                )
            node = node[key]

        last_key = keys[-1]
        node[last_key] = copy.deepcopy(value)
        self.save()

    # ---- 重置 ----

    def reset_to_defaults(self) -> None:
        """将所有配置恢复为出厂默认值并保存。"""
        self._config = copy.deepcopy(DEFAULT_CONFIG)
        self.save()

    # ---- 校验 ----

    def validate_shortcut_format(self, shortcut: str) -> bool:
        """校验快捷键格式是否合法。

        规则：至少包含一个有效键名。
        支持格式:
            - 单键: "F1", "Numpad1"
            - 组合键: "Ctrl+Shift+O", "Alt+F4"

        Returns:
            True 如果格式合法。
        """
        if not shortcut or not isinstance(shortcut, str):
            return False
        # 至少有 1 个有效组成部分
        parts = [p.strip() for p in shortcut.split("+") if p.strip()]
        return len(parts) >= 1

    def validate_appearance(self) -> Dict[str, str]:
        """校验外观配置的合法性。

        Returns:
            错误字典，键为配置路径，值为错误描述。空字典 = 全部合法。
        """
        errors: Dict[str, str] = {}
        appearance = self._config.get("appearance", {})

        # 字号: 10-72
        font_size = appearance.get("font_size")
        if not isinstance(font_size, (int, float)) or not (10 <= font_size <= 72):
            errors["appearance.font_size"] = "字号必须在 10-72 之间"

        # 不透明度: 0-100
        opacity = appearance.get("opacity")
        if not isinstance(opacity, (int, float)) or not (0 <= opacity <= 100):
            errors["appearance.opacity"] = "不透明度必须在 0-100 之间"

        # 字体
        font = appearance.get("font_family")
        if font not in AVAILABLE_FONTS:
            errors["appearance.font_family"] = f"字体 '{font}' 不在可选列表中"

        # 颜色格式: #RRGGBB
        for color_key in ("font_color", "background_color"):
            color = appearance.get(color_key, "")
            if not self._is_valid_hex_color(color):
                errors[f"appearance.{color_key}"] = (
                    f"颜色 '{color}' 格式无效，需要 #RRGGBB"
                )

        return errors

    @staticmethod
    def _is_valid_hex_color(value: str) -> bool:
        """检查是否为合法的 #RRGGBB 颜色值。"""
        if not isinstance(value, str) or not value.startswith("#"):
            return False
        hex_part = value[1:]
        return len(hex_part) == 6 and all(c in "0123456789ABCDEFabcdef" for c in hex_part)

    # ---- 便捷方法 ----

    @property
    def config_file_path(self) -> str:
        """返回配置文件完整路径（用于日志/诊断）。"""
        return str(self.config_path)
