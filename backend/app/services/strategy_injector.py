"""
策略注入器
根据意图分类、对话轮次、RAG 置信度等条件，向 RAG 内容中注入回答策略。

v2 变更：
1. 支持从数据库 AiConfig.intent_strategies 动态读取策略（可配置化）
2. RAG 内容过长时自动截断（防止挤压模型回答空间）
3. 策略文案精简化（减少 ~47% Token 消耗）
"""

import logging
from typing import Optional

logger = logging.getLogger(__name__)

# ====== RAG 内容截断限制 ======
_MAX_RAG_CHARS = 3000  # RAG 内容最大字符数（约 1500 token）

# ====== 硬编码回退策略（当数据库无配置时使用） ======
_DEFAULT_INTENT_HINTS: dict[str, str] = {
    "pricing": (
        ''
    ),
    "policy": (
        ''
    ),
    "case_study": (
        ''
    ),
    "career": (
        ''
    ),
    "background": (
        ''
    ),
    "background_age": (
        ''
    ),
    "course_info": (
        ''
    ),
    "learning": (
        ''
    ),
    "human_handoff": (
        ''
    ),
}

# 默认对话参数
_DEFAULT_CHAT_PARAMS = {
    "chitchat_transition_rounds": 3,
    "proactive_care_rounds": 6,
}


def _truncate_rag(rag_content: str, max_chars: int = _MAX_RAG_CHARS) -> str:
    """
    截断过长的 RAG 内容，避免挤压模型回答空间。

    策略：按段落截断，保留最前面的内容（通常是 score 最高的结果）。
    """
    if not rag_content or len(rag_content) <= max_chars:
        return rag_content

    # 按段落分割，保留前 N 段
    paragraphs = rag_content.split("\n\n")
    truncated = []
    total_len = 0

    for p in paragraphs:
        if total_len + len(p) > max_chars:
            break
        truncated.append(p)
        total_len += len(p) + 2  # +2 for "\n\n"

    if truncated:
        result = "\n\n".join(truncated)
        logger.info(
            f"[Strategy] RAG 内容截断: {len(rag_content)} → {len(result)} 字符 "
            f"(保留 {len(truncated)}/{len(paragraphs)} 段)"
        )
        return result

    # 段落太少/太长，直接硬截断
    return rag_content[:max_chars]


def inject_chitchat_transition(rag_content: str, user_msg_count: int, threshold: int = 3) -> str:
    """
    闲聊→咨询自然过渡：多轮闲聊后适时引导转向咨询话题。

    :param rag_content: 当前 RAG 内容（闲聊场景通常为空）
    :param user_msg_count: 用户消息累计轮次
    :param threshold: 触发轮次（可配置）
    :return: 追加策略后的内容
    """
    if user_msg_count >= threshold:
        rag_content += (
            '\n\n【过渡】聊了几轮了，自然回应后轻松问一句相关的，'
        )
    return rag_content


def inject_intent_hints(rag_content: str, intent: str, intent_hints: dict | None = None, entities: dict | None = None) -> str:
    """
    意图驱动的回答策略：根据意图分类追加对应的回答提示。

    :param rag_content: RAG 检索内容
    :param intent: 意图分类标签
    :param intent_hints: 策略字典（数据库配置 > 硬编码默认值）
    :param entities: 实体追踪结果（用于年龄等细分策略）
    :return: 追加策略后的内容
    """
    hints = intent_hints or _DEFAULT_INTENT_HINTS
    if rag_content and intent in hints:
        rag_content += hints[intent]

 
    if intent == "background" and entities and entities.get("age") == "":
        age_hint = hints.get("background_age")
        if age_hint:
            rag_content += age_hint
            logger.info("")

    return rag_content


def inject_low_confidence_warning(rag_content: str, rag_metadata: dict) -> str:
    """
    低置信度保护：当 RAG 检索质量极低时，提醒 LLM 谨慎使用。

    阈值：精排平均分 < 4 或向量 top_score < 0.2
    """
    if not rag_content:
        return rag_content

    top_score = rag_metadata.get("top_score")
    avg_rerank = rag_metadata.get("avg_rerank_score")

    is_low_confidence = (
        (avg_rerank is not None and avg_rerank < 4) or
        (top_score is not None and top_score < 0.2)
    )

    if is_low_confidence:
        rag_content = (
            '⚠️ 以下知识库匹配度不高，谨慎使用。'
            '不相关则忽略，用自己知识回答通用部分，'
           
            + rag_content
        )
        logger.info(
            f"[Strategy] 低置信度保护: top_score={top_score}, avg_rerank={avg_rerank}"
        )

    return rag_content


def inject_proactive_care(rag_content: str, user_msg_count: int, threshold: int = 6) -> str:
    """
    主动关怀触发：多轮对话后引导用户留联系方式。

    :param rag_content: RAG 内容
    :param user_msg_count: 用户消息累计轮次
    :param threshold: 触发轮次（可配置）
    :return: 追加策略后的内容
    """
    if user_msg_count >= threshold and rag_content:
        rag_content += (
            ''
        )
    return rag_content


async def enrich(
    rag_content: str,
    rag_metadata: dict,
    messages: list[dict],
    is_chitchat: bool,
    scene_id: str = "default",
    config: dict = None,
    entities: dict = None,
    user_query: str = "",
) -> str:
    """
    一键执行所有策略注入（Pipeline 入口方法）。

    根据场景执行不同组合：
    - 闲聊场景：仅注入闲聊过渡策略
    - 知识检索场景：截断 → 意图提示 → 低置信度保护 → 主动关怀

    v2: 优先从数据库 AiConfig 读取策略配置，回退到硬编码默认值。

    :param rag_content: 原始 RAG 检索内容
    :param rag_metadata: RAG 元信息（intent, top_score 等）
    :param messages: 完整消息列表（用于统计轮次）
    :param is_chitchat: 是否闲聊
    :param scene_id: 场景标识（用于从数据库读取配置）
    :param config: 预加载的场景配置（Pipeline 透传，避免重复读库）
    :return: 增强后的 RAG 内容
    """
    user_msg_count = sum(1 for m in messages if m.get('role') == 'user')

    # 从透传 config 或数据库读取策略配置
    intent_hints = None
    chat_params = _DEFAULT_CHAT_PARAMS.copy()

    try:
        if config is None:
            from app.services.ai_config_service import ai_config_service
            config = await ai_config_service.get_config(scene_id)
        db_intent = config.get("intent_strategies")
        db_chat = config.get("chat_strategies")
        if db_intent and isinstance(db_intent, dict):
            intent_hints = db_intent
            logger.debug(f"[Strategy] 使用数据库意图策略: {list(db_intent.keys())}")
        if db_chat and isinstance(db_chat, dict):
            chat_params.update(db_chat)
    except Exception as e:
        logger.warning(f"[Strategy] 读取数据库配置失败，使用默认值: {e}")

    chitchat_rounds = chat_params.get("chitchat_transition_rounds", 3)
    care_rounds = chat_params.get("proactive_care_rounds", 6)

    if is_chitchat:
        return inject_chitchat_transition(rag_content, user_msg_count, threshold=chitchat_rounds)

    # 知识检索场景：截断 → ★关键事实覆盖 → 意图提示 → 低置信度保护 → 主动关怀
    result = _truncate_rag(rag_content)
    intent = rag_metadata.get("intent", "")

    # ★ 关键业务事实注入（优先级高于 RAG，用于纠正过时/错误的知识库内容）
    try:
        from app.services.business_fact_service import business_fact_service
        facts = await business_fact_service.get_facts_for_intent(intent, user_query=user_query)
        if facts:
            facts_text = business_fact_service.format_facts_for_prompt(facts)
            result = facts_text + "\n\n" + result
            logger.info(f"[Strategy] 注入 {len(facts)} 条关键事实 (intent={intent})")
    except Exception as e:
        logger.warning(f"[Strategy] 关键事实注入失败，不影响主流程: {e}")

    result = inject_intent_hints(result, intent, intent_hints=intent_hints, entities=entities)
    result = inject_low_confidence_warning(result, rag_metadata)
    result = inject_proactive_care(result, user_msg_count, threshold=care_rounds)

    return result
