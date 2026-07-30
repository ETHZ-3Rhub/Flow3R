from typing import Callable

from PySide6.QtWidgets import QWidget

from flow3r.core.api.app.app_context import IAppContext
from flow3r.core.pipeline.abc.pipeline_type import IPipelineType
from flow3r.plugins.homecage.pipeline.straight_to_disk_homecage_analysis.config import SHomecageAnalysisConfig
from flow3r.plugins.homecage.pipeline.straight_to_disk_homecage_analysis.config_widget import SHomecageAnalysisConfigWidget
from flow3r.plugins.homecage.pipeline.straight_to_disk_homecage_analysis.pipeline import SHomecageAnalysisPipeline


class SHomecageAnalysisPipelineType(IPipelineType[SHomecageAnalysisConfig, SHomecageAnalysisPipeline]):
    @property
    def name(self) -> str:
        return "Straight to Disk Homecage Analysis"

    @property
    def config_factory(self) -> Callable[[], SHomecageAnalysisConfig]:
        return SHomecageAnalysisConfig

    @property
    def config_widget_factory(self) -> Callable[[IAppContext, SHomecageAnalysisConfig, QWidget], QWidget]:
        return SHomecageAnalysisConfigWidget

    @property
    def pipeline_factory(self) -> Callable[[], SHomecageAnalysisPipeline]:
        return SHomecageAnalysisPipeline
