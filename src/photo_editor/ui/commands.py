"""Undoable commands for the editor."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtGui import QUndoCommand

from photo_editor.core.image_document import ImageDocument
from photo_editor.operations.basic import EditOperation


class AddOperationCommand(QUndoCommand):
    def __init__(
        self,
        document: ImageDocument,
        operation: EditOperation,
        changed_callback: Callable[[], None],
    ) -> None:
        super().__init__(operation.label)
        self.document = document
        self.operation = operation
        self.changed_callback = changed_callback

    def redo(self) -> None:
        self.document.add_operation(self.operation)
        self.changed_callback()

    def undo(self) -> None:
        removed = self.document.remove_last_operation()
        if removed != self.operation:
            raise RuntimeError("编辑历史与操作管线不同步。")
        self.changed_callback()

