from typing import Dict, List, Optional, Set

from PySide6.QtCore import QObject, Signal, Qt

from flow3r.app.config.app_config import AppConfig
from flow3r.app.config.group_config import GroupConfig
from flow3r.app.config.pipeline_config import PipelineConfig
from flow3r.app.config.placeholder_config import PlaceholderConfig
from flow3r.app.config.source_config import SourceConfig
from flow3r.app.controller.controller import Controller


class ConfigService(QObject):
    """Concrete app-scoped service for reading, writing, and observing config entities.

    Acts as the thread boundary between the controller worker thread and the
    UI thread.  Inbound state signals from the controller are received via
    ``QueuedConnection`` and re-emitted on the UI thread.  Outbound action
    calls are dispatched to the controller via private relay signals, also
    using ``QueuedConnection``.

    One instance is created per application and exposed through ``AppContext``.
    """

    # ------------------------------------------------------------------
    # Public state signals (controller thread → UI thread)
    # ------------------------------------------------------------------

    # (app_config: AppConfig)
    config_changed = Signal(AppConfig)

    # Sources
    source_added = Signal(SourceConfig)
    source_changed = Signal(SourceConfig)
    source_removed = Signal(str)

    # Groups
    group_added = Signal(GroupConfig)
    group_changed = Signal(GroupConfig)
    group_snapshot = Signal(GroupConfig)
    group_removed = Signal(str)

    # Pipelines
    pipeline_added = Signal(PipelineConfig)
    pipeline_changed = Signal(PipelineConfig)
    pipeline_removed = Signal(str)

    # Placeholders
    placeholder_added = Signal(PlaceholderConfig)
    placeholder_changed = Signal(PlaceholderConfig)
    placeholder_removed = Signal(str)

    # ------------------------------------------------------------------
    # Private relay signals (UI thread → controller thread)
    # ------------------------------------------------------------------

    # Sources
    _add_source_requested = Signal(object)
    _edit_source_requested = Signal(object)
    _remove_source_requested = Signal(str)
    _assign_group_requested = Signal(str, object)           # source_id, group_id
    _assign_pipeline_to_source_requested = Signal(str, object)  # source_id, pipeline_id

    # Groups
    _add_group_requested = Signal(object)
    _edit_group_requested = Signal(object, bool)            # group_config, propagate_duration
    _remove_group_requested = Signal(str)
    _set_pipeline_assignment_requested = Signal(str, object, object)

    # Pipelines
    _add_pipeline_requested = Signal(object)
    _edit_pipeline_requested = Signal(object)
    _remove_pipeline_requested = Signal(str)

    # Placeholders
    _add_placeholder_requested = Signal(object)
    _edit_placeholder_requested = Signal(object)
    _remove_placeholder_requested = Signal(str)
    _reorder_placeholders_requested = Signal(list)
    _update_placeholder_values_requested = Signal(object, object)

    # Group snapshot (bootstrap)
    _group_snapshot_requested = Signal(str)

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------

    def __init__(self, controller: Controller) -> None:
        super().__init__()

        # ── Controller thread → UI thread (force queued — signal-to-signal) ──
        controller.config_changed.connect(
            self.config_changed, Qt.ConnectionType.QueuedConnection
        )
        controller.source_added.connect(
            self.source_added, Qt.ConnectionType.QueuedConnection
        )
        controller.source_changed.connect(
            self.source_changed, Qt.ConnectionType.QueuedConnection
        )
        controller.source_removed.connect(
            self.source_removed, Qt.ConnectionType.QueuedConnection
        )
        controller.group_added.connect(
            self.group_added, Qt.ConnectionType.QueuedConnection
        )
        controller.group_changed.connect(
            self.group_changed, Qt.ConnectionType.QueuedConnection
        )
        controller.group_snapshot.connect(
            self.group_snapshot, Qt.ConnectionType.QueuedConnection
        )
        controller.group_removed.connect(
            self.group_removed, Qt.ConnectionType.QueuedConnection
        )
        controller.pipeline_added.connect(
            self.pipeline_added, Qt.ConnectionType.QueuedConnection
        )
        controller.pipeline_changed.connect(
            self.pipeline_changed, Qt.ConnectionType.QueuedConnection
        )
        controller.pipeline_removed.connect(
            self.pipeline_removed, Qt.ConnectionType.QueuedConnection
        )
        controller.placeholder_added.connect(
            self.placeholder_added, Qt.ConnectionType.QueuedConnection
        )
        controller.placeholder_changed.connect(
            self.placeholder_changed, Qt.ConnectionType.QueuedConnection
        )
        controller.placeholder_removed.connect(
            self.placeholder_removed, Qt.ConnectionType.QueuedConnection
        )

        # ── UI thread → controller thread (force queued) ───────────────────
        self._add_source_requested.connect(
            controller.add_source, Qt.ConnectionType.QueuedConnection
        )
        self._edit_source_requested.connect(
            controller.edit_source, Qt.ConnectionType.QueuedConnection
        )
        self._remove_source_requested.connect(
            controller.remove_source, Qt.ConnectionType.QueuedConnection
        )
        self._assign_group_requested.connect(
            controller.assign_group, Qt.ConnectionType.QueuedConnection
        )
        self._assign_pipeline_to_source_requested.connect(
            controller.assign_pipeline_to_source, Qt.ConnectionType.QueuedConnection
        )

        self._add_group_requested.connect(
            controller.add_group, Qt.ConnectionType.QueuedConnection
        )
        self._edit_group_requested.connect(
            controller.edit_group, Qt.ConnectionType.QueuedConnection
        )
        self._remove_group_requested.connect(
            controller.remove_group, Qt.ConnectionType.QueuedConnection
        )
        self._set_pipeline_assignment_requested.connect(
            controller.set_pipeline_assignment, Qt.ConnectionType.QueuedConnection
        )

        self._add_pipeline_requested.connect(
            controller.add_pipeline, Qt.ConnectionType.QueuedConnection
        )
        self._edit_pipeline_requested.connect(
            controller.edit_pipeline, Qt.ConnectionType.QueuedConnection
        )
        self._remove_pipeline_requested.connect(
            controller.remove_pipeline, Qt.ConnectionType.QueuedConnection
        )

        self._add_placeholder_requested.connect(
            controller.add_placeholder, Qt.ConnectionType.QueuedConnection
        )
        self._edit_placeholder_requested.connect(
            controller.edit_placeholder, Qt.ConnectionType.QueuedConnection
        )
        self._remove_placeholder_requested.connect(
            controller.remove_placeholder, Qt.ConnectionType.QueuedConnection
        )
        self._reorder_placeholders_requested.connect(
            controller.reorder_placeholders, Qt.ConnectionType.QueuedConnection
        )
        self._update_placeholder_values_requested.connect(
            controller.update_placeholder_values, Qt.ConnectionType.QueuedConnection
        )

        self._group_snapshot_requested.connect(
            controller.send_group_snapshot, Qt.ConnectionType.QueuedConnection
        )

    # ------------------------------------------------------------------
    # Public API — Actions: Sources
    # ------------------------------------------------------------------

    def add_source(self, source_config: SourceConfig) -> None:
        """Create a new source from *source_config*."""
        self._add_source_requested.emit(source_config)

    def edit_source(self, source_config: SourceConfig) -> None:
        """Replace an existing source's config."""
        self._edit_source_requested.emit(source_config)

    def remove_source(self, source_id: str) -> None:
        """Delete the source identified by *source_id*."""
        self._remove_source_requested.emit(source_id)

    def assign_group_to_source(self, source_id: str, group_id: Optional[str]) -> None:
        """Assign *source_id* to *group_id*, or unassign if ``None``."""
        self._assign_group_requested.emit(source_id, group_id)

    def assign_pipeline_to_source(self, source_id: str, pipeline_id: Optional[str]) -> None:
        """Assign a pipeline to an implicit (single-source) group, or unassign if ``None``."""
        self._assign_pipeline_to_source_requested.emit(source_id, pipeline_id)

    # ------------------------------------------------------------------
    # Public API — Actions: Groups
    # ------------------------------------------------------------------

    def add_group(self, group_config: GroupConfig) -> None:
        """Create a new group from *group_config*."""
        self._add_group_requested.emit(group_config)

    def edit_group(self, group_config: GroupConfig, propagate_duration: bool = False) -> None:
        """Replace an existing group's config.

        Set *propagate_duration* to ``True`` to also update the recording
        duration of an already-running session.
        """
        self._edit_group_requested.emit(group_config, propagate_duration)

    def remove_group(self, group_id: str) -> None:
        """Delete the group identified by *group_id*."""
        self._remove_group_requested.emit(group_id)

    def set_pipeline_assignment(
        self,
        group_id: str,
        pipeline_ids: Set[str],
        source_mapping: Optional[Dict[str, Dict[str, str]]] = None,
    ) -> None:
        """Set which pipelines are active for *group_id* and how their inputs map to sources."""
        self._set_pipeline_assignment_requested.emit(group_id, pipeline_ids, source_mapping)

    # ------------------------------------------------------------------
    # Public API — Actions: Pipelines
    # ------------------------------------------------------------------

    def add_pipeline(self, pipeline_config: PipelineConfig) -> None:
        """Create a new pipeline from *pipeline_config*."""
        self._add_pipeline_requested.emit(pipeline_config)

    def edit_pipeline(self, pipeline_config: PipelineConfig) -> None:
        """Replace an existing pipeline's config."""
        self._edit_pipeline_requested.emit(pipeline_config)

    def remove_pipeline(self, pipeline_id: str) -> None:
        """Delete the pipeline identified by *pipeline_id*."""
        self._remove_pipeline_requested.emit(pipeline_id)

    # ------------------------------------------------------------------
    # Public API — Actions: Placeholders
    # ------------------------------------------------------------------

    def add_placeholder(self, placeholder_config: PlaceholderConfig) -> None:
        """Create a new placeholder from *placeholder_config*."""
        self._add_placeholder_requested.emit(placeholder_config)

    def edit_placeholder(self, placeholder_config: PlaceholderConfig) -> None:
        """Replace an existing placeholder's config."""
        self._edit_placeholder_requested.emit(placeholder_config)

    def remove_placeholder(self, placeholder_id: str) -> None:
        """Delete the placeholder identified by *placeholder_id*."""
        self._remove_placeholder_requested.emit(placeholder_id)

    def reorder_placeholders(self, ordered_ids: List[str]) -> None:
        """Set the display order of placeholders."""
        self._reorder_placeholders_requested.emit(ordered_ids)

    def update_placeholder_values(
        self,
        global_values: Dict[str, str],
        group_values: Dict[str, Dict[str, str]],
    ) -> None:
        """Merge global and per-group placeholder values.

        An empty string is treated as "unset" and removes the key.
        """
        self._update_placeholder_values_requested.emit(global_values, group_values)

    # ------------------------------------------------------------------
    # Public API — Bootstrap
    # ------------------------------------------------------------------

    def request_group_snapshot(self, group_id: str) -> None:
        """Ask the controller to re-emit ``group_changed`` for *group_id*.

        Use this to bootstrap a widget that was created before the config
        signals from the current transaction were delivered.
        """
        self._group_snapshot_requested.emit(group_id)

