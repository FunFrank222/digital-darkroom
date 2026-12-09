from pathlib import Path

import cv2
import numpy as np

from photo_editor.advanced.dehaze import dehaze
from photo_editor.advanced.face import FaceDetector, auto_beauty_params, beautify_faces, draw_face_boxes
from photo_editor.advanced.watermark import add_watermark
from photo_editor.operations.basic import EditOperation, apply_operation


def test_dehaze_zero_strength_is_identity() -> None:
    source = np.full((24, 32, 3), 170, dtype=np.uint8)
    assert np.array_equal(dehaze(source, strength=0), source)


def test_dehaze_increases_range_on_synthetic_haze() -> None:
    gradient = np.linspace(0, 170, 96, dtype=np.float32)
    clean = np.repeat(gradient[None, :, None], 64, axis=0)
    clean = np.repeat(clean, 3, axis=2)
    hazy = np.clip(clean * 0.35 + 165, 0, 255).astype(np.uint8)
    result = dehaze(hazy, strength=80, window=9, min_transmission=10)
    assert np.ptp(result.astype(np.int16)) >= np.ptp(hazy.astype(np.int16))
    assert result.shape == hazy.shape


def test_text_watermark_is_visible_but_local() -> None:
    source = np.full((180, 320, 3), 40, dtype=np.uint8)
    result = add_watermark(
        source,
        text="课程作业",
        opacity=35,
        scale=18,
        position="右下",
    )
    changed = np.any(result != source, axis=2)
    assert 0 < changed.sum() < source.shape[0] * source.shape[1] // 3


def test_png_watermark_preserves_output_shape(tmp_path: Path) -> None:
    watermark_path = tmp_path / "标志.png"
    rgba = np.zeros((20, 40, 4), dtype=np.uint8)
    rgba[:, :, :3] = (255, 30, 20)
    rgba[:, :, 3] = 180
    success, encoded = cv2.imencode(".png", cv2.cvtColor(rgba, cv2.COLOR_RGBA2BGRA))
    assert success
    encoded.tofile(watermark_path)
    source = np.zeros((100, 160, 3), dtype=np.uint8)
    result = add_watermark(source, image_path=str(watermark_path), opacity=50, scale=20)
    assert result.shape == source.shape
    assert np.any(result != source)


def test_beauty_changes_only_inside_face_box() -> None:
    rng = np.random.default_rng(12)
    source = rng.integers(40, 200, size=(100, 120, 3), dtype=np.uint8)
    box = [30, 20, 50, 60]
    result = beautify_faces(source, [box], smooth=80, brighten=12)
    outside = np.ones(source.shape[:2], dtype=bool)
    outside[20:80, 30:80] = False
    assert np.array_equal(result[outside], source[outside])
    assert np.any(result[20:80, 30:80] != source[20:80, 30:80])


def test_face_box_preview_does_not_mutate_source() -> None:
    source = np.zeros((80, 100, 3), dtype=np.uint8)
    result = draw_face_boxes(source, [[20, 15, 40, 50]])
    assert np.any(result != source)
    assert not np.any(source)


def test_yunet_model_loads_and_blank_image_has_no_faces() -> None:
    detector = FaceDetector()
    assert detector.is_available
    assert detector.detect(np.zeros((240, 320, 3), dtype=np.uint8)) == []


def test_advanced_operations_run_through_pipeline() -> None:
    source = np.full((100, 140, 3), 90, dtype=np.uint8)
    watermarked = apply_operation(
        source,
        EditOperation("watermark", "水印", {"text": "W", "opacity": 40, "scale": 20}),
    )
    beautified = apply_operation(
        watermarked,
        EditOperation(
            "beauty",
            "美颜",
            {"boxes": [[30, 20, 50, 60]], "smooth": 50, "brighten": 8},
        ),
    )
    assert watermarked.shape == source.shape
    assert beautified.shape == source.shape


def test_detection_recovers_upscaled_face_and_merges_duplicate(monkeypatch):
    detector = FaceDetector()

    class ScaleSensitiveDetector:
        def detect(self, image):
            if image.shape[1] == 100:
                return 1, np.array([[50, 20, 20, 20, 0.95]])
            return 1, np.array([[100, 40, 40, 40, 0.85], [20, 20, 16, 16, 0.82]])

    monkeypatch.setattr(detector, "_ensure_detector", lambda *_: ScaleSensitiveDetector())
    pixels = np.zeros((80, 100, 3), dtype=np.uint8)
    assert detector.detect(pixels) == [[50, 20, 20, 20], [10, 10, 8, 8]]


def test_beauty_brightening_fades_before_reaching_face_edge():
    pixels = np.full((160, 160, 4), 100, dtype=np.uint8)
    result = beautify_faces(pixels, [[30, 30, 100, 100]], smooth=0, brighten=30)
    assert result[80, 80, 0] > result[35, 80, 0] > result[30, 80, 0]
    assert result[30, 80, 0] == pixels[30, 80, 0]
    np.testing.assert_array_equal(result[:, :, 3], pixels[:, :, 3])

def test_auto_beauty_adapts_to_light_face_size_and_skin_color():
    box = [[10, 10, 100, 100]]
    dark = np.full((120, 120, 3), (120, 75, 55), dtype=np.uint8)
    bright = np.full((120, 120, 3), (240, 200, 170), dtype=np.uint8)
    grayscale = np.full_like(dark, 85)
    dark_params = auto_beauty_params(dark, box)
    bright_params = auto_beauty_params(bright, box)
    assert dark_params["brighten"] > bright_params["brighten"] == 0
    assert dark_params["whiten"] > auto_beauty_params(grayscale, box)["whiten"] == 0
    assert dark_params["smooth"] > auto_beauty_params(dark, [[10, 10, 24, 24]])["smooth"]
    assert dark_params["slim"] == dark_params["enlarge_eyes"] == 0
