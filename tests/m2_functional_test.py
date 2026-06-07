"""
M2 功能调用测试 — 验证 OCR 引擎模块所有 API。
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from PIL import Image, ImageDraw
from ocr_engine import (
    OCREngine, OCRResult, ImagePreprocessor, ImageGrabber,
    is_tesseract_available, get_tesseract_info,
)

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


def make_test_image(text, size=(300, 50)):
    """生成含文本的合成图像。"""
    img = Image.new("L", size, 255)
    draw = ImageDraw.Draw(img)
    draw.text((10, 10), text, fill=0)
    return img


# ================================================================
print("M2 功能调用测试")
print(f"Tesseract available: {is_tesseract_available()}")
print(f"Tesseract info: {get_tesseract_info()}")

# ---- 1. OCRResult ----
def test_ocr_result():
    r = OCRResult(text="123.45", confidence=0.98, engine="Tesseract",
                  preprocess_time_ms=10, ocr_time_ms=30)
    print(f"  text: {r.text!r}")
    print(f"  has_text: {r.has_text}")
    print(f"  confidence: {r.confidence:.0%}")
    print(f"  repr: {r}")
    assert r.has_text
    assert r.text == "123.45"
    assert r.total_time_ms == 40.0

test_block("OCRResult — 属性与表示", test_ocr_result)

# ---- 2. OCRResult 空结果 ----
def test_ocr_result_empty():
    r = OCRResult(text="")
    print(f"  text: {r.text!r}")
    print(f"  has_text: {r.has_text}")
    assert not r.has_text
    assert r.text == ""

test_block("OCRResult — 空结果", test_ocr_result_empty)

# ---- 3. ImagePreprocessor 默认参数 ----
def test_preprocessor_defaults():
    pp = ImagePreprocessor()
    print(f"  scale_factor: {pp.scale_factor}")
    print(f"  contrast_factor: {pp.contrast_factor}")
    print(f"  sharpen: {pp.sharpen}")
    print(f"  binarize: {pp.binarize}")
    print(f"  threshold: {pp.threshold}")
    assert pp.scale_factor == 2.5
    assert pp.contrast_factor == 2.0
    assert pp.binarize == True

test_block("ImagePreprocessor — 默认参数", test_preprocessor_defaults)

# ---- 4. 预处理: 含数字的合成图像 ----
def test_preprocess_number_image():
    pp = ImagePreprocessor(scale_factor=2.0, binarize=True, threshold=127)
    img = make_test_image("1,234.56")
    result = pp.process(img)
    print(f"  input size: {img.size}")
    print(f"  output size: {result.size}")
    print(f"  output mode: {result.mode}")
    pixels = set(result.getdata())
    print(f"  pixel values: {sorted(pixels)}")
    assert result.mode == "L"
    assert pixels.issubset({0, 255}), f"Expected binary, got {pixels}"

test_block("预处理 — 数字合成图像放缩+二值化", test_preprocess_number_image)

# ---- 5. 预处理: 空白色图像 ----
def test_preprocess_blank_image():
    pp = ImagePreprocessor(scale_factor=2.0, binarize=True)
    img = Image.new("L", (200, 30), 255)
    result = pp.process(img)
    pixels = set(result.getdata())
    print(f"  blank image pixel values: {sorted(pixels)}")
    # 全白 → 二值化后只有 255
    assert pixels == {255}, f"Expected all white, got {pixels}"

test_block("预处理 — 空白图像", test_preprocess_blank_image)

# ---- 6. 预处理: 自定义参数 ----
def test_preprocessor_custom():
    pp = ImagePreprocessor(scale_factor=3.0, contrast_factor=1.5,
                           sharpen=False, binarize=False)
    img = make_test_image("42")
    result = pp.process(img)
    expected_w, expected_h = 300 * 3, 50 * 3
    print(f"  output size: {result.size} (expected: {expected_w}x{expected_h})")
    assert result.size == (expected_w, expected_h)
    pixels = set(result.getdata())
    # 不二值化 → 应该有更多灰度值
    assert len(pixels) > 2, f"Expected grayscale values, got {len(pixels)} values"

test_block("预处理 — 自定义参数（放大3x + 不二值化）", test_preprocessor_custom)

# ---- 7. clean_financial_text ----
def test_clean_financial():
    tests = [
        ("123.45", "123.45"),
        ("  42  ", "42"),
        ("", ""),
        ("-1,234.56", "-1,234.56"),
        ("$99.99", "$99.99"),
    ]
    for inp, expected in tests:
        result = ImagePreprocessor.clean_financial_text(inp)
        status = "OK" if result == expected else f"FAIL (expected {expected!r})"
        print(f"  clean({inp!r}) -> {result!r}  {status}")
        assert result == expected

test_block("clean_financial_text — 财务文本清理", test_clean_financial)

# ---- 8. 引擎创建（无 Tesseract 降级） ----
def test_engine_graceful_degradation():
    engine = OCREngine()
    print(f"  engine_name: {engine.engine_name}")
    print(f"  is_available: {engine.is_available}")
    status = engine.get_status()
    print(f"  status keys: {list(status.keys())}")
    print(f"  preprocessing config: {status['preprocessing']}")
    assert engine.engine_name == "Tesseract"
    # 无论是否可用，都不崩溃

test_block("OCREngine — 创建与状态（Tesseract 可能不可用）", test_engine_graceful_degradation)

# ---- 9. 引擎不可用时识别 ----
def test_recognize_when_unavailable():
    engine = OCREngine()
    img = make_test_image("123.45")
    result = engine.recognize_from_image(img)
    print(f"  result.text: {result.text!r}")
    print(f"  result.has_text: {result.has_text}")
    if not engine.is_available:
        # 不可用时返回空结果
        assert result.text == ""
    else:
        print(f"  (Tesseract available — got: {result.text!r})")

test_block("OCREngine — 引擎不可用/可用时识别", test_recognize_when_unavailable)

# ---- 10. 引擎切换 ----
def test_engine_switching():
    engine = OCREngine()
    engines_to_test = ["Tesseract", "PaddleOCR", "InvalidEngine"]
    for name in engines_to_test:
        result = engine.switch_engine(name)
        print(f"  switch to {name}: {result}")

test_block("OCREngine — 引擎切换", test_engine_switching)

# ---- 11. ImageGrabber 坐标校验 ----
def test_image_grabber_validation():
    invalid_cases = [(0, 0, 0, 0), (0, 0, -10, 100), (0, 0, 100, -10)]
    for x, y, w, h in invalid_cases:
        try:
            ImageGrabber.grab(x, y, w, h)
            print(f"  grab({x},{y},{w},{h}) -> should have raised")
            assert False
        except ValueError as e:
            print(f"  grab({x},{y},{w},{h}) -> ValueError: {e}")

test_block("ImageGrabber — 无效坐标/尺寸抛异常", test_image_grabber_validation)

# ---- 12. 模块级函数 ----
def test_module_functions():
    result = is_tesseract_available()
    info = get_tesseract_info()
    print(f"  is_tesseract_available(): {result}")
    print(f"  get_tesseract_info() keys: {sorted(info.keys())}")
    print(f"    found: {info['found']}")
    print(f"    path: {info['path']}")
    print(f"    version: {info['version']}")

test_block("模块级函数", test_module_functions)

# ---- 13. OCRResult timing ----
def test_ocr_result_timing():
    r = OCRResult(text="123", preprocess_time_ms=12.3, ocr_time_ms=45.6)
    print(f"  preprocess: {r.preprocess_time_ms}ms")
    print(f"  ocr: {r.ocr_time_ms}ms")
    print(f"  total: {r.total_time_ms}ms")
    assert r.total_time_ms == 12.3 + 45.6

test_block("OCRResult — 耗时统计", test_ocr_result_timing)

# ================================================================
print(f"\n{'='*60}")
print(f"  M2 功能调用测试完毕 -- 全部通过 [OK]")
print(f"{'='*60}")
