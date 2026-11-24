#!/usr/bin/env python3
"""Weave Cache — 缓存层
核心能力:
  - LRU / TTL / LFU 淘汰策略
  - 分区缓存: 不同模块独立缓存空间
  - 统计: 命中率/未命中率/淘汰数
  - 失效: 单键/模式/全量失效
"""

import time
import hashlib
import threading
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass, field
from collections import OrderedDict
from enum import Enum


class EvictionPolicy(Enum):
    LRU = "lru"
    LFU = "lfu"
    TTL = "ttl"


@dataclass
class CacheEntry:
    key: str
    value: Any
    created_at: float = 0.0
    accessed_at: float = 0.0
    ttl: float = 0.0  # 0 = no expiry
    hits: int = 0
    partition: str = "default"

    def is_expired(self) -> bool:
        if self.ttl <= 0:
            return False
        return time.time() - self.created_at > self.ttl


class CachePartition:
    """分区缓存"""

    def __init__(self, name: str, max_size: int = 1000,
                 policy: EvictionPolicy = EvictionPolicy.LRU,
                 default_ttl: float = 0):
        self.name = name
        self.max_size = max_size
        self.policy = policy
        self.default_ttl = default_ttl
        self._entries: OrderedDict[str, CacheEntry] = OrderedDict()
        self._stats = {'hits': 0, 'misses': 0, 'evictions': 0, 'sets': 0}

    def get(self, key: str) -> Optional[Any]:
        entry = self._entries.get(key)
        if entry is None:
            self._stats['misses'] += 1
            return None
        if entry.is_expired():
            del self._entries[key]
            self._stats['misses'] += 1
            return None
        entry.accessed_at = time.time()
        entry.hits += 1
        self._stats['hits'] += 1
        if self.policy == EvictionPolicy.LRU:
            self._entries.move_to_end(key)
        return entry.value

    def set(self, key: str, value: Any, ttl: float = None):
        if len(self._entries) >= self.max_size and key not in self._entries:
            self._evict()
        entry = CacheEntry(
            key=key, value=value, created_at=time.time(),
            accessed_at=time.time(), ttl=ttl or self.default_ttl,
            partition=self.name,
        )
        self._entries[key] = entry
        self._stats['sets'] += 1

    def _evict(self):
        if not self._entries:
            return
        if self.policy == EvictionPolicy.LRU:
            self._entries.popitem(last=False)
        elif self.policy == EvictionPolicy.LFU:
            min_key = min(self._entries, key=lambda k: self._entries[k].hits)
            del self._entries[min_key]
        elif self.policy == EvictionPolicy.TTL:
            expired = [k for k, v in self._entries.items() if v.is_expired()]
            if expired:
                del self._entries[expired[0]]
            else:
                self._entries.popitem(last=False)
        self._stats['evictions'] += 1

    def invalidate(self, key: str) -> bool:
        if key in self._entries:
            del self._entries[key]
            return True
        return False

    def invalidate_pattern(self, pattern: str) -> int:
        keys = [k for k in self._entries if pattern in k]
        for k in keys:
            del self._entries[k]
        return len(keys)

    def clear(self):
        self._entries.clear()

    def size(self) -> int:
        return len(self._entries)

    def hit_rate(self) -> float:
        total = self._stats['hits'] + self._stats['misses']
        return self._stats['hits'] / total if total > 0 else 0.0

    def stats(self) -> Dict:
        return {
            'partition': self.name, 'size': self.size(),
            'max_size': self.max_size, 'policy': self.policy.value,
            'hits': self._stats['hits'], 'misses': self._stats['misses'],
            'evictions': self._stats['evictions'], 'sets': self._stats['sets'],
            'hit_rate': round(self.hit_rate(), 4),
        }


class WeaveCache:
    """统一缓存管理器 — 分区/策略/统计"""

    def __init__(self, default_max_size: int = 1000,
                 default_policy: EvictionPolicy = EvictionPolicy.LRU,
                 default_ttl: float = 0):
        self._partitions: Dict[str, CachePartition] = {}
        self._default_max_size = default_max_size
        self._default_policy = default_policy
        self._default_ttl = default_ttl
        # 默认分区
        self._partitions['default'] = CachePartition(
            'default', default_max_size, default_policy, default_ttl)

    def get_partition(self, name: str) -> CachePartition:
        if name not in self._partitions:
            self._partitions[name] = CachePartition(
                name, self._default_max_size, self._default_policy, self._default_ttl)
        return self._partitions[name]

    def get(self, key: str, partition: str = "default") -> Optional[Any]:
        return self.get_partition(partition).get(key)

    def set(self, key: str, value: Any, ttl: float = None,
            partition: str = "default"):
        self.get_partition(partition).set(key, value, ttl)

    def invalidate(self, key: str, partition: str = "default") -> bool:
        return self.get_partition(partition).invalidate(key)

    def invalidate_all(self, partition: str = "default"):
        self.get_partition(partition).clear()

    def stats(self) -> Dict:
        partition_stats = {name: p.stats() for name, p in self._partitions.items()}
        total_hits = sum(p._stats['hits'] for p in self._partitions.values())
        total_misses = sum(p._stats['misses'] for p in self._partitions.values())
        total = total_hits + total_misses
        return {
            'partitions': len(self._partitions),
            'total_entries': sum(p.size() for p in self._partitions.values()),
            'total_hits': total_hits,
            'total_misses': total_misses,
            'global_hit_rate': round(total_hits / total, 4) if total > 0 else 0.0,
            'partition_details': partition_stats,
        }


if __name__ == '__main__':
    cache = WeaveCache(default_max_size=10, default_ttl=60)
    cache.set('key1', 'value1')
    cache.set('key2', [1, 2, 3], partition='render')
    print('Get key1:', cache.get('key1'))
    print('Get key2:', cache.get('key2', 'render'))
    print('Stats:', cache.stats())
    print('[PASS] weave_cache: WeaveCache ready')
