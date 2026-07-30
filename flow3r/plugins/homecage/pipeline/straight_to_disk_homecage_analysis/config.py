from dataclasses import dataclass, replace
from typing import List, Set, Tuple, Optional

from flow3r.core.pipeline.abc.pipeline_config import PipelineConfigBase
from flow3r.core.placeholder.abc.placeholder_provider import IPlaceholderProvider
from flow3r.core.placeholder.placeholder_formatter import PlaceholderFormatter


@dataclass
class SHomecageAnalysisConfig(PipelineConfigBase):
    TYPE_ID = "homecage.pipeline.straight_to_disk_homecage_analysis"
    VERSION = 1

    top_camera_device: Optional[Tuple[str, int]] = None
    grimace_camera_device: Optional[Tuple[str, int]] = None

    top_video_file: str = "top_video.mp4"
    grimace_video_file: str = "grimace_video.mp4"

    top_pose_results_file: str = "top_poses.csv"
    offset_pose_results_file: str = "offset_poses.csv"

    recording_name: str = "recording_{recording_number}"
    calibration_file: str = "calibration.json"
    live_results_input_folder: str = "live_results_input"

    mouse_pose_model_id: str = None
    environment_pose_model_id: str = None

    @property
    def settings_dependencies(self) -> Set[Tuple[str, ...]]:
        return {("pose_estimation", "models")}

    def resolve(self, placeholder_provider: IPlaceholderProvider) -> "SHomecageAnalysisConfig":
        top_video_file = PlaceholderFormatter(self.top_video_file).format(**placeholder_provider.get_placeholder_values())
        grimace_video_file = PlaceholderFormatter(self.grimace_video_file).format(**placeholder_provider.get_placeholder_values())
        top_pose_results_file = PlaceholderFormatter(self.top_pose_results_file).format(**placeholder_provider.get_placeholder_values())
        offset_pose_results_file = PlaceholderFormatter(self.offset_pose_results_file).format(**placeholder_provider.get_placeholder_values())
        recording_name = PlaceholderFormatter(self.recording_name).format(**placeholder_provider.get_placeholder_values())
        calibration_file = PlaceholderFormatter(self.calibration_file).format(**placeholder_provider.get_placeholder_values())
        live_results_input_folder = PlaceholderFormatter(self.live_results_input_folder).format(**placeholder_provider.get_placeholder_values())
        return replace(self, top_video_file=top_video_file, grimace_video_file=grimace_video_file,
                       top_pose_results_file=top_pose_results_file, offset_pose_results_file=offset_pose_results_file,
                       recording_name=recording_name, calibration_file=calibration_file,
                       live_results_input_folder=live_results_input_folder)

    @property
    def inputs(self) -> List[str]:
        return ["Dummy"]

    @property
    def optional_inputs(self) -> List[str]:
        return []

    @property
    def files(self) -> List[str]:
        # TODO: Maybe return a few example files that would be created in the live_results_input_folder folder?
        return [self.top_video_file, self.grimace_video_file, self.top_pose_results_file, self.offset_pose_results_file]
