"""
关键业务事实服务

带内存缓存（TTL 60s），避免每次请求都查库。
提供按意图匹配 + 格式化注入的能力。
"""

import logging
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select

logger = logging.getLogger(__name__)


class BusinessFactService:
    """关键业务事实服务（带内存缓存）"""

    def __init__(self):
        self._cache: list[dict] = []
        self._cache_time: Optional[datetime] = None
        self._cache_ttl = 60  # 秒

    def _is_cache_valid(self) -> bool:
        if not self._cache_time:
            return False
        elapsed = (datetime.now(timezone.utc) - self._cache_time).total_seconds()
        return elapsed < self._cache_ttl

    def invalidate_cache(self):
        """手动清除缓存（Admin 更新时调用）"""
        self._cache = []
        self._cache_time = None
        logger.info("[BusinessFact] 缓存已清除")

    async def _load_all(self):
        """从数据库加载所有启用的事实"""
        from app.models.user import get_session
        from app.models.business_fact import BusinessFact

        session = get_session()
        if session is None:
            self._cache = []
            self._cache_time = datetime.now(timezone.utc)
            return

        async with session as db:
            result = await db.execute(
                select(BusinessFact)
                .where(BusinessFact.is_active == True)  # noqa: E712
                .order_by(BusinessFact.priority.desc())
            )
            facts = result.scalars().all()
            self._cache = [
                {
                    "id": f.id,
                    "intent": f.intent,
                    "title": f.title,
                    "content": f.content,
                    "priority": f.priority,
                }
                for f in facts
            ]
            self._cache_time = datetime.now(timezone.utc)
            logger.info(f"[BusinessFact] 已加载 {len(self._cache)} 条关键事实到缓存")

    async def get_facts_for_intent(self, intent: str, user_query: str = "") -> list[dict]:
        """
        获取匹配指定意图的事实列表

        匹配规则（按优先级）：
        1. intent 精确匹配 OR intent='ALL'（全局注入）
        2. ★ 关键词模糊兜底：当精确匹配无结果且有 user_query 时，
           从事实的 title+content 中做关键词匹配（防止因意图分类偏差导致遗漏）

        :param intent: 当前检测到的意图
        :param user_query: 用户原始查询（用于关键词模糊匹配兜底）
        :return: 匹配的事实列表
        """
        if not self._is_cache_valid():
            await self._load_all()

        # 第一优先级：精确意图匹配
        matched = [
            f for f in self._cache
            if f["intent"] == intent or f["intent"] == "ALL"
        ]

        # 第二优先级：关键词模糊兜底（精确匹配无结果 + 有用户查询）
        if not matched and user_query and len(user_query) >= 4:
            # 从用户查询中提取关键词（去掉常见停用词）
            _STOPWORDS = {"的", "了", "吗", "呢", "吧", "啊", "呀", "嘛", "是", "有", "在", "怎么", "什么", "如何", "可以", "能"}
            query_chars = set(user_query)
            for fact in self._cache:
                if fact["intent"] == "ALL":
                    continue  # ALL 类型已在第一步处理
                # 用事实标题中的关键词做匹配（标题通常是最精准的语义标签）
                title = fact["title"]
                # 标题中至少 2 个字在查询中出现（模糊匹配）
                title_chars = set(title) - _STOPWORDS
                overlap = title_chars & query_chars
                if len(overlap) >= 2 and len(overlap) / len(title_chars) >= 0.5:
                    matched.append(fact)
                    logger.info(
                        f"[BusinessFact] 关键词兜底命中: title='{title}', "
                        f"intent={fact['intent']}, overlap={overlap}"
                    )

        return matched

    def format_facts_for_prompt(self, facts: list[dict]) -> str:
        """
        将事实列表格式化为 LLM 可理解的注入文本

        :param facts: get_facts_for_intent 的返回值
        :return: 注入到 RAG 内容前面的文本块
        """
        if not facts:
            return ""

        lines = []
        for f in facts:
            lines.append(f"• {f['title']}：{f['content']}")

        return (
            "\n\n⚠️【已确认的官方事实 — 优先级最高，与知识库冲突时以此为准】\n"
            + "\n".join(lines)
        )


# 单例
business_fact_service = BusinessFactService()
