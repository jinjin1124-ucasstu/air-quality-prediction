"""轻量级进程内 TTL 缓存。

看板数据是历史数据，变化很少。缓存可以避免演示时反复触发百万行聚合，
同时不引入 Redis 依赖（原有页面仍然使用 Redis）。
"""

from __future__ import annotations

import threading
import time
from typing import Any, Optional, Tuple


class TTLCache:
    def __init__(self, ttl_seconds: int = 300, max_size: int = 256,
                 wait_timeout: float = 60.0):
        self.ttl = ttl_seconds
        self.max_size = max_size
        self._data = {}
        self._lock = threading.Lock()
        # 正在计算中的 key -> 完成信号，用于并发请求合并（单飞）
        self._pending = {}
        self._wait_timeout = wait_timeout
        self.hits = 0
        self.misses = 0

    def get(self, key: str) -> Tuple[Optional[Any], bool]:
        now = time.monotonic()
        with self._lock:
            item = self._data.get(key)
            if item is None:
                self.misses += 1
                return None, False
            expires_at, value = item
            if expires_at <= now:
                self._data.pop(key, None)
                self.misses += 1
                return None, False
            self.hits += 1
            return value, True

    def set(self, key: str, value: Any) -> None:
        with self._lock:
            if len(self._data) >= self.max_size:
                # 简单淘汰最早过期的条目
                oldest = min(self._data, key=lambda k: self._data[k][0])
                self._data.pop(oldest, None)
            self._data[key] = (time.monotonic() + self.ttl, value)

    def get_or_load(self, key: str, loader) -> Tuple[Any, bool]:
        """带单飞（single-flight）的读取：同一个 key 并发未命中时只算一次。

        看板首屏会并发打出多个请求，而未命中缓存时每个请求都会独立跑一遍
        几十万行的聚合，互相抢数据库、耗时叠加。这里让第一个进入的线程
        负责计算，其余线程等它算完直接取结果。
        """
        value, hit = self.get(key)
        if hit:
            return value, True

        with self._lock:
            pending = self._pending.get(key)
            owner = pending is None
            if owner:
                pending = threading.Event()
                self._pending[key] = pending

        if not owner:
            # 等待计算方完成（超时兜底，避免计算方异常时永久阻塞）
            pending.wait(timeout=self._wait_timeout)
            value, hit = self.get(key)
            if hit:
                return value, True
            # 计算方超时仍未产出结果，退化为自己计算
            value = loader()
            self.set(key, value)
            return value, False

        try:
            value = loader()
            self.set(key, value)
            return value, False
        finally:
            # 只有 owner 负责唤醒等待者
            with self._lock:
                event = self._pending.pop(key, None)
            if event is not None:
                event.set()

    def clear(self) -> None:
        with self._lock:
            self._data.clear()
            self.hits = 0
            self.misses = 0

    def stats(self) -> dict:
        with self._lock:
            return {
                "size": len(self._data),
                "ttl_seconds": self.ttl,
                "hits": self.hits,
                "misses": self.misses,
            }
