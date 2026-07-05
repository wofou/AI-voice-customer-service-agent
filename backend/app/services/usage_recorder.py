"""
Token 用量记录器
异步记录 LLM Token 消耗，供 callback 和 image_chat 复用。
从两处路由中抽取的公共逻辑。
"""

import asyncio
import logging

logger = logging.getLogger(__name__)


def record_if_present(
    usage_data,
    user_id: int | None = None,
    scene_id: str = "default",
    tag: str = "回调",
) -> None:
    """
    如果存在 usage 数据，异步记录 Token 用量。

    :param usage_data: LLM 返回的 usage 对象（含 prompt_tokens, completion_tokens）
    :param user_id: 用户 ID（可选）
    :param scene_id: 场景标识
    :param tag: 日志标签（区分来源）
    """
    if not usage_data:
        return

    try:
        from app.services.token_usage_service import token_usage_service

        prompt_t = getattr(usage_data, 'prompt_tokens', 0) or 0
        completion_t = getattr(usage_data, 'completion_tokens', 0) or 0
        logger.info(
            f"⚖️ [{tag}] Token 用量: prompt={prompt_t}, completion={completion_t}, "
            f"total={prompt_t + completion_t}"
        )
        asyncio.create_task(
            token_usage_service.record_usage(
                user_id=user_id,
                prompt_tokens=prompt_t,
                completion_tokens=completion_t,
                scene_id=scene_id,
            )
        )
    except Exception as e:
        logger.error(f"[TokenUsage] {tag}记录失败: {e}")
