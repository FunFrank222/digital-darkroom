"""YuNet face detection and face-local beauty processing."""

from __future__ import annotations

from pathlib import Path
import shutil
import tempfile

import cv2
import numpy as np


DEFAULT_MODEL = Path(__file__).resolve().parents[3] / "models" / "face_detection_yunet_2026may.onnx"


class FaceModelError(RuntimeError):
    """Raised when the face detector model is unavailable or invalid."""


class FaceDetector:
    def __init__(self, model_path: str | Path = DEFAULT_MODEL) -> None:
        self.model_path = Path(model_path)
        self._detector = None

    @property
    def is_available(self) -> bool:
        return self.model_path.exists() and self.model_path.stat().st_size > 10_000

    def _ensure_detector(self, width: int, height: int):
        if not self.is_available:
            raise FaceModelError(f"缺少人脸检测模型：{self.model_path}")
        if self._detector is None:
            runtime_model = self._runtime_model_path()
            try:
                self._detector = cv2.FaceDetectorYN.create(
                    str(runtime_model),
                    "",
                    (width, height),
                    score_threshold=0.75,
                    nms_threshold=0.3,
                    top_k=5000,
                )
            except cv2.error as exc:
                raise FaceModelError("无法加载 YuNet 人脸检测模型。") from exc
        self._detector.setInputSize((width, height))
        return self._detector

    def _runtime_model_path(self) -> Path:
        """Return an ASCII model path for OpenCV builds with Windows path limits."""

        try:
            str(self.model_path).encode("ascii")
            return self.model_path
        except UnicodeEncodeError:
            cache_dir = Path(tempfile.gettempdir()) / "digital_darkroom_models"
            cache_dir.mkdir(parents=True, exist_ok=True)
            cached_model = cache_dir / self.model_path.name
            if (
                not cached_model.exists()
                or cached_model.stat().st_size != self.model_path.stat().st_size
            ):
                shutil.copyfile(self.model_path, cached_model)
            return cached_model

    def detect(self, pixels: np.ndarray) -> list[list[int]]:
        if pixels.ndim == 2:
            bgr = cv2.cvtColor(pixels, cv2.COLOR_GRAY2BGR)
        elif pixels.shape[2] == 4:
            bgr = cv2.cvtColor(pixels, cv2.COLOR_RGBA2BGR)
        else:
            bgr = cv2.cvtColor(pixels, cv2.COLOR_RGB2BGR)
        height, width = bgr.shape[:2]
        # Preserve native detail on ordinary photos and bound the cost on large ones.
        native_scale = min(1.0, 1600 / max(width, height))
        scales = [native_scale]
        if max(width, height) <= 1000:
            scales.append(min(2.0, 1600 / max(width, height)))

        boxes: list[list[int]] = []
        scores: list[float] = []
        for scale in scales:
            scaled_width = max(1, round(width * scale))
            scaled_height = max(1, round(height * scale))
            image = bgr if scale == 1 else cv2.resize(
                bgr, (scaled_width, scaled_height),
                interpolation=cv2.INTER_CUBIC if scale > 1 else cv2.INTER_AREA,
            )
            detector = self._ensure_detector(scaled_width, scaled_height)
            try:
                _, faces = detector.detect(image)
            except cv2.error as exc:
                raise FaceModelError("人脸检测运行失败。") from exc
            if faces is None:
                continue
            scale_x = width / scaled_width
            scale_y = height / scaled_height
            for face in faces:
                x, y, box_width, box_height = face[:4]
                left = max(0, round(float(x) * scale_x))
                top = max(0, round(float(y) * scale_y))
                right = min(width, round(float(x + box_width) * scale_x))
                bottom = min(height, round(float(y + box_height) * scale_y))
                if right > left and bottom > top:
                    boxes.append([left, top, right - left, bottom - top])
                    scores.append(float(face[-1]))

        if not boxes:
            return []
        indices = cv2.dnn.NMSBoxes(boxes, scores, 0.0, 0.3)
        return [boxes[index] for index in np.asarray(indices).reshape(-1)]


def draw_face_boxes(pixels: np.ndarray, boxes: list[list[int]]) -> np.ndarray:
    if pixels.ndim == 2:
        result = cv2.cvtColor(pixels, cv2.COLOR_GRAY2RGB)
    else:
        result = pixels.copy()
    color = (240, 195, 108, 255) if result.shape[2] == 4 else (240, 195, 108)
    for index, (x, y, width, height) in enumerate(boxes, start=1):
        thickness = max(2, round(min(result.shape[:2]) / 500))
        cv2.rectangle(result, (x, y), (x + width, y + height), color, thickness)
        cv2.putText(
            result,
            str(index),
            (x, max(18, y - 6)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            color,
            thickness,
            cv2.LINE_AA,
        )
    return np.ascontiguousarray(result)


def beautify_faces(
    pixels: np.ndarray,
    boxes: list[list[int]],
    smooth: int = 55,
    brighten: int = 8,
) -> np.ndarray:
    """Apply feathered smoothing and lightening only inside face boxes."""

    if not boxes or (smooth <= 0 and brighten == 0):
        return pixels.copy()
    alpha = None
    if pixels.ndim == 2:
        color = cv2.cvtColor(pixels, cv2.COLOR_GRAY2RGB)
    elif pixels.shape[2] == 4:
        color = pixels[:, :, :3]
        alpha = pixels[:, :, 3:4]
    else:
        color = pixels

    height, width = color.shape[:2]
    mask = np.zeros((height, width), dtype=np.float32)
    for x, y, box_width, box_height in boxes:
        left = max(0, int(x))
        top = max(0, int(y))
        right = min(width, int(x) + max(1, int(box_width)))
        bottom = min(height, int(y) + max(1, int(box_height)))
        if right <= left or bottom <= top:
            continue
        # Fade across a fixed fraction of each face, independent of image size.
        face_width = right - left
        face_height = bottom - top
        horizontal = (np.arange(face_width, dtype=np.float32) + 0.5) * (2 / face_width) - 1
        vertical = (np.arange(face_height, dtype=np.float32) + 0.5) * (2 / face_height) - 1
        radius = np.hypot(horizontal[None, :], vertical[:, None])
        weight = np.clip((1 - radius) / 0.5, 0, 1)
        weight = weight * weight * (3 - 2 * weight)
        region = mask[top:bottom, left:right]
        np.maximum(region, weight, out=region)

    mask = mask[:, :, None]

    amount = float(np.clip(smooth, 0, 100)) / 100.0
    diameter = 5 + 2 * round(amount * 6)
    softened = cv2.bilateralFilter(color, diameter, 35 + amount * 65, 35 + amount * 65)
    enhanced = color.astype(np.float32) * (1.0 - amount * 0.75) + softened.astype(np.float32) * (amount * 0.75)
    enhanced += float(np.clip(brighten, -30, 30)) / 100.0 * 255.0
    blended = color.astype(np.float32) * (1.0 - mask) + np.clip(enhanced, 0, 255) * mask
    result = np.clip(np.rint(blended), 0, 255).astype(np.uint8)
    if alpha is not None:
        result = np.concatenate((result, alpha.copy()), axis=2)
    return np.ascontiguousarray(result)
