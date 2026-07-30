import csv
import tempfile
from pathlib import Path
from typing import Callable

from flow3r.core.streaming.abc.sink import Sink
from flow3r.plugins.core.typing.video_segment import VideoSegmentFormat, VideoSegment


SegmentFileFactory = Callable[[int], Path]


def default_segment_file_factory(folder: Path):
    def _factory(segment_index: int):
        return folder / f"segment_{segment_index}.csv"
    return _factory


class VideoSegmentTimestampWriter(Sink[VideoSegmentFormat, VideoSegment]):
    def __init__(self, segment_file_factory: SegmentFileFactory = None, folder: Path = None):
        super().__init__()

        if segment_file_factory is not None and folder is not None:
            raise ValueError("Pass either segment_file_factory or folder, not both.")

        if segment_file_factory is not None:
            self._segment_file_factory = segment_file_factory
        else:
            folder = folder or Path(tempfile.mkdtemp(prefix="segment_timestamps_"))
            self._segment_file_factory = default_segment_file_factory(folder)

    def on_completed(self) -> None:
        pass

    def setup(self, desc: VideoSegmentFormat) -> None:
        pass

    def on_next(self, item: VideoSegment) -> None:
        segment_file = item.file_path.with_suffix(".csv")
        with segment_file.open("w", newline="") as f:
            writer = csv.writer(f)
            for frame_index, meta in enumerate(item.frame_metas):
                timestamp = meta.timestamp
                writer.writerow([frame_index, timestamp])

    def cleanup(self) -> None:
        pass
