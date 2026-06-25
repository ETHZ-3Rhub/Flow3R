from PySide6.QtCore import QObject, Signal, Qt

from flow3r.app.controller.controller import Controller
from flow3r.logger import get_logger

logger = get_logger(__name__)


class RecordingService(QObject):
    """Concrete app-scoped service for recording lifecycle actions and state.

    Acts as the thread boundary between the controller worker thread and the
    UI thread.  Inbound state signals from the controller are received via
    ``QueuedConnection`` and re-emitted on the UI thread.  Outbound action
    calls are dispatched to the controller via private relay signals, also
    using ``QueuedConnection``.

    One instance is created per application and shared across all
    ``GroupRecordingService`` wrappers.
    """

    # ------------------------------------------------------------------
    # Public state signals (controller thread → UI thread)
    # ------------------------------------------------------------------

    # (group_id: str, session_id: str, state: SessionStateBase)
    active_session_changed = Signal(str, str, object)
    active_session_snapshot = Signal(str, str, object)
    session_state_changed = Signal(str, str, object)

    # ------------------------------------------------------------------
    # Private relay signals (UI thread → controller thread)
    # ------------------------------------------------------------------

    _start_recording_requested = Signal(str, str)
    _stop_recording_requested = Signal(str, str)
    _set_recording_number_requested = Signal(str, int)
    _active_session_snapshot_requested = Signal(str)

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------

    def __init__(self, controller: Controller) -> None:
        super().__init__()

        # ── Controller thread → UI thread (force queued — signal-to-signal) ──
        controller.active_session_changed.connect(
            self.active_session_changed, Qt.ConnectionType.QueuedConnection
        )
        controller.active_session_snapshot.connect(
            self.active_session_snapshot, Qt.ConnectionType.QueuedConnection
        )
        controller.session_state_changed.connect(
            self.session_state_changed, Qt.ConnectionType.QueuedConnection
        )

        # ── UI thread → controller thread (force queued) ───────────────────
        self._start_recording_requested.connect(
            controller.start_recording, Qt.ConnectionType.QueuedConnection
        )
        self._stop_recording_requested.connect(
            controller.stop_recording, Qt.ConnectionType.QueuedConnection
        )
        self._set_recording_number_requested.connect(
            controller.set_recording_number, Qt.ConnectionType.QueuedConnection
        )
        self._active_session_snapshot_requested.connect(
            controller.send_active_session_snapshot, Qt.ConnectionType.QueuedConnection
        )

    # ------------------------------------------------------------------
    # Public API — bootstrap
    # ------------------------------------------------------------------

    def request_active_session_snapshot(self, group_id: str) -> None:
        """Ask the controller to re-emit ``active_session_snapshot`` for *group_id*.

        Use this to bootstrap a widget that was created before the session
        state signals from the current transaction were delivered.
        """
        self._active_session_snapshot_requested.emit(group_id)

    # ------------------------------------------------------------------
    # Public API — actions
    # ------------------------------------------------------------------

    def start_recording(self, group_id: str, session_id: str) -> None:
        """Request that *session_id* in *group_id* begins recording."""
        self._start_recording_requested.emit(group_id, session_id)

    def stop_recording(self, group_id: str, session_id: str) -> None:
        """Request that *session_id* in *group_id* stops recording."""
        self._stop_recording_requested.emit(group_id, session_id)

    def set_recording_number(self, group_id: str, number: int) -> None:
        """Set the recording number counter for *group_id* to *number*."""
        self._set_recording_number_requested.emit(group_id, number)

