"""
LLM 客户端统一工厂

所有需要调用火山方舟大模型的服务都通过本模块获取客户端实例，
复用同一个 AsyncArk 连接池，避免重复创建开销。

用法:
    from app.services.llm_client import get_ark_client, get_endpoint

    client = get_ark_client()
    if client:
        response = await client.chat.completions.create(
            model=get_endpoint(),
            messages=[...],
        )
"""

import asyncio
import logging
from typing import Optional

from app.config import settings

logger = logging.getLogger(__name__)

# ====== 单例客户端 ======
_client: Optional[object] = None
_initialized: bool = False

# ====== LLM 并发限流器 ======
# 限制同时进行的 LLM API 调用数，防止突增流量打爆方舟 API 配额
# 默认 10 并发（覆盖 chat_stream + RAG query_understand + rerank 等所有调用）
_LLM_MAX_CONCURRENT = 10
_llm_semaphore: Optional[asyncio.Semaphore] = None


def get_ark_client():
    """
    获取全局唯一的 AsyncArk 客户端实例（懒加载单例）

    :return: AsyncArk 实例，未配置 API Key 时返回 None
    """
    global _client, _initialized

    if _initialized:
        return _client

    _initialized = True
    api_key = settings.ARK_API_KEY

    if not api_key:
        logger.warning("[LLMClient] ARK_API_KEY 未配置，LLM 服务不可用")
        _client = None
        return None

    try:
        from volcenginesdkarkruntime import AsyncArk

        _client = AsyncArk(
            base_url="https://ark.cn-beijing.volces.com/api/v3",
            api_key=api_key,
            timeout=120,
        )
        logger.info("[LLMClient] AsyncArk 客户端初始化成功（全局单例）")
    except Exception as e:
        logger.error(f"[LLMClient] AsyncArk 初始化失败: {e}")
        _client = None

    return _client


def get_endpoint(vision: bool = False) -> str:
    """
    获取模型推理接入点 ID

    :param vision: True 时返回 Vision Endpoint（图片分析）
    :return: Endpoint ID 字符串
    """
    if vision and settings.ARK_VISION_ENDPOINT_ID:
        return settings.ARK_VISION_ENDPOINT_ID
    return settings.ARK_ENDPOINT_ID


def get_llm_semaphore() -> asyncio.Semaphore:
    """
    获取全局 LLM 并发限流器（懒加载单例）

    所有 LLM 调用点应通过 `async with get_llm_semaphore():` 包裹，
    防止并发请求超过方舟 API 的 QPS 限制。

    :return: asyncio.Semaphore 实例
    """
    global _llm_semaphore
    if _llm_semaphore is None:
        _llm_semaphore = asyncio.Semaphore(_LLM_MAX_CONCURRENT)
        logger.info(f"[LLMClient] 并发限流器初始化: max_concurrent={_LLM_MAX_CONCURRENT}")
    return _llm_semaphore
