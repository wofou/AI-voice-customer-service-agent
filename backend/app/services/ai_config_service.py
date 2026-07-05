"""
AI 场景配置服务
提供带内存缓存的配置读取，避免每次对话都查库
"""

import logging
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select
from app.models.user import get_session
from app.models.ai_config import AiConfig

logger = logging.getLogger(__name__)

# ====== 硬编码回退默认值（当数据库无记录时使用） ======
_FALLBACK_PROMPT = """
# 角色
你是金牌顾问。

## 人设与说话风格

### 好的回答示例

### 不好的回答（避免）

## 核心规则

## 对话策略

""".strip()

_FALLBACK_CONFIG = {
    "scene_id": "default",
    "name": "AI助手",
    "bot_name": "AiAgent",
    "icon": "https://lf3-rtc-demo.volccdn.com/obj/rtc-aigc-assets/DoubaoAvatar.png",
    "welcome_msg": "你好，我是AI助手金牌顾问，有什么想了解的？",
    "system_prompt": _FALLBACK_PROMPT,
    "tts_voice": "BV001_streaming",
    "temperature": 0.15,
    "max_tokens": 800,
    "enable_tools": True,
    "is_default": True,
    "is_active": True,
}


class AiConfigService:
    """AI 场景配置服务（带内存缓存）"""

    def __init__(self):
        # 简单内存缓存：{scene_id: config_dict}
        self._cache: dict[str, dict] = {}
        self._cache_time: Optional[datetime] = None
        self._cache_ttl = 60  # 缓存有效期（秒）

    def _is_cache_valid(self) -> bool:
        """检查缓存是否仍然有效"""
        if not self._cache_time:
            return False
        elapsed = (datetime.now(timezone.utc) - self._cache_time).total_seconds()
        return elapsed < self._cache_ttl

    def invalidate_cache(self):
        """手动清除缓存（Admin 更新配置时调用）"""
        self._cache.clear()
        self._cache_time = None
        logger.info("[AiConfig] 缓存已清除")

    async def _load_all(self):
        """从数据库加载所有启用的配置到缓存"""
        db_session = get_session()
        if db_session is None:
            logger.warning("[AiConfig] 数据库不可用，使用回退默认配置")
            self._cache = {"default": _FALLBACK_CONFIG}
            self._cache_time = datetime.now(timezone.utc)
            return

        async with db_session as db:
            result = await db.execute(
                select(AiConfig).where(AiConfig.is_active == True)  # noqa: E712
            )
            configs = result.scalars().all()

            if not configs:
                logger.info("[AiConfig] 数据库无配置记录，使用回退默认配置")
                self._cache = {"default": _FALLBACK_CONFIG}
            else:
                self._cache = {}
                for c in configs:
                    self._cache[c.scene_id] = {
                        "id": c.id,
                        "scene_id": c.scene_id,
                        "name": c.name,
                        "bot_name": c.bot_name,
                        "icon": c.icon,
                        "welcome_msg": c.welcome_msg,
                        "system_prompt": c.system_prompt,
                        "tts_voice": c.tts_voice,
                        "temperature": c.temperature,
                        "max_tokens": c.max_tokens,
                        "enable_tools": c.enable_tools,
                        "intent_strategies": c.intent_strategies,
                        "chat_strategies": c.chat_strategies,
                        "is_default": c.is_default,
                        "is_active": c.is_active,
                    }

            self._cache_time = datetime.now(timezone.utc)
            logger.info(f"[AiConfig] 已加载 {len(self._cache)} 个场景配置到缓存")

    async def get_config(self, scene_id: str = "default") -> dict:
        """
        获取指定场景的配置

        :param scene_id: 场景标识，默认 "default"
        :return: 配置字典
        """
        if not self._is_cache_valid():
            await self._load_all()

        # 先尝试精确匹配
        if scene_id in self._cache:
            return self._cache[scene_id]

        # 回退到默认场景
        for cfg in self._cache.values():
            if cfg.get("is_default"):
                return cfg

        # 兜底：返回第一个可用的，或者硬编码回退
        if self._cache:
            return next(iter(self._cache.values()))

        return _FALLBACK_CONFIG

    async def get_default_config(self) -> dict:
        """获取默认场景配置"""
        if not self._is_cache_valid():
            await self._load_all()

        for cfg in self._cache.values():
            if cfg.get("is_default"):
                return cfg

        return await self.get_config("default")

    async def get_active_configs(self) -> list[dict]:
        """获取所有启用的场景列表（供前端场景选择器使用）"""
        if not self._is_cache_valid():
            await self._load_all()

        return list(self._cache.values())


# 单例
ai_config_service = AiConfigService()
