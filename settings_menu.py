"""
M6: 设置菜单模块（Settings Menu）

点击识别框齿轮按钮弹出的设置对话框。
所有设置即时保存至配置文件。

菜单项（从上至下）:
  - OCR 引擎选择
  - 快捷键设置
  - 字体选择
  - 字号选择
  - 字体颜色
  - 底色
  - 不透明度
  - 重置设置
  - 关于

依赖: PyQt5, config_manager
"""

from typing import Optional, List

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QColor, QFont
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout,
    QComboBox, QSpinBox, QSlider, QPushButton, QLabel,
    QLineEdit, QGroupBox, QColorDialog, QMessageBox,
    QWidget, QGridLayout, QSizePolicy,
)


# ============================================================
# 常量
# ============================================================
AVAILABLE_FONTS = [
    "微软雅黑", "宋体", "仿宋", "黑体",
    "Arial", "Consolas", "Courier New",
]

AVAILABLE_ENGINES = ["Tesseract", "PaddleOCR"]

# 颜色调色板
COLOR_PALETTE = [
    "#d4d4d4", "#1e1e1e", "#007acc", "#cccccc", "#ffffff",
    "#f44747", "#4ec9b0", "#ffaa00", "#569cd6",
    "#FF0000", "#00FF00", "#0000FF", "#FFFF00", "#FF00FF",
    "#808080", "#C0C0C0", "#000000", "#252526",
]

# 深色主题样式表
VSCODE_THEME_STYLE = """
    QDialog {
        background-color: #252526;
        color: #cccccc;
    }
    QGroupBox {
        border: 1px solid #3e3e42;
        border-radius: 3px;
        margin-top: 12px;
        padding-top: 16px;
        color: #cccccc;
        font-weight: normal;
    }
    QGroupBox::title {
        subcontrol-origin: margin;
        left: 12px;
        padding: 0 6px;
    }
    QLabel {
        color: #cccccc;
    }
    QComboBox, QSpinBox {
        background: #3c3c3c;
        color: #d4d4d4;
        border: 1px solid #3e3e42;
        border-radius: 2px;
        padding: 4px 8px;
        min-width: 120px;
    }
    QComboBox:hover, QSpinBox:hover {
        border-color: #007acc;
    }
    QComboBox:focus, QSpinBox:focus {
        border-color: #007acc;
    }
    QComboBox::drop-down {
        border: none;
        padding-right: 6px;
    }
    QComboBox QAbstractItemView {
        background: #333333;
        color: #d4d4d4;
        selection-background-color: #094771;
        border: 1px solid #3e3e42;
    }
    QLineEdit {
        background: #3c3c3c;
        color: #d4d4d4;
        border: 1px solid #3e3e42;
        border-radius: 2px;
        padding: 4px 8px;
    }
    QLineEdit:hover {
        border-color: #007acc;
    }
    QLineEdit:focus {
        border-color: #007acc;
    }
    QPushButton {
        background: #0e639c;
        color: #ffffff;
        border: none;
        border-radius: 2px;
        padding: 6px 16px;
    }
    QPushButton:hover {
        background: #1177bb;
    }
    QCheckBox {
        color: #cccccc;
    }
    QCheckBox::indicator {
        width: 16px;
        height: 16px;
        background: #3c3c3c;
        border: 1px solid #555555;
        border-radius: 2px;
    }
    QCheckBox::indicator:checked {
        background: #007acc;
        border-color: #007acc;
    }
    QSlider::groove:horizontal {
        border: 1px solid #3e3e42;
        height: 4px;
        background: #2d2d2d;
        border-radius: 2px;
    }
    QSlider::handle:horizontal {
        background: #007acc;
        border: none;
        width: 14px;
        height: 14px;
        margin: -6px 0;
        border-radius: 7px;
    }
    QSlider::sub-page:horizontal {
        background: rgba(0, 122, 204, 0.4);
        border-radius: 2px;
    }
"""

VERSION = "1.0.0"


# ============================================================
# 颜色选择按钮
# ============================================================

class ColorPickerButton(QPushButton):
    """带颜色预览的按钮。点击弹出 QColorDialog。"""

    color_changed = pyqtSignal(str)  # #RRGGBB

    def __init__(self, color: str = "#000000", parent=None):
        super().__init__(parent)
        self._color = color
        self.setFixedSize(28, 28)
        self.setToolTip(f"当前: {color}\n点击选择自定义颜色")
        self.clicked.connect(self._pick_custom)
        self._update_style()

    def _update_style(self) -> None:
        self.setStyleSheet(
            f"background-color: {self._color}; border: 1px solid #999; border-radius: 3px;"
        )

    def _pick_custom(self) -> None:
        color = QColorDialog.getColor(QColor(self._color), self, "选择颜色")
        if color.isValid():
            self._color = color.name()
            self._update_style()
            self.color_changed.emit(self._color)

    @property
    def current_color(self) -> str:
        return self._color

    def set_color(self, color: str) -> None:
        self._color = color
        self._update_style()


class ColorPaletteWidget(QWidget):
    """颜色调色板 + 自定义取色器。"""

    color_changed = pyqtSignal(str)

    def __init__(self, current_color: str = "#000000", parent=None):
        super().__init__(parent)
        self._current = current_color
        layout = QGridLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)

        # 标准色盘
        for i, color in enumerate(COLOR_PALETTE):
            btn = QPushButton()
            btn.setFixedSize(24, 24)
            btn.setStyleSheet(
                f"background-color: {color}; border: 1px solid #ccc; border-radius: 2px;"
            )
            btn.clicked.connect(lambda checked, c=color: self._select(c))
            layout.addWidget(btn, i // 4, i % 4)

        # 自定义取色器放在最后
        self._picker = ColorPickerButton(current_color)
        self._picker.color_changed.connect(self._select)
        layout.addWidget(QLabel("自定义:"), 4, 0, 1, 2)
        layout.addWidget(self._picker, 4, 2)

    def _select(self, color: str) -> None:
        self._current = color
        self._picker.set_color(color)
        self.color_changed.emit(color)

    @property
    def current_color(self) -> str:
        return self._current


# ============================================================
# 设置对话框
# ============================================================

class SettingsDialog(QDialog):
    """设置对话框。

    信号:
        settings_changed(): 任何设置变更时发射。
    """

    settings_changed = pyqtSignal()

    def __init__(self, config_manager, parent=None):
        """
        Args:
            config_manager: ConfigManager 实例。
            parent: 父窗口。
        """
        super().__init__(parent)
        self._config = config_manager
        self._setup_ui()
        self._load_settings()

    def _setup_ui(self) -> None:
        """构建 UI 布局，分栏归类: 引擎 | 操作 | 外观 | 其他。"""
        self.setWindowTitle("设置")
        self.setMinimumWidth(400)
        self.setWindowFlags(
            self.windowFlags()
            & ~Qt.WindowContextHelpButtonHint
        )
        self.setStyleSheet(VSCODE_THEME_STYLE)

        self._layout = QVBoxLayout(self)
        self._layout.setSpacing(8)

        # ================================================================
        # 【引擎】
        # ================================================================
        engine_group = QGroupBox("引擎")
        engine_layout = QFormLayout()
        self._engine_combo = QComboBox()
        self._engine_combo.addItems(AVAILABLE_ENGINES)
        self._engine_combo.currentTextChanged.connect(self._on_engine_changed)
        engine_layout.addRow("OCR 引擎", self._engine_combo)
        engine_group.setLayout(engine_layout)
        self._layout.addWidget(engine_group)

        # ================================================================
        # 【操作】
        # ================================================================
        shortcut_group = QGroupBox("操作")
        shortcut_form = QFormLayout()
        self._shortcut_inputs = {}
        for action, label in [
            ("recognize", "开始识别"),
            ("copy", "复制到剪贴板"),
            ("paste", "粘贴到目标"),
            ("move_to_cursor", "识别框移到鼠标"),
        ]:
            le = QLineEdit()
            le.setPlaceholderText("例如: Ctrl+Shift+O")
            le.textChanged.connect(lambda t, a=action: self._on_shortcut_changed(a, t))
            shortcut_form.addRow(label, le)
            self._shortcut_inputs[action] = le
        shortcut_group.setLayout(shortcut_form)
        self._layout.addWidget(shortcut_group)

        # ================================================================
        # 【外观】
        # ================================================================
        appearance_group = QGroupBox("外观")
        appearance_layout = QFormLayout()

        # 字体
        self._font_combo = QComboBox()
        self._font_combo.addItems(AVAILABLE_FONTS)
        self._font_combo.currentTextChanged.connect(self._on_font_changed)
        appearance_layout.addRow("字体", self._font_combo)

        # 字号
        self._font_size_spin = QSpinBox()
        self._font_size_spin.setRange(10, 72)
        self._font_size_spin.setSuffix(" pt")
        self._font_size_spin.valueChanged.connect(self._on_font_size_changed)
        appearance_layout.addRow("字号", self._font_size_spin)

        # 字体颜色
        self._font_color_palette = ColorPaletteWidget("#000000")
        self._font_color_palette.color_changed.connect(self._on_font_color_changed)
        appearance_layout.addRow("字体颜色", self._font_color_palette)

        # 底色
        self._bg_color_palette = ColorPaletteWidget("#FFFFFF")
        self._bg_color_palette.color_changed.connect(self._on_bg_color_changed)
        appearance_layout.addRow("底色", self._bg_color_palette)

        # 不透明度
        opacity_widget = QWidget()
        opacity_layout = QHBoxLayout(opacity_widget)
        opacity_layout.setContentsMargins(0, 0, 0, 0)
        self._opacity_slider = QSlider(Qt.Horizontal)
        self._opacity_slider.setRange(0, 100)
        self._opacity_slider.setTickPosition(QSlider.TicksBelow)
        self._opacity_slider.setTickInterval(10)
        self._opacity_label = QLabel("100%")
        self._opacity_label.setFixedWidth(40)
        self._opacity_slider.valueChanged.connect(self._on_opacity_changed)
        opacity_layout.addWidget(self._opacity_slider)
        opacity_layout.addWidget(self._opacity_label)
        appearance_layout.addRow("不透明度", opacity_widget)

        # 贴合显示框
        from PyQt5.QtWidgets import QCheckBox
        self._fit_check = QCheckBox("贴合显示框（自动调节字号填满宽度）")
        self._fit_check.toggled.connect(self._on_fit_changed)
        appearance_layout.addRow(self._fit_check)

        appearance_group.setLayout(appearance_layout)
        self._layout.addWidget(appearance_group)

        # ================================================================
        # 【其他】
        # ================================================================
        other_group = QGroupBox("其他")
        other_layout = QVBoxLayout()

        reset_btn = QPushButton("重置设置")
        reset_btn.clicked.connect(self._on_reset)
        other_layout.addWidget(reset_btn)

        about_label = QLabel(f"财务数字离线 OCR 工具 v{VERSION}")
        about_label.setAlignment(Qt.AlignCenter)
        about_label.setStyleSheet("color: #858585; font-size: 11px;")
        other_layout.addWidget(about_label)

        other_group.setLayout(other_layout)
        self._layout.addWidget(other_group)

        self._layout.addStretch()
        self.setLayout(self._layout)

    def _add_section(self, label: str, parent_layout) -> QComboBox:
        """添加标签+下拉框行。"""
        row = QHBoxLayout()
        row.addWidget(QLabel(label))
        combo = QComboBox()
        row.addWidget(combo)
        row.addStretch()
        parent_layout.addLayout(row)
        return combo

    def _add_color_section(self, label: str, widget: QWidget) -> None:
        """添加颜色选择区域。"""
        group = QGroupBox(label)
        layout = QVBoxLayout()
        layout.addWidget(widget)
        group.setLayout(layout)
        self._layout.addWidget(group)

    # ================================================================
    # 加载设置
    # ================================================================

    def _load_settings(self) -> None:
        """从配置加载所有设置到 UI。"""
        # OCR 引擎
        engine = self._config.get("ocr_engine") or "Tesseract"
        idx = self._engine_combo.findText(engine)
        if idx >= 0:
            self._engine_combo.setCurrentIndex(idx)

        # 快捷键
        shortcuts = self._config.get("shortcuts") or {}
        for action, le in self._shortcut_inputs.items():
            le.blockSignals(True)
            le.setText(shortcuts.get(action, ""))
            le.blockSignals(False)

        # 外观
        appearance = self._config.get("appearance") or {}

        font = appearance.get("font_family", "微软雅黑")
        idx = self._font_combo.findText(font)
        if idx >= 0:
            self._font_combo.setCurrentIndex(idx)

        self._font_size_spin.blockSignals(True)
        self._font_size_spin.setValue(appearance.get("font_size", 20))
        self._font_size_spin.blockSignals(False)

        self._font_color_palette._select(appearance.get("font_color", "#000000"))
        self._bg_color_palette._select(appearance.get("background_color", "#FFFFFF"))

        self._opacity_slider.blockSignals(True)
        opacity = appearance.get("opacity", 100)
        self._opacity_slider.setValue(int(opacity))
        self._opacity_label.setText(f"{int(opacity)}%")
        self._opacity_slider.blockSignals(False)

        self._fit_check.blockSignals(True)
        self._fit_check.setChecked(appearance.get("fit_to_box", False))
        self._fit_check.blockSignals(False)

    # ================================================================
    # 事件处理 — 即时保存
    # ================================================================

    def _on_engine_changed(self, text: str) -> None:
        self._config.set("ocr_engine", text)
        self.settings_changed.emit()

    def _on_shortcut_changed(self, action: str, text: str) -> None:
        self._config.set("shortcuts", action, text)
        self.settings_changed.emit()

    def _on_font_changed(self, text: str) -> None:
        self._config.set("appearance", "font_family", text)
        self.settings_changed.emit()

    def _on_font_size_changed(self, value: int) -> None:
        self._config.set("appearance", "font_size", value)
        self.settings_changed.emit()

    def _on_font_color_changed(self, color: str) -> None:
        self._config.set("appearance", "font_color", color)
        self.settings_changed.emit()

    def _on_bg_color_changed(self, color: str) -> None:
        self._config.set("appearance", "background_color", color)
        self.settings_changed.emit()

    def _on_fit_changed(self, checked: bool) -> None:
        self._config.set("appearance", "fit_to_box", checked)
        self.settings_changed.emit()

    def _on_opacity_changed(self, value: int) -> None:
        self._opacity_label.setText(f"{value}%")
        self._config.set("appearance", "opacity", value)
        self.settings_changed.emit()

    def _on_reset(self) -> None:
        """重置设置确认对话框。"""
        reply = QMessageBox.question(
            self, "确认重置",
            "确定恢复默认设置吗？",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            self._config.reset_to_defaults()
            self._load_settings()
            self.settings_changed.emit()
