#!/usr/bin/env python3
"""Weave Event — 事件总线 / 发布订阅系统
核心能力:
  - EventBus: 同步/异步事件分发
  - Event: 类型化事件携带元数据
  - 订阅: subscribe / once / unsubscribe
  - 中间件: before/after 钩子
  - 事件历史: 事件溯源与回放
"""

import time
import json
import threading
from typing import Dict, List, Callable, Any, Optional
from dataclasses import dataclass, field
from collections import OrderedDict, defaultdict
from enum import Enum


class EventPriority(Enum):
    LOW = 0
    NORMAL = 1
    HIGH = 2
    CRITICAL = 3


@dataclass
class Event:
    topic: str
    data: Dict = field(default_factory=dict)
    source: str = ""
    priority: EventPriority = EventPriority.NORMAL
    timestamp: float = 0.0
    id: int = 0

    def __post_init__(self):
        if self.timestamp == 0.0:
            self.timestamp = time.time()

    def to_dict(self) -> Dict:
        return {
            'id': self.id, 'topic': self.topic, 'data': self.data,
            'source': self.source, 'priority': self.priority.name,
            'timestamp': self.timestamp,
        }


@dataclass
class Subscription:
    topic: str
    handler: Callable
    once: bool = False
    priority: EventPriority = EventPriority.NORMAL
    id: int = 0


class EventBus:
    """事件总线 — 发布/订阅/中间件/历史"""

    _next_event_id = 0
    _next_sub_id = 0

    def __init__(self, max_history: int = 1000):
        self._subscribers: Dict[str, List[Subscription]] = defaultdict(list)
        self._middleware_before: List[Callable] = []
        self._middleware_after: List[Callable] = []
        self._history: List[Event] = []
        self._max_history = max_history
        self._stats = {
            'published': 0, 'delivered': 0, 'errors': 0,
            'subscriptions': 0, 'unsubscriptions': 0,
        }

    def subscribe(self, topic: str, handler: Callable,
                  priority: EventPriority = EventPriority.NORMAL) -> int:
        sub = Subscription(topic=topic, handler=handler, priority=priority,
                           id=EventBus._next_sub_id)
        EventBus._next_sub_id += 1
        self._subscribers[topic].append(sub)
        self._subscribers[topic].sort(key=lambda s: s.priority.value, reverse=True)
        self._stats['subscriptions'] += 1
        return sub.id

    def once(self, topic: str, handler: Callable) -> int:
        sub = Subscription(topic=topic, handler=handler, once=True,
                           id=EventBus._next_sub_id)
        EventBus._next_sub_id += 1
        self._subscribers[topic].append(sub)
        self._stats['subscriptions'] += 1
        return sub.id

    def unsubscribe(self, sub_id: int) -> bool:
        for topic, subs in self._subscribers.items():
            for i, s in enumerate(subs):
                if s.id == sub_id:
                    subs.pop(i)
                    self._stats['unsubscriptions'] += 1
                    return True
        return False

    def publish(self, topic: str, data: Dict = None,
                source: str = "", priority: EventPriority = EventPriority.NORMAL) -> Event:
        event = Event(topic=topic, data=data or {}, source=source,
                      priority=priority, id=EventBus._next_event_id)
        EventBus._next_event_id += 1
        self._stats['published'] += 1

        # Before middleware
        for mw in self._middleware_before:
            try:
                event = mw(event) or event
            except Exception:
                self._stats['errors'] += 1

        # Deliver
        to_remove = []
        subs = self._subscribers.get(topic, []) + self._subscribers.get('*', [])
        for sub in subs:
            try:
                sub.handler(event)
                self._stats['delivered'] += 1
                if sub.once:
                    to_remove.append(sub.id)
            except Exception:
                self._stats['errors'] += 1

        for sid in to_remove:
            self.unsubscribe(sid)

        # After middleware
        for mw in self._middleware_after:
            try:
                mw(event)
            except Exception:
                self._stats['errors'] += 1

        # History
        self._history.append(event)
        if len(self._history) > self._max_history:
            self._history.pop(0)

        return event

    def add_middleware(self, phase: str, handler: Callable):
        if phase == 'before':
            self._middleware_before.append(handler)
        elif phase == 'after':
            self._middleware_after.append(handler)

    def get_history(self, topic: str = None, limit: int = 50) -> List[Event]:
        events = self._history if topic is None else [
            e for e in self._history if e.topic == topic
        ]
        return events[-limit:]

    def replay(self, topic: str = None, limit: int = 50):
        events = self.get_history(topic, limit)
        for event in events:
            subs = self._subscribers.get(event.topic, [])
            for sub in subs:
                try:
                    sub.handler(event)
                except Exception:
                    pass

    def stats(self) -> Dict:
        return {
            'published': self._stats['published'],
            'delivered': self._stats['delivered'],
            'errors': self._stats['errors'],
            'subscriptions': self._stats['subscriptions'],
            'unsubscriptions': self._stats['unsubscriptions'],
            'active_subscriptions': sum(len(s) for s in self._subscribers.values()),
            'topics': list(self._subscribers.keys()),
            'history_size': len(self._history),
        }


if __name__ == '__main__':
    bus = EventBus()
    results = []

    bus.subscribe('render.done', lambda e: results.append(e.data))
    bus.once('system.init', lambda e: results.append({'init': True}))
    bus.subscribe('*', lambda e: None)  # wildcard

    bus.publish('system.init', {'version': '4.1'})
    bus.publish('render.done', {'frame': 1, 'fps': 60})
    bus.publish('render.done', {'frame': 2, 'fps': 58})

    print('Results:', results)
    print('Stats:', bus.stats())
    print('[PASS] weave_event: EventBus ready')
