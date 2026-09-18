"""Visible text or PNG watermark compositing."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from photo_editor.operations.basic import _load_text_font


def _anchor_position(position: str, width: int, height: int, margin: int) -> tuple[int, int]:
    horizontal = {"左": margin, "中": width // 2, "右": width - margin}
    vertical = {"上": margin, "中": height // 2, "下": height - margin}
    x_key = "中"
    y_key = "中"
    for key in horizontal:
        if key in position:
            x_key = key
            break
    for key in vertical:
        if key in position:
            y_key = key
            break
    return horizontal[x_key], vertical[y_key]


def add_watermark(
    pixels: np.ndarray,
    text: str = "",
    image_path: str = "",
    opacity: int = 28,
    scale: int = 16,
    position: str = "右下",
    repeat: bool = False,
) -> np.ndarray:
    if not text and not image_path:
        return pixels.copy()
    source_has_alpha = pixels.ndim == 3 and pixels.shape[2] == 4
    if pixels.ndim == 2:
        base = Image.fromarray(pixels, mode="L").convert("RGBA")
    else:
        base = Image.fromarray(pixels, mode="RGBA" if source_has_alpha else "RGB").convert("RGBA")
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    alpha_value = round(255 * float(np.clip(opacity, 1, 100)) / 100.0)
    target_width = max(24, round(base.width * float(np.clip(scale, 3, 60)) / 100.0))

    watermark: Image.Image
    path = Path(image_path) if image_path else None
    if path and path.exists():
        watermark = Image.open(path).convert("RGBA")
        target_height = max(1, round(watermark.height * target_width / watermark.width))
        watermark = watermark.resize((target_width, target_height), Image.Resampling.LANCZOS)
        watermark.putalpha(watermark.getchannel("A").point(lambda value: value * alpha_value // 255))
    else:
        font_size = max(14, round(base.width * float(np.clip(scale, 3, 60)) / 100.0 * 0.28))
        font = _load_text_font(font_size)
        probe = ImageDraw.Draw(overlay)
        bbox = probe.textbbox((0, 0), text, font=font, stroke_width=max(1, font_size // 30))
        watermark = Image.new("RGBA", (bbox[2] - bbox[0] + 12, bbox[3] - bbox[1] + 12), (0, 0, 0, 0))
        draw = ImageDraw.Draw(watermark)
        draw.text(
            (6 - bbox[0], 6 - bbox[1]),
            text,
            font=font,
            fill=(255, 255, 255, alpha_value),
            stroke_width=max(1, font_size // 30),
            stroke_fill=(0, 0, 0, alpha_value),
        )

    margin = max(12, round(min(base.size) * 0.025))
    if repeat:
        step_x = watermark.width + max(40, watermark.width // 2)
        step_y = watermark.height + max(40, watermark.height * 2)
        for y in range(margin, base.height, step_y):
            offset = step_x // 2 if (y // step_y) % 2 else 0
            for x in range(margin - offset, base.width, step_x):
                overlay.alpha_composite(watermark, (x, y))
    else:
        x, y = _anchor_position(position, base.width, base.height, margin)
        if "右" in position:
            x -= watermark.width
        elif "中" in position:
            x -= watermark.width // 2
        if "下" in position:
            y -= watermark.height
        elif position == "中":
            y -= watermark.height // 2
        overlay.alpha_composite(watermark, (x, y))

    result = np.asarray(Image.alpha_composite(base, overlay), dtype=np.uint8)
    if not source_has_alpha:
        result = result[:, :, :3]
    return np.ascontiguousarray(result)

