import os
import sys
from pathlib import Path

# ── Logging must be set up before any other Flow3R imports ────────────────────
from flow3r.logger import setup_logging as _setup_logging
_setup_logging()
# ─────────────────────────────────────────────────────────────────────────────

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from flow3r.app.api.plugins.plugins import PluginAPI
from flow3r.app.widgets.main_window import MainWindow
from flow3r.plugins.core.plugin import CorePlugin
from flow3r.plugins.grimace.plugin import GrimacePlugin
from flow3r.plugins.homecage.plugin import HomecagePlugin
from flow3r.plugins.pose_estimation.plugin import PoseEstimationPlugin

if __name__ == "__main__":
    import logging
    _startup_logger = logging.getLogger("flow3r")

    os.environ['OPENCV_LOG_LEVEL'] = 'OFF'
    os.environ['OPENCV_FFMPEG_LOGLEVEL'] = "-8"

    sys._excepthook = sys.excepthook  # type: ignore[attr-defined]

    def exception_hook(exctype, value, traceback):
        _startup_logger.critical(
            "Unhandled exception", exc_info=(exctype, value, traceback)
        )
        sys._excepthook(exctype, value, traceback)  # type: ignore[attr-defined]

    sys.excepthook = exception_hook

    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon("res/flow3r.png"))
    app.setStyleSheet(Path("res/style.qss").read_text())

    api = PluginAPI()
    core_plugin = CorePlugin()
    core_plugin.initialize(api)

    pose_estimation_plugin = PoseEstimationPlugin()
    pose_estimation_plugin.initialize(api)

    homecage_plugin = HomecagePlugin()
    homecage_plugin.initialize(api)

    grimace_plugin = GrimacePlugin()
    grimace_plugin.initialize(api)

    _startup_logger.info("Flow3R application starting")
    window = MainWindow(api)
    window.setWindowTitle("Flow3R")
    window.show()

    exit_code = app.exec()
    _startup_logger.info("Flow3R application exiting (code %d)", exit_code)
    sys.exit(exit_code)
