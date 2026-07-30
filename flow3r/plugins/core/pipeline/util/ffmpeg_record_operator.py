import re
import subprocess
import threading
from pathlib import Path
from typing import Callable, Optional, List

import reactivex as rx
from py3r.media.types import FrameMeta
from reactivex import Observable
from reactivex.disposable import CompositeDisposable, Disposable

from flow3r.plugins.core.typing.video_segment import VideoSegment


# Parses the framecrc time-base header: "#tb 0: 1/10000000"
_TB_RE = re.compile(r'^#tb\s+0:\s*(-?\d+)/(-?\d+)')


def record_with_ffmpeg(
    camera: str,
    width: int,
    height: int,
    fps: int,
    segment_time: int,
    output_template: str,
) -> Callable[[Observable], Observable[VideoSegment]]:
    """
    RxPY operator: control observable → ``Observable[VideoSegment]``.

    The *source* observable acts purely as a control signal – its values are
    ignored:

    * **First item** – starts the ffmpeg subprocess.
    * **on_completed** – gracefully stops ffmpeg (sends ``q`` to stdin) and
      waits for it to exit.
    * **on_error / dispose** – force-kills the subprocess.

    The output observable emits a :class:`VideoSegment` for every completed
    segment file and **completes after the last segment**.  Each
    ``VideoSegment`` carries:

    * ``file_path``     – absolute ``Path`` to the ``.mp4`` file.
    * ``segment_index`` – 0-based segment counter.
    * ``frame_metas``   – one :class:`FrameMeta` per frame, with

      * ``size``         – ``(width, height)``
      * ``frame_index``  – monotonically increasing global frame counter
      * ``timestamp``    – seconds since recording start, taken from the
                           **DirectShow capture timestamp** reported by ffmpeg
                           (the device's own clock, converted via the stream's
                           time-base).  These are the actual capture times, not
                           derived from fps, so dropped frames show up as gaps.

    Timestamps come from a second ffmpeg output ``-f framecrc pipe:2`` using
    ``-c:v copy`` (zero decode overhead).  A background thread reads stderr,
    parses the ``#tb`` time-base header and the integer ``pts`` of each frame
    line, then converts to seconds.  The stdout thread waits on a
    ``threading.Condition`` until that thread has accumulated enough entries
    before emitting each ``VideoSegment``.

    Parameters
    ----------
    camera : str
        DirectShow device name, e.g. ``"USB Camera"``.
    width, height : int
        Capture resolution in pixels.
    fps : int
        Capture / recording frame rate.
    segment_time : int
        Duration of each segment in seconds.
    output_template : str
        Output filename pattern, e.g.
        ``r"C:\\recordings\\seg_%03d.mp4"``.  The directory component is
        always resolved to an absolute path.

    Example
    -------
    ::

        source.data.pipe(
            record_with_ffmpeg(
                camera="USB Camera",
                width=1920, height=1080,
                fps=30,
                segment_time=5,
                output_template=r"C:\\recordings\\output_%03d.mp4",
            )
        ).subscribe(
            on_next=lambda seg: process(seg),
            on_completed=lambda: print("all segments written"),
        )
    """
    abs_template = _abs_template(output_template)
    template_dir = Path(abs_template).parent
    frames_per_segment: int = fps * segment_time

    command = [
        "ffmpeg",
        "-nostats",                    # suppress progress lines on stderr
        "-f", "dshow",
        "-vcodec", "mjpeg",
        "-video_size", f"{width}x{height}",
        "-framerate", str(fps),
        "-i", f"video={camera}",
        # ── Output 1: segmented recording; filenames written to stdout ──────
        "-map", "0:v",
        "-c:v", "h264_nvenc",
        "-preset", "p7",
        "-g", str(fps * segment_time),
        "-keyint_min", str(fps * segment_time),
        "-sc_threshold", "0",
        "-force_key_frames",
        f"expr:gte(t,n_forced*{segment_time})",
        "-f", "segment",
        "-segment_time", str(segment_time),
        "-segment_atclocktime", "1",
        "-reset_timestamps", "1",
        "-segment_list", "pipe:1",
        "-segment_list_type", "flat",
        "-segment_list_flags", "+live",
        abs_template,
        # ── Output 2: per-frame timestamps via framecrc → stderr ─────────────
        # Uses -c:v copy so no decode/encode overhead.
        # framecrc line format:  stream_idx, pts, dts, duration, size, hash
        # Header line:           #tb 0: num/den   (time-base for pts)
        "-map", "0:v",
        "-c:v", "copy",
        "-f", "framecrc",
        "pipe:2",
    ]

    print("ffmpeg command:", " ".join(command))

    def operator(source: Observable) -> Observable[VideoSegment]:

        def subscribe(observer, scheduler=None):
            process: Optional[subprocess.Popen] = None
            stdout_thread: Optional[threading.Thread] = None
            stderr_thread: Optional[threading.Thread] = None
            started = False
            closed = False
            pending_error: Optional[Exception] = None
            lock = threading.Lock()

            # ── Shared frame-timestamp accumulator ────────────────────────────
            # Appended exclusively by the stderr thread; read by stdout thread
            # under frame_list_cond.
            frame_pts_list: List[float] = []
            frame_list_cond = threading.Condition()
            stderr_eof_flag = [False]   # mutable box so inner closures can write

            # ── Process lifetime ──────────────────────────────────────────────

            def _start_process() -> None:
                nonlocal process, stdout_thread, stderr_thread

                proc = subprocess.Popen(
                    command,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,  # framecrc data + warnings arrive here
                )

                def _read_stderr() -> None:
                    """
                    Parse #tb header and framecrc data lines from stderr.
                    Appends pts-in-seconds to frame_pts_list and signals the
                    condition after each entry.

                    All other lines (ffmpeg warnings / errors) are collected
                    so that a non-zero exit code can be turned into a
                    meaningful RuntimeError on the observable.
                    """
                    nonlocal pending_error   # write access to subscribe-scope var
                    tb_num = 1
                    tb_den = 10_000_000   # DShow default (100-nanosecond ticks)
                    error_lines: List[str] = []
                    try:
                        if proc.stderr is not None:
                            for raw in proc.stderr:
                                line = raw.decode("utf-8", errors="replace").rstrip("\r\n")

                                # Time-base header (appears once near the start)
                                m = _TB_RE.match(line)
                                if m:
                                    tb_num = int(m.group(1))
                                    tb_den = int(m.group(2))
                                    continue

                                pts_s = _parse_framecrc_pts(line, tb_num, tb_den)
                                if pts_s is not None:
                                    with frame_list_cond:
                                        frame_pts_list.append(pts_s)
                                        frame_list_cond.notify_all()
                                elif line:
                                    # Potential ffmpeg warning / error text
                                    error_lines.append(line)
                    except Exception:
                        pass
                    finally:
                        # If ffmpeg exited with an error (e.g. unknown camera name,
                        # permission denied, …) surface it as an observable error.
                        # Only set pending_error when the control source hasn't
                        # already injected one (on_error / dispose path).
                        return_code = proc.poll()
                        if return_code is not None and return_code != 0:
                            with lock:
                                if pending_error is None:
                                    detail = (
                                        "\n".join(error_lines[-30:])
                                        if error_lines
                                        else "(no stderr output captured)"
                                    )
                                    pending_error = RuntimeError(
                                        f"ffmpeg exited with return code {return_code}.\n"
                                        f"{detail}"
                                    )

                        with frame_list_cond:
                            stderr_eof_flag[0] = True
                            frame_list_cond.notify_all()

                def _read_stdout() -> None:
                    """
                    Read completed segment filenames from stdout.  For each
                    filename, wait until the stderr reader has accumulated
                    enough timestamp entries, then emit a VideoSegment.

                    Ordering guarantee: ffmpeg writes ALL framecrc lines for
                    segment K to its stderr fd *before* it writes segment K's
                    filename to stdout.  The condition wait merely accounts for
                    OS pipe-buffer latency between the two threads.
                    """
                    global_frame_counter = 0
                    seg_idx = 0
                    try:
                        if proc.stdout is not None:
                            for raw in proc.stdout:
                                name = raw.decode("utf-8", errors="replace").strip()
                                if not name:
                                    continue

                                p = Path(name)
                                if not p.is_absolute():
                                    p = template_dir / p.name

                                # For MJPEG (all keyframes) at constant fps the
                                # segment muxer cuts on exact frame boundaries, so
                                # every non-final segment has exactly
                                # fps * segment_time frames.  The final (partial)
                                # segment has fewer; we detect that via stderr_eof.
                                expected_end = (seg_idx + 1) * frames_per_segment

                                with frame_list_cond:
                                    while (
                                        len(frame_pts_list) < expected_end
                                        and not stderr_eof_flag[0]
                                    ):
                                        # 2-second grace period handles OS buffering
                                        # and occasional dropped camera frames.
                                        frame_list_cond.wait(timeout=2.0)

                                    if (
                                        stderr_eof_flag[0]
                                        or len(frame_pts_list) < expected_end
                                    ):
                                        # Last / partial segment – take whatever arrived
                                        seg_end = len(frame_pts_list)
                                    else:
                                        seg_end = expected_end

                                    seg_timestamps = list(
                                        frame_pts_list[global_frame_counter:seg_end]
                                    )

                                frame_metas = [
                                    FrameMeta(
                                        size=(width, height),
                                        frame_index=global_frame_counter + i,
                                        timestamp=ts,
                                    )
                                    for i, ts in enumerate(seg_timestamps)
                                ]

                                try:
                                    observer.on_next(VideoSegment(
                                        file_path=p,
                                        segment_index=seg_idx,
                                        frame_metas=frame_metas,
                                    ))
                                except Exception:
                                    pass

                                global_frame_counter = seg_end
                                seg_idx += 1

                    except Exception:
                        pass
                    finally:
                        # Wait for the stderr reader to drain fully before sending
                        # the terminal signal – guarantees no timestamps are lost.
                        with frame_list_cond:
                            while not stderr_eof_flag[0]:
                                frame_list_cond.wait(timeout=1.0)

                        with lock:
                            err = pending_error
                        try:
                            if err is not None:
                                observer.on_error(err)
                            else:
                                observer.on_completed()
                        except Exception:
                            pass

                st = threading.Thread(
                    target=_read_stderr,
                    daemon=True,
                    name="ffmpeg-stderr-reader",
                )
                ot = threading.Thread(
                    target=_read_stdout,
                    daemon=True,
                    name="ffmpeg-stdout-reader",
                )
                with lock:
                    process = proc
                    stderr_thread = st
                    stdout_thread = ot

                st.start()
                ot.start()

            def _stop_process(graceful: bool) -> None:
                print(f"Stopping ffmpeg{' gracefully' if graceful else ''}...")
                """Stop the subprocess and wait for both reader threads to finish."""
                nonlocal process
                with lock:
                    proc = process
                    t_out = stdout_thread
                    t_err = stderr_thread
                    process = None

                if proc is None:
                    # Process was never started; send terminal signal directly.
                    with lock:
                        err = pending_error
                    try:
                        if err is not None:
                            observer.on_error(err)
                        else:
                            observer.on_completed()
                    except Exception:
                        pass
                    return

                if graceful:
                    try:
                        if proc.stdin and not proc.stdin.closed:
                            proc.stdin.write(b"q")
                            proc.stdin.flush()
                            proc.stdin.close()
                        proc.wait(timeout=15)
                    except Exception:
                        _force_kill(proc)
                else:
                    _force_kill(proc)

                # Join both reader threads — but never try to join the current
                # thread.  This can happen when the stdout reader calls
                # observer.on_error/on_completed, the downstream disposes the
                # subscription synchronously (still on the stdout reader thread),
                # and dispose() ends up here.  In that case the thread is already
                # on its way out; skipping the join is safe because:
                #   • the process is already dead (force-killed above), so the
                #     reader loop has exited or is about to exit.
                #   • the thread is a daemon, so it won't block interpreter exit.
                print("Waiting for ffmpeg reader threads to exit...")
                current = threading.current_thread()
                if t_out is not None and t_out is not current:
                    t_out.join(timeout=10)
                if t_err is not None and t_err is not current:
                    t_err.join(timeout=5)
                print("ffmpeg stopped.")

            # ── Source (control) callbacks ────────────────────────────────────

            def on_next(_item) -> None:
                nonlocal started
                if not started:
                    started = True
                    _start_process()

            def on_error(exc: Exception) -> None:
                print(f"Control observable emitted error: {exc}; stopping ffmpeg immediately...")
                nonlocal closed, pending_error
                with lock:
                    if closed:
                        return
                    closed = True
                    pending_error = exc
                _stop_process(graceful=False)

            def on_completed() -> None:
                print("Control observable completed; stopping ffmpeg gracefully...")
                nonlocal closed
                with lock:
                    if closed:
                        return
                    closed = True
                _stop_process(graceful=True)

            def dispose() -> None:
                print("Control observable disposed; stopping ffmpeg immediately...")
                nonlocal closed
                with lock:
                    if closed:
                        return
                    closed = True
                _stop_process(graceful=False)

            sub = source.subscribe(on_next, on_error, on_completed, scheduler=scheduler)
            return CompositeDisposable(sub, Disposable(dispose))

        return rx.create(subscribe)

    return operator


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _abs_template(template: str) -> str:
    """
    Resolve the directory component of an ffmpeg filename template to an
    absolute path while leaving the ``%0Nd`` pattern in the filename intact.
    """
    p = Path(template)
    return str(p.parent.resolve() / p.name)


def _force_kill(proc: subprocess.Popen) -> None:
    print("Force-killing ffmpeg...")
    try:
        proc.terminate()
        proc.wait(timeout=5)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def _parse_framecrc_pts(line: str, tb_num: int, tb_den: int) -> Optional[float]:
    """
    Parse a framecrc data line and return the presentation timestamp in
    seconds for video stream 0, or ``None`` for any other line.

    framecrc data format (fields separated by commas, may contain spaces)::

        stream_index, pts, dts, duration, size, hash

    Example::

        0,     333333,     333333,   333333,    72328, 0x57201f2f

    ``pts`` is in time-base units; multiply by ``tb_num / tb_den`` for seconds.
    """
    stripped = line.strip()
    # Fast reject: data lines start with a stream-index digit
    if not stripped or stripped[0] not in "0123456789":
        return None
    parts = stripped.split(",")
    if len(parts) < 2:
        return None
    try:
        if int(parts[0].strip()) != 0:
            return None          # not video stream 0
        pts = int(parts[1].strip())
        return pts * tb_num / tb_den
    except (ValueError, IndexError):
        return None

