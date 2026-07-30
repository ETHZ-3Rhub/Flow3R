import subprocess
import time
from typing import Optional, Tuple

import numpy as np

from py3r.media.types import VideoFrame
from py3r.media.video import VideoSource


class FFmpegDummyVideoSource(VideoSource):
    def __init__(
        self,
        device_index: int = 0,  # unused, kept for interface compatibility
        grayscale: bool = True,
        width: Optional[int] = None,
        height: Optional[int] = None,
        fps: Optional[float] = None,
        ffmpeg_executable: str = "ffmpeg",
    ):
        self._idx = 0
        self._proc = None

        self._grayscale = grayscale
        self._requested_width = width or 640
        self._requested_height = height or 480
        self._requested_fps = fps or 30.0

        self._size = (self._requested_width, self._requested_height)
        self._fps = self._requested_fps

        self._ffmpeg = ffmpeg_executable

        # pixel format
        self._pix_fmt = "gray" if grayscale else "rgb24"
        self._bytes_per_pixel = 1 if grayscale else 3

        self._frame_size_bytes = (
            self._requested_width
            * self._requested_height
            * self._bytes_per_pixel
        )

    # -------------------------
    # Lifecycle
    # -------------------------
    def open(self) -> None:
        cmd = [
            self._ffmpeg,
            "-hide_banner",
            "-loglevel", "error",
            "-f", "lavfi",
            "-i",
            f"nullsrc=size={self._requested_width}x{self._requested_height}:rate={self._requested_fps}",
            "-pix_fmt", self._pix_fmt,
            "-f", "rawvideo",
            "pipe:1",
        ]

        self._proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            bufsize=10**8,  # large buffer helps reduce blocking
        )

        self._idx = 0

    def close(self) -> None:
        if self._proc:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=1)
            except subprocess.TimeoutExpired:
                self._proc.kill()
        self._proc = None

    def is_open(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    # -------------------------
    # Capabilities
    # -------------------------
    def has_timing(self) -> bool: return True
    def has_size(self) -> bool: return True
    def has_fps(self) -> bool: return True
    def has_num_frames(self) -> bool: return False
    def is_seekable(self) -> bool: return False

    def get_size(self) -> Optional[Tuple[int, int]]: return self._size
    def get_fps(self) -> Optional[float]: return self._fps
    def get_num_channels(self) -> int: return 1 if self._grayscale else 3
    def get_num_frames(self) -> Optional[int]: return None

    def seek(self, frame_index: int) -> None:
        pass

    # -------------------------
    # Read frames
    # -------------------------
    def read(self, timeout: Optional[float] = None) -> Optional[VideoFrame]:
        if not self._proc or not self._proc.stdout:
            return None

        t0 = time.perf_counter()
        buf = bytearray(self._frame_size_bytes)
        view = memoryview(buf)

        read_bytes = 0
        while read_bytes < self._frame_size_bytes:
            chunk = self._proc.stdout.read(self._frame_size_bytes - read_bytes)
            if not chunk:
                return None

            view[read_bytes:read_bytes + len(chunk)] = chunk
            read_bytes += len(chunk)

            if timeout is not None and (time.perf_counter() - t0) > timeout:
                return None

        ts = time.perf_counter()

        # Convert to numpy array without copy
        frame = np.frombuffer(buf, dtype=np.uint8)

        if self._grayscale:
            frame = frame.reshape(self._size[1], self._size[0])
        else:
            frame = frame.reshape(self._size[1], self._size[0], 3)

        f = VideoFrame(frame, self._idx, ts)
        self._idx += 1
        return f
