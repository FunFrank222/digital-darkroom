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
        return [box for box, _ in self.detect_with_eyes(pixels)]

    def detect_with_eyes(
        self, pixels: np.ndarray, *, include_mouth: bool = False
    ) -> list[tuple[list[int], list[tuple[float, float]]]]:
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
        eyes: list[list[tuple[float, float]]] = []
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
                    eyes.append([
                        (float(face[i]) * scale_x, float(face[i + 1]) * scale_y)
                        for i in ((4, 6, 10, 12) if include_mouth else (4, 6))
                    ] if len(face) >= 15 else [])

        if not boxes:
            return []
        indices = cv2.dnn.NMSBoxes(boxes, scores, 0.0, 0.3)
        return [(boxes[index], eyes[index]) for index in np.asarray(indices).reshape(-1)]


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


def auto_beauty_params(pixels: np.ndarray, boxes: list[list[int]]) -> dict[str, int]:
    """Suggest conservative settings from the interiors of the detected faces."""
    params = {"smooth": 0, "brighten": 0, "whiten": 0, "slim": 0, "enlarge_eyes": 0}
    brightness = []
    face_sizes = []
    skin_coverage = []
    height, width = pixels.shape[:2]
    for x, y, w, h in boxes:
        left, right = max(0, x + w // 4), min(width, x + w - w // 4)
        top, bottom = max(0, y + h // 3), min(height, y + h - h // 5)
        if right <= left or bottom <= top:
            continue
        stride = max(1, min(right - left, bottom - top) // 48)
        sample = pixels[top:bottom:stride, left:right:stride]
        face_sizes.append(min(w, h))
        if sample.ndim == 2:
            brightness.append(float(np.median(sample)))
            skin_coverage.append(0.0)
            continue
        ycrcb = cv2.cvtColor(sample[:, :, :3], cv2.COLOR_RGB2YCrCb)
        luminance, cr, cb = cv2.split(ycrcb)
        skin = (cr > 134) & (cr < 175) & (cb > 80) & (cb < 128)
        coverage = float(skin.mean())
        skin_coverage.append(coverage)
        brightness.append(float(np.median(luminance[skin] if coverage >= 0.2 else luminance)))

    if brightness:
        # All faces share the sliders. Favor the brighter faces in mixed lighting.
        level = float(np.percentile(brightness, 75))
        params["brighten"] = round(float(np.clip((155 - level) / 6, 0, 16)))
        params["smooth"] = round(float(np.clip(12 + min(face_sizes) / 5, 12, 45)))
        if min(skin_coverage) >= 0.2:
            params["whiten"] = round(float(np.clip((175 - level) / 5, 0, 18)))
    return params


def beautify_faces(
    pixels: np.ndarray,
    boxes: list[list[int]],
    smooth: int = 55,
    brighten: int = 8,
    whiten: int = 0,
    slim: int = 0,
    enlarge_eyes: int = 0,
    under_eye: int = 0,
    even_tone: int = 0,
    eye_detail: int = 0,
    lip_color: int = 0,
    mouths: list[list[tuple[float, float]]] | None = None,
    eyes: list[list[tuple[float, float]]] | None = None,
) -> np.ndarray:
    """Apply feathered smoothing and lightening only inside face boxes."""

    if not boxes or not any((
        smooth > 0, brighten, whiten, slim, enlarge_eyes, under_eye,
        even_tone, eye_detail, lip_color,
    )):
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
    face_regions = []
    face_eyes = []
    face_mouths = []
    for index, (x, y, box_width, box_height) in enumerate(boxes):
        left = max(0, int(x))
        top = max(0, int(y))
        right = min(width, int(x) + max(1, int(box_width)))
        bottom = min(height, int(y) + max(1, int(box_height)))
        if right <= left or bottom <= top:
            continue
        face_regions.append((left, top, right, bottom))
        face_eyes.append(eyes[index] if eyes and index < len(eyes) else [])
        face_mouths.append(mouths[index] if mouths and index < len(mouths) else [])
    if not face_regions:
        return pixels.copy()

    x0 = min(region[0] for region in face_regions)
    y0 = min(region[1] for region in face_regions)
    x1 = max(region[2] for region in face_regions)
    y1 = max(region[3] for region in face_regions)
    mask = np.zeros((y1 - y0, x1 - x0), dtype=np.float32)
    for left, top, right, bottom in face_regions:
        # Fade across a fixed fraction of each face, independent of image size.
        face_width = right - left
        face_height = bottom - top
        horizontal = (np.arange(face_width, dtype=np.float32) + 0.5) * (2 / face_width) - 1
        vertical = (np.arange(face_height, dtype=np.float32) + 0.5) * (2 / face_height) - 1
        radius = np.hypot(horizontal[None, :], vertical[:, None])
        weight = np.clip((1 - radius) / 0.5, 0, 1)
        weight = weight * weight * (3 - 2 * weight)
        region = mask[top - y0:bottom - y0, left - x0:right - x0]
        np.maximum(region, weight, out=region)

    mask = mask[:, :, None]

    amount = float(np.clip(smooth, 0, 100)) / 100.0
    diameter = 5 + 2 * round(amount * 6)
    patch = color[y0:y1, x0:x1]
    enhanced = patch.astype(np.float32)
    if amount > 0:
        # Keep the full filter neighborhood, including pixels just outside the mask.
        radius = diameter // 2
        filter_left = max(0, x0 - radius)
        filter_top = max(0, y0 - radius)
        padded = color[filter_top:min(height, y1 + radius), filter_left:min(width, x1 + radius)]
        sigma = 35 + amount * 65
        softened = cv2.bilateralFilter(padded, diameter, sigma, sigma)
        offset_x, offset_y = x0 - filter_left, y0 - filter_top
        softened = softened[offset_y:offset_y + patch.shape[0], offset_x:offset_x + patch.shape[1]]
        enhanced = enhanced * (1.0 - amount * 0.75) + softened.astype(np.float32) * (amount * 0.75)
    # Adjust midtones while preserving shadows and highlights. Apply the same
    # luminance-derived change to all channels to avoid tinting the face.
    tone = float(np.clip(brighten, -30, 30)) / 100.0
    luminance = cv2.cvtColor(enhanced, cv2.COLOR_RGB2GRAY) / 255.0
    enhanced += (tone * 255.0 * luminance * (1 - luminance))[:, :, None]
    if whiten > 0 or even_tone > 0:
        # Prefer warm skin tones and fade the change on neutral or strongly colored details.
        ycrcb = cv2.cvtColor(patch, cv2.COLOR_RGB2YCrCb).astype(np.float32)
        cr, cb = ycrcb[:, :, 1], ycrcb[:, :, 2]
        skin = np.clip((cr - 131) / 13, 0, 1) * np.clip((131 - cb) / 12, 0, 1)
        skin *= np.clip((185 - cr) / 20, 0, 1) * np.clip((cb - 65) / 20, 0, 1)
        strength = (np.clip(whiten, 0, 100) / 100) * skin * luminance * (1 - luminance)
        enhanced += strength[:, :, None] * (90 + 0.12 * (luminance[:, :, None] * 255 - enhanced))
        if even_tone > 0:
            # Blend only chroma toward a local average of nearby skin pixels.
            weight = skin * mask[:, :, 0]
            sigma = max(1.0, min(min(r - l, b - t) for l, t, r, b in face_regions) * 0.035)
            total = cv2.GaussianBlur(weight, (0, 0), sigma)
            chroma = ycrcb[:, :, 1:] - 128
            local = cv2.GaussianBlur(chroma * weight[:, :, None], (0, 0), sigma)
            delta = local / np.maximum(total[:, :, None], 1e-5) - chroma
            cr_delta, cb_delta = np.moveaxis(np.clip(delta, -14, 14), 2, 0)
            rgb_delta = np.stack((1.403 * cr_delta, -0.714 * cr_delta - 0.344 * cb_delta, 1.773 * cb_delta), axis=2)
            enhanced += rgb_delta * (np.clip(even_tone, 0, 100) / 100 * skin)[:, :, None]
    blended = patch.astype(np.float32) * (1.0 - mask) + np.clip(enhanced, 0, 255) * mask
    result = color.copy()
    result[y0:y1, x0:x1] = np.clip(np.rint(blended), 0, 255).astype(np.uint8)
    if eye_detail > 0 or lip_color > 0:
        for (left, top, right, bottom), landmarks, mouth in zip(face_regions, face_eyes, face_mouths):
            region = result[top:bottom, left:right]
            if eye_detail > 0 and len(landmarks) == 2:
                distance = float(np.linalg.norm(np.subtract(*landmarks)))
                for x, y in landmarks:
                    _adjust_feature(region, x - left, y - top, distance * 0.38, distance * 0.23, eye_detail)
            if lip_color > 0 and len(mouth) == 2:
                (x_a, y_a), (x_b, y_b) = mouth
                distance = float(np.linalg.norm(np.subtract(*mouth)))
                _adjust_feature(
                    region, (x_a + x_b) / 2 - left, (y_a + y_b) / 2 - top,
                    distance * 0.60, distance * 0.24, lip_color, lips=True,
                    angle=float(np.arctan2(y_b - y_a, x_b - x_a)),
                )
    if under_eye > 0:
        strength = float(np.clip(under_eye, 0, 100)) / 100
        for (left, top, right, bottom), landmarks in zip(face_regions, face_eyes):
            if len(landmarks) == 2:
                _soften_under_eye_shadows(result[top:bottom, left:right], left, top, landmarks, strength)
    if slim > 0 or enlarge_eyes > 0:
        for (left, top, right, bottom), landmarks in zip(face_regions, face_eyes):
            region = result[top:bottom, left:right]
            region[:] = _reshape_face(region, left, top, landmarks, slim, enlarge_eyes)
    if alpha is not None:
        result = np.concatenate((result, alpha.copy()), axis=2)
    return np.ascontiguousarray(result)

def _reshape_face(
    patch: np.ndarray, left: int, top: int, eyes: list[tuple[float, float]],
    slim: int, enlarge_eyes: int,
) -> np.ndarray:
    height, width = patch.shape[:2]
    y, x = np.indices((height, width), dtype=np.float32)
    map_x, map_y = x.copy(), y.copy()
    horizontal = x / max(1, width - 1) * 2 - 1
    vertical = y / max(1, height - 1)
    if slim > 0:
        cheek = np.clip(1 - np.abs(vertical - 0.67) / 0.3, 0, 1) ** 2
        taper = np.clip(1 - horizontal**2, 0, 1) ** 2
        map_x += (0.16 * np.clip(slim, 0, 100) / 100) * width * horizontal * taper * cheek
    if enlarge_eyes > 0 and len(eyes) == 2:
        distance = np.hypot(eyes[0][0] - eyes[1][0], eyes[0][1] - eyes[1][1])
        strength = 0.35 * np.clip(enlarge_eyes, 0, 100) / 100
        for eye_x, eye_y in eyes:
            cx, cy = eye_x - left, eye_y - top
            radius = min(distance * 0.43, cx, cy, width - 1 - cx, height - 1 - cy)
            if not np.isfinite(radius) or radius < 2:
                continue
            dx, dy = x - cx, y - cy
            weight = np.clip(1 - (dx * dx + dy * dy) / radius**2, 0, 1) ** 2
            map_x -= strength * weight * dx
            map_y -= strength * weight * dy
    return cv2.remap(patch, map_x, map_y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)

def _soften_under_eye_shadows(
    patch: np.ndarray, left: int, top: int, eyes: list[tuple[float, float]], strength: float,
) -> None:
    distance = float(np.hypot(eyes[0][0] - eyes[1][0], eyes[0][1] - eyes[1][1]))
    if not np.isfinite(distance) or distance < 8:
        return
    radius_x, radius_y = distance * 0.30, distance * 0.09
    height, width = patch.shape[:2]
    for eye_x, eye_y in eyes:
        cx, cy = eye_x - left, eye_y - top + distance * 0.16
        x0, x1 = max(0, int(cx - radius_x)), min(width, int(cx + radius_x) + 1)
        y0, y1 = max(0, int(cy - radius_y)), min(height, int(cy + radius_y) + 1)
        if x0 >= x1 or y0 >= y1:
            continue
        x = (np.arange(x0, x1) - cx) / radius_x
        y = (np.arange(y0, y1) - cy) / radius_y
        weight = np.clip(1 - x[None, :] ** 2 - y[:, None] ** 2, 0, 1) ** 2
        region = patch[y0:y1, x0:x1]
        light = cv2.cvtColor(region, cv2.COLOR_RGB2GRAY).astype(np.float32)
        lift = 18 * strength * weight * np.clip((190 - light) / 100, 0, 1)
        region[:] = np.clip(np.rint(region + lift[:, :, None]), 0, 255).astype(np.uint8)

def _adjust_feature(
    patch: np.ndarray, cx: float, cy: float, rx: float, ry: float,
    strength: int, *, lips: bool = False, angle: float = 0.0,
) -> None:
    if not np.isfinite([cx, cy, rx, ry]).all() or min(rx, ry) < 1:
        return
    extent = max(rx, ry)
    height, width = patch.shape[:2]
    x0, x1 = max(0, int(cx - extent)), min(width, int(cx + extent) + 1)
    y0, y1 = max(0, int(cy - extent)), min(height, int(cy + extent) + 1)
    if x1 <= x0 or y1 <= y0:
        return
    x = np.arange(x0, x1, dtype=np.float32)[None, :] - cx
    y = np.arange(y0, y1, dtype=np.float32)[:, None] - cy
    cosine, sine = np.cos(angle), np.sin(angle)
    weight = np.clip(1 - ((cosine * x + sine * y) / rx)**2 - ((cosine * y - sine * x) / ry)**2, 0, 1)**2
    weight *= float(np.clip(strength, 0, 100)) / 100
    region = patch[y0:y1, x0:x1]
    color = region.astype(np.float32)
    light = cv2.cvtColor(color, cv2.COLOR_RGB2GRAY)
    if lips:
        red, green, blue = cv2.split(color)
        # Prefer existing rosy tones, excluding neutral teeth and dark mouth interiors.
        weight *= np.clip((red - green - 12) / 25, 0, 1) * np.clip((blue - green + 12) / 20, 0, 1)
        weight *= np.clip((light - 35) / 60, 0, 1)
        delta = 0.55 * (color - light[:, :, None])
    else:
        blurred = cv2.GaussianBlur(light, (0, 0), 0.9)
        delta = np.clip(light - blurred, -18, 18)[:, :, None] * 0.85
    region[:] = np.clip(np.rint(color + weight[:, :, None] * delta), 0, 255).astype(np.uint8)
