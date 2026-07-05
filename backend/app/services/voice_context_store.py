"""
语音会话上下文暂存。

RTC 的 LLM callback 不会携带浏览器 JWT，因此 StartVoiceChat 时需要把
RoomId/TaskId 对应的场景、用户和业务会话信息短暂保存起来，供 callback 恢复。
"""

from __future__ import annotations

import time
import threading
from dataclasses import dataclass, field


_DEFAULT_TTL_SECONDS = 2 * 60 * 60


@dataclass
class VoiceContext:
    """一次 RTC 语音任务对应的业务上下文。"""

    room_id: str
    task_id: str
    scene_id: str = "default"
    user_id: int | None = None
    session_id: int | None = None
    is_trial: bool = True
    expires_at: float = field(default=0)

    def __post_init__(self):
        if not self.expires_at:
            self.expires_at = time.time() + _DEFAULT_TTL_SECONDS


class VoiceContextStore:
    """进程内 TTL 上下文表。多实例部署时可替换成 Redis 实现。"""

    def __init__(self, ttl_seconds: int = _DEFAULT_TTL_SECONDS):
        self._ttl_seconds = ttl_seconds
        self._items: dict[tuple[str, str], VoiceContext] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _key(room_id: str | None, task_id: str | None) -> tuple[str, str] | None:
        if not room_id or not task_id:
            return None
        return str(room_id), str(task_id)

    def set(self, context: VoiceContext):
        key = self._key(context.room_id, context.task_id)
        if key is None:
            return
        context.expires_at = time.time() + self._ttl_seconds
        with self._lock:
            self._purge_expired_locked()
            self._items[key] = context

    def get(self, room_id: str | None, task_id: str | None) -> VoiceContext | None:
        key = self._key(room_id, task_id)
        if key is None:
            return None
        with self._lock:
            self._purge_expired_locked()
            return self._items.get(key)

    def remove(self, room_id: str | None, task_id: str | None):
        key = self._key(room_id, task_id)
        if key is None:
            return
        with self._lock:
            self._items.pop(key, None)

    def clear(self):
        with self._lock:
            self._items.clear()

    def _purge_expired_locked(self):
        now = time.time()
        expired = [key for key, ctx in self._items.items() if ctx.expires_at <= now]
        for key in expired:
            self._items.pop(key, None)


voice_context_store = VoiceContextStore()
