"""
Tool Call 反馈闭环服务
接收前端上报的工具调用结果（成功/失败/点击/忽略），
并在下次对话时将反馈信息注入 System Prompt，让 LLM 感知工具执行状态。

存储方式：内存级 TTL 缓存，不需要入库（反馈具有时效性）。
"""

import time
import logging
from dataclasses import dataclass, field
from threading import Lock

logger = logging.getLogger(__name__)

# 反馈条目最大存活时间（秒）
_FEEDBACK_TTL = 1800  # 30 分钟

# 每个 session 最多保留的反馈条数
_MAX_ITEMS_PER_SESSION = 10


@dataclass
class FeedbackItem:
    """单条工具反馈"""
    tool_name: str              # 工具名称（如 recommend_video, show_image）
    tool_args: dict             # 工具调用参数（如 {title, url}）
    status: str                 # success / failed / clicked / ignored
    error_msg: str = ""         # 失败原因（如 "404 Not Found"）
    created_at: float = field(default_factory=time.time)


class ToolFeedbackStore:
    """
    内存级工具反馈缓存。

    按 session_key（如 "user:123"）分组存储，自动淘汰过期条目。
    线程安全（使用 Lock 保护写操作）。
    """

    def __init__(self, ttl: int = _FEEDBACK_TTL, max_per_session: int = _MAX_ITEMS_PER_SESSION):
        self._store: dict[str, list[FeedbackItem]] = {}
        self._ttl = ttl
        self._max_per_session = max_per_session
        self._lock = Lock()

    def record(self, session_key: str, item: FeedbackItem) -> None:
        """记录一条工具反馈"""
        with self._lock:
            if session_key not in self._store:
                self._store[session_key] = []

            items = self._store[session_key]
            items.append(item)

            # 淘汰超限条目（保留最新的）
            if len(items) > self._max_per_session:
                self._store[session_key] = items[-self._max_per_session:]

        logger.info(
            f"[ToolFeedback] 记录反馈: session={session_key}, "
            f"tool={item.tool_name}, status={item.status}"
        )

    def get_prompt_hint(self, session_key: str) -> str:
        """
        生成注入到 System Prompt 的反馈提示文本。

        只返回未过期的反馈信息，生成后自动清除已使用的反馈条目。

        :return: 提示文本，无反馈时返回空字符串
        """
        now = time.time()

        with self._lock:
            items = self._store.get(session_key, [])
            if not items:
                return ""

            # 过滤未过期的条目
            valid = [it for it in items if (now - it.created_at) < self._ttl]
            if not valid:
                del self._store[session_key]
                return ""

            # 生成提示文本
            lines = ["### 工具执行反馈（来自前端上报，请注意）"]
            for it in valid:
                if it.status == "failed":
                    if it.tool_name == "recommend_video":
                        title = it.tool_args.get("title", "未知视频")
                        url = it.tool_args.get("url", "")
                        lines.append(
                            f"- ⚠️ 上次推荐的视频《{title}》链接已失效"
                            f"({it.error_msg or '无法访问'})，"
                            f"请不要再推荐该链接：{url}"
                        )
                    elif it.tool_name == "show_image":
                        url = it.tool_args.get("url", "")
                        lines.append(
                            f"- ⚠️ 上次展示的图片链接已失效：{url}，请不要再使用该链接"
                        )
                    else:
                        lines.append(
                            f"- ⚠️ 工具 {it.tool_name} 调用失败：{it.error_msg or '未知错误'}"
                        )
                elif it.status == "clicked":
                    if it.tool_name == "recommend_video":
                        title = it.tool_args.get("title", "未知视频")
                        lines.append(
                            f"- ✅ 用户已点击观看视频《{title}》，可以基于此继续推荐相关内容"
                        )
                elif it.status == "ignored":
                    if it.tool_name == "recommend_video":
                        title = it.tool_args.get("title", "未知视频")
                        lines.append(
                            f"- 用户没有点击视频《{title}》，可能不感兴趣，不要重复推荐"
                        )

            # 清除已使用的反馈
            del self._store[session_key]

        if len(lines) <= 1:
            return ""

        return "\n".join(lines)

    def cleanup(self) -> int:
        """
        全局清理过期条目（可定期调用）。

        :return: 清理的 session 数
        """
        now = time.time()
        cleaned = 0

        with self._lock:
            expired_keys = []
            for key, items in self._store.items():
                valid = [it for it in items if (now - it.created_at) < self._ttl]
                if valid:
                    self._store[key] = valid
                else:
                    expired_keys.append(key)

            for key in expired_keys:
                del self._store[key]
                cleaned += 1

        if cleaned:
            logger.info(f"[ToolFeedback] 清理了 {cleaned} 个过期 session")
        return cleaned


# 全局单例
tool_feedback_store = ToolFeedbackStore()
