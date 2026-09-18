"""Non-destructive basic operations used by the MVP editing pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np


@dataclass(frozen=True, slots=True)
class EditOperation:
    kind: str
    label: str
    params: dict[str, Any] = field(default_factory=dict)


def apply_operation(pixels: np.ndarray, operation: EditOperation) -> np.ndarray:
    if operation.kind == "adjust":
        return apply_adjustments(pixels, **operation.params)
    if operation.kind == "rotate":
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
) -> np.ndarray:
    """Apply MVP tone controls.

    Brightness, contrast and saturation use a -100..100 UI range. Exposure is
    expressed in tenths of an EV so a value of 10 means +1 EV.
    """

    if not any((brightness, exposure, contrast, saturation)):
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

    result = np.clip(np.rint(working * 255.0), 0, 255).astype(np.uint8)
    if alpha is not None:
        result = np.concatenate((result, alpha.copy()), axis=2)
    return np.ascontiguousarray(result)


def apply_crop(
    pixels: np.ndarray,
    x: int,
    y: int,
    width: int,
    height: int,
) -> np.ndarray:
    image_height, image_width = pixels.shape[:2]
    left = int(np.clip(x, 0, image_width - 1))
    top = int(np.clip(y, 0, image_height - 1))
    right = int(np.clip(left + width, left + 1, image_width))
    bottom = int(np.clip(top + height, top + 1, image_height))
    return np.ascontiguousarray(pixels[top:bottom, left:right])

