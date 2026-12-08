"""Map text and watermark controls to their rendered positions on the canvas."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QPainterPath, QTransform

from photo_editor.advanced.watermark import watermark_bounds
from photo_editor.core.image_document import ImageDocument
from photo_editor.operations.basic import EditOperation, crop_bounds, free_rotation_transform, text_bounds


def affine_to_qtransform(matrix) -> QTransform:
    (a, b, x), (c, d, y) = matrix
    return QTransform(a, c, b, d, x, y)


def _geometry_step(
    operation: EditOperation, width: int, height: int
) -> tuple[QTransform, int, int] | None:
    if operation.kind == "crop":
        left, top, right, bottom = crop_bounds(width, height, **operation.params)
        return QTransform.fromTranslate(-left, -top), right - left, bottom - top
    if operation.kind != "rotate":
        return None
    if "angle" in operation.params:
        matrix, size = free_rotation_transform(width, height, operation.params["angle"])
        return affine_to_qtransform(matrix), *size
    turns = operation.params["turns"] % 4
    if turns == 1:
        return QTransform(0, -1, 1, 0, 0, width), height, width
    if turns == 2:
        return QTransform(-1, 0, 0, -1, width, height), width, height
    if turns == 3:
        return QTransform(0, 1, -1, 0, height, 0), height, width
    return None


def _image_bounds(width: int, height: int) -> QPainterPath:
    bounds = QPainterPath()
    bounds.addRect(0, 0, width, height)
    return bounds


@dataclass
class OverlayPlacement:
    bounds: QRectF
    to_canvas: QTransform
    width: int
    height: int
    x_percent: float
    y_percent: float

    def moved_position(self, dx: float, dy: float) -> tuple[float, float]:
        inverse, _ = self.to_canvas.inverted()
        local = inverse.map(QPointF(dx, dy)) - inverse.map(QPointF())
        return (
            min(100, max(0, self.x_percent + 100 * local.x() / self.width)),
            min(100, max(0, self.y_percent + 100 * local.y() / self.height)),
        )


def locate_overlay(
    document: ImageDocument, operation: EditOperation, replace_index: int | None
) -> OverlayPlacement | None:
    width, height = document.width, document.height
    anchor = None
    transform = QTransform()
    path = QPainterPath()
    if replace_index is None:
        sequence = [*document.operations, operation]
        replace_index = len(document.operations)
    else:
        sequence = document.operations

    for index, current in enumerate(sequence):
        if index == replace_index:
            params = operation.params
            if operation.kind == "text" and params["text"]:
                x, y = params["x_percent"], params["y_percent"]
                left, top, right, bottom = text_bounds(
                    width, height, params["text"], params["font_size"], params["stroke_width"], x, y
                )
                rect = QRectF(left, top, right - left, bottom - top)
            elif operation.kind == "watermark":
                bounds = watermark_bounds(width, height, **params)
                if bounds is None:
                    return None
                rect = QRectF(*bounds)
                x = 100 * rect.center().x() / width
                y = 100 * rect.center().y() / height
            else:
                return None
            anchor = (width, height, x, y)
            path.addRect(rect)
            path = path.intersected(_image_bounds(width, height))
        elif (geometry := _geometry_step(current, width, height)) is not None:
            step, width, height = geometry
            if anchor is not None:
                transform = transform * step
                path = step.map(path).intersected(_image_bounds(width, height))

    if anchor is None or path.isEmpty():
        return None
    return OverlayPlacement(path.boundingRect(), transform, *anchor)
