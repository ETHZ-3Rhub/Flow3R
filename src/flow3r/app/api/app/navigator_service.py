from typing import Callable, Dict, Tuple

from PySide6.QtCore import QObject, Slot, Signal, Qt
from PySide6.QtWidgets import QWidget, QDialog

from flow3r.app.widgets.settings_menu_dialog import SettingsMenuDialog
from flow3r.core.api.app.app_context import IAppContext
from flow3r.core.settings.abc.settings_menu import ISettingsMenu

DialogFactory = Callable[..., QDialog]


class NavigatorService(QObject):
    """Centralised dialog-opening service.

    All dialogs opened through this service are parented to the main window
    and always open modally.  Each dialog is registered under a key tuple
    (e.g. ``("sources", "list")``) with a factory ``(app_context, parent,
    **kwargs) -> QDialog``.  The service injects *parent* automatically.

    Settings-menu dialogs are registered via :meth:`register_settings_menu`,
    which wraps the ``ISettingsMenu.widget_factory`` automatically.

    Use :meth:`register` during application startup and :meth:`open`
    wherever a dialog needs to be shown.
    """

    # Fired on the UI thread; ensures thread-safe registration from any thread.
    _register_requested = Signal(tuple, object)

    def __init__(self, default_parent: QWidget) -> None:
        super().__init__()
        self._factories: Dict[Tuple[str, ...], DialogFactory] = {}
        self._default_parent = default_parent
        self.__app_context: IAppContext | None = None

        self._register_requested.connect(
            self._on_register_requested, Qt.ConnectionType.BlockingQueuedConnection
        )

    @property
    def _app_context(self) -> IAppContext:
        assert self.__app_context is not None
        return self.__app_context

    def set_app_context(self, app_context: IAppContext):
        self.__app_context = app_context

    # ------------------------------------------------------------------
    # Registration
    # ------------------------------------------------------------------

    def register(self, key: Tuple[str, ...], factory: DialogFactory) -> None:
        """Register a dialog factory under *key*.

        If called from a non-UI thread, dispatching is handled internally
        so non-UI callers (e.g., an app-level plugin) can safely call this
        during plugin initialisation.
        """
        if self.thread() is not QObject.thread(self):
            self._register_requested.emit(key, factory)
        else:
            self._on_register_requested(key, factory)

    def register_settings_menu(
        self, key: Tuple[str, ...], settings_menu: ISettingsMenu
    ) -> None:
        """Register a settings-menu dialog under *key*.

        The ``ISettingsMenu.widget_factory`` is wrapped in a
        :class:`SettingsMenuDialog` automatically.
        """

        def factory(app_context, parent, **kwargs):
            dialog = SettingsMenuDialog(app_context, settings_menu.widget_factory, parent=parent)
            title = kwargs.get("title") or settings_menu.path[-1]
            dialog.setWindowTitle(title)
            return dialog

        self.register(key, factory)

    @Slot(tuple, object)
    def _on_register_requested(self, key: Tuple[str, ...], factory: DialogFactory) -> None:
        self._factories[key] = factory

    # ------------------------------------------------------------------
    # Open
    # ------------------------------------------------------------------

    def open(self, key: Tuple[str, ...], **kwargs) -> None:
        """Create and show the dialog registered under *key*.

        The dialog is always parented to the main window and opened modally.
        Extra keyword arguments are forwarded to the factory.
        """
        factory = self._factories[key]
        dialog = factory(self._app_context, self._default_parent, **kwargs)
        dialog.exec()
