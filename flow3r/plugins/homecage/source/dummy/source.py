import reactivex as rx
from reactivex import operators as ops

from flow3r.core.source.abc.source import ISource
from flow3r.core.streaming.stream import Stream
from flow3r.plugins.homecage.source.dummy.config import DummySourceConfig


class DummySource(ISource[None, bool]):
    def __init__(self, config: DummySourceConfig):
        obs = rx.interval(1.0 / 30).pipe(
            ops.map(lambda _: True)
        )
        self._stream = Stream(None, obs)

    @property
    def stream(self) -> Stream[None, bool]:
        return self._stream

    def open(self):
        pass

    def close(self):
        pass
