import time
from pathlib import Path
from typing import Protocol, Optional, Callable

import cv2
import reactivex as rx
from py3r.media.types import VideoFrame
from py3r.media.video.ffmpeg_video_file_source import FFmpegVideoFileSource
from reactivex import operators as ops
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


class VideoSegmentReader2(Transform[VideoSegmentFormat, VideoSegment, VideoFormat, VideoFrame]):
    """
    Like VideoSegmentReader but does **not** restore frame metadata
    (frame_index, timestamp) from ``VideoSegment.frame_metas`` onto the
    decoded frames.

    Frames are emitted with the natural metadata produced by the file reader.
    Because segment files are recorded with ``-reset_timestamps 1``, each
    file's first frame has ``frame_index == 0``.  Downstream operators such as
    ``PoseSegmentWriter2`` can therefore detect segment boundaries simply by
    watching for ``frame_index == 0``, with no need for an external counter or
    segment-length parameter.

    ``frame_metas`` is still used for its *length* (to know how many frames to
    read), but its per-frame values are ignored.
    """

    def __init__(self, reader_factory: VideoReaderFactory = default_video_reader_factory):
        self._reader_factory = reader_factory
        self._io_sched = EventLoopScheduler()
        self._video_format: Optional[VideoFormat] = None

    def infer_format(self, desc_in: VideoSegmentFormat) -> VideoFormat:
        return desc_in.video_format

    def setup(self, desc_in: VideoSegmentFormat) -> None:
        self._video_format = desc_in.video_format

    def transform_observable(self, obs: rx.Observable[VideoSegment]) -> rx.Observable[VideoFrame]:
        return obs.pipe(ops.concat_map(self._read_segment))

    def _read_segment(self, seg: VideoSegment) -> rx.Observable[VideoFrame]:
        video_format = self._video_format
        reader_factory = self._reader_factory
        num_frames = len(seg.frame_metas)  # count only — values are not used

        vc = cv2.VideoCapture(seg.file_path)
        actual_num_frames = int(vc.get(cv2.CAP_PROP_FRAME_COUNT))
        vc.release()
        if actual_num_frames != num_frames:
            print(f"WARNING: {seg.file_path} has {actual_num_frames} frames, but {num_frames} were expected")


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
                while True:
                    if closed:
                        break

                    frame = reader.read()
                    if frame is None:
                        break
                        #observer.on_error(RuntimeError(
                        #    f"EOF before {num_frames} frames were read from "
                        #    f"{seg.file_path}"
                        #))
                        #cleanup()
                        #return Disposable(cleanup)

                    # Emit with the file reader's natural metadata.
                    # frame_index restarts at 0 for every segment file.
                    observer.on_next(frame)
                    time.sleep(0.01)

                observer.on_completed()
            except Exception as exc:
                observer.on_error(exc)
            finally:
                cleanup()

            return Disposable(cleanup)

        return rx.create(factory).pipe(ops.subscribe_on(self._io_sched))

