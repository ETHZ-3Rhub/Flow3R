from dataclasses import dataclass

from flow3r.core.source.abc.source_config import SourceConfigBase


@dataclass
class DummySourceConfig(SourceConfigBase):
    TYPE_ID = "homecage.source.dummy"
    VERSION = 1

    fps: float = 30.0
