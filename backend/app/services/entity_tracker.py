"""
多轮对话实体追踪器
从对话历史中提取关键实体，
用于增强 RAG Query 改写和 LLM System Prompt 上下文感知。

纯规则方案，零延迟，不额外调用 LLM。
"""

import re
import logging
from typing import Optional

logger = logging.getLogger(__name__)

# ====== 实体正则规则 ======
_ENTITY_PATTERNS: dict[str, re.Pattern] = {
    "city": re.compile(

    ),
    "course": re.compile(

        re.IGNORECASE,
    ),
    "career": re.compile(

    ),
    "education": re.compile(

    ),
    "graduation": re.compile(

    ),
    "age": re.compile(

    ),
    "concern": re.compile(

    ),
}

# 实体标签中文名（用于 Prompt 注入）
_ENTITY_LABELS: dict[str, str] = {

}

# ====== 教育实体标准化映射 ======
# 将口语化表达映射为知识库标签可命中的标准关键词
_EDU_NORMALIZE: dict[str, str] = {

}

# ====== 年龄实体标准化映射 ======
# 将各种口语化表达统一为知识库标签 "大龄"
_AGE_NORMALIZE: dict[str, str] = {

}

# ====== 届别实体标准化映射 ======
_GRAD_NORMALIZE: dict[str, str] = {

}


class EntityTracker:
    """
    从对话历史中提取关键实体。

    策略：从最新消息往前扫描，每个类别保留最新出现的值。
    仅扫描用户消息（role=user），AI 回复中的信息可能不准确。
    """

    @staticmethod
    def extract(messages: list[dict]) -> dict[str, str]:
        """
        扫描所有用户消息，提取最新的实体值。
        """
        entities: dict[str, str] = {}

        # 从后往前扫描，保留最新值
        for msg in reversed(messages):
            if msg.get("role") != "user":
                continue

            content = msg.get("content", "")
            # 跳过多模态消息
            if not isinstance(content, str):
                continue

            for entity_type, pattern in _ENTITY_PATTERNS.items():
                if entity_type in entities:
                    continue  # 已有更新的值，跳过
                match = pattern.search(content)
                if match:
                    raw_value = match.group(1)
                    # 标准化
                    if entity_type == "education":
                        raw_value = _EDU_NORMALIZE.get(raw_value, raw_value)
                    # 标准化
                    if entity_type == "age":
                        if re.match(r"\d{2}岁", raw_value):
                            age_num = int(raw_value[:2])
                            raw_value = "" if age_num >= 28 else raw_value
                        else:
                            raw_value = _AGE_NORMALIZE.get(raw_value, raw_value)
                    # 标准化
                    if entity_type == "graduation":
                        raw_value = _GRAD_NORMALIZE.get(raw_value, raw_value)
                    entities[entity_type] = raw_value

            # 所有类别都找到了，提前退出
            if len(entities) >= len(_ENTITY_PATTERNS):
                break

        if entities:
            logger.debug(f"[EntityTracker] 提取到实体: {entities}")

        return entities

    @staticmethod
    def format_for_rag(entities: dict[str, str]) -> str:
        """
        格式化为 RAG Query 补充信息。
        """
        if not entities:
            return ""

        parts = []
        for key, value in entities.items():
            label = _ENTITY_LABELS.get(key, key)
            parts.append(f"{label}={value}")

        return "用户背景：" + ", ".join(parts)

    @staticmethod
    def format_for_prompt(entities: dict[str, str]) -> str:
        """
        格式化为 System Prompt 上下文块。
        注入到 LLM 对话上下文中，让 AI 有针对性地回答。

        :return: 多行格式的上下文文本，或空字符串
        """
        if not entities:
            return ""

        lines = ["### 对话上下文（实时追踪的用户画像，自然地融入回答）"]
        for key, value in entities.items():
            label = _ENTITY_LABELS.get(key, key)
            lines.append(f"- {label}: {value}")

        return "\n".join(lines)
