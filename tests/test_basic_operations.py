from pathlib import Path

import cv2
import numpy as np
import pytest

from photo_editor.core.image_document import ImageDocument
from photo_editor.operations.basic import (
    EditOperation,
    apply_adjustments,
    apply_color,
    apply_crop,
    apply_detail,
    apply_operation,
    apply_text,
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


@pytest.mark.parametrize("pixel", [170, (80, 140, 200), (80, 140, 200, 160)])
def test_free_rotation_expands_canvas_without_reflected_corners(
    pixel: int | tuple[int, ...],
) -> None:
    source = np.empty((40, 80, *np.shape(pixel)), dtype=np.uint8)
    source[...] = pixel

    result = apply_operation(source, EditOperation("rotate", "旋转", {"angle": 45}))

    assert result.shape == (85, 85, *source.shape[2:])
    np.testing.assert_array_equal(result[42, 42], pixel)
    corners = result[np.ix_([0, -1], [0, -1])]
    assert not np.any(corners)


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


def test_light_control_targets_midtones() -> None:
    source = np.array([[[0, 0, 0], [128, 128, 128], [255, 255, 255]]], dtype=np.uint8)
    result = apply_adjustments(source, light=50)
    assert result[0, 0, 0] == 0
    assert result[0, 1, 0] > 128
    assert result[0, 2, 0] == 255


def test_curve_uses_control_points_as_lut() -> None:
    source = np.array([[[0, 128, 255]]], dtype=np.uint8)
    result = apply_adjustments(source, curve_points=[[0, 255], [255, 0]])
    assert result[0, 0].tolist() == [255, 127, 0]


def test_temperature_changes_red_and_blue_in_opposite_directions() -> None:
    source = np.full((3, 3, 3), 128, dtype=np.uint8)
    warm = apply_color(source, temperature=50)
    assert warm[0, 0, 0] > source[0, 0, 0]
    assert warm[0, 0, 2] < source[0, 0, 2]


def test_selective_hsl_changes_red_more_than_blue() -> None:
    source = np.array([[[255, 0, 0], [0, 0, 255]]], dtype=np.uint8)
    result = apply_color(source, hsl_channel="红", hsl_lightness=-50)
    red_change = np.abs(result[0, 0].astype(int) - source[0, 0].astype(int)).sum()
    blue_change = np.abs(result[0, 1].astype(int) - source[0, 1].astype(int)).sum()
    assert red_change > blue_change


def test_detail_smoothing_reduces_noise_variance() -> None:
    rng = np.random.default_rng(7)
    source = rng.integers(0, 256, size=(32, 32, 3), dtype=np.uint8)
    result = apply_detail(source, smooth=80, smooth_mode="高斯")
    assert result.var() < source.var()


def test_histogram_equalization_preserves_color_shape() -> None:
    ramp = np.linspace(80, 150, 64, dtype=np.uint8)
    source = np.repeat(ramp[None, :, None], 32, axis=0)
    source = np.repeat(source, 3, axis=2)
    result = apply_detail(source, equalization="全局")
    assert result.shape == source.shape
    assert np.ptp(result[:, :, 0]) > np.ptp(source[:, :, 0])


def test_text_overlay_changes_only_a_local_region() -> None:
    source = np.zeros((120, 240, 3), dtype=np.uint8)
    result = apply_text(source, text="测试", font_size=36, x_percent=50, y_percent=50)
    changed = np.any(result != source, axis=2)
    assert 0 < changed.sum() < source.shape[0] * source.shape[1] // 2
