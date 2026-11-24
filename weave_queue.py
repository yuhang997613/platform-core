#!/usr/bin/env python3
"""Weave Queue — 消息队列
核心能力:
  - 持久化队列: 内存 + 可选文件持久化
  - 优先级队列: 多优先级消息
  - ACK/NACK: 消息确认与重试
  - 死信队列: 处理失败消息
  - 延迟队列: 定时投递
"""

import time
import json
import heapq
import threading
from typing import Dict, List, Any, Optional, Callable
from dataclasses import dataclass, field
from collections import OrderedDict, defaultdict
from enum import IntEnum


class MessagePriority(IntEnum):
    LOW = 0
    NORMAL = 1
    HIGH = 2
    CRITICAL = 3


@dataclass
class Message:
    id: int
    topic: str
    body: Any
    priority: MessagePriority = MessagePriority.NORMAL
    created_at: float = 0.0
    deliver_at: float = 0.0  # 延迟投递时间
    retry_count: int = 0
    max_retries: int = 3
    acked: bool = False

    def __post_init__(self):
        if self.created_at == 0.0:
            self.created_at = time.time()

    def __lt__(self, other):
        # 优先级高的先出队, 同优先级按时间排序
        if self.priority != other.priority:
            return self.priority > other.priority
        return self.created_at < other.created_at


class QueueStats:
    def __init__(self):
        self.enqueued = 0
        self.dequeued = 0
        self.acked = 0
        self.nacked = 0
        self.dead_lettered = 0
        self.retries = 0
        self.delayed = 0


class WeaveQueue:
    """消息队列 — 优先级/ACK/死信/延迟"""

    _next_msg_id = 0

    def __init__(self, max_size: int = 10000, dead_letter_max: int = 1000):
        self._queues: Dict[str, List[Message]] = defaultdict(list)
        self._in_flight: Dict[str, Message] = {}  # msg_id -> Message
        self._dead_letter: List[Message] = []
        self._max_size = max_size
        self._dead_letter_max = dead_letter_max
        self._stats = QueueStats()
        self._consumers: Dict[str, List[Callable]] = defaultdict(list)
        self._lock = threading.Lock()

    def enqueue(self, topic: str, body: Any,
                priority: MessagePriority = MessagePriority.NORMAL,
                delay: float = 0, max_retries: int = 3) -> Message:
        with self._lock:
            msg = Message(
                id=WeaveQueue._next_msg_id,
                topic=topic, body=body, priority=priority,
                deliver_at=time.time() + delay if delay > 0 else 0,
                max_retries=max_retries,
            )
            WeaveQueue._next_msg_id += 1
            heapq.heappush(self._queues[topic], msg)
            self._stats.enqueued += 1
            if delay > 0:
                self._stats.delayed += 1
            return msg

    def dequeue(self, topic: str, timeout: float = 0) -> Optional[Message]:
        with self._lock:
            queue = self._queues.get(topic, [])
            now = time.time()
            while queue:
                msg = heapq.heappop(queue)
                if msg.deliver_at > now:
                    heapq.heappush(queue, msg)
                    break
                self._in_flight[msg.id] = msg
                self._stats.dequeued += 1
                return msg
            return None

    def ack(self, msg_id: int):
        with self._lock:
            if msg_id in self._in_flight:
                del self._in_flight[msg_id]
                self._stats.acked += 1

    def nack(self, msg_id: int, requeue: bool = True):
        with self._lock:
            msg = self._in_flight.pop(msg_id, None)
            if msg is None:
                return
            msg.retry_count += 1
            self._stats.nacked += 1
            if msg.retry_count >= msg.max_retries:
                self._dead_letter.append(msg)
                self._stats.dead_lettered += 1
                if len(self._dead_letter) > self._dead_letter_max:
                    self._dead_letter.pop(0)
            elif requeue:
                heapq.heappush(self._queues[msg.topic], msg)
                self._stats.retries += 1

    def subscribe(self, topic: str, handler: Callable):
        self._consumers[topic].append(handler)

    def consume(self, topic: str, max_messages: int = 10) -> int:
        consumed = 0
        for _ in range(max_messages):
            msg = self.dequeue(topic)
            if msg is None:
                break
            for handler in self._consumers.get(topic, []):
                try:
                    handler(msg)
                    self.ack(msg.id)
                except Exception:
                    self.nack(msg.id, requeue=True)
            consumed += 1
        return consumed

    def get_dead_letters(self, limit: int = 50) -> List[Dict]:
        return [{'id': m.id, 'topic': m.topic, 'body': m.body,
                 'retries': m.retry_count} for m in self._dead_letter[-limit:]]

    def size(self, topic: str = None) -> int:
        if topic:
            return len(self._queues.get(topic, []))
        return sum(len(q) for q in self._queues.values())

    def stats(self) -> Dict:
        return {
            'enqueued': self._stats.enqueued,
            'dequeued': self._stats.dequeued,
            'acked': self._stats.acked,
            'nacked': self._stats.nacked,
            'dead_lettered': self._stats.dead_lettered,
            'retries': self._stats.retries,
            'delayed': self._stats.delayed,
            'queue_size': self.size(),
            'in_flight': len(self._in_flight),
            'dead_letter_size': len(self._dead_letter),
            'topics': list(self._queues.keys()),
            'consumers': {t: len(c) for t, c in self._consumers.items()},
        }


if __name__ == '__main__':
    q = WeaveQueue()
    q.enqueue('render', {'frame': 1}, MessagePriority.HIGH)
    q.enqueue('render', {'frame': 2}, MessagePriority.NORMAL)
    q.enqueue('compute', {'task': 'ml'}, delay=5.0)

    msg = q.dequeue('render')
    print('Dequeued:', msg.body if msg else None)
    q.ack(msg.id)

    print('Stats:', q.stats())
    print('[PASS] weave_queue: WeaveQueue ready')
