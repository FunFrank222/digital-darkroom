"""Dark-channel-prior image dehazing."""

from __future__ import annotations

import cv2
import numpy as np


def _dark_channel(rgb: np.ndarray, window: int) -> np.ndarray:
    minimum = np.min(rgb, axis=2)
    kernel_size = max(3, int(window) | 1)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (kernel_size, kernel_size))
    return cv2.erode(minimum, kernel)


def _estimate_atmospheric_light(rgb: np.ndarray, dark: np.ndarray) -> np.ndarray:
    flat_dark = dark.ravel()
    count = max(1, int(flat_dark.size * 0.001))
    indices = np.argpartition(flat_dark, -count)[-count:]
    candidates = rgb.reshape(-1, 3)[indices]
    brightest = candidates[np.argmax(np.sum(candidates, axis=1))]
    return np.maximum(brightest, 1e-3)


def dehaze(
    pixels: np.ndarray,
    strength: int = 70,
    window: int = 15,
    min_transmission: int = 10,
) -> np.ndarray:
    """Recover a hazy image with a strength-blended dark channel prior."""

    if strength <= 0:
        return pixels.copy()
    alpha = None
    if pixels.ndim == 2:
        rgb_u8 = cv2.cvtColor(pixels, cv2.COLOR_GRAY2RGB)
    elif pixels.shape[2] == 4:
        rgb_u8 = pixels[:, :, :3]
        alpha = pixels[:, :, 3:4]
    else:
        rgb_u8 = pixels

    rgb = rgb_u8.astype(np.float32) / 255.0
    dark = _dark_channel(rgb, window)
    atmospheric = _estimate_atmospheric_light(rgb, dark)
    normalized = rgb / atmospheric.reshape(1, 1, 3)
    transmission = 1.0 - 0.95 * _dark_channel(normalized, window)

    guide = cv2.cvtColor(rgb_u8, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0
    radius = max(5, int(window) | 1)
    if hasattr(cv2, "ximgproc") and hasattr(cv2.ximgproc, "guidedFilter"):
        transmission = cv2.ximgproc.guidedFilter(
            guide=guide,
            src=transmission.astype(np.float32),
            radius=radius,
            eps=1e-3,
        )
    else:
        transmission = cv2.bilateralFilter(
            transmission.astype(np.float32), 9, 0.08, float(radius)
        )

    floor = float(np.clip(min_transmission, 1, 95)) / 100.0
    transmission = np.maximum(transmission, floor)[:, :, None]
    recovered = (rgb - atmospheric) / transmission + atmospheric
    recovered = np.clip(recovered, 0.0, 1.0)
    blend = float(np.clip(strength, 0, 100)) / 100.0
    result = np.clip(np.rint((rgb * (1.0 - blend) + recovered * blend) * 255), 0, 255).astype(np.uint8)
    if alpha is not None:
        result = np.concatenate((result, alpha.copy()), axis=2)
    return np.ascontiguousarray(result)

