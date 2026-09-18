"""Image document model with Unicode-safe file loading."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np


SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"}


class ImageLoadError(ValueError):
    """Raised when a selected file cannot be decoded as an image."""


@dataclass(slots=True)
class ImageDocument:
    """Holds the immutable source image for one editing session.

    Pixel data uses RGB or RGBA channel order so the model has one clear
    boundary between OpenCV's BGR convention and the Qt display layer.
    """

    source_path: Path | None = None
    source_pixels: np.ndarray | None = field(default=None, repr=False)

    @property
    def is_open(self) -> bool:
        return self.source_pixels is not None

    @property
    def width(self) -> int:
        return 0 if self.source_pixels is None else int(self.source_pixels.shape[1])

    @property
    def height(self) -> int:
        return 0 if self.source_pixels is None else int(self.source_pixels.shape[0])

    @property
    def channels(self) -> int:
        if self.source_pixels is None:
            return 0
        return 1 if self.source_pixels.ndim == 2 else int(self.source_pixels.shape[2])

    def open(self, path: str | Path) -> np.ndarray:
        image_path = Path(path)
        if image_path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            raise ImageLoadError(f"暂不支持 {image_path.suffix or '无扩展名'} 格式。")

        try:
            encoded = np.fromfile(image_path, dtype=np.uint8)
        except OSError as exc:
            raise ImageLoadError(f"无法读取文件：{image_path}") from exc

        decoded = cv2.imdecode(encoded, cv2.IMREAD_UNCHANGED)
        if decoded is None:
            raise ImageLoadError("文件不是有效图片，或图片内容已经损坏。")

        if decoded.ndim == 2:
            pixels = decoded
        elif decoded.shape[2] == 4:
            pixels = cv2.cvtColor(decoded, cv2.COLOR_BGRA2RGBA)
        else:
            pixels = cv2.cvtColor(decoded, cv2.COLOR_BGR2RGB)

        self.source_path = image_path.resolve()
        self.source_pixels = np.ascontiguousarray(pixels)
        return self.source_pixels

    def close(self) -> None:
        self.source_path = None
        self.source_pixels = None

