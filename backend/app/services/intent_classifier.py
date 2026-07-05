"""
意图分类器
轻量本地正则分类，零延迟判断用户输入是闲聊还是知识/任务型。
从 callback.py 抽取，独立可测试。

v2: 新增 classify() 方法，返回细分类标签。
"""

import re

# 明确的知识/任务型关键词（命中则必须查知识库）
_KNOWLEDGE_KEYWORDS = re.compile(

    re.IGNORECASE,
)

# 明确的闲聊词（命中则直接判断为闲聊）
_CHITCHAT_PATTERNS = re.compile(

    re.IGNORECASE,
)

# 追问/承接句式（不应被判为闲聊，需要走 RAG 流程理解上下文）
_FOLLOWUP_PATTERNS = re.compile(

    re.IGNORECASE,
)

# ====== 细分类关键词（用于 classify 方法） ======
_INTENT_KEYWORD_MAP: list[tuple[str, re.Pattern]] = [
    ("human_handoff", re.compile(
        r"", re.IGNORECASE
    )),
    ("pricing", re.compile(
        r"", re.IGNORECASE
    )),
    ("policy", re.compile(
        r"", re.IGNORECASE
    )),
    ("case_study", re.compile(
        r"", re.IGNORECASE
    )),
    ("career", re.compile(
        r"", re.IGNORECASE
    )),
    ("background", re.compile(
        r"", re.IGNORECASE
    )),
    ("learning", re.compile(
        r"", re.IGNORECASE
    )),
    ("course_info", re.compile(
        r"", re.IGNORECASE
    )),
]


def is_chitchat(text: str) -> bool:
    """
    轻量意图分类：判断用户输入是否为闲聊。

    - 命中明确闲聊词 → True
    - 命中知识/任务型关键词 → False（必须查知识库）
    - 命中追问句式 → False（需要结合上下文走 RAG）
    - 超短文本（≤3字）且无知识关键词 → True（大概率是语气词/回应）
    - 其他：默认 False（走完整 RAG 流程，保险）
    """
    text = text.strip()
    if not text:
        return True

    if _CHITCHAT_PATTERNS.match(text):
        return True

    if _KNOWLEDGE_KEYWORDS.search(text):
        return False

    # 追问/承接句式 → 不是闲聊（需结合上下文理解）
    if _FOLLOWUP_PATTERNS.search(text):
        return False

    # 超短文本（3个字及以下）且无知识关键词，视为闲聊
    if len(text) <= 3:
        return True

    return False


def classify(text: str) -> str:
    """
    细分类：返回预分类标签。

    比 is_chitchat 更细致，用于 Pipeline 中与 RAG LLM 分类结果协调。

    :param text: 用户输入文本
    :return: 分类标签，如 "chitchat" / "pricing" / "career" / "unknown"
    """
    text = text.strip()
    if not text:
        return "chitchat"

    if is_chitchat(text):
        return "chitchat"

    # 按优先级匹配细分类关键词
    for intent, pattern in _INTENT_KEYWORD_MAP:
        if pattern.search(text):
            return intent

    # 有知识关键词但无法细分 → 通用知识类
    if _KNOWLEDGE_KEYWORDS.search(text):
        return "unknown"

    # 追问类
    if _FOLLOWUP_PATTERNS.search(text):
        return "followup"

    return "unknown"
