import os
import sys
from pathlib import Path

os.environ['OMP_NUM_THREADS']='1'

# ── Logging must be set up before any other Flow3R imports ────────────────────
from flow3r.logger import setup_logging as _setup_logging
_setup_logging()
# ─────────────────────────────────────────────────────────────────────────────
os.environ['MKL_NUM_THREADS']='1'
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['NUMEXPR_NUM_THREADS']='1'

#os.environ["QT_OPENGL"] = "software"
#os.environ["QT_QUICK_BACKEND"] = "software"
#os.environ["OPENCV_VIDEOIO_MSMF_ENABLE_HW_TRANSFORMS"] = "0"

from PySide6.QtGui import QIcon, Qt
from PySide6.QtWidgets import QApplication

from flow3r.app.api.plugins.plugins import PluginAPI
from flow3r.app.widgets.main_window import MainWindow
from flow3r.plugins.core.plugin import CorePlugin

QApplication.setAttribute(Qt.ApplicationAttribute.AA_UseSoftwareOpenGL)


if __name__ == "__main__":
    import logging
    _startup_logger = logging.getLogger("flow3r")

    os.environ['OPENCV_LOG_LEVEL'] = 'OFF'
    os.environ['OPENCV_FFMPEG_LOGLEVEL'] = "-8"
    os.environ['PYLON_CAMEMU'] = "2"

    bundle_dir = Path(getattr(sys, '_MEIPASS', os.getcwd()))
    res_folder = Path(os.path.abspath(os.path.join(bundle_dir, 'flow3r/app/res')))

    sys._excepthook = sys.excepthook

    def exception_hook(exctype, value, traceback):
        _startup_logger.critical(
            "Unhandled exception", exc_info=(exctype, value, traceback)
        )
        sys._excepthook(exctype, value, traceback)

    sys.excepthook = exception_hook

    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(str(res_folder / "flow3r.png")))
    app.setStyleSheet(Path(str(res_folder / "style.qss")).read_text())

    api = PluginAPI()
    core_plugin = CorePlugin()
    core_plugin.initialize(api)

    from flow3r.plugins.pose_estimation.plugin import PoseEstimationPlugin
    pose_estimation_plugin = PoseEstimationPlugin()
    pose_estimation_plugin.initialize(api)

    from flow3r.plugins.homecage.plugin import HomecagePlugin
    homecage_plugin = HomecagePlugin()
    homecage_plugin.initialize(api)

    #grimace_plugin = GrimacePlugin()
    #grimace_plugin.initialize(api)

    #radar_plugin = RadarPlugin()
    #radar_plugin.initialize(api)

    #test_plugin = TestPlugin()
    #test_plugin.initialize(api)

    _startup_logger.info("Flow3R application starting")
    window = MainWindow(api)
    window.setWindowTitle("Flow3R")
    window.show()

    exit_code = app.exec()
    _startup_logger.info("Flow3R application exiting (code %d)", exit_code)
    sys.exit(exit_code)
