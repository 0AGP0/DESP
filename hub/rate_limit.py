"""Basit bellek içi hız sınırı (claim/bind)."""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque


class RateLimiter:
    def __init__(self, max_events: int, window_sec: float):
        self.max_events = int(max_events)
        self.window_sec = float(window_sec)
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            cut = now - self.window_sec
            # Bellek sızıntısı önleme: 1000+ anahtar birikirse süresi dolanları temizle
            if len(self._hits) > 1000:
                stale = [k for k, v in self._hits.items() if not v or v[-1] < cut]
                for k in stale:
                    del self._hits[k]
            q = self._hits[key]
            while q and q[0] < cut:
                q.popleft()
            if len(q) >= self.max_events:
                return False
            q.append(now)
            return True


# Ürün: claim/bind IP başına dakikada 20
CLAIM_BIND = RateLimiter(20, 60.0)
# Kurulum kodu (4 haneli): IP başına dakikada 10 deneme
SETUP_CODE = RateLimiter(10, 60.0)
