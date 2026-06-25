from typing import Protocol

from flow3r.core.visualization.abc.visualizer_handle import IConnectableSignal


class IRecordingService(Protocol):
    """App-scoped service for recording lifecycle actions and state signals.

    All signals carry thread-safe, queued-connection semantics — callers on the
    UI thread can connect slots directly without worrying about the controller
    worker thread.

    Signal payloads
    ---------------
    active_session_changed / active_session_snapshot
        (group_id: str, session_id: str, state: SessionStateBase)
    session_state_changed
        (group_id: str, session_id: str, state: SessionStateBase) — fires for
        *all* sessions (including finishing ones), not only the active session.
    group_changed / group_snapshot
        (group_config: GroupConfig)

    Widgets bound to a single group should prefer the group-scoped
    ``IGroupRecordingService`` wrapper, which pre-filters all signals and
    drops the ``group_id`` parameter from every action.
    """

    # ------------------------------------------------------------------
    # State signals (controller thread → UI thread)
    # ------------------------------------------------------------------

    @property
    def active_session_changed(self) -> IConnectableSignal:
        """Emitted when the active session for a group changes."""
        ...

    @property
    def session_state_changed(self) -> IConnectableSignal:
        """Emitted on any session state change, including non-active sessions."""
        ...

    # ------------------------------------------------------------------
    # Actions (UI thread → controller)
    # ------------------------------------------------------------------

    def start_recording(self, group_id: str, session_id: str) -> None:
        """Request that *session_id* in *group_id* begins recording."""
        ...

    def stop_recording(self, group_id: str, session_id: str) -> None:
        """Request that *session_id* in *group_id* stops recording."""
        ...

    def set_recording_number(self, group_id: str, number: int) -> None:
        """Set the recording number counter for *group_id* to *number*."""
        ...
