from pathlib import Path

import cv2
import numpy as np
import pytest

from photo_editor.core.image_document import ImageDocument, ImageLoadError


def write_png(path: Path, bgr_pixels: np.ndarray) -> None:
    success, encoded = cv2.imencode(".png", bgr_pixels)
    assert success
    encoded.tofile(path)


def test_opens_image_from_unicode_path(tmp_path: Path) -> None:
    path = tmp_path / "中文测试图.png"
    bgr = np.zeros((12, 18, 3), dtype=np.uint8)
    bgr[:, :] = (10, 20, 30)
    write_png(path, bgr)

    document = ImageDocument()
    pixels = document.open(path)

    assert document.is_open
    assert (document.width, document.height, document.channels) == (18, 12, 3)
    assert pixels[0, 0].tolist() == [30, 20, 10]


def test_rejects_unsupported_extension(tmp_path: Path) -> None:
    path = tmp_path / "not-an-image.txt"
    path.write_text("hello", encoding="utf-8")

    with pytest.raises(ImageLoadError, match="暂不支持"):
        ImageDocument().open(path)


def test_rejects_corrupted_supported_file(tmp_path: Path) -> None:
    path = tmp_path / "broken.png"
    path.write_bytes(b"not a png")

    with pytest.raises(ImageLoadError, match="损坏"):
        ImageDocument().open(path)


def test_rejects_empty_image_without_replacing_current_document(tmp_path: Path) -> None:
    original = tmp_path / "sample.png"
    write_png(original, np.zeros((5, 7, 3), dtype=np.uint8))
    document = ImageDocument()
    document.open(original)
    empty = tmp_path / "empty.png"
    empty.touch()

    with pytest.raises(ImageLoadError, match="损坏"):
        document.open(empty)

    assert document.source_path == original
    assert (document.width, document.height, document.channels) == (7, 5, 3)


def test_close_clears_document(tmp_path: Path) -> None:
    path = tmp_path / "sample.png"
    write_png(path, np.zeros((5, 7, 3), dtype=np.uint8))
    document = ImageDocument()
    document.open(path)

    document.close()

    assert not document.is_open
    assert document.source_path is None
    assert (document.width, document.height, document.channels) == (0, 0, 0)

