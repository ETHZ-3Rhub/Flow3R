import tempfile
import uuid
from pathlib import Path
from typing import Optional, Dict, Tuple

from py3r.media.streaming.operators import observe_on_bounded
from py3r.media.types import VideoFrame
from py3r.pose.core.types import VideoFramePoses, Poses
from reactivex import operators as ops

import reactivex as rx
from reactivex.disposable import CompositeDisposable
from reactivex.scheduler import EventLoopScheduler

from flow3r.core.api.app.session_context import ISessionContext
from flow3r.core.pipeline.abc.pipeline import PipelineSubscription, PreviewSubscription, PipelineBase
from flow3r.core.streaming.abc.stream import IStream
from flow3r.core.streaming.stream import Stream
from flow3r.core.visualization.abc.visualizer_handle import IVisualizerHandle
from flow3r.core.visualization.visualizer_sink import VisualizerSink
from flow3r.plugins.core.node.do_nothing_sink import DoNothingSink
from flow3r.plugins.core.node.video_segment_reader_2 import VideoSegmentReader2
from flow3r.plugins.core.pipeline.util.ffmpeg_record_operator import record_with_ffmpeg
from flow3r.plugins.core.source.video.source_observable import source_observable
from flow3r.plugins.core.source.video.util.ffmpeg_webcam_video_source import FFmpegWebcamSource
from flow3r.plugins.core.typing.video import VideoFormat
from flow3r.plugins.core.typing.video_segment import VideoSegmentFormat
from flow3r.plugins.homecage.node.live_results_sink import HomecageLiveResultsSink
from flow3r.plugins.homecage.node.pose_segment_writer_transform_2 import PoseSegmentWriter
from flow3r.plugins.homecage.node.video_segment_timestamp_writer import VideoSegmentTimestampWriter
from flow3r.plugins.homecage.pipeline.straight_to_disk_homecage_analysis.config import SHomecageAnalysisConfig
from flow3r.plugins.homecage.typing.data_segment import HomecageDataSegmentFormat, HomecageDataSegment, TopDataSegment, \
    TopCameraDataSegment
from flow3r.plugins.homecage.util.stereo_instances_tracker import StereoInstancesTracker
from flow3r.plugins.pose_estimation.node.pose_estimation_transform import PoseEstimationTransform
from flow3r.plugins.pose_estimation.node.video_pacer import VideoPacer
from flow3r.plugins.pose_estimation.settings.pose_estimation_models.settings import PoseEstimationModelConfig
from flow3r.plugins.pose_estimation.util.pose_model_service import PoseModelService, PoseModelLease

pose_model_service = PoseModelService()


class SHomecageAnalysisPipeline(PipelineBase[SHomecageAnalysisConfig]):
    def __init__(self):
        self._main_scheduler = EventLoopScheduler()
        self._video_reader_scheduler = EventLoopScheduler()
        self._pose_estimation_scheduler = EventLoopScheduler()

        self._config: Optional[SHomecageAnalysisConfig] = None

        self._current_mouse_model_config: Optional[PoseEstimationModelConfig] = None
        self._current_env_model_config: Optional[PoseEstimationModelConfig] = None

        self._top_preview_widget_handle: Optional[IVisualizerHandle] = None
        self._offset_preview_widget_handle: Optional[IVisualizerHandle] = None
        self._grimace_preview_widget_handle: Optional[IVisualizerHandle] = None

        self._mouse_model_lease: Optional[PoseModelLease] = None
        self._env_model_lease: Optional[PoseModelLease] = None

    def _configure_widget_handles(self, session_context: ISessionContext, config: SHomecageAnalysisConfig):
        if not self._top_preview_widget_handle:
            self._top_preview_widget_handle = session_context.widget_service.get_visualizer_handle("Top Preview")

        if not self._offset_preview_widget_handle:
            self._offset_preview_widget_handle = session_context.widget_service.get_visualizer_handle("Offset Preview")

        if not self._grimace_preview_widget_handle:
            self._grimace_preview_widget_handle = session_context.widget_service.get_visualizer_handle("Grimace Preview")

    def _dispose_widget_handles(self):
        if self._top_preview_widget_handle:
            self._top_preview_widget_handle.dispose()
            self._top_preview_widget_handle = None

        if self._offset_preview_widget_handle:
            self._offset_preview_widget_handle.dispose()
            self._offset_preview_widget_handle = None

        if self._grimace_preview_widget_handle:
            self._grimace_preview_widget_handle.dispose()
            self._grimace_preview_widget_handle = None

    def _configure_pose_models(self, session_context: ISessionContext, config: SHomecageAnalysisConfig):
        pose_models_settings = session_context.settings.get(("pose_estimation", "models"))
        if not pose_models_settings:
            self._dispose_pose_models()
            return

        mouse_pose_model_config = pose_models_settings.models.get(config.mouse_pose_model_id)
        env_pose_model_config = pose_models_settings.models.get(config.environment_pose_model_id)

        if mouse_pose_model_config:
            if mouse_pose_model_config != self._current_mouse_model_config:
                if self._mouse_model_lease:
                    self._mouse_model_lease.dispose()
                    self._mouse_model_lease = None
                self._mouse_model_lease = pose_model_service.get_model(mouse_pose_model_config)
                self._current_mouse_model_config = mouse_pose_model_config
        else:
            if self._mouse_model_lease:
                self._mouse_model_lease.dispose()
                self._mouse_model_lease = None

        if env_pose_model_config:
            if env_pose_model_config != self._current_env_model_config:
                if self._env_model_lease:
                    self._env_model_lease.dispose()
                    self._env_model_lease = None
                self._env_model_lease = pose_model_service.get_model(env_pose_model_config)
                self._current_env_model_config = env_pose_model_config
        else:
            if self._env_model_lease:
                self._env_model_lease.dispose()
                self._env_model_lease = None

    def _dispose_pose_models(self):
        if self._mouse_model_lease:
            self._mouse_model_lease.dispose()
            self._mouse_model_lease = None

        if self._env_model_lease:
            self._env_model_lease.dispose()
            self._env_model_lease = None

    def configure(self, session_context: ISessionContext, config: SHomecageAnalysisConfig):
        self._configure_widget_handles(session_context, config)
        self._configure_pose_models(session_context, config)

        self._config = config

    def _split_3d_video(self, source: IStream[VideoFormat, VideoFrame]) -> Tuple[Stream[VideoFormat, VideoFrame], Stream[VideoFormat, VideoFrame]]:
        source = source.pipe(ops.share())
        width, height = source.format.size
        new_format = VideoFormat((width // 2, height), source.format.fps, source.format.fmt)

        return Stream(
            new_format,
            source.data.pipe(ops.map(lambda f: f.with_image(f.img[:, :f.img.shape[1] // 2])))
        ), Stream(
            new_format,
            source.data.pipe(ops.map(lambda f: f.with_image(f.img[:, f.img.shape[1] // 2:])))
        )

    def preview(self, session_context: ISessionContext, sources: Dict[str, IStream]) -> PreviewSubscription:
        assert self._config is not None

        # Open a new webcam video source and display the video in the preview widget

        top_source = FFmpegWebcamSource(device_name="3D USB Camera", fps=30, width=3840, height=1080, grayscale=False)
        top_data = source_observable(top_source, read_timeout_seconds=10.)
        top_fmt = VideoFormat((3840, 1080), 30, "rgb24")
        top_video_stream = Stream(top_fmt, top_data)
        top_video_stream, offset_video_stream = self._split_3d_video(top_video_stream)

        top_visualizer_sink = VisualizerSink(session_context.widget_service, "Top Preview")
        top_preview_widget_sub = top_visualizer_sink.subscribe(top_video_stream)

        offset_visualizer_sink = VisualizerSink(session_context.widget_service, "Offset Preview")
        offset_preview_widget_sub = offset_visualizer_sink.subscribe(offset_video_stream)

        grimace_source = FFmpegWebcamSource(device_name="HD USB Camera", fps=30, width=1920, height=1080, grayscale=False)
        grimace_data = source_observable(grimace_source, read_timeout_seconds=10.)
        grimace_fmt = VideoFormat((1920, 1080), 30, "rgb24")
        grimace_video_stream = Stream(grimace_fmt, grimace_data)

        grimace_video_sink = VisualizerSink(session_context.widget_service, "Grimace Preview")
        grimace_preview_widget_sub = grimace_video_sink.subscribe(grimace_video_stream)

        disposable = CompositeDisposable(top_preview_widget_sub, offset_preview_widget_sub, grimace_preview_widget_sub)
        preview_done = rx.zip(top_preview_widget_sub.done, offset_preview_widget_sub.done, grimace_preview_widget_sub.done)
        return PreviewSubscription(disposable, preview_done)

    def build(self, session_context: ISessionContext, sources: Dict[str, IStream]) -> PipelineSubscription:
        assert self._config is not None

        dummy_source = sources["Dummy"]
        dummy_source = dummy_source.pipe(ops.observe_on(self._main_scheduler), ops.share())

        # --- Primary pipeline (Video Recording) ---

        top_video_fmt = VideoFormat((3840, 1080), 30, "rgb24")
        top_segment_fmt = VideoSegmentFormat(top_video_fmt, 5.)

        #segment_folder = Path(tempfile.mkdtemp(prefix="homecage_recording_")).absolute()
        segment_folder = (Path("C:/Users/Neo/Recordings/Homecage Segments") / self._config.recording_name).absolute()
        print(f"Recording to {segment_folder}")

        top_segment_folder = segment_folder / "top"
        top_segment_folder.mkdir(parents=True, exist_ok=True)
        top_output_template = str(top_segment_folder) + "\\" + "top_%03d.mp4"

        top_segment_observable = dummy_source.data.pipe(
            record_with_ffmpeg(
                camera="3D USB Camera",
                width=3840,
                height=1080,
                fps=30,
                segment_time=5,
                output_template=top_output_template,
            )
        )
        top_video_segment_stream = Stream(top_segment_fmt, top_segment_observable).pipe(ops.share())
        top_video_segment_stream.data.subscribe(lambda segment: print(f"Segment {segment.segment_index} length: {len(segment.frame_metas)}"))

        def top_timestamp_writer_segment_file_factory(segment_index: int):
            return top_segment_folder / f"top_{segment_index:03d}.csv"
        top_timestamp_writer = VideoSegmentTimestampWriter(segment_file_factory=top_timestamp_writer_segment_file_factory)

        top_timestamp_writer_sub = top_timestamp_writer.subscribe(top_video_segment_stream)

        top_video_sink = DoNothingSink()
        top_video_sub = top_video_sink.subscribe(top_video_segment_stream)

        grimace_video_fmt = VideoFormat((1920, 1080), 30, "rgb24")
        grimace_segment_fmt = VideoSegmentFormat(grimace_video_fmt, 5.)

        grimace_segment_folder = segment_folder / "grimace"
        grimace_segment_folder.mkdir(parents=True, exist_ok=True)
        offset_output_template = str(grimace_segment_folder) + "\\" + "grimace_%03d.mp4"

        grimace_segment_observable = dummy_source.data.pipe(
            record_with_ffmpeg(
                camera="HD USB Camera",
                width=1920,
                height=1080,
                fps=30,
                segment_time=5,
                output_template=offset_output_template,
            )
        )
        grimace_video_segment_stream = Stream(grimace_segment_fmt, grimace_segment_observable).pipe(ops.share())
        grimace_video_segment_stream.data.subscribe(lambda segment: print(f"Recorded new grimace segment: {segment}"))

        def grimace_timestamp_writer_segment_file_factory(segment_index: int):
            return grimace_segment_folder / f"grimace_{segment_index:03d}.csv"
        grimace_timestamp_writer = VideoSegmentTimestampWriter(segment_file_factory=grimace_timestamp_writer_segment_file_factory)

        grimace_timestamp_writer_sub = grimace_timestamp_writer.subscribe(grimace_video_segment_stream)

        grimace_video_sink = DoNothingSink()
        grimace_video_sub = grimace_video_sink.subscribe(grimace_video_segment_stream)

#        extra_video_fmt = VideoFormat((1920, 1080), 30, "rgb24")
#        extra_segment_fmt = VideoSegmentFormat(extra_video_fmt, 5.)
#
#        extra_segment_folder = segment_folder / "extra"
#        extra_segment_folder.mkdir(parents=True, exist_ok=True)
#        extra_output_template = str(extra_segment_folder) + "\\" + "extra_%03d.mp4"
#
#        extra_segment_observable = dummy_source.data.pipe(
#            record_with_ffmpeg(
#                camera="HD USB Camera",
#                width=1920,
#                height=1080,
#                fps=30,
#                segment_time=5,
#                output_template=extra_output_template,
#            )
#        )
#        extra_video_segment_stream = Stream(extra_segment_fmt, extra_segment_observable).pipe(ops.share())
#        extra_video_segment_stream.data.subscribe(lambda segment: print(f"Recorded new extra segment: {segment}"))
#
#        def extra_timestamp_writer_segment_file_factory(segment_index: int):
#            return extra_segment_folder / f"extra_{segment_index:03d}.csv"
#        extra_timestamp_writer = VideoSegmentTimestampWriter(segment_file_factory=extra_timestamp_writer_segment_file_factory)
#
#        extra_timestamp_writer_sub = extra_timestamp_writer.subscribe(extra_video_segment_stream)
#
#        extra_video_sink = DoNothingSink()
#        extra_video_sub = extra_video_sink.subscribe(extra_video_segment_stream)

        # --- Secondary pipeline (Pose Estimation) ---

        # Decode each segment back to individual VideoFrames with restored metadata
        segment_reader = VideoSegmentReader2()
        top_video_stream = segment_reader.pipe(top_video_segment_stream.pipe(ops.observe_on(self._video_reader_scheduler)))
        top_video_stream, offset_video_stream = self._split_3d_video(top_video_stream)
        top_video_stream = top_video_stream.pipe(ops.share())
        offset_video_stream = offset_video_stream.pipe(ops.share())

        pose_model_configs = (self._current_mouse_model_config, self._current_env_model_config)
        top_pose_estimation_transform = PoseEstimationTransform(pose_model_service, pose_model_configs, batch_size=8)
        offset_pose_estimation_transform = PoseEstimationTransform(pose_model_service, pose_model_configs, batch_size=8)

        top_pose_input_stream = top_video_stream.pipe(observe_on_bounded(self._pose_estimation_scheduler))
        offset_pose_input_stream = offset_video_stream.pipe(observe_on_bounded(self._pose_estimation_scheduler))

        top_pose_stream = top_pose_estimation_transform.pipe(top_pose_input_stream)
        offset_pose_stream = offset_pose_estimation_transform.pipe(offset_pose_input_stream)
        paired_pose_obs = rx.zip(top_pose_stream.data, offset_pose_stream.data).pipe(ops.observe_on(self._main_scheduler))

        stereo_tracker = StereoInstancesTracker(["mouse_top", "mouse_top", "mouse_top", "mouse_top", "running_wheel", "smart_home_cage", "home_cage_house", "home_cage_tunnel",
             "home_cage_climbing_grid", "home_cage_door", "home_cage_waterbottle", "cage_card"])

        def stereo_track(p: Tuple[VideoFramePoses, VideoFramePoses]) -> Tuple[VideoFramePoses, VideoFramePoses]:
            tracked_instances1, tracked_instances2 = stereo_tracker.filter(p[0].instances, p[1].instances)
            return p[0].with_poses(Poses(tracked_instances1)), p[1].with_poses(Poses(tracked_instances2))

        tracked_paired_pose_obs = paired_pose_obs.pipe(ops.map(stereo_track), ops.share())
        top_pose_stream = Stream(top_pose_stream.format, tracked_paired_pose_obs.pipe(ops.map(lambda p: p[0]), ops.share()))
        offset_pose_stream = Stream(offset_pose_stream.format, tracked_paired_pose_obs.pipe(ops.map(lambda p: p[1]), ops.share()))

        # --- Secondary pipeline (Homecage Data Segments) ---

        calibration_file = Path(self._config.calibration_file)

        top_pose_segment_folder = segment_folder / "top_pose"
        top_pose_segment_writer = PoseSegmentWriter(folder=top_pose_segment_folder)
        offset_pose_segment_folder = segment_folder / "offset_pose"
        offset_pose_segment_writer = PoseSegmentWriter(folder=offset_pose_segment_folder)

        top_pose_segment_stream = top_pose_segment_writer.pipe(top_pose_stream).pipe(ops.share())
        offset_pose_segment_stream = offset_pose_segment_writer.pipe(offset_pose_stream).pipe(ops.share())

        data_format = HomecageDataSegmentFormat(top_video_segment_stream.format, top_pose_segment_stream.format, 5.0)

        def _build_data_segment(segments):
            top_video_segment, offset_video_segment, top_pose_segment, offset_pose_segment = segments
            assert top_video_segment.segment_index == offset_video_segment.segment_index == top_pose_segment.segment_index == offset_pose_segment.segment_index
            return HomecageDataSegment(
                top_video_segment.segment_index,
                TopDataSegment(
                    TopCameraDataSegment(top_video_segment.file_path, None, top_pose_segment.file_path),
                    TopCameraDataSegment(offset_video_segment.file_path, None, offset_pose_segment.file_path),
                    calibration_file
                )
            )

        data_observable = rx.zip(
            top_video_segment_stream.data,
            top_video_segment_stream.data,
            top_pose_segment_stream.data,
            offset_pose_segment_stream.data
        ).pipe(
            ops.map(_build_data_segment),
            ops.do_action(on_next=lambda seg: print(seg)),
        )
        data_segment_stream = Stream(data_format, data_observable)

        live_results_input_folder = Path(self._config.live_results_input_folder)
        recording_id = self._config.recording_name
        def segment_folder_factory(segment_index: int) -> Path:
            folder = live_results_input_folder / f"{recording_id}_segment_{segment_index}"
            return folder

        data_segment_sink = HomecageLiveResultsSink(segment_folder_factory)
        data_segment_sub = data_segment_sink.subscribe(data_segment_stream)

        # --- Preview ---

        top_pose_preview_pacer = VideoPacer(buffer_size=150)
        top_pose_preview_stream = Stream(
            (top_video_stream.format, top_pose_stream.format),
            rx.zip(top_video_stream.data, top_pose_stream.data)
        )
        top_pose_preview_stream = top_pose_preview_pacer.pipe(top_pose_preview_stream)

        offset_pose_preview_pacer = VideoPacer(buffer_size=150)
        offset_pose_preview_stream = Stream(
            (offset_video_stream.format, offset_pose_stream.format),
            rx.zip(offset_video_stream.data, offset_pose_stream.data)
        )
        offset_pose_preview_stream = offset_pose_preview_pacer.pipe(offset_pose_preview_stream)

        top_visualizer_sink = VisualizerSink(session_context.widget_service, "Top Preview")
        top_preview_widget_sub = top_visualizer_sink.subscribe(top_pose_preview_stream)

        offset_visualizer_sink = VisualizerSink(session_context.widget_service, "Offset Preview")
        offset_preview_widget_sub = offset_visualizer_sink.subscribe(offset_pose_preview_stream)

        # --- Contract ---

        disposable = CompositeDisposable(top_video_sub, grimace_video_sub, top_preview_widget_sub, offset_preview_widget_sub, data_segment_sub, top_timestamp_writer_sub, grimace_timestamp_writer_sub)#, extra_video_sub, extra_timestamp_writer_sub)
        primary_done = rx.zip(top_video_sub.done, grimace_video_sub.done, top_timestamp_writer_sub.done, grimace_timestamp_writer_sub.done)#, extra_video_sub.done, extra_timestamp_writer_sub.done)
        secondary_done = rx.zip(data_segment_sub.done)

        return PipelineSubscription(disposable, primary_done, secondary_done)

    def dispose(self):
        self._dispose_pose_models()
        self._dispose_widget_handles()
