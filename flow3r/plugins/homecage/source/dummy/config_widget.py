from PySide6.QtWidgets import QWidget, QLineEdit, QFormLayout, QCheckBox

from flow3r.plugins.homecage.source.dummy.config import DummySourceConfig


class DummySourceConfigWidget(QWidget):
    def __init__(self, config: DummySourceConfig, parent=None):
        super().__init__(parent)
