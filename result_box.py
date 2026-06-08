"""
M4: 显示框模块（Result / Edit Box）

位于识别框正下方的可编辑文本框。
功能:
  - 始终跟随识别框移动
  - 独立缩放（右下角手柄）
  - 显示 OCR 识别结果，用户可编辑
  - 未识别时短暂显示红色提示 "未识别到文本"（约2秒后消失）
  - 复制后短暂显示 "已复制"（约1.5秒）
  - 外观可配置：字体、字号、颜色、底色、不透明度

依赖: PyQt5, config_manager (可选)
"""

from typing import Optional, Tuple

from PyQt5.QtCore import (
    Qt, QTimer, pyqtSignal, QPoint, QRect,
)
from PyQt5.QtGui import (
    QPainter, QPen, QColor, QFont, QPolygon, QPalette,
    QMouseEvent, QPaintEvent, QResizeEvent, QMoveEvent,
    QTextCharFormat, QSyntaxHighlighter, QTextCursor,
)
from PyQt5.QtWidgets import (
    QWidget, QLineEdit, QLabel, QVBoxLayout, QHBoxLayout,
    QSizePolicy, QApplication, QTextEdit,
)


# ============================================================
# 常量
# ============================================================
HANDLE_SIZE = 14
HANDLE_HIT_AREA = 20
EDGE_MARGIN = 6
# --- VS Code 暗色风格 ---
HANDLE_COLOR = QColor(62, 62, 66)             # #3e3e42 暗灰手柄
BORDER_COLOR = QColor(62, 62, 66)              # 细边框
BORDER_GLOW_COLOR = QColor(62, 62, 66, 30)     # 微弱外层
BG_COLOR = QColor(30, 30, 30, 248)             # #1e1e1e 编辑器背景
TOAST_NO_TEXT = "识别失败"
TOAST_COPIED = "已复制"
TOAST_NO_TEXT_COLOR = QColor(244, 71, 71)      # VS Code 红
TOAST_COPIED_COLOR = QColor(78, 201, 176)      # VS Code 绿
TOAST_NO_TEXT_DURATION = 2000    # ms
TOAST_COPIED_DURATION = 1500     # ms


# ============================================================
# 语法高亮编辑框
# ============================================================

class _NumberHighlighter(QSyntaxHighlighter):
    """数字语法高亮：数字白色、千分号紫色、小数点蓝色。"""

    COLOR_DIGIT = QColor("#d4d4d4")
    COLOR_COMMA = QColor("#c586c0")
    COLOR_DOT = QColor("#569cd6")

    def __init__(self, parent=None):
        super().__init__(parent)

    def highlightBlock(self, text: str) -> None:
        fmt_comma = QTextCharFormat()
        fmt_comma.setForeground(self.COLOR_COMMA)
        fmt_dot = QTextCharFormat()
        fmt_dot.setForeground(self.COLOR_DOT)
        fmt_digit = QTextCharFormat()
        fmt_digit.setForeground(self.COLOR_DIGIT)

        # 先给整个块设置默认数字色，防止未覆盖字符（如空格）显示为黑色
        self.setFormat(0, len(text), fmt_digit)

        for i, ch in enumerate(text):
            if ch == ',':
                self.setFormat(i, 1, fmt_comma)
            elif ch == '.':
                self.setFormat(i, 1, fmt_dot)


class SyntaxLineEdit(QTextEdit):
    """支持数字语法高亮的单行编辑框。"""

    textChanged = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptRichText(False)
        self.setUndoRedoEnabled(False)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setTabChangesFocus(True)
        self.setLineWrapMode(QTextEdit.NoWrap)
        self.document().setDocumentMargin(3)
        # 居中
        from PyQt5.QtGui import QTextOption
        option = QTextOption()
        option.setAlignment(Qt.AlignCenter)
        self.document().setDefaultTextOption(option)
        # 高亮器
        self._highlighter = _NumberHighlighter(self.document())
        # 信号转发
        self.document().contentsChange.connect(self._on_content_change)
        # 初始高度
        self._update_height()

    def _update_height(self) -> None:
        """根据当前字体计算合适高度。"""
        from PyQt5.QtGui import QFontMetrics
        fm = QFontMetrics(self.currentFont())
        h = fm.height() + 10  # 上下各留 5px
        self.setFixedHeight(max(28, h))

    def setFont(self, font) -> None:
        super().setFont(font)
        self._update_height()

    def _on_content_change(self, pos, removed, added):
        self.textChanged.emit(self.toPlainText())

    def text(self) -> str:
        return self.toPlainText()

    def setText(self, text: str) -> None:
        self.setPlainText(text)

    def get_text(self) -> str:
        return self.toPlainText()

    def clear(self) -> None:
        self.setPlainText("")

    def cursorPosition(self) -> int:
        return self.textCursor().position()

    def setCursorPosition(self, pos: int) -> None:
        cursor = self.textCursor()
        cursor.setPosition(pos)
        self.setTextCursor(cursor)

    def blockSignals(self, blocked: bool) -> None:
        self.document().blockSignals(blocked)

    def setAlignment(self, align) -> None:
        from PyQt5.QtGui import QTextOption
        option = QTextOption()
        option.setAlignment(align)
        self.document().setDefaultTextOption(option)


# ============================================================
# 显示框
# ============================================================

class ResultBox(QWidget):
    """可编辑结果显示框，跟随识别框移动。

    信号:
        text_changed(str): 文本内容变化时发射。
    """

    text_changed = pyqtSignal(str)

    def __init__(self, config_manager=None, parent=None):
        """
        Args:
            config_manager: ConfigManager 实例（可选）。
            parent: 父窗口。
        """
        super().__init__(parent)
        self._config = config_manager
        self._resizing = False
        self._resize_start_pos: Optional[QPoint] = None
        self._resize_start_geom: Optional[QRect] = None
        self._opacity = 100
        self._always_on_top = False
        self._fit_to_box = False     # 贴合显示框
        self._base_font_size = 20    # 基础字号

        self._setup_window()
        self._create_widgets()
        self._setup_toasts()
        self._load_appearance()

    # ================================================================
    # 窗口初始化
    # ================================================================

    def _setup_window(self) -> None:
        """配置无边框窗口。"""
        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.Tool
            | Qt.NoDropShadowWindowHint
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)  # 开启透明以绘制圆角
        self.setMouseTracking(True)
        self.setMinimumSize(50, 25)

        # 默认尺寸
        w, h = 200, 32
        if self._config:
            w = self._config.get("result_box", "width") or 200
            h = self._config.get("result_box", "height") or 32
        self.resize(w, h)

    # ================================================================
    # 子控件
    # ================================================================

    def _create_widgets(self) -> None:
        """创建文本输入框和布局。"""
        # 主布局
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(3, 2, HANDLE_SIZE + 3, 2)
        self._layout.setSpacing(0)

        # 文本编辑框（语法高亮）
        self._edit = SyntaxLineEdit(self)
        self._edit.setAlignment(Qt.AlignCenter)
        self._edit.setFrameShape(QTextEdit.NoFrame)
        self._edit.textChanged.connect(self._on_text_changed)
        # 用户手动输入时也自动贴合
        self._edit.textChanged.connect(self._on_user_input_fit)
        self._layout.addWidget(self._edit)

        # Toast 标签（覆盖在中间）
        self._toast_label = QLabel(self)
        self._toast_label.setAlignment(Qt.AlignCenter)
        self._toast_label.hide()

        self.setLayout(self._layout)

    def _setup_toasts(self) -> None:
        """创建 Toast 定时器。"""
        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(self._hide_toast)

    # ================================================================
    # 外观加载
    # ================================================================

    def _load_appearance(self) -> None:
        """从配置加载外观设置。"""
        if not self._config:
            self._apply_default_appearance()
            return

        family = self._config.get("appearance", "font_family") or "微软雅黑"
        size = self._config.get("appearance", "font_size") or 20
        fg = self._config.get("appearance", "font_color") or "#000000"
        bg = self._config.get("appearance", "background_color") or "#FFFFFF"
        opacity = self._config.get("appearance", "opacity")
        if opacity is None:
            opacity = 100

        self.apply_appearance(family, size, fg, bg, opacity)
        self._fit_to_box = self._config.get("appearance", "fit_to_box") or False

    def _apply_default_appearance(self) -> None:
        """应用默认外观（VS Code 暗色风格）。"""
        self.apply_appearance("Consolas", 20, "#d4d4d4", "#1e1e1e", 98)

    def apply_appearance(self, family: str, size: int,
                         fg_color: str, bg_color: str,
                         opacity: int) -> None:
        """应用外观设置。

        Args:
            family: 字体名。
            size: 字号（pt）。
            fg_color: 字体颜色 (#RRGGBB)。
            bg_color: 背景色 (#RRGGBB)。
            opacity: 不透明度 (0-100)。
        """
        # 字体
        font = QFont(family, size)
        self._edit.setFont(font)
        self._toast_label.setFont(QFont(family, max(10, size // 2)))
        self._edit.setStyleSheet(self._edit_style(fg_color, bg_color))

        # 窗口不透明度
        self._opacity = max(0, min(100, opacity))
        self.setWindowOpacity(self._opacity / 100.0)

    def _edit_style(self, fg: str, bg: str) -> str:
        return f"""
            QTextEdit {{
                color: {fg};
                background-color: transparent;
                border: none;
                padding: 0px;
                selection-background-color: rgba(38, 79, 120, 0.6);
            }}
        """

    # ================================================================
    # 跟随识别框
    # ================================================================

    def follow(self, capture_x: int, capture_y: int,
               capture_w: int, capture_h: int) -> None:
        """将显示框定位在识别框正下方。

        Args:
            capture_x, capture_y: 识别框左上角。
            capture_w, capture_h: 识别框尺寸。
        """
        # 显示框位于识别框正下方
        new_x = capture_x
        new_y = capture_y + capture_h
        self.move(new_x, new_y)

    # ================================================================
    # 文本操作
    # ================================================================

    def set_text(self, text: str) -> None:
        """设置显示文本，自动添加千位分隔符。
        如果启用贴合显示框，自动调节字号填满宽度。
        支持括号转负数: (123.12) → -123.12
        修正误识别小数点: 1.234.56 → 1,234.56
        """
        text = self._convert_parentheses_to_negative(text)
        filtered = self._filter_numeric(text)
        filtered = self._fix_decimal_points(filtered)
        formatted = self._add_thousand_separator(filtered)
        self._edit.setText(formatted)
        if self._fit_to_box and formatted:
            self._auto_fit_font(formatted)

    def set_fit_to_box(self, enabled: bool) -> None:
        """设置是否贴合显示框。"""
        self._fit_to_box = enabled

    def _auto_fit_font(self, text: str) -> None:
        """自动计算字号使文本填满显示框宽度。"""
        if not text or self.width() < 20:
            return
        from PyQt5.QtGui import QFontMetrics
        # 可用宽度：窗口宽度扣 12px，再打 95 折，确保不贴边
        avail_w = int((self.width() - 12) * 0.95)
        lo, hi = 8, 200
        best = self._base_font_size
        while lo <= hi:
            mid = (lo + hi) // 2
            font = self._edit.font()
            font.setPixelSize(mid)
            fm = QFontMetrics(font)
            tw = fm.boundingRect(text).width()
            if tw <= avail_w:
                best = mid
                lo = mid + 1
            else:
                hi = mid - 1
        font = self._edit.font()
        font.setPixelSize(best)
        self._edit.setFont(font)

    @staticmethod
    def _add_thousand_separator(text: str) -> str:
        """为数字添加千位分隔符。如 1234567.89 → 1,234,567.89"""
        if not text:
            return text
        import re
        # 匹配: 可选负号 + 数字 + 可选小数部分
        m = re.match(r"^(-?)(\d+)(\.\d*)?$", text)
        if not m:
            return text
        sign, integer, decimal = m.groups()
        # 整数部分加逗号
        integer = re.sub(r"(\d)(?=(\d{3})+$)", r"\1,", integer)
        return sign + integer + (decimal or "")

    @staticmethod
    def _convert_parentheses_to_negative(text: str) -> str:
        """将括号包裹的数字转换为负数表示。如 (123.12) → -123.12"""
        import re
        # 匹配括号包裹的数字（支持千位分隔符、小数点和多位小数）
        # 例如: (123.45), (1,234.56), (1.234.56), (123)
        return re.sub(r'\(([\d,.-]+)\)', r'-\1', text)

    @staticmethod
    def _fix_decimal_points(text: str) -> str:
        """修正误识别的小数点：目标数字均为两位小数，
        小数点只应出现在最后两位数字之前，其余位置的小数点视为
        千分号被误识别，予以移除（后续由 _add_thousand_separator 重新添加）。
        例如: 1.234.56 → 1234.56 → 1,234.56
              1.234.567.89 → 1234567.89 → 1,234,567.89
        """
        if not text or '.' not in text:
            return text
        parts = text.split('.')
        # 最后一部分恰好是2位数字 → 这是真正的小数部分
        if len(parts) >= 2 and len(parts[-1]) == 2 and parts[-1].isdigit():
            integer_part = ''.join(parts[:-1])  # 移除整数部分中多余的点
            return integer_part + '.' + parts[-1]
        # 无法确定小数位，保持原样
        return text

    @staticmethod
    def _filter_numeric(text: str) -> str:
        """只保留数字、正负号、小数点、逗号。"""
        import re
        return re.sub(r"[^\d.\-+,]", "", text)

    def get_text(self) -> str:
        """获取当前文本（含用户手动编辑）。"""
        return self._edit.text()

    def clear(self) -> None:
        """清空文本。"""
        self._edit.clear()

    # ================================================================
    # Toast 提示
    # ================================================================

    def show_no_text_hint(self) -> None:
        """显示红色提示 "识别失败"，约 2 秒后消失。"""
        self._show_toast(TOAST_NO_TEXT, TOAST_NO_TEXT_COLOR)

    def show_copied_hint(self) -> None:
        """显示 "已复制" 提示，约 1.5 秒后消失。"""
        self._show_toast(TOAST_COPIED, TOAST_COPIED_COLOR)

    def _show_toast(self, text: str, color: QColor) -> None:
        """显示 Toast 提示文字。

        Args:
            text: 提示文字。
            color: 文字颜色。
        """
        self._toast_label.setText(text)
        self._toast_label.setStyleSheet(
            f"color: {color.name()}; background: transparent; font-weight: bold;"
        )
        # 定位 toast 在中间
        self._toast_label.setGeometry(0, 0, self.width(), self.height())
        self._toast_label.show()
        self._toast_label.raise_()

        duration = (
            TOAST_NO_TEXT_DURATION if text == TOAST_NO_TEXT
            else TOAST_COPIED_DURATION
        )
        self._toast_timer.start(duration)

    def _hide_toast(self) -> None:
        """隐藏 Toast 并停止定时器。"""
        self._toast_timer.stop()
        self._toast_label.hide()

    # ================================================================
    # 绘制
    # ================================================================

    def paintEvent(self, event: QPaintEvent) -> None:
        """绘制 VS Code 风格：暗色背景 + 细边框 + 灰手柄。"""
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        r = self.rect()
        bg_rect = r.adjusted(1, 1, -1, -1)

        # --- 暗色背景 ---
        painter.setPen(Qt.NoPen)
        painter.setBrush(BG_COLOR)
        painter.drawRoundedRect(bg_rect, 3, 3)

        # --- 细边框 ---
        pen = QPen(BORDER_COLOR, 1)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(bg_rect, 3, 3)

        # --- 缩放手柄 ---
        self._draw_resize_handle(painter, r)

    def _draw_resize_handle(self, painter: QPainter, rect: QRect) -> None:
        """在右下角绘制灰色实心三角。"""
        x = rect.right() - HANDLE_SIZE - 1
        y = rect.bottom() - HANDLE_SIZE - 1
        top = rect.bottom() - 1

        painter.setBrush(HANDLE_COLOR)
        painter.setPen(Qt.NoPen)

        triangle = QPolygon([
            QPoint(x, top),
            QPoint(rect.right() - 1, top),
            QPoint(rect.right() - 1, y),
        ])
        painter.drawPolygon(triangle)

    # ================================================================
    # 鼠标事件 — 缩放（边缘 + 右下角手柄）
    # ================================================================

    _EDGE_CURSORS = {
        "left": Qt.SizeHorCursor, "right": Qt.SizeHorCursor,
        "top": Qt.SizeVerCursor, "bottom": Qt.SizeVerCursor,
        "topleft": Qt.SizeFDiagCursor, "bottomright": Qt.SizeFDiagCursor,
        "topright": Qt.SizeBDiagCursor, "bottomleft": Qt.SizeBDiagCursor,
    }

    def _detect_edge(self, pos: QPoint) -> str:
        r = self.rect()
        on_left = pos.x() <= EDGE_MARGIN
        on_right = pos.x() >= r.width() - EDGE_MARGIN
        on_top = pos.y() <= EDGE_MARGIN
        on_bottom = pos.y() >= r.height() - EDGE_MARGIN
        if on_left and on_top:     return "topleft"
        if on_right and on_top:    return "topright"
        if on_left and on_bottom:  return "bottomleft"
        if on_right and on_bottom: return "bottomright"
        if on_left:   return "left"
        if on_right:  return "right"
        if on_top:    return "top"
        if on_bottom: return "bottom"
        return None

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.LeftButton:
            return
        pos = event.pos()
        self._edge = self._detect_edge(pos)
        if self._edge:
            self._resizing = True
            self._resize_start_pos = event.globalPos()
            self._resize_start_geom = self.geometry()
            self.setCursor(self._EDGE_CURSORS.get(self._edge, Qt.ArrowCursor))

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._resizing and self._resize_start_pos is not None:
            delta = event.globalPos() - self._resize_start_pos
            g = self._resize_start_geom
            edge = self._edge or "bottomright"
            new_x, new_y = g.x(), g.y()
            new_w, new_h = g.width(), g.height()
            min_w, min_h = self.minimumWidth(), self.minimumHeight()

            if "left" in edge:
                new_x = g.x() + delta.x()
                new_w = max(min_w, g.width() - delta.x())
            if "right" in edge:
                new_w = max(min_w, g.width() + delta.x())
            if "top" in edge:
                new_y = g.y() + delta.y()
                new_h = max(min_h, g.height() - delta.y())
            if "bottom" in edge:
                new_h = max(min_h, g.height() + delta.y())
            if "left" in edge and new_w == min_w:
                new_x = g.x() + g.width() - min_w
            if "top" in edge and new_h == min_h:
                new_y = g.y() + g.height() - min_h

            self.setGeometry(new_x, new_y, new_w, new_h)
        else:
            edge = self._detect_edge(event.pos())
            self.setCursor(self._EDGE_CURSORS.get(edge, Qt.ArrowCursor))

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._resizing = False
        self._edge = None
        self._resize_start_pos = None
        self._resize_start_geom = None
        self.setCursor(Qt.ArrowCursor)
        self._save_size()

    # ================================================================
    # 布局调整
    # ================================================================

    def resizeEvent(self, event: QResizeEvent) -> None:
        """窗口尺寸变化时更新内部布局。"""
        super().resizeEvent(event)
        # 更新 toast 位置
        self._toast_label.setGeometry(0, 0, self.width(), self.height())
        self._save_size()

    # ================================================================
    # 保存
    # ================================================================

    def _save_size(self) -> None:
        """保存尺寸到配置。"""
        if self._config:
            self._config.set("result_box", "width", self.width())
            self._config.set("result_box", "height", self.height())

    def _on_user_input_fit(self, text: str) -> None:
        """用户手动输入时：实时添加千位分隔符 + 贴合字号。
        支持括号转负数: (123.12) → -123.12
        修正误识别小数点: 1.234.56 → 1,234.56
        """
        # 去掉可能已有的逗号再重新格式化
        raw = text.replace(",", "")
        raw = self._convert_parentheses_to_negative(raw)
        filtered = self._filter_numeric(raw)
        filtered = self._fix_decimal_points(filtered)
        formatted = self._add_thousand_separator(filtered)
        if formatted != text:
            # 计算光标新位置
            old_pos = self._edit.cursorPosition()
            # 统计光标之前有多少逗号
            commas_before = text[:old_pos].count(",")
            new_commas_before = formatted[:old_pos].count(",") if old_pos <= len(formatted) else formatted.count(",")
            new_pos = old_pos + (new_commas_before - commas_before)
            new_pos = max(0, min(new_pos, len(formatted)))

            self._edit.blockSignals(True)
            self._edit.setText(formatted)
            self._edit.setCursorPosition(new_pos)
            self._edit.blockSignals(False)
            self._edit._highlighter.rehighlight()
        if self._fit_to_box and formatted:
            self._auto_fit_font(formatted)

    def _on_text_changed(self, text: str) -> None:
        """文本变化时发射信号。"""
        self.text_changed.emit(text)

    # ================================================================
    # 公共 API
    # ================================================================

    def get_geometry(self) -> Tuple[int, int, int, int]:
        """返回 (x, y, width, height)。"""
        g = self.geometry()
        return (g.x(), g.y(), g.width(), g.height())

    def set_opacity(self, opacity: int) -> None:
        """设置窗口不透明度 (0-100)。"""
        self._opacity = max(0, min(100, opacity))
        self.setWindowOpacity(self._opacity / 100.0)

    @property
    def opacity(self) -> int:
        return self._opacity

    def set_always_on_top(self, enabled: bool) -> None:
        """设置窗口置顶，与识别框同步。

        Args:
            enabled: True = 置顶, False = 取消置顶。
        """
        if self._always_on_top == enabled:
            return
        self._always_on_top = enabled
        geometry = self.geometry()
        self.hide()
        flags = self.windowFlags()
        if enabled:
            flags |= Qt.WindowStaysOnTopHint
        else:
            flags &= ~Qt.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setGeometry(geometry)
        self.show()

    @property
    def is_always_on_top(self) -> bool:
        return self._always_on_top


# ============================================================
# 便捷函数
# ============================================================

def create_result_box(config_manager=None):
    """创建并返回一个配置好的 ResultBox 实例。"""
    box = ResultBox(config_manager=config_manager)
    return box
