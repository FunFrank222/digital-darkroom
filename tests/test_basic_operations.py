from pathlib import Path

import cv2
import numpy as np

from photo_editor.core.image_document import ImageDocument
from photo_editor.operations.basic import (
    EditOperation,
    apply_adjustments,
    apply_crop,
    apply_operation,
)


def write_png(path: Path, bgr_pixels: np.ndarray) -> None:
    success, encoded = cv2.imencode(".png", bgr_pixels)
    assert success
    encoded.tofile(path)


def test_zero_adjustments_are_identity_copy() -> None:
    source = np.arange(27, dtype=np.uint8).reshape(3, 3, 3)
    result = apply_adjustments(source)
    assert np.array_equal(result, source)
    assert result is not source


def test_brightness_and_exposure_have_distinct_results() -> None:
    source = np.full((2, 2, 3), 64, dtype=np.uint8)
    brighter = apply_adjustments(source, brightness=10)
    exposed = apply_adjustments(source, exposure=10)
    assert brighter[0, 0, 0] == 90
    assert exposed[0, 0, 0] == 128


def test_negative_saturation_produces_grayscale() -> None:
    source = np.array([[[255, 40, 10]]], dtype=np.uint8)
    result = apply_adjustments(source, saturation=-100)
    assert result[0, 0, 0] == result[0, 0, 1] == result[0, 0, 2]


def test_adjustment_preserves_alpha() -> None:
    source = np.array([[[30, 60, 90, 17]]], dtype=np.uint8)
    result = apply_adjustments(source, brightness=20, saturation=30)
    assert result.shape == source.shape
    assert result[0, 0, 3] == 17


def test_rotate_and_crop_pipeline() -> None:
    source = np.arange(24, dtype=np.uint8).reshape(2, 4, 3)
    rotated = apply_operation(source, EditOperation("rotate", "左转", {"turns": 1}))
    cropped = apply_crop(rotated, x=0, y=1, width=2, height=2)
    assert rotated.shape == (4, 2, 3)
    assert cropped.shape == (2, 2, 3)


def test_document_renders_operations_and_saves_unicode_path(tmp_path: Path) -> None:
    source_path = tmp_path / "原图.png"
    write_png(source_path, np.full((8, 12, 3), (10, 20, 30), dtype=np.uint8))
    document = ImageDocument()
    document.open(source_path)
    document.add_operation(EditOperation("rotate", "左转", {"turns": 1}))
    document.add_operation(
        EditOperation("crop", "裁剪", {"x": 0, "y": 0, "width": 5, "height": 7})
    )

    rendered = document.render()
    output_path = tmp_path / "导出结果.png"
    document.save(output_path)

    assert rendered.shape == (7, 5, 3)
    assert output_path.exists()
    saved = cv2.imdecode(np.fromfile(output_path, dtype=np.uint8), cv2.IMREAD_COLOR)
    assert saved.shape[:2] == (7, 5)


def test_rgba_document_can_export_to_jpeg(tmp_path: Path) -> None:
    source_path = tmp_path / "透明原图.png"
    rgba = np.zeros((4, 6, 4), dtype=np.uint8)
    rgba[:, :, :3] = (120, 80, 40)
    rgba[:, :, 3] = 128
    success, encoded = cv2.imencode(".png", cv2.cvtColor(rgba, cv2.COLOR_RGBA2BGRA))
    assert success
    encoded.tofile(source_path)

    document = ImageDocument()
    document.open(source_path)
    output_path = tmp_path / "不透明导出.jpg"
    document.save(output_path)

    saved = cv2.imdecode(np.fromfile(output_path, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
    assert saved.shape == (4, 6, 3)
