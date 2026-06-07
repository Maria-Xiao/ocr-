"""
M2: OCR 引擎模块

负责屏幕区域截图、图像预处理、OCR 识别。
支持 Tesseract 引擎（默认），预留 PaddleOCR 扩展接口。

核心职责:
  - 截取屏幕指定区域（PIL ImageGrab）
  - 图像预处理（灰度化、对比度增强、二值化、放大）
  - 调用 Tesseract OCR 识别文本
  - 错误处理：引擎不可用时返回明确错误信息

依赖:
  - pytesseract (pip install pytesseract)
  - Tesseract OCR (https://github.com/UB-Mannheim/tesseract/wiki 下载安装)
  - Pillow (随 pytesseract 安装)
"""

import logging
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Dict, Optional, Tuple

import pytesseract
from PIL import Image, ImageEnhance, ImageFilter

# ---- Pillow 版本兼容 ----
# Image.Resampling 在 Pillow >= 10.0 中引入，旧版用 Image.BICUBIC
try:
    _BICUBIC = Image.Resampling.BICUBIC
except AttributeError:
    _BICUBIC = Image.BICUBIC  # type: ignore[attr-defined]

# ---- 日志 ----
logger = logging.getLogger(__name__)


# ============================================================
# Tesseract 路径检测
# ============================================================

# Windows 常见安装路径
_TESSERACT_CANDIDATE_PATHS = [
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe"),
    os.path.expandvars(r"%LOCALAPPDATA%\Tesseract-OCR\tesseract.exe"),
]

# 项目内便携版（开发模式）
_TESSERACT_CANDIDATE_PATHS.insert(0, str(
    Path(__file__).parent / "tesseract_portable" / "tesseract.exe"
))

# PyInstaller onedir 打包路径
import sys as _sys
if getattr(_sys, 'frozen', False):
    _exe_dir = Path(_sys.executable).parent
    _TESSERACT_CANDIDATE_PATHS.insert(0, str(
        _exe_dir / "_internal" / "tesseract_portable" / "tesseract.exe"
    ))

# Conda 环境候选路径
for _conda_root in [
    os.path.expandvars(r"%USERPROFILE%\anaconda3"),
    os.path.expandvars(r"%USERPROFILE%\miniconda3"),
    r"C:\ProgramData\anaconda3",
    r"D:\anaconda3",
]:
    if os.path.isdir(_conda_root):
        _TESSERACT_CANDIDATE_PATHS.append(
            os.path.join(_conda_root, "Library", "bin", "tesseract.exe")
        )
        # 也检查所有 conda 环境
        _envs_dir = os.path.join(_conda_root, "envs")
        if os.path.isdir(_envs_dir):
            for _env_name in os.listdir(_envs_dir):
                _tess_path = os.path.join(_envs_dir, _env_name, "Library", "bin", "tesseract.exe")
                _TESSERACT_CANDIDATE_PATHS.append(_tess_path)


def _find_tesseract() -> Optional[str]:
    """在系统中搜索 tesseract.exe。

    Returns:
        tesseract.exe 的完整路径，未找到时返回 None。
    """
    # 1. 检查 pytesseract 是否已配置
    configured = pytesseract.pytesseract.tesseract_cmd
    if configured and Path(configured).exists():
        return configured

    # 2. 检查 PATH
    result = subprocess.run(
        ["where", "tesseract"],
        capture_output=True, text=True, shell=True
    )
    if result.returncode == 0:
        path = result.stdout.strip().split("\n")[0].strip()
        if Path(path).exists():
            return path

    # 3. 检查常见安装路径
    for candidate in _TESSERACT_CANDIDATE_PATHS:
        if Path(candidate).exists():
            return candidate

    return None


def _find_tessdata(tesseract_path: str) -> Optional[str]:
    """根据 tesseract.exe 路径推断 tessdata 目录。

    Args:
        tesseract_path: tesseract.exe 的完整路径。

    Returns:
        tessdata 目录路径，未找到返回 None。
    """
    exe_dir = Path(tesseract_path).parent

    # 标准布局: tessdata 与 tesseract.exe 同级或上级
    candidates = [
        exe_dir / "tessdata",                            # 便携版：tesseract_portable/tessdata
        exe_dir.parent / "tessdata",
        exe_dir.parent.parent / "share" / "tessdata",    # conda: env/share/tessdata
        exe_dir.parent / "share" / "tessdata",           # conda: env/Library/share/tessdata
    ]
    for c in candidates:
        # 不仅检查目录存在，还需包含 .traineddata 文件
        if c.is_dir() and any(c.glob("*.traineddata")):
            return str(c)
    return None


def _auto_configure_tesseract() -> bool:
    """自动检测并配置 Tesseract 路径和数据目录。

    Returns:
        True 如果找到并配置成功。
    """
    tesseract_path = _find_tesseract()
    if tesseract_path:
        pytesseract.pytesseract.tesseract_cmd = tesseract_path
        # 设置 TESSDATA_PREFIX
        tessdata = _find_tessdata(tesseract_path)
        if tessdata and "TESSDATA_PREFIX" not in os.environ:
            os.environ["TESSDATA_PREFIX"] = tessdata
            logger.info("TESSDATA_PREFIX set to: %s", tessdata)
        elif tessdata:
            logger.info("TESSDATA_PREFIX already set: %s", os.environ["TESSDATA_PREFIX"])
        logger.info("Tesseract found at: %s", tesseract_path)
        return True
    logger.warning("Tesseract not found on this system.")
    return False


# ============================================================
# OCR 结果
# ============================================================

class OCRResult:
    """OCR 识别结果。"""

    def __init__(self, text: str, confidence: float = 0.0,
                 engine: str = "", preprocess_time_ms: float = 0,
                 ocr_time_ms: float = 0):
        self.text = text.strip() if text else ""
        self.confidence = confidence
        self.engine = engine
        self.preprocess_time_ms = preprocess_time_ms
        self.ocr_time_ms = ocr_time_ms
        self.total_time_ms = preprocess_time_ms + ocr_time_ms

    @property
    def has_text(self) -> bool:
        """是否识别到有效文本。"""
        return len(self.text) > 0

    def __repr__(self) -> str:
        return (f"OCRResult(text={self.text!r}, confidence={self.confidence:.0%}, "
                f"engine={self.engine}, {self.total_time_ms:.0f}ms)")


# ============================================================
# 图像预处理
# ============================================================

class ImagePreprocessor:
    """OCR 图像预处理流水线。

    针对财务数字优化:
      - 放大: 小字体数字在低分辨率截图中难以识别，放大 2-3 倍
      - 灰度化: 去除颜色噪声
      - 对比度增强: 拉大文字与背景差距
      - 锐化: 增强边缘
      - 二值化: 转为纯黑白（可选）
    """

    # 财务数字可能包含的字符
    FINANCIAL_CHAR_PATTERN = re.compile(r"[\d.,+\-¥$€£%() ]+")

    def __init__(self, scale_factor: float = 2.5, contrast_factor: float = 2.0,
                 sharpen: bool = True, binarize: bool = True,
                 threshold: int = 127):
        """
        Args:
            scale_factor: 放大倍数（1.0 = 不变，推荐 2.0-3.0）
            contrast_factor: 对比度增强倍数（1.0 = 不变）
            sharpen: 是否锐化
            binarize: 是否二值化
            threshold: 二值化阈值（0-255）
        """
        self.scale_factor = scale_factor
        self.contrast_factor = contrast_factor
        self.sharpen = sharpen
        self.binarize = binarize
        self.threshold = threshold

    def process(self, image: Image.Image) -> Image.Image:
        """执行完整的预处理流水线。

        Args:
            image: PIL Image 对象（RGB/RGBA/L）。

        Returns:
            处理后的 PIL Image（模式 L，即灰度）。
        """
        # 1. 转为灰度
        if image.mode not in ("L",):
            image = image.convert("L")

        # 2. 放大（双三次插值）
        if self.scale_factor != 1.0:
            w, h = image.size
            new_size = (int(w * self.scale_factor), int(h * self.scale_factor))
            image = image.resize(new_size, _BICUBIC)

        # 3. 对比度增强
        if self.contrast_factor != 1.0:
            image = ImageEnhance.Contrast(image).enhance(self.contrast_factor)

        # 4. 锐化
        if self.sharpen:
            image = image.filter(ImageFilter.SHARPEN)

        # 5. 二值化
        if self.binarize:
            image = image.point(lambda x: 255 if x > self.threshold else 0, "L")

        return image

    @staticmethod
    def clean_financial_text(text: str) -> str:
        """清理 OCR 结果，针对财务数字优化。

        - 去除表格边框字符: |
        - 去除首尾空白和杂项符号
        - 保留: 数字、小数点、逗号、负号、百分号、货币符号
        """
        if not text:
            return ""
        # 去除表格分隔符
        text = text.replace("|", "")
        # 去除首尾空白
        text = text.strip()
        # 压缩多余空格
        import re
        text = re.sub(r"\s+", " ", text)
        return text


# ============================================================
# OCR 引擎
# ============================================================

class OCREngine:
    """OCR 引擎封装。

    负责:
      - 引擎初始化与可用性检查
      - 屏幕区域捕获
      - 图像预处理 + OCR 识别
      - 引擎切换

    用法:
        engine = OCREngine(config_manager)
        if engine.is_available:
            result = engine.capture_and_recognize(x, y, w, h)
            if result.has_text:
                print(result.text)
    """

    # Tesseract PSM 模式:
    #   6 = 假定一个统一的文本块
    #   7 = 将图像视为单行文本
    #   8 = 将图像视为单个单词
    #   13 = 原始行，将图像视为单行文本（不进行版面分析）
    _TESSERACT_PSM = "7"

    # OCR 引擎配置（允许的字符白名单）
    _TESSERACT_CHAR_WHITELIST = (
        "0123456789"
        ".,+-*/=()"
        "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
        "abcdefghijklmnopqrstuvwxyz"
        "¥$€£% "
    )

    def __init__(self, config_manager=None):
        """
        Args:
            config_manager: ConfigManager 实例（可选），用于读取引擎偏好。
        """
        self._config = config_manager
        self._available = False
        self._engine_name = "Tesseract"
        self._preprocessor = ImagePreprocessor()
        self._init_engine()

    def _init_engine(self) -> None:
        """初始化 OCR 引擎。"""
        # 自动检测 Tesseract
        if not _auto_configure_tesseract():
            self._available = False
            logger.warning(
                "Tesseract OCR not found. "
                "Download from: https://github.com/UB-Mannheim/tesseract/wiki"
            )
            return

        # 验证 Tesseract 可用
        try:
            version = pytesseract.get_tesseract_version()
            logger.info("Tesseract version: %s", version)
            self._available = True
        except Exception as e:
            self._available = False
            logger.error("Tesseract found but failed to run: %s", e)

    # ---- 公共属性 ----

    @property
    def is_available(self) -> bool:
        """OCR 引擎是否可用。"""
        return self._available

    @property
    def engine_name(self) -> str:
        return self._engine_name

    @property
    def preprocessor(self) -> ImagePreprocessor:
        """获取预处理实例，用于调整预处理参数。"""
        return self._preprocessor

    # ---- 核心识别 ----

    def recognize_from_image(self, image: Image.Image) -> OCRResult:
        """对 PIL Image 执行 OCR 识别。

        Args:
            image: 要识别的图像（RGB/RGBA/L）。

        Returns:
            OCRResult，包含识别文本和置信度。
        """
        import time

        if not self._available:
            return OCRResult(
                text="",
                confidence=0.0,
                engine=self._engine_name,
            )

        t0 = time.time()
        try:
            processed = self._preprocessor.process(image)
        except Exception as e:
            logger.error("Image preprocessing failed: %s", e)
            return OCRResult(text="", confidence=0.0, engine=self._engine_name)
        t1 = time.time()

        try:
            # pytesseract 调用
            ocr_data = pytesseract.image_to_data(
                processed,
                lang="eng",                    # 英文（数字）优先
                config=(
                    f"--psm {self._TESSERACT_PSM}"
                ),
                output_type=pytesseract.Output.DICT,
            )
        except Exception as e:
            logger.error("Tesseract OCR failed: %s", e)
            return OCRResult(
                text="",
                confidence=0.0,
                engine=self._engine_name,
                preprocess_time_ms=(t1 - t0) * 1000,
            )
        t2 = time.time()

        # 聚合所有识别文本
        texts = []
        confidences = []
        for i in range(len(ocr_data["text"])):
            text = ocr_data["text"][i].strip()
            conf = int(ocr_data["conf"][i]) if ocr_data["conf"][i] != "-1" else 0
            if text:
                texts.append(text)
                confidences.append(conf)

        combined_text = " ".join(texts)
        combined_text = ImagePreprocessor.clean_financial_text(combined_text)
        avg_confidence = (
            sum(confidences) / len(confidences) if confidences else 0.0
        ) / 100.0  # 归一化到 [0, 1]

        return OCRResult(
            text=combined_text,
            confidence=avg_confidence,
            engine=self._engine_name,
            preprocess_time_ms=(t1 - t0) * 1000,
            ocr_time_ms=(t2 - t1) * 1000,
        )

    def capture_and_recognize(self, x: int, y: int, width: int, height: int) -> OCRResult:
        """截取屏幕区域并 OCR 识别。

        Args:
            x, y: 屏幕左上角坐标。
            width, height: 区域尺寸。

        Returns:
            OCRResult。
        """
        import time

        if not self._available:
            return OCRResult(text="", confidence=0.0, engine=self._engine_name)

        if width <= 0 or height <= 0:
            return OCRResult(text="", confidence=0.0, engine=self._engine_name)

        # 截取屏幕
        try:
            image = ImageGrabber.grab(x, y, width, height)
        except Exception as e:
            logger.error("Screen capture failed: %s", e)
            return OCRResult(text="", confidence=0.0, engine=self._engine_name)

        # 识别
        return self.recognize_from_image(image)

    # ---- 引擎切换 ----

    def switch_engine(self, engine_name: str) -> bool:
        """切换 OCR 引擎。

        Args:
            engine_name: "Tesseract" 或 "PaddleOCR"。

        Returns:
            切换是否成功。
        """
        if engine_name == "Tesseract":
            self._engine_name = "Tesseract"
            self._init_engine()
            return self._available
        elif engine_name == "PaddleOCR":
            # 预留接口，PaddleOCR 暂未实现
            logger.warning("PaddleOCR engine not implemented yet.")
            return False
        else:
            logger.error("Unknown OCR engine: %s", engine_name)
            return False

    # ---- 状态 ----

    def get_status(self) -> Dict:
        """返回引擎状态信息（用于诊断/关于页面）。"""
        return {
            "engine": self._engine_name,
            "available": self._available,
            "tesseract_path": pytesseract.pytesseract.tesseract_cmd,
            "tesseract_version": (
                str(pytesseract.get_tesseract_version())
                if self._available else "N/A"
            ),
            "preprocessing": {
                "scale_factor": self._preprocessor.scale_factor,
                "contrast_factor": self._preprocessor.contrast_factor,
                "sharpen": self._preprocessor.sharpen,
                "binarize": self._preprocessor.binarize,
                "threshold": self._preprocessor.threshold,
            },
        }


# ============================================================
# 屏幕捕获工具
# ============================================================

class ImageGrabber:
    """屏幕区域截图工具。

    封装 PIL ImageGrab，提供平台适配和错误处理。
    """

    @staticmethod
    def grab(x: int, y: int, width: int, height: int) -> Image.Image:
        """截取屏幕指定区域。

        Args:
            x, y: 左上角坐标（屏幕像素）。
            width, height: 区域宽高。

        Returns:
            RGB PIL Image。

        Raises:
            ValueError: 坐标或尺寸无效。
            OSError: 截图失败（权限、显示驱动等）。
        """
        if width <= 0 or height <= 0:
            raise ValueError(f"Invalid dimensions: {width}x{height}")

        # 计算 bbox: (left, top, right, bottom)
        bbox = (x, y, x + width, y + height)

        try:
            image = Image.ImageGrabber.grab(bbox=bbox)  # type: ignore[attr-defined]
        except AttributeError:
            # 某些 Pillow 版本的 API 路径不同
            from PIL import ImageGrab as IG
            image = IG.grab(bbox=bbox)

        if image is None:
            raise OSError("Screen capture returned None.")

        return image

    @staticmethod
    def get_screen_size() -> Tuple[int, int]:
        """获取主屏幕分辨率。"""
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
        w = root.winfo_screenwidth()
        h = root.winfo_screenheight()
        root.destroy()
        return w, h


# ============================================================
# 模块级便捷函数
# ============================================================

# 模块初始化时自动检测
_tesseract_path = _find_tesseract()
if _tesseract_path:
    pytesseract.pytesseract.tesseract_cmd = _tesseract_path


def is_tesseract_available() -> bool:
    """检查 Tesseract 是否可用（便捷函数）。"""
    return _find_tesseract() is not None


def get_tesseract_info() -> Dict:
    """获取 Tesseract 信息（便捷函数）。"""
    path = _find_tesseract()
    info = {
        "found": path is not None,
        "path": path or "N/A",
        "version": "N/A",
    }
    if path:
        pytesseract.pytesseract.tesseract_cmd = path
        try:
            info["version"] = str(pytesseract.get_tesseract_version())
        except Exception:
            pass
    return info
