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


class ReplaceOperationCommand(QUndoCommand):
    def __init__(
        self, document: ImageDocument, index: int, operation: EditOperation,
        changed_callback: Callable[[], None],
    ) -> None:
        super().__init__("修改" + operation.label)
        self.document = document
        self.index = index
        self.before = document.operations[index]
        self.after = operation
        self.changed_callback = changed_callback

    def redo(self) -> None:
        self.document.replace_operation(self.index, self.after)
        self.changed_callback()

    def undo(self) -> None:
        self.document.replace_operation(self.index, self.before)
        self.changed_callback()


class RestoreOriginalCommand(QUndoCommand):
    def __init__(
        self, document: ImageDocument, changed_callback: Callable[[], None],
    ) -> None:
        super().__init__("恢复原图")
        self.document = document
        self.previous_operations = tuple(document.operations)
        self.changed_callback = changed_callback

    def redo(self) -> None:
        self.document.set_operations(())
        self.changed_callback()

    def undo(self) -> None:
        self.document.set_operations(self.previous_operations)
        self.changed_callback()

