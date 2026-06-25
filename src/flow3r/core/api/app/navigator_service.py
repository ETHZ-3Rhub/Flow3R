from typing import Callable, Tuple, Protocol

from PySide6.QtWidgets import QDialog

DialogFactory = Callable[..., QDialog]


class INavigatorService(Protocol):
    def open(self, key: Tuple[str, ...], **kwargs) -> None: ...
