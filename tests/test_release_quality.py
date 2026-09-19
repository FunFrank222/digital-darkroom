from pathlib import Path

import cv2
import numpy as np
import pytest

from photo_editor.advanced.dehaze import dehaze
from photo_editor.advanced.face import FaceDetector, FaceModelError, beautify_faces
from photo_editor.advanced.watermark import add_watermark
from photo_editor.operations.basic import apply_adjustments, apply_color, apply_detail


@pytest.mark.parametrize("shape", [(1, 1, 3), (9, 13, 3), (12, 8, 4)])
def test_zero_strength_operations_are_exact_identities(shape) -> None:
    pixels = np.random.default_rng(10).integers(0, 256, shape, dtype=np.uint8)
    assert np.array_equal(apply_adjustments(pixels), pixels)
    assert np.array_equal(apply_color(pixels), pixels)
    assert np.array_equal(apply_detail(pixels), pixels)
    assert np.array_equal(dehaze(pixels, strength=0), pixels)
    assert np.array_equal(beautify_faces(pixels, [], smooth=70), pixels)


def test_extreme_adjustments_keep_valid_uint8_output() -> None:
    pixels = np.random.default_rng(11).integers(0, 256, (48, 64, 3), dtype=np.uint8)
    result = apply_adjustments(
        pixels,
        brightness=100,
        exposure=30,
        contrast=100,
        saturation=100,
        light=100,
        curve_points=[[0, 255], [255, 0]],
    )
    assert result.shape == pixels.shape
    assert result.dtype == np.uint8
    assert 0 <= int(result.min()) <= int(result.max()) <= 255


def test_watermark_with_missing_png_falls_back_to_text() -> None:
    pixels = np.full((120, 180, 3), 90, dtype=np.uint8)
    result = add_watermark(pixels, text="DSP", image_path="Z:/missing/logo.png")
    assert result.shape == pixels.shape
    assert np.any(result != pixels)


def test_beauty_never_changes_pixels_outside_face_box() -> None:
    pixels = np.random.default_rng(12).integers(0, 256, (160, 220, 3), dtype=np.uint8)
    box = [40, 35, 90, 100]
    result = beautify_faces(pixels, [box], smooth=100, brighten=20)
    outside = np.ones(pixels.shape[:2], dtype=bool)
    x, y, width, height = box
    outside[y : y + height, x : x + width] = False
    assert np.array_equal(result[outside], pixels[outside])


def test_face_detector_reports_missing_model(tmp_path: Path) -> None:
    detector = FaceDetector(tmp_path / "missing.onnx")
    with pytest.raises(FaceModelError, match="缺少人脸检测模型"):
        detector.detect(np.zeros((80, 80, 3), dtype=np.uint8))


def test_unicode_png_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "质量验收图像.png"
    source = np.random.default_rng(13).integers(0, 256, (64, 96, 4), dtype=np.uint8)
    ok, encoded = cv2.imencode(".png", cv2.cvtColor(source, cv2.COLOR_RGBA2BGRA))
    assert ok
    encoded.tofile(path)
    decoded = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
    restored = cv2.cvtColor(decoded, cv2.COLOR_BGRA2RGBA)
    assert np.array_equal(restored, source)
