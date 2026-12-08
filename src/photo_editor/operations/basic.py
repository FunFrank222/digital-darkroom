"""Non-destructive basic operations used by the MVP editing pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont


@dataclass(frozen=True, slots=True)
class EditOperation:
    kind: str
    label: str
    params: dict[str, Any] = field(default_factory=dict)


def apply_operation(pixels: np.ndarray, operation: EditOperation) -> np.ndarray:
    if operation.kind == "adjust":
        return apply_adjustments(pixels, **operation.params)
    if operation.kind == "color":
        return apply_color(pixels, **operation.params)
    if operation.kind == "detail":
        return apply_detail(pixels, **operation.params)
    if operation.kind == "text":
        return apply_text(pixels, **operation.params)
    if operation.kind == "dehaze":
        from photo_editor.advanced.dehaze import dehaze

        return dehaze(pixels, **operation.params)
    if operation.kind == "watermark":
        from photo_editor.advanced.watermark import add_watermark

        return add_watermark(pixels, **operation.params)
    if operation.kind == "beauty":
        from photo_editor.advanced.face import beautify_faces

        return beautify_faces(pixels, **operation.params)
    if operation.kind == "rotate":
        if "angle" in operation.params:
            return apply_free_rotation(pixels, float(operation.params["angle"]))
        turns = int(operation.params.get("turns", 0)) % 4
        return np.ascontiguousarray(np.rot90(pixels, k=turns))
    if operation.kind == "crop":
        return apply_crop(pixels, **operation.params)
    raise ValueError(f"未知图像操作：{operation.kind}")


def apply_adjustments(
    pixels: np.ndarray,
    brightness: int = 0,
    exposure: int = 0,
    contrast: int = 0,
    saturation: int = 0,
    light: int = 0,
    curve_points: list[list[int]] | None = None,
) -> np.ndarray:
    """Apply MVP tone controls.

    Brightness, contrast and saturation use a -100..100 UI range. Exposure is
    expressed in tenths of an EV so a value of 10 means +1 EV.
    """

    identity_curve = curve_points is None or curve_points == [[0, 0], [255, 255]]
    if not any((brightness, exposure, contrast, saturation, light)) and identity_curve:
        return pixels.copy()

    alpha = None
    if pixels.ndim == 3 and pixels.shape[2] == 4:
        color = pixels[:, :, :3]
        alpha = pixels[:, :, 3:4]
    else:
        color = pixels

    working = color.astype(np.float32) / 255.0
    working += float(brightness) / 100.0
    working *= 2.0 ** (float(exposure) / 10.0)

    contrast_value = float(np.clip(contrast, -100, 100))
    contrast_factor = (
        1.0 + 2.0 * contrast_value / 100.0
        if contrast_value >= 0
        else 1.0 + 0.9 * contrast_value / 100.0
    )
    working = (working - 0.5) * contrast_factor + 0.5

    if light:
        if working.ndim == 2:
            luminance_for_light = working
        else:
            luminance_for_light = (
                working[:, :, 0] * 0.2126
                + working[:, :, 1] * 0.7152
                + working[:, :, 2] * 0.0722
            )
        midtone_weight = 4.0 * np.clip(luminance_for_light, 0.0, 1.0) * (
            1.0 - np.clip(luminance_for_light, 0.0, 1.0)
        )
        if working.ndim == 3:
            midtone_weight = midtone_weight[:, :, None]
        working += float(light) / 100.0 * 0.4 * midtone_weight

    if working.ndim == 3 and working.shape[2] >= 3 and saturation:
        luminance = (
            working[:, :, 0:1] * 0.2126
            + working[:, :, 1:2] * 0.7152
            + working[:, :, 2:3] * 0.0722
        )
        saturation_value = float(np.clip(saturation, -100, 100))
        saturation_factor = (
            1.0 + saturation_value / 100.0
            if saturation_value >= 0
            else 1.0 + saturation_value / 100.0
        )
        working = luminance + (working - luminance) * saturation_factor

    if not identity_curve:
        points = sorted(curve_points or [[0, 0], [255, 255]], key=lambda point: point[0])
        xs = np.array([point[0] for point in points], dtype=np.float32)
        ys = np.array([point[1] for point in points], dtype=np.float32)
        lut = np.interp(np.arange(256, dtype=np.float32), xs, ys) / 255.0
        indices = np.clip(np.rint(working * 255.0), 0, 255).astype(np.uint8)
        working = lut[indices]

    result = np.clip(np.rint(working * 255.0), 0, 255).astype(np.uint8)
    if alpha is not None:
        result = np.concatenate((result, alpha.copy()), axis=2)
    return np.ascontiguousarray(result)


def apply_color(
    pixels: np.ndarray,
    saturation: int = 0,
    temperature: int = 0,
    tint: int = 0,
    hsl_channel: str = "全部",
    hsl_hue: int = 0,
    hsl_saturation: int = 0,
    hsl_lightness: int = 0,
) -> np.ndarray:
    if not any((saturation, temperature, tint, hsl_hue, hsl_saturation, hsl_lightness)):
        return pixels.copy()

    alpha = None
    if pixels.ndim == 2:
        rgb = cv2.cvtColor(pixels, cv2.COLOR_GRAY2RGB)
    elif pixels.shape[2] == 4:
        rgb = pixels[:, :, :3].copy()
        alpha = pixels[:, :, 3:4]
    else:
        rgb = pixels.copy()

    working = apply_adjustments(rgb, saturation=saturation).astype(np.float32) / 255.0
    temperature_amount = float(np.clip(temperature, -100, 100)) / 100.0 * 0.28
    working[:, :, 0] += temperature_amount
    working[:, :, 2] -= temperature_amount
    working = np.clip(working, 0.0, 1.0)

    if tint:
        lab = cv2.cvtColor(np.rint(working * 255).astype(np.uint8), cv2.COLOR_RGB2LAB)
        a_channel = lab[:, :, 1].astype(np.float32)
        a_channel += float(np.clip(tint, -100, 100)) * 0.45
        lab[:, :, 1] = np.clip(a_channel, 0, 255).astype(np.uint8)
        working = cv2.cvtColor(lab, cv2.COLOR_LAB2RGB).astype(np.float32) / 255.0

    if any((hsl_hue, hsl_saturation, hsl_lightness)):
        hls = cv2.cvtColor(np.rint(working * 255).astype(np.uint8), cv2.COLOR_RGB2HLS).astype(np.float32)
        centers = {
            "红": 0.0,
            "橙": 15.0,
            "黄": 30.0,
            "绿": 60.0,
            "青": 90.0,
            "蓝": 120.0,
            "紫": 145.0,
            "洋红": 165.0,
        }
        if hsl_channel == "全部":
            weight = np.ones(hls.shape[:2], dtype=np.float32)
        else:
            center = centers.get(hsl_channel, 0.0)
            distance = np.abs(hls[:, :, 0] - center)
            distance = np.minimum(distance, 180.0 - distance)
            weight = np.clip(1.0 - distance / 22.5, 0.0, 1.0)

        hls[:, :, 0] = np.mod(
            hls[:, :, 0] + weight * float(np.clip(hsl_hue, -100, 100)) * 0.15,
            180.0,
        )
        for channel_index, value in ((2, hsl_saturation), (1, hsl_lightness)):
            amount = float(np.clip(value, -100, 100)) / 100.0
            channel = hls[:, :, channel_index]
            delta = (255.0 - channel) * amount if amount >= 0 else channel * amount
            hls[:, :, channel_index] = np.clip(channel + delta * weight, 0, 255)
        working = cv2.cvtColor(hls.astype(np.uint8), cv2.COLOR_HLS2RGB).astype(np.float32) / 255.0

    result = np.clip(np.rint(working * 255.0), 0, 255).astype(np.uint8)
    if alpha is not None:
        result = np.concatenate((result, alpha.copy()), axis=2)
    return np.ascontiguousarray(result)


def apply_detail(
    pixels: np.ndarray,
    sharpen: int = 0,
    sharpen_radius: int = 10,
    smooth: int = 0,
    smooth_mode: str = "双边",
    equalization: str = "无",
) -> np.ndarray:
    if not sharpen and not smooth and equalization == "无":
        return pixels.copy()

    alpha = None
    if pixels.ndim == 3 and pixels.shape[2] == 4:
        color = pixels[:, :, :3].copy()
        alpha = pixels[:, :, 3:4]
    else:
        color = pixels.copy()

    result = color
    if equalization != "无":
        if result.ndim == 2:
            if equalization == "CLAHE":
                result = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(result)
            else:
                result = cv2.equalizeHist(result)
        else:
            lab = cv2.cvtColor(result, cv2.COLOR_RGB2LAB)
            if equalization == "CLAHE":
                lab[:, :, 0] = cv2.createCLAHE(
                    clipLimit=2.0, tileGridSize=(8, 8)
                ).apply(lab[:, :, 0])
            else:
                lab[:, :, 0] = cv2.equalizeHist(lab[:, :, 0])
            result = cv2.cvtColor(lab, cv2.COLOR_LAB2RGB)

    if smooth:
        amount = float(np.clip(smooth, 0, 100)) / 100.0
        if smooth_mode == "双边":
            diameter = 5 + 2 * round(amount * 5)
            filtered = cv2.bilateralFilter(result, diameter, 25 + amount * 75, 25 + amount * 75)
        else:
            kernel = 3 + 2 * round(amount * 5)
            filtered = cv2.GaussianBlur(result, (kernel, kernel), 0)
        result = cv2.addWeighted(result, 1.0 - amount, filtered, amount, 0)

    if sharpen:
        amount = float(np.clip(sharpen, 0, 100)) / 50.0
        sigma = max(0.1, float(np.clip(sharpen_radius, 1, 30)) / 10.0)
        blurred = cv2.GaussianBlur(result, (0, 0), sigma)
        result = np.clip(
            result.astype(np.float32)
            + amount * (result.astype(np.float32) - blurred.astype(np.float32)),
            0,
            255,
        ).astype(np.uint8)

    if alpha is not None:
        result = np.concatenate((result, alpha.copy()), axis=2)
    return np.ascontiguousarray(result)


def _load_text_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        Path("C:/Windows/Fonts/msyh.ttc"),
        Path("C:/Windows/Fonts/simhei.ttf"),
        Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
    )
    for candidate in candidates:
        if candidate.exists():
            return ImageFont.truetype(str(candidate), size=size)
    return ImageFont.load_default()


def text_position(width: int, height: int, x_percent: float, y_percent: float) -> tuple[float, float]:
    return (
        width * float(np.clip(x_percent, 0, 100)) / 100,
        height * float(np.clip(y_percent, 0, 100)) / 100,
    )


def text_bounds(
    width: int, height: int, text: str, font_size: int, stroke_width: int,
    x_percent: float, y_percent: float,
) -> tuple[float, float, float, float]:
    draw = ImageDraw.Draw(Image.new("L", (1, 1)))
    return draw.textbbox(
        text_position(width, height, x_percent, y_percent),
        text,
        font=_load_text_font(int(np.clip(font_size, 8, 300))),
        anchor="mm",
        align="center",
        stroke_width=int(np.clip(stroke_width, 0, 12)),
    )


def apply_text(
    pixels: np.ndarray,
    text: str,
    font_size: int = 48,
    color: list[int] | tuple[int, int, int] = (255, 255, 255),
    opacity: int = 100,
    stroke_width: int = 0,
    x_percent: int = 50,
    y_percent: int = 50,
) -> np.ndarray:
    if not text:
        return pixels.copy()

    source_has_alpha = pixels.ndim == 3 and pixels.shape[2] == 4
    if pixels.ndim == 2:
        base = Image.fromarray(pixels, mode="L").convert("RGBA")
    else:
        mode = "RGBA" if source_has_alpha else "RGB"
        base = Image.fromarray(pixels, mode=mode).convert("RGBA")

    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    font = _load_text_font(int(np.clip(font_size, 8, 300)))
    rgb = tuple(int(np.clip(value, 0, 255)) for value in color[:3])
    alpha_value = round(255 * float(np.clip(opacity, 0, 100)) / 100.0)
    draw.text(
        text_position(base.width, base.height, x_percent, y_percent),
        text,
        font=font,
        fill=(*rgb, alpha_value),
        anchor="mm",
        align="center",
        stroke_width=int(np.clip(stroke_width, 0, 12)),
        stroke_fill=(0, 0, 0, alpha_value),
    )
    composed = Image.alpha_composite(base, overlay)
    result = np.asarray(composed, dtype=np.uint8)
    if not source_has_alpha:
        result = result[:, :, :3]
    return np.ascontiguousarray(result)


def apply_crop(
    pixels: np.ndarray,
    x: int,
    y: int,
    width: int,
    height: int,
) -> np.ndarray:
    image_height, image_width = pixels.shape[:2]
    left, top, right, bottom = crop_bounds(image_width, image_height, x, y, width, height)
    return np.ascontiguousarray(pixels[top:bottom, left:right])


def crop_bounds(
    image_width: int, image_height: int, x: int, y: int, width: int, height: int
) -> tuple[int, int, int, int]:
    left = int(np.clip(x, 0, image_width - 1))
    top = int(np.clip(y, 0, image_height - 1))
    right = int(np.clip(left + width, left + 1, image_width))
    bottom = int(np.clip(top + height, top + 1, image_height))
    return left, top, right, bottom


def free_rotation_transform(
    width: int, height: int, angle: float
) -> tuple[np.ndarray, tuple[int, int]]:
    center = (width / 2.0, height / 2.0)
    matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
    cosine = abs(matrix[0, 0])
    sine = abs(matrix[0, 1])
    output_width = int(np.ceil(height * sine + width * cosine))
    output_height = int(np.ceil(height * cosine + width * sine))
    matrix[0, 2] += output_width / 2.0 - center[0]
    matrix[1, 2] += output_height / 2.0 - center[1]
    return matrix, (output_width, output_height)


def apply_free_rotation(pixels: np.ndarray, angle: float) -> np.ndarray:
    """Rotate into an expanded canvas with black or transparent padding."""
    if abs(angle) < 1e-9:
        return pixels.copy()
    height, width = pixels.shape[:2]
    matrix, output_size = free_rotation_transform(width, height, angle)
    return cv2.warpAffine(
        pixels,
        matrix,
        output_size,
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=0,
    )

