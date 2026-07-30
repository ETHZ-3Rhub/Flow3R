import time
from pathlib import Path
from typing import Protocol, Optional, Callable

import reactivex as rx
from py3r.media.types import VideoFrame
from py3r.media.video.ffmpeg_video_file_source import FFmpegVideoFileSource
from reactivex import Observable, operators as ops
from reactivex.disposable import Disposable
from reactivex.scheduler import EventLoopScheduler

from flow3r.core.streaming.abc.transform import Transform
from flow3r.plugins.core.typing.video import VideoFormat
from flow3r.plugins.core.typing.video_segment import VideoSegmentFormat, VideoSegment


class IVideoReader(Protocol):
    def open(self) -> None: ...
    def read(self) -> Optional[VideoFrame]: ...  # returns None at EOF
    def close(self) -> None: ...


VideoReaderFactory = Callable[[Path, VideoFormat], IVideoReader]


def default_video_reader_factory(video_file: Path, desc: VideoFormat) -> IVideoReader:
    return FFmpegVideoFileSource(video_file, grayscale=desc.fmt == "mono8")


class VideoSegmentReader(
    Transform[VideoSegmentFormat, VideoSegment, VideoFormat, Observable[VideoFrame]]
):
    """
    Reads a stream of ``VideoSegment`` objects and emits one
    ``Observable[VideoFrame]`` per segment instead of a flat continuous stream.

    Each inner observable emits exactly ``len(seg.frame_metas)`` frames and
    then completes, preserving the variable per-segment frame count produced
    by the ffmpeg segment muxer (149, 150, 151 …).

    Typical usage — split into a CSV-writer path and a live-preview path while
    running pose estimation only once per frame::

        reader = GroupedVideoSegmentReader()

        grouped = reader.pipe(segment_stream).data.pipe(
            ops.publish(), ops.ref_count()   # share outer between both paths
        )

        poses_subject = Subject()

        # Path A: write one CSV per segment, emit a PoseSegment
        pose_seg_obs = grouped.pipe(
            ops.concat_map(lambda inner: inner.pipe(
                observe_on_bounded(pose_scheduler),
                pose_transform.transform_observable,
                ops.do_action(on_next=poses_subject.on_next),  # feed preview
                ops.to_list(),
                ops.map(lambda results: write_to_csv(results)),
            ))
        )

        # Path B: continuous pose stream for the preview widget
        continuous_poses = poses_subject   # fed by the do_action above
    """

    def __init__(self, reader_factory: VideoReaderFactory = default_video_reader_factory):
        self._reader_factory = reader_factory
        # Single-threaded scheduler keeps strict segment order.
        self._io_sched = EventLoopScheduler()
        self._video_format: Optional[VideoFormat] = None

    # ------------------------------------------------------------------
    # Transform wiring
    # ------------------------------------------------------------------

    def infer_format(self, desc_in: VideoSegmentFormat) -> VideoFormat:
        return desc_in.video_format

    def setup(self, desc_in: VideoSegmentFormat) -> None:
        self._video_format = desc_in.video_format

    def transform_observable(
        self, obs: rx.Observable[VideoSegment]
    ) -> Observable[Observable[VideoFrame]]:
        """Map each incoming ``VideoSegment`` to its own ``Observable[VideoFrame]``."""
        return obs.pipe(ops.map(self.read_segment))

    # ------------------------------------------------------------------
    # Public building block
    # ------------------------------------------------------------------

    def read_segment(self, seg: VideoSegment) -> Observable[VideoFrame]:
        """
        Return an ``Observable[VideoFrame]`` that emits exactly
        ``len(seg.frame_metas)`` frames from *seg* and then completes.

        ``setup()`` must have been called before the first call (this happens
        automatically when you use the normal ``pipe()`` workflow).
        """
        if self._video_format is None:
            return rx.throw(RuntimeError(
                "GroupedVideoSegmentReader.read_segment() requires setup() to have "
                "been called first.  Either use pipe() or call setup() manually."
            ))

        video_format = self._video_format
        reader_factory = self._reader_factory

        def factory(observer, _sched=None):
            closed = False
            reader = None

            def cleanup():
                nonlocal closed, reader
                if closed:
                    return
                closed = True
                if reader is not None:
                    try:
                        reader.close()
                    finally:
                        reader = None

            try:
                reader = reader_factory(seg.file_path, video_format)
                reader.open()
            except Exception as exc:
                observer.on_error(exc)
                cleanup()
                return Disposable(cleanup)

            try:
                for meta in seg.frame_metas:
                    if closed:
                        break

                    frame = reader.read()
                    if frame is None:
                        observer.on_error(RuntimeError(
                            f"EOF before all frame_metas were consumed for "
                            f"{seg.file_path}"
                        ))
                        cleanup()
                        return Disposable(cleanup)

                    observer.on_next(frame.with_meta(meta))
                    time.sleep(0.01)

                observer.on_completed()
            except Exception as exc:
                observer.on_error(exc)
            finally:
                cleanup()

            return Disposable(cleanup)

        return rx.create(factory).pipe(ops.subscribe_on(self._io_sched))

