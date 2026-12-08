"""Undo and redo tool previews before they are applied to the document."""

from photo_editor.operations.basic import EditOperation


class PreviewHistory:
    def __init__(self) -> None:
        self.reset()

    def reset(self, initial: EditOperation | None = None) -> None:
        self._states = [initial]
        self._index = 0
        self._gesture_start: int | None = None

    @property
    def can_undo(self) -> bool:
        return self._index > 0

    @property
    def can_redo(self) -> bool:
        return self._index + 1 < len(self._states)

    def begin_gesture(self) -> None:
        self._gesture_start = self._index

    def end_gesture(self) -> None:
        self._gesture_start = None

    def record(self, operation: EditOperation | None) -> None:
        if operation == self._states[self._index]:
            return
        del self._states[self._index + 1:]
        start = self._gesture_start
        if start is not None and self._index > start:
            self._states.pop()
            self._index = start
            if operation == self._states[start]:
                return
        self._states.append(operation)
        self._index += 1

    def step(self, offset: int) -> EditOperation | None:
        self.end_gesture()
        self._index += offset
        return self._states[self._index]
