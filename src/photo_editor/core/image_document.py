"""Image document model with Unicode-safe file loading."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from photo_editor.advanced.watermark import add_export_footer
from photo_editor.operations.basic import EditOperation, apply_operation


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
    operations: list[EditOperation] = field(default_factory=list, repr=False)
    export_path: Path | None = None
    _render_cache: np.ndarray | None = field(default=None, init=False, repr=False)
    _rendered_count: int = field(default=0, init=False, repr=False)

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

        try:
            decoded = cv2.imdecode(encoded, cv2.IMREAD_UNCHANGED)
        except cv2.error as exc:
            raise ImageLoadError("文件不是有效图片，或图片内容已经损坏。") from exc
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
        self.operations.clear()
        self.export_path = None
        self._render_cache = None
        return self.source_pixels

    def close(self) -> None:
        self.source_path = None
        self.source_pixels = None
        self.operations.clear()
        self.export_path = None
        self._render_cache = None

    def add_operation(self, operation: EditOperation) -> None:
        if not self.is_open:
            raise RuntimeError("没有已打开的图片。")
        self.operations.append(operation)

    def remove_last_operation(self) -> EditOperation:
        if not self.operations:
            raise RuntimeError("没有可移除的图像操作。")
        operation = self.operations.pop()
        self._render_cache = None
        return operation

    def replace_operation(self, index: int, operation: EditOperation) -> None:
        self.operations[index] = operation
        self._render_cache = None

    def set_operations(self, operations: tuple[EditOperation, ...]) -> None:
        self.operations[:] = operations
        self._render_cache = None

    def render(
        self, preview: EditOperation | None = None, *, replace_index: int | None = None
    ) -> np.ndarray:
        if self.source_pixels is None:
            raise RuntimeError("没有已打开的图片。")
        if preview is not None and replace_index is not None:
            result = self.source_pixels
            for index, operation in enumerate(self.operations):
                result = apply_operation(result, preview if index == replace_index else operation)
            return result.copy()
        start = 0 if self._render_cache is None else self._rendered_count
        if self._render_cache is None or start < len(self.operations):
            result = self.source_pixels if self._render_cache is None else self._render_cache
            for operation in self.operations[start:]:
                result = apply_operation(result, operation)
            self._render_cache = result.copy()
            self._rendered_count = len(self.operations)
        result = self._render_cache
        if preview is not None:
            result = apply_operation(result, preview)
        return result.copy()

    def save(
        self, path: str | Path, jpeg_quality: int = 95, *,
        footer: tuple[str, str, str] | None = None,
    ) -> Path:
        output_path = Path(path)
        suffix = output_path.suffix.lower()
        if suffix not in SUPPORTED_EXTENSIONS:
            raise ValueError(f"暂不支持导出 {suffix or '无扩展名'} 格式。")

        pixels = self.render()
        if footer is not None:
            pixels = add_export_footer(pixels, *footer)
        if pixels.ndim == 3 and pixels.shape[2] == 4:
            conversion = (
                cv2.COLOR_RGBA2BGR
                if suffix in {".jpg", ".jpeg"}
                else cv2.COLOR_RGBA2BGRA
            )
            encoded_pixels = cv2.cvtColor(pixels, conversion)
        elif pixels.ndim == 3:
            encoded_pixels = cv2.cvtColor(pixels, cv2.COLOR_RGB2BGR)
        else:
            encoded_pixels = pixels

        params: list[int] = []
        if suffix in {".jpg", ".jpeg"}:
            params = [cv2.IMWRITE_JPEG_QUALITY, int(np.clip(jpeg_quality, 1, 100))]
        success, encoded = cv2.imencode(suffix, encoded_pixels, params)
        if not success:
            raise OSError("图像编码失败。")
        try:
            encoded.tofile(output_path)
        except OSError as exc:
            raise OSError(f"无法写入文件：{output_path}") from exc
        self.export_path = output_path.resolve()
        return self.export_path

