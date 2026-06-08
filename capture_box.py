"""
M3: 识别框模块（Capture Box）

顶部实体标题栏 "识别OCR" + 下方透明红色边框捕捉区域。
功能:
  - 标题栏拖拽移动（主要拖拽方式）
  - 右下角手柄缩放
  - 窗口置顶切换
  - 齿轮设置按钮
  - 任务栏图标
  - 位置/尺寸变化信号（供显示框跟随）

依赖: PyQt5, config_manager (可选)
"""

from typing import Optional, Tuple

from PyQt5.QtCore import (
    Qt, QPoint, QRect, pyqtSignal,
)
from PyQt5.QtGui import (
    QPainter, QPen, QBrush, QColor, QPolygon, QFont,
    QMouseEvent, QPaintEvent, QResizeEvent, QMoveEvent,
)
from PyQt5.QtWidgets import (
    QWidget, QPushButton, QApplication, QLabel,
)


# ============================================================
# 常量
# ============================================================
TITLE_BAR_HEIGHT = 36
# --- VS Code 暗色风格 ---
TITLE_BAR_COLOR = QColor(50, 50, 51)          # #323233 标题栏
TITLE_BAR_COLOR_BOTTOM = QColor(45, 45, 46)   # 微渐变
TITLE_TEXT_COLOR = QColor(204, 204, 204)        # #cccccc 文字
BORDER_COLOR = QColor(0, 122, 204)              # #007acc 蓝色边框
BORDER_GLOW_COLOR = QColor(0, 122, 204, 30)     # 微发光
BORDER_WIDTH = 2
CAPTURE_BG_COLOR = QColor(0, 0, 0, 25)         # 暗遮罩
DEFAULT_WIDTH = 200
DEFAULT_HEIGHT = TITLE_BAR_HEIGHT + 30     # 标题栏 + 捕捉区
MIN_WIDTH = 80
MIN_HEIGHT = TITLE_BAR_HEIGHT + 10
RESIZE_HANDLE_SIZE = 12
RESIZE_HIT_AREA = 20
EDGE_MARGIN = 6    # 边缘拖拽缩放的触发距离
BTN_SIZE = 30
BTN_MARGIN = 6


# ============================================================
# 识别框
# ============================================================

class CaptureBox(QWidget):
    """识别框 — 实体标题栏 + 透明红色边框捕捉区。

    信号:
        geometry_changed(x, y, w, h): 位置或尺寸变化时发射。
        settings_requested(): 点击齿轮按钮时发射。
    """

    geometry_changed = pyqtSignal(int, int, int, int)
    settings_requested = pyqtSignal()
    close_requested = pyqtSignal()
    always_on_top_changed = pyqtSignal(bool)

    def __init__(self, config_manager=None, hotkey_manager=None, parent=None):
        super().__init__(parent)
        self._config = config_manager
        self._hotkey_manager = hotkey_manager
        self._dragging = False
        self._resizing = False
        self._drag_offset: Optional[QPoint] = None
        self._resize_start_pos: Optional[QPoint] = None
        self._resize_start_geom: Optional[QRect] = None
        self._always_on_top = False

        self._setup_window()
        self._create_title_bar()
        self._create_buttons()
        self._load_geometry()

    # ================================================================
    # 窗口初始化
    # ================================================================

    def _setup_window(self) -> None:
        """配置无边框窗口，任务栏可见。"""
        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.Window           # 显示在任务栏
            | Qt.WindowStaysOnTopHint
            | Qt.NoDropShadowWindowHint
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self.setMinimumSize(MIN_WIDTH, MIN_HEIGHT)

    # ================================================================
    # 标题栏
    # ================================================================

    def _create_title_bar(self) -> None:
        """创建实体标题栏标签。"""
        self._title_label = QLabel(" 识别OCR", self)
        self._title_label.setFixedHeight(TITLE_BAR_HEIGHT)
        self._title_label.setStyleSheet(
            f"background-color: transparent; "
            f"color: {TITLE_TEXT_COLOR.name()}; "
            f"font-size: 12px; "
            f"border-top-left-radius: 3px; border-top-right-radius: 3px;"
            f"padding-left: 14px;"
        )
        self._title_label.setCursor(Qt.SizeAllCursor)
        self._title_label.setMouseTracking(True)

    def _reposition_title(self) -> None:
        """根据窗口宽度重新定位标题栏。"""
        self._title_label.setGeometry(0, 0, self.width(), TITLE_BAR_HEIGHT)

    # ================================================================
    # 按钮（放在标题栏右侧）
    # ================================================================

    def _create_buttons(self) -> None:
        """创建置顶按钮和齿轮按钮，放在标题栏上。"""
        self._pin_btn = QPushButton(self)
        self._pin_btn.setFixedSize(BTN_SIZE, BTN_SIZE)
        self._pin_btn.setText("↑")
        self._pin_btn.setToolTip("窗口置顶")
        self._pin_btn.setStyleSheet(self._btn_style())
        self._pin_btn.setCursor(Qt.PointingHandCursor)
        self._pin_btn.clicked.connect(self._toggle_always_on_top)

        self._gear_btn = QPushButton(self)
        self._gear_btn.setFixedSize(BTN_SIZE, BTN_SIZE)
        self._gear_btn.setText("⚙")
        self._gear_btn.setToolTip("设置")
        self._gear_btn.setStyleSheet(self._btn_style())
        self._gear_btn.setCursor(Qt.PointingHandCursor)
        self._gear_btn.clicked.connect(self.settings_requested.emit)

        # 关闭按钮
        self._close_btn = QPushButton(self)
        self._close_btn.setFixedSize(BTN_SIZE, BTN_SIZE)
        self._close_btn.setText("✕")
        self._close_btn.setToolTip("关闭")
        self._close_btn.setStyleSheet(self._btn_style() + """
            QPushButton:hover {
                background: rgba(244, 71, 71, 0.2);
                color: #f44747;
            }
        """)
        self._close_btn.setCursor(Qt.PointingHandCursor)
        self._close_btn.clicked.connect(self.close_requested.emit)

        self._reposition_buttons()

    def _btn_style(self) -> str:
        return """
            QPushButton {
                background: transparent;
                color: #858585;
                border: none;
                border-radius: 4px;
                font-size: 17px;
                font-weight: bold;
            }
            QPushButton:hover {
                background: rgba(255, 255, 255, 0.08);
                color: #cccccc;
            }
        """

    def _reposition_buttons(self) -> None:
        """按钮定位在标题栏右上角: [置顶] [设置] [关闭]。"""
        w = self.width()
        y = (TITLE_BAR_HEIGHT - BTN_SIZE) // 2
        close_x = w - BTN_SIZE - BTN_MARGIN
        gear_x = close_x - BTN_SIZE - BTN_MARGIN
        pin_x = gear_x - BTN_SIZE - BTN_MARGIN
        self._close_btn.move(close_x, y)
        self._gear_btn.move(gear_x, y)
        self._pin_btn.move(pin_x, y)

    # ================================================================
    # 几何加载 / 保存
    # ================================================================

    def _load_geometry(self) -> None:
        if self._config:
            x = self._config.get("capture_box", "x")
            y = self._config.get("capture_box", "y")
            w = self._config.get("capture_box", "width") or DEFAULT_WIDTH
            h = self._config.get("capture_box", "height") or DEFAULT_HEIGHT

            if x is not None and y is not None:
                self.setGeometry(x, y, w, h)
            else:
                self._center_on_screen(w, h)

            always_on_top = self._config.get("always_on_top")
            if always_on_top:
                self.set_always_on_top(True)
        else:
            self._center_on_screen(DEFAULT_WIDTH, DEFAULT_HEIGHT)

    def _center_on_screen(self, w: int, h: int) -> None:
        screen = QApplication.primaryScreen()
        if screen:
            geom = screen.availableGeometry()
            x = (geom.width() - w) // 2
            y = (geom.height() - h) // 2
            self.setGeometry(x, y, w, h)

    def save_geometry(self) -> None:
        if self._config:
            g = self.geometry()
            self._config.set("capture_box", "x", g.x())
            self._config.set("capture_box", "y", g.y())
            self._config.set("capture_box", "width", g.width())
            self._config.set("capture_box", "height", g.height())
            self._config.set("always_on_top", self._always_on_top)

    # ================================================================
    # 绘制
    # ================================================================

    def paintEvent(self, event: QPaintEvent) -> None:
        """绘制: 标题栏 → 捕捉区遮罩 → 蓝色边框 + 手柄。"""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        r = self.rect()

        # --- 标题栏 ---
        title_rect = QRect(0, 0, r.width(), TITLE_BAR_HEIGHT)
        painter.setPen(Qt.NoPen)
        painter.setBrush(TITLE_BAR_COLOR)
        painter.drawRoundedRect(title_rect, 3, 3)

        # --- 捕捉区域遮罩 ---
        capture_rect = QRect(0, TITLE_BAR_HEIGHT,
                             r.width(), r.height() - TITLE_BAR_HEIGHT)
        painter.setBrush(CAPTURE_BG_COLOR)
        painter.setPen(Qt.NoPen)
        painter.drawRect(capture_rect)

        # --- 蓝色边框 ---
        pen = QPen(BORDER_COLOR, BORDER_WIDTH)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawRect(capture_rect.adjusted(0, 0, -1, -1))

        # --- 缩放手柄 ---
        self._draw_resize_handle(painter, r)

    def _draw_resize_handle(self, painter: QPainter, rect: QRect) -> None:
        x = rect.right() - RESIZE_HANDLE_SIZE - 1
        y = rect.bottom() - RESIZE_HANDLE_SIZE - 1
        top = rect.bottom() - 1

        painter.setBrush(BORDER_COLOR)
        painter.setPen(Qt.NoPen)

        triangle = QPolygon([
            QPoint(x, top),
            QPoint(rect.right() - 1, top),
            QPoint(rect.right() - 1, y),
        ])
        painter.drawPolygon(triangle)

    # ================================================================
    # 鼠标事件 — 拖拽（标题栏） & 缩放（边缘/右下角）
    # ================================================================

    _EDGE_CURSORS = {
        "left": Qt.SizeHorCursor, "right": Qt.SizeHorCursor,
        "top": Qt.SizeVerCursor, "bottom": Qt.SizeVerCursor,
        "topleft": Qt.SizeFDiagCursor, "bottomright": Qt.SizeFDiagCursor,
        "topright": Qt.SizeBDiagCursor, "bottomleft": Qt.SizeBDiagCursor,
    }

    def _detect_edge(self, pos: QPoint) -> str:
        """检测鼠标在窗口边缘的位置。返回 None 或 edge 名称。"""
        r = self.rect()
        on_left = pos.x() <= EDGE_MARGIN
        on_right = pos.x() >= r.width() - EDGE_MARGIN
        on_top = pos.y() <= EDGE_MARGIN
        on_bottom = pos.y() >= r.height() - EDGE_MARGIN
        # 标题栏区域不触发 top 边缘缩放
        if pos.y() < TITLE_BAR_HEIGHT:
            on_top = False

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

        # 检查缩放手柄
        if self._is_in_resize_handle(pos):
            self._resizing = True
            self._edge = "bottomright"
            self._resize_start_pos = event.globalPos()
            self._resize_start_geom = self.geometry()
            self.setCursor(Qt.SizeFDiagCursor)
            return

        # 检查边缘缩放（标题栏以下区域）
        self._edge = self._detect_edge(pos) if pos.y() >= TITLE_BAR_HEIGHT else None
        if self._edge:
            self._resizing = True
            self._resize_start_pos = event.globalPos()
            self._resize_start_geom = self.geometry()
            self.setCursor(self._EDGE_CURSORS.get(self._edge, Qt.ArrowCursor))
            return

        # 标题栏拖拽
        if pos.y() < TITLE_BAR_HEIGHT:
            self._dragging = True
            self._drag_offset = pos
            self.setCursor(Qt.SizeAllCursor)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._dragging and self._drag_offset is not None:
            self.move(event.globalPos() - self._drag_offset)
            self._emit_geometry_changed()

        elif self._resizing and self._resize_start_pos is not None:
            delta = event.globalPos() - self._resize_start_pos
            g = self._resize_start_geom
            edge = self._edge or "bottomright"
            new_x, new_y, new_w, new_h = g.x(), g.y(), g.width(), g.height()

            if "left" in edge:
                new_x = g.x() + delta.x()
                new_w = max(MIN_WIDTH, g.width() - delta.x())
            if "right" in edge:
                new_w = max(MIN_WIDTH, g.width() + delta.x())
            if "top" in edge:
                new_y = g.y() + delta.y()
                new_h = max(MIN_HEIGHT, g.height() - delta.y())
            if "bottom" in edge:
                new_h = max(MIN_HEIGHT, g.height() + delta.y())

            # 如果 left/top 被 MIN 限制，修正 x/y
            if "left" in edge and new_w == MIN_WIDTH:
                new_x = g.x() + g.width() - MIN_WIDTH
            if "top" in edge and new_h == MIN_HEIGHT:
                new_y = g.y() + g.height() - MIN_HEIGHT

            self.setGeometry(new_x, new_y, new_w, new_h)
            self._emit_geometry_changed()

        else:
            pos = event.pos()
            if self._is_in_resize_handle(pos):
                self.setCursor(Qt.SizeFDiagCursor)
            elif pos.y() >= TITLE_BAR_HEIGHT:
                edge = self._detect_edge(pos)
                self.setCursor(self._EDGE_CURSORS.get(edge, Qt.ArrowCursor))
            else:
                self.setCursor(Qt.SizeAllCursor)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._dragging = False
        self._resizing = False
        self._edge = None
        self._drag_offset = None
        self._resize_start_pos = None
        self._resize_start_geom = None
        self.setCursor(Qt.ArrowCursor)
        self.save_geometry()

    def _is_in_resize_handle(self, pos: QPoint) -> bool:
        r = self.rect()
        return (
            pos.x() > r.width() - RESIZE_HIT_AREA
            and pos.y() > r.height() - RESIZE_HIT_AREA
        )

    def _emit_geometry_changed(self) -> None:
        g = self.geometry()
        self.geometry_changed.emit(g.x(), g.y(), g.width(), g.height())

    # ================================================================
    # 置顶切换
    # ================================================================

    def _toggle_always_on_top(self) -> None:
        self.set_always_on_top(not self._always_on_top)

    def set_always_on_top(self, enabled: bool) -> None:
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

        self._update_pin_button()
        self.always_on_top_changed.emit(enabled)
        self.save_geometry()

    def _update_pin_button(self) -> None:
        if self._always_on_top:
            self._pin_btn.setStyleSheet("""
                QPushButton {
                    background: rgba(0, 122, 204, 0.2);
                    color: #4fc1ff;
                    border: 1px solid rgba(0, 122, 204, 0.4);
                    border-radius: 4px;
                    font-size: 17px;
                }
            """)
            self._pin_btn.setToolTip("取消置顶")
        else:
            self._pin_btn.setStyleSheet(self._btn_style())
            self._pin_btn.setToolTip("窗口置顶")

    @property
    def is_always_on_top(self) -> bool:
        return self._always_on_top

    # ================================================================
    # 公共 API
    # ================================================================

    def get_geometry(self) -> Tuple[int, int, int, int]:
        """返回整个窗口的 (x, y, width, height)。"""
        g = self.geometry()
        return (g.x(), g.y(), g.width(), g.height())

    def get_capture_rect(self) -> Tuple[int, int, int, int]:
        """返回实际 OCR 捕捉区域的屏幕坐标 (x, y, w, h)。
        捕捉区域 = 窗口区域减去标题栏高度。
        """
        g = self.geometry()
        cap_x = g.x()
        cap_y = g.y() + TITLE_BAR_HEIGHT
        cap_w = g.width()
        cap_h = g.height() - TITLE_BAR_HEIGHT
        return (cap_x, cap_y, cap_w, cap_h)

    def nativeEvent(self, event_type, message):
        """覆盖 QWidget.nativeEvent 捕获 WM_HOTKEY。
        委托给 HotkeyManager 处理。
        注意: message 是 sip.voidptr，需要转为 int 传递。"""
        if self._hotkey_manager:
            handled, result = self._hotkey_manager.nativeEventFilter(
                event_type, int(message)
            )
            if handled:
                return True, result
        return super().nativeEvent(event_type, message)

    def moveEvent(self, event: QMoveEvent) -> None:
        super().moveEvent(event)
        self._emit_geometry_changed()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._reposition_title()
        self._reposition_buttons()
        self._emit_geometry_changed()


# ============================================================
# 便捷函数
# ============================================================

def create_capture_box(config_manager=None):
    """创建并返回一个配置好的 CaptureBox 实例。"""
    box = CaptureBox(config_manager=config_manager)
    return box
