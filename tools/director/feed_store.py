#!/usr/bin/env python3
"""K8 ortak görsel akış — kalıcılık (state/feed_posts.json).

wall_posts olay şablonundan ayrı: bilinçli Desp paylaşımları.
"""
from __future__ import annotations

import json
import os
import threading
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import liveness as lv  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_FEED_PATH = ROOT / "state" / "feed_posts.json"
MAX_POSTS = 400
MAX_CAPTION = 220
MAX_QUERY = 120
MAX_COMMENT = 120


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


class FeedStore:
    def __init__(self, path: Path = DEFAULT_FEED_PATH):
        self.path = Path(path)
        self._lock = threading.Lock()
        self.data = self._load()

    def _empty(self) -> dict:
        return {
            "posts": [],
            "meta": {
                "posts_today": {},
                "comments_llm_today": {},
                "comment_batches_today": 0,
                "feed_day": None,
                "likes_done_day": None,
            },
        }

    def _load(self) -> dict:
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                data.setdefault("posts", [])
                meta = data.setdefault("meta", {})
                meta.setdefault("posts_today", {})
                meta.setdefault("comments_llm_today", {})
                meta.setdefault("comment_batches_today", 0)
                meta.setdefault("feed_day", None)
                meta.setdefault("likes_done_day", None)
                return data
            except Exception:
                pass
        return self._empty()

    def save(self) -> None:
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_name(self.path.name + ".tmp")
            tmp.write_text(
                json.dumps(self.data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            os.replace(tmp, self.path)

    def ensure_day(self, day: str) -> None:
        meta = self.data.setdefault("meta", {})
        if meta.get("feed_day") != day:
            meta["feed_day"] = day
            meta["posts_today"] = {}
            meta["comments_llm_today"] = {}
            meta["comment_batches_today"] = 0

    def posts_today_count(self, agent_id: str) -> int:
        return int((self.data.get("meta") or {}).get("posts_today", {}).get(agent_id, 0))

    def comment_batches_today(self) -> int:
        return int((self.data.get("meta") or {}).get("comment_batches_today", 0))

    def bump_comment_batch(self) -> None:
        meta = self.data.setdefault("meta", {})
        meta["comment_batches_today"] = int(meta.get("comment_batches_today", 0)) + 1

    def add_post(
        self,
        author_id: str,
        day: str,
        minute: int,
        caption: str,
        image_query: str,
        image_url: str | None = None,
    ) -> dict:
        self.ensure_day(day)
        cap = (caption or "").strip()[:MAX_CAPTION]
        q = (image_query or "").strip()[:MAX_QUERY]
        if not cap:
            raise ValueError("empty caption")
        post = {
            "id": _new_id("p"),
            "author_id": author_id,
            "day": day,
            "minute": int(minute),
            "caption": cap,
            "image_query": q,
            "image_url": image_url,
            "likes": [],
            "comments": [],
        }
        posts = self.data.setdefault("posts", [])
        posts.append(post)
        if len(posts) > MAX_POSTS:
            self.data["posts"] = posts[-MAX_POSTS:]
        today = self.data.setdefault("meta", {}).setdefault("posts_today", {})
        today[author_id] = int(today.get(author_id, 0)) + 1
        return post

    def get_post(self, post_id: str) -> dict | None:
        for p in self.data.get("posts", []):
            if p.get("id") == post_id:
                return p
        return None

    def list_posts(
        self,
        limit: int = 40,
        before: str | None = None,
        now: tuple | None = None,
    ) -> list[dict]:
        """now=(gün, dakika) verilirse K11 süzgeci: şimdiden ilerideki post ve yorumlar gizlenir."""
        posts = list(self.data.get("posts", []))
        if now is not None:
            posts = lv.filter_feed_posts(posts, now[0], now[1])
        posts.reverse()
        if before:
            idx = next((i for i, p in enumerate(posts) if p.get("id") == before), None)
            if idx is not None:
                posts = posts[idx + 1 :]
        return posts[: max(1, min(100, int(limit)))]

    def posts_for_agent(self, agent_id: str, limit: int = 24, now: tuple | None = None) -> list[dict]:
        owned = [p for p in self.data.get("posts", []) if p.get("author_id") == agent_id]
        if now is not None:
            owned = lv.filter_feed_posts(owned, now[0], now[1])
        owned.reverse()
        return owned[: max(1, min(60, int(limit)))]

    def add_like(self, post_id: str, agent_id: str, day: str) -> bool:
        post = self.get_post(post_id)
        if not post:
            return False
        likes = post.setdefault("likes", [])
        if any(x.get("agent_id") == agent_id for x in likes):
            return False
        likes.append({"agent_id": agent_id, "day": day})
        return True

    def add_comment(
        self,
        post_id: str,
        author_id: str,
        text: str,
        day: str,
        minute: int,
    ) -> dict | None:
        post = self.get_post(post_id)
        if not post:
            return None
        cleaned = (text or "").strip()[:MAX_COMMENT]
        if not cleaned:
            return None
        c = {
            "id": _new_id("c"),
            "author_id": author_id,
            "text": cleaned,
            "day": day,
            "minute": int(minute),
        }
        post.setdefault("comments", []).append(c)
        return c
