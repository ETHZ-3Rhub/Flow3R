from __future__ import annotations
import subprocess
from pathlib import Path
from typing import Optional, Tuple, Literal, Dict, Any

import numpy as np

from py3r.media.types import HasImage

QualityName = Literal["very_low", "low", "medium", "high", "very_high", "lossless"]


class FFmpegDummyVideoWriter:
    """
    Stream raw frames (gray or BGR) to ffmpeg, which discards them.

    This is useful for benchmarking Python -> ffmpeg pipe overhead without
    encoding or disk I/O.

    Parameters
    ----------
    path : str | Path
        Kept for interface compatibility. Ignored.
    size : (width, height)
        Frame size in pixels.
    fps : float
        Nominal framerate; used for ffmpeg input timestamps.
    grayscale : bool
        If True, expect grayscale frames (HxW or HxWx1).
        If False, expect color frames (HxWx3) in BGR order.
    quality : QualityName
        Kept for interface compatibility. Ignored.
    ffmpeg_path : str
        Optional custom ffmpeg binary path.
    extra_output_args : list[str] | None
        Extra flags appended before the null output, if needed.
    """

    QUALITY_PRESETS: Dict[str, Dict[str, Any]] = {
        "very_low":  dict(crf=36, preset="ultrafast"),
        "low":       dict(crf=32, preset="ultrafast"),
        "medium":    dict(crf=28, preset="veryfast"),
        "high":      dict(crf=22, preset="medium"),
        "very_high": dict(crf=18, preset="fast"),
    }

    def __init__(
        self,
        path: Path | str,
        size: Tuple[int, int],
        fps: float,
        *,
        grayscale: bool = False,
        quality: QualityName = "medium",
        ffmpeg_path: str = "ffmpeg",
        extra_output_args: Optional[list[str]] = None,
    ):
        self._path = str(path)  # kept only for interface compatibility
        self._w, self._h = int(size[0]), int(size[1])
        self._fps = float(fps)
        self._grayscale = bool(grayscale)
        self._quality = quality  # ignored, kept for compatibility
        self._ffmpeg = ffmpeg_path
        self._extra = extra_output_args or []

        self._proc: Optional[subprocess.Popen] = None
        self._frame_nbytes = self._w * self._h * (1 if self._grayscale else 3)
        self._closed = True

    # ----------------- lifecycle -----------------

    def open(self) -> None:
        if not self._closed:
            return

        in_pix_fmt = "gray" if self._grayscale else "bgr24"

        cmd = [
            self._ffmpeg,
            "-hide_banner",
            "-loglevel", "error",
            "-threads", "1",
            "-nostdin",
            "-f", "rawvideo",
            "-pix_fmt", in_pix_fmt,
            "-s:v", f"{self._w}x{self._h}",
            "-r", f"{self._fps:g}",
            "-i", "pipe:0",
            *self._extra,
            "-an",
            "-sn",
            "-dn",
            "-f", "null",
            "-",
        ]

        self._proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            bufsize=0,
        )
        if self._proc.stdin is None:
            raise RuntimeError("Failed to open ffmpeg stdin pipe.")
        self._closed = False

    def close(self) -> None:
        if self._closed:
            return
        try:
            if self._proc and self._proc.stdin:
                self._proc.stdin.flush()
                self._proc.stdin.close()
            if self._proc:
                self._proc.wait(timeout=5.0)
                if self._proc.returncode not in (0, None):
                    err = (
                        self._proc.stderr.read().decode("utf-8", errors="ignore")
                        if self._proc.stderr else ""
                    )
                    raise RuntimeError(
                        f"ffmpeg exited with code {self._proc.returncode}\n{err}"
                    )
        finally:
            self._proc = None
            self._closed = True

    def __enter__(self):
        self.open()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()

    # ----------------- writing -----------------

    def write(self, frame: HasImage | np.ndarray) -> None:
        """
        Write a single frame.

        frame:
            - grayscale=True:   shape (H, W) or (H, W, 1), dtype=uint8
            - grayscale=False:  shape (H, W, 3), dtype=uint8, BGR order
        """
        frame = frame if isinstance(frame, np.ndarray) else frame.img

        if self._closed or self._proc is None or self._proc.stdin is None:
            raise RuntimeError("FFmpegDummyVideoWriter is not open. Call .open() first.")

        if frame.dtype != np.uint8:
            raise ValueError(f"Expected frame dtype=uint8, got {frame.dtype}")

        if self._grayscale:
            if frame.ndim == 3 and frame.shape[2] == 1:
                frame = frame.reshape((frame.shape[0], frame.shape[1]))
            elif frame.ndim != 2:
                raise ValueError(
                    f"Grayscale mode requires shape (H, W) or (H, W, 1), got {frame.shape}"
                )
            if frame.shape[0] != self._h or frame.shape[1] != self._w:
                raise ValueError(
                    f"Frame size mismatch. Expected {(self._h, self._w)}, got {frame.shape}"
                )
        else:
            if frame.ndim != 3 or frame.shape[2] != 3:
                raise ValueError(
                    f"Color mode requires shape (H, W, 3), got {frame.shape}"
                )
            if frame.shape[0] != self._h or frame.shape[1] != self._w:
                raise ValueError(
                    f"Frame size mismatch. Expected {(self._h, self._w)}, got {frame.shape[:2]}"
                )

        if not frame.flags["C_CONTIGUOUS"]:
            frame = np.ascontiguousarray(frame)

        try:
            self._proc.stdin.write(memoryview(frame))
        except BrokenPipeError:
            err = (
                self._proc.stderr.read().decode("utf-8", errors="ignore")
                if self._proc and self._proc.stderr else ""
            )
            raise RuntimeError(f"ffmpeg pipe closed. {err}") from None

    # ----------------- helpers -----------------

    @property
    def is_open(self) -> bool:
        return not self._closed
