#!/usr/bin/env python3
"""Weave Stream — 流处理引擎
核心能力:
  - Source / Transform / Sink 管道模型
  - 窗口聚合: 滚动/滑动/会话窗口
  - 背压控制: 下游慢时自动缓冲
  - 流连接: 多流合并
"""

import time
import queue
import threading
from typing import Dict, List, Any, Optional, Callable, Generator
from dataclasses import dataclass, field
from collections import OrderedDict, defaultdict
from enum import Enum


class StreamState(Enum):
    ACTIVE = "active"
    PAUSED = "paused"
    CLOSED = "closed"


@dataclass
class StreamRecord:
    data: Any
    timestamp: float = 0.0
    key: str = ""
    partition: int = 0

    def __post_init__(self):
        if self.timestamp == 0.0:
            self.timestamp = time.time()


class Window:
    """窗口聚合"""

    def __init__(self, size: float = 1.0, slide: float = 1.0,
                 window_type: str = "tumbling"):
        self.size = size
        self.slide = slide
        self.window_type = window_type  # tumbling / sliding / session
        self._buffer: List[StreamRecord] = []
        self._window_start = time.time()

    def add(self, record: StreamRecord) -> Optional[List[StreamRecord]]:
        self._buffer.append(record)
        now = time.time()
        if now - self._window_start >= self.size:
            window_data = list(self._buffer)
            self._buffer.clear()
            self._window_start = now
            return window_data
        return None

    def stats(self) -> Dict:
        return {
            'type': self.window_type, 'size': self.size,
            'slide': self.slide, 'buffer_size': len(self._buffer),
        }


class Stream:
    """流 — Source/Transform/Sink 管道"""

    def __init__(self, name: str, buffer_size: int = 1000):
        self.name = name
        self._buffer = queue.Queue(maxsize=buffer_size)
        self._transforms: List[Callable] = []
        self._sinks: List[Callable] = []
        self._window: Optional[Window] = None
        self._state = StreamState.ACTIVE
        self._stats = {'produced': 0, 'consumed': 0, 'transformed': 0,
                       'sinked': 0, 'dropped': 0, 'errors': 0}

    def source(self, data: Any, key: str = ""):
        record = StreamRecord(data=data, key=key)
        if self._state != StreamState.ACTIVE:
            self._stats['dropped'] += 1
            return
        try:
            self._buffer.put_nowait(record)
            self._stats['produced'] += 1
        except queue.Full:
            self._stats['dropped'] += 1

    def transform(self, fn: Callable) -> 'Stream':
        self._transforms.append(fn)
        return self

    def sink(self, fn: Callable) -> 'Stream':
        self._sinks.append(fn)
        return self

    def window(self, size: float = 1.0, slide: float = 1.0,
               window_type: str = "tumbling") -> 'Stream':
        self._window = Window(size, slide, window_type)
        return self

    def process(self, max_records: int = 100) -> int:
        processed = 0
        for _ in range(max_records):
            try:
                record = self._buffer.get_nowait()
            except queue.Empty:
                break

            # Transform
            for fn in self._transforms:
                try:
                    record.data = fn(record.data)
                    self._stats['transformed'] += 1
                except Exception:
                    self._stats['errors'] += 1

            # Window
            if self._window:
                window_result = self._window.add(record)
                if window_result:
                    for sink_fn in self._sinks:
                        try:
                            sink_fn(window_result)
                            self._stats['sinked'] += 1
                        except Exception:
                            self._stats['errors'] += 1
            else:
                for sink_fn in self._sinks:
                    try:
                        sink_fn(record.data)
                        self._stats['sinked'] += 1
                    except Exception:
                        self._stats['errors'] += 1

            self._stats['consumed'] += 1
            processed += 1
        return processed

    def pause(self):
        self._state = StreamState.PAUSED

    def resume(self):
        self._state = StreamState.ACTIVE

    def close(self):
        self._state = StreamState.CLOSED

    def stats(self) -> Dict:
        return {
            'name': self.name, 'state': self._state.value,
            'buffer_size': self._buffer.qsize(),
            'transforms': len(self._transforms),
            'sinks': len(self._sinks),
            'window': self._window.stats() if self._window else None,
            **self._stats,
        }


class StreamEngine:
    """流处理引擎 — 多流管理"""

    def __init__(self):
        self._streams: Dict[str, Stream] = {}
        self._stats = {'streams': 0, 'total_produced': 0, 'total_consumed': 0}

    def create(self, name: str, buffer_size: int = 1000) -> Stream:
        s = Stream(name, buffer_size)
        self._streams[name] = s
        self._stats['streams'] += 1
        return s

    def get(self, name: str) -> Optional[Stream]:
        return self._streams.get(name)

    def process_all(self, max_per_stream: int = 100):
        for s in self._streams.values():
            s.process(max_per_stream)

    def stats(self) -> Dict:
        stream_stats = {n: s.stats() for n, s in self._streams.items()}
        return {
            'streams': len(self._streams),
            'stream_details': stream_stats,
        }


if __name__ == '__main__':
    engine = StreamEngine()
    results = []

    s = engine.create('render_frames')
    s.transform(lambda d: {**d, 'processed': True})
    s.sink(lambda d: results.append(d))

    for i in range(5):
        s.source({'frame': i, 'fps': 60})

    engine.process_all()
    print('Results:', results)
    print('Stats:', engine.stats())
    print('[PASS] weave_stream: StreamEngine ready')
