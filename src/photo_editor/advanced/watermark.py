"""Visible text or PNG watermark compositing."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from photo_editor import APP_NAME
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


def _watermark_tile(
    width: int, text: str, image_path: str, opacity: int, scale: int
) -> Image.Image:
    alpha_value = round(255 * float(np.clip(opacity, 1, 100)) / 100.0)
    fraction = float(np.clip(scale, 3, 60)) / 100
    target_width = max(24, round(width * fraction))

    watermark: Image.Image
    path = Path(image_path) if image_path else None
    if path and path.is_file():
        with Image.open(path) as image:
            watermark = image.convert("RGBA")
        target_height = max(1, round(watermark.height * target_width / watermark.width))
        watermark = watermark.resize((target_width, target_height), Image.Resampling.LANCZOS)
        watermark.putalpha(watermark.getchannel("A").point(lambda value: value * alpha_value // 255))
    else:
        font_size = max(14, round(width * fraction * 0.28))
        font = _load_text_font(font_size)
        probe = ImageDraw.Draw(Image.new("L", (1, 1)))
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
    return watermark


def _watermark_origin(
    width: int, height: int, tile: Image.Image, position: str,
    x_percent: float | None, y_percent: float | None,
) -> tuple[int, int]:
    if x_percent is not None and y_percent is not None:
        return (
            round(width * np.clip(x_percent, 0, 100) / 100 - tile.width / 2),
            round(height * np.clip(y_percent, 0, 100) / 100 - tile.height / 2),
        )
    margin = max(12, round(min(width, height) * 0.025))
    x, y = _anchor_position(position, width, height, margin)
    if "右" in position:
        x -= tile.width
    elif "中" in position:
        x -= tile.width // 2
    if "下" in position:
        y -= tile.height
    elif position == "中":
        y -= tile.height // 2
    return x, y


def watermark_bounds(
    width: int,
    height: int,
    text: str = "",
    image_path: str = "",
    opacity: int = 28,
    scale: int = 16,
    position: str = "右下",
    repeat: bool = False,
    x_percent: float | None = None,
    y_percent: float | None = None,
) -> tuple[int, int, int, int] | None:
    if repeat or not (text or image_path):
        return None
    tile = _watermark_tile(width, text, image_path, opacity, scale)
    x, y = _watermark_origin(width, height, tile, position, x_percent, y_percent)
    return x, y, tile.width, tile.height


def add_watermark(
    pixels: np.ndarray,
    text: str = "",
    image_path: str = "",
    opacity: int = 28,
    scale: int = 16,
    position: str = "右下",
    repeat: bool = False,
    x_percent: float | None = None,
    y_percent: float | None = None,
) -> np.ndarray:
    if not text and not image_path:
        return pixels.copy()
    source_has_alpha = pixels.ndim == 3 and pixels.shape[2] == 4
    if pixels.ndim == 2:
        base = Image.fromarray(pixels, mode="L").convert("RGBA")
    else:
        base = Image.fromarray(pixels, mode="RGBA" if source_has_alpha else "RGB").convert("RGBA")
    watermark = _watermark_tile(base.width, text, image_path, opacity, scale)
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))

    margin = max(12, round(min(base.size) * 0.025))
    if repeat:
        step_x = watermark.width + max(40, watermark.width // 2)
        step_y = watermark.height + max(40, watermark.height * 2)
        for y in range(margin, base.height, step_y):
            offset = step_x // 2 if (y // step_y) % 2 else 0
            for x in range(margin - offset, base.width, step_x):
                overlay.alpha_composite(watermark, (x, y))
    else:
        x, y = _watermark_origin(base.width, base.height, watermark, position, x_percent, y_percent)
        overlay.alpha_composite(watermark, (x, y))

    result = np.asarray(Image.alpha_composite(base, overlay), dtype=np.uint8)
    if not source_has_alpha:
        result = result[:, :, :3]
    return np.ascontiguousarray(result)


def footer_timestamp(path: Path | None) -> tuple[str, str]:
    """Read capture time when available, otherwise label the local generation time."""
    if path is not None:
        try:
            with Image.open(path) as photo:
                exif = photo.getexif()
                captured = exif.get_ifd(34665).get(36867) or exif.get(36867) or exif.get(306)
                if captured:
                    date = datetime.strptime(captured, "%Y:%m:%d %H:%M:%S")
                    return "拍摄时间", date.strftime("%Y.%m.%d  %H:%M")
        except (OSError, ValueError, TypeError, SyntaxError):
            pass
    return "生成时间", datetime.now().strftime("%Y.%m.%d  %H:%M")


def add_export_footer(
    pixels: np.ndarray, title: str, timestamp: str = "", time_label: str = "拍摄时间",
) -> np.ndarray:
    """Append the title strip and branded date card below the photograph."""
    photo = Image.fromarray(pixels).convert("RGBA" if pixels.ndim == 3 and pixels.shape[2] == 4 else "RGB")
    width, height = photo.size
    # Lay out against a minimum canvas so all elements scale together on tiny images.
    design_width = max(480, width)
    header = round(design_width * 0.052)
    card = round(design_width * 0.116)
    footer = Image.new("RGB", (design_width, header + card), "#fcfbf8")
    draw = ImageDraw.Draw(footer)
    draw.rectangle((0, 0, design_width - 1, header - 1), fill="#141518")
    draw.text((design_width / 2, header / 2), title[:28], fill="#f4f0e7",
              font=_load_text_font(round(design_width * 0.024)), anchor="mm")

    margin = round(design_width * 0.035)
    center = header + card / 2
    radius = round(design_width * 0.024)
    cx = margin + radius
    ink = "#202124"
    draw.ellipse((cx - radius, center - radius, cx + radius, center + radius), fill="#f3c74f")
    # Original mark: a darkroom aperture with six offset blades.
    angles = np.arange(6) * np.pi / 3
    for angle in angles:
        points = [
            (cx + np.cos(angle + offset) * radius * scale,
             center + np.sin(angle + offset) * radius * scale)
            for offset, scale in ((0, .69), (.90, .69), (1.64, .24), (.40, .29))
        ]
        draw.polygon(points, fill=ink)
    brand_x = cx + radius + margin * .44
    draw.text((brand_x, center - card * .12), APP_NAME, fill=ink,
              font=_load_text_font(round(design_width * .029)), anchor="lm")
    draw.text((brand_x, center + card * .20), "PHOTO EDITOR", fill="#626168",
              font=_load_text_font(round(design_width * .013)), anchor="lm")
    right = design_width - margin
    draw.text((right, center - card * .18), time_label, fill="#626168",
              font=_load_text_font(round(design_width * .015)), anchor="rm")
    draw.text((right, center + card * .14), timestamp, fill=ink,
              font=_load_text_font(round(design_width * .027)), anchor="rm")
    if design_width != width:
        footer = footer.resize((width, max(1, round(footer.height * width / design_width))), Image.Resampling.LANCZOS)
    result = Image.new(photo.mode, (width, height + footer.height))
    result.paste(photo, (0, 0))
    result.paste(footer, (0, height))
    return np.asarray(result).copy()
