"""
Token 计数与上下文窗口管理工具

提供轻量级的 token 估算，用于在发送 LLM 请求前
对历史消息进行滑动窗口截断，防止超出模型上下文限制。

估算规则（火山引擎方舟 / 类 GPT 模型）：
  - 中文字符：1 字 ≈ 1.5 tokens
  - 英文单词：1 词 ≈ 1.3 tokens
  - 消息结构开销：每条消息 ≈ 4 tokens（role + 分隔符）
"""

import re
import logging

logger = logging.getLogger(__name__)

# ====== 上下文预算配置 ======

# 模型总上下文窗口（根据实际使用的模型调整）
MODEL_CONTEXT_WINDOW = 8192

# 预留给 system prompt（含 RAG、记忆等）的 token 数
SYSTEM_PROMPT_RESERVE = 2500

# 预留给 LLM 输出的 token 数（与 llm_service._MAX_TOKENS_HARD_LIMIT 保持一致）
OUTPUT_RESERVE = 400

# 可分配给历史消息的 token 预算
HISTORY_TOKEN_BUDGET = MODEL_CONTEXT_WINDOW - SYSTEM_PROMPT_RESERVE - OUTPUT_RESERVE
# 默认约 4892 tokens


def _extract_text_from_content(content) -> str:
    """
    从消息 content 中提取纯文本（兼容多模态 list 格式）

    :param content: str 或 [{"type": "text", "text": "..."}, {"type": "image_url", ...}]
    :return: 纯文本字符串
    """
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        # 多模态消息：只提取 text 类型的部分，忽略图片数据
        parts = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                parts.append(item.get("text", ""))
        return " ".join(parts)
    return str(content) if content else ""


def estimate_tokens(text) -> int:
    """
    轻量级 token 估算（无需依赖 tiktoken 库）

    规则：
      - 中文字符按 1.5 token/字 计算
      - 英文/数字按空格分词后 1.3 token/词 计算
      - 标点符号按 1 token 计算

    :param text: 输入文本（str 或多模态 list）
    :return: 估算的 token 数
    """
    # 兼容多模态 content（list 格式）
    text = _extract_text_from_content(text)
    if not text:
        return 0

    # 中文字符计数
    chinese_chars = len(re.findall(r'[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef]', text))

    # 非中文部分按空格分词
    non_chinese = re.sub(r'[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef]', ' ', text)
    english_words = len(non_chinese.split())

    return int(chinese_chars * 1.5 + english_words * 1.3) + 1  # +1 避免空串返回 0


def count_messages_tokens(messages: list) -> int:
    """
    计算消息列表的总 token 数

    :param messages: [{"role": "user", "content": "..."},  ...]
    :return: 估算的 token 总数
    """
    total = 0
    for msg in messages:
        content = msg.get("content", "") or ""
        total += estimate_tokens(_extract_text_from_content(content)) + 4
    return total


# ====== 关键消息识别正则 ======
_CRITICAL_PATTERNS = re.compile(
    r"",
    re.IGNORECASE,
)


def _is_critical_message(msg: dict) -> bool:
    """
    判断消息是否为"关键消息"，截断时应优先保留。

    关键消息包含：价格数字、承诺、手机号、确认信号、退款等。
    """
    content = msg.get("content", "") or ""
    text = _extract_text_from_content(content)
    if not text:
        return False
    return bool(_CRITICAL_PATTERNS.search(text))


async def trim_history(
    history_messages: list,
    token_budget: int = HISTORY_TOKEN_BUDGET,
    min_keep: int = 2,
) -> list:
    """
    滑动窗口截断 + 关键消息保留 + 智能摘要。

    v2 改进：
    1. 关键消息优先保留（含价格、承诺、手机号等）
    2. 丢弃消息 ≥ 6 条时尝试 LLM 语义摘要，< 6 条用规则摘要
    3. async 接口，支持异步 LLM 摘要调用

    始终保留最近 min_keep 条消息（至少保留用户最后一个问题和一条上文）。

    :param history_messages: 原始对话历史 [{"role": "user", "content": "..."}, ...]
    :param token_budget: 历史消息的 token 预算
    :param min_keep: 最少保留的消息条数
    :return: 截断后的消息列表
    """
    if not history_messages:
        return history_messages

    total_tokens = count_messages_tokens(history_messages)

    # 未超限，直接返回
    if total_tokens <= token_budget:
        return history_messages

    # ---- 第一步：识别关键消息（打标） ----
    critical_indices = set()
    for i, msg in enumerate(history_messages):
        if _is_critical_message(msg):
            critical_indices.add(i)

    # ---- 第二步：从最新消息倒序累加，直到超出预算 ----
    kept_indices = []
    accumulated = 0
    msg_count = len(history_messages)

    for i in range(msg_count - 1, -1, -1):
        msg = history_messages[i]
        content = msg.get("content", "") or ""
        msg_tokens = estimate_tokens(_extract_text_from_content(content)) + 4
        if accumulated + msg_tokens > token_budget and len(kept_indices) >= min_keep:
            break
        kept_indices.append(i)
        accumulated += msg_tokens

    kept_indices.reverse()
    kept_set = set(kept_indices)

    # ---- 第三步：关键消息补救——被丢弃但是关键的消息尝试补回 ----
    rescued = []
    for ci in sorted(critical_indices):
        if ci not in kept_set:
            msg = history_messages[ci]
            content = msg.get("content", "") or ""
            msg_tokens = estimate_tokens(_extract_text_from_content(content)) + 4
            # 只在预算允许时补回（预留 200 tokens 给摘要）
            if accumulated + msg_tokens <= token_budget - 200:
                rescued.append(ci)
                accumulated += msg_tokens

    # 合并并排序
    all_kept_indices = sorted(set(kept_indices) | set(rescued))
    kept = [history_messages[i] for i in all_kept_indices]

    trimmed_count = msg_count - len(kept)
    if trimmed_count > 0:
        logger.info(
            f"[Context] 滑动窗口截断: 原始={msg_count}条({total_tokens}tokens) "
            f"→ 保留={len(kept)}条({accumulated}tokens), "
            f"丢弃={trimmed_count}条, 关键消息补救={len(rescued)}条"
        )

        # ---- 第四步：生成摘要 ----
        discarded = [history_messages[i] for i in range(msg_count) if i not in set(all_kept_indices)]

        summary = ""
        if len(discarded) >= 6:
            # 丢弃消息较多，尝试 LLM 语义摘要
            summary = await _llm_summary(discarded)

        if not summary:
            # LLM 摘要失败或丢弃消息较少，降级到规则摘要
            summary = _rule_based_summary(discarded)

        if summary:
            kept.insert(0, {
                "role": "system",
                "content": f"[早期对话摘要] {summary}",
            })
            logger.info(f"[Context] 已注入对话摘要: {summary[:80]}...")

    return kept


async def _llm_summary(messages: list) -> str:
    """
    调用 LLM 生成被丢弃消息的语义摘要（≤ 150 字）。

    超时 3 秒，失败返回空字符串（降级到规则摘要）。
    """
    import asyncio

    try:
        from app.services.llm_client import get_ark_client, get_endpoint

        client = get_ark_client()
        if not client:
            return ""

        # 构造对话文本（截断到 2000 字）
        conv_lines = []
        for m in messages:
            role_label = "用户" if m.get("role") == "user" else "AI"
            text = _extract_text_from_content(m.get("content", ""))
            if text:
                conv_lines.append(f"{role_label}: {text}")
        conversation = "\n".join(conv_lines)[:2000]

        if not conversation.strip():
            return ""

        prompt = (
            "请用 150 字以内总结以下对话的关键信息，包括：\n"
            "1. 用户的核心需求和意图\n"
            "2. 已确认的关键信息（如价格、城市、课程、个人背景）\n"
            "3. 未解决的问题\n"
            "只输出摘要文本，不要有多余格式。\n\n"
            f"对话记录：\n{conversation}"
        )

        # 带超时的 LLM 调用
        response = await asyncio.wait_for(
            client.chat.completions.create(
                model=get_endpoint(),
                messages=[{"role": "user", "content": prompt}],
                temperature=0.1,
                max_tokens=200,
            ),
            timeout=3.0,
        )

        result = response.choices[0].message.content.strip()
        if result:
            logger.info(f"[Context] LLM 摘要生成成功: {len(result)}字")
        return result

    except asyncio.TimeoutError:
        logger.warning("[Context] LLM 摘要超时(3s)，降级到规则摘要")
        return ""
    except Exception as e:
        logger.warning(f"[Context] LLM 摘要失败，降级到规则摘要: {e}")
        return ""


def _rule_based_summary(messages: list) -> str:
    """
    从被丢弃的消息中提取关键用户画像信息（纯规则，不调 LLM）

    """
    keywords = []
    _patterns = {
        "城市": r"",
        "学历": r"",
        "年龄": r"(\d{2})\s*岁",
        "职业": r"",
        "课程": r"",
        "价格": r"",
    }

    for msg in messages:
        if msg.get("role") != "user":
            continue
        text = _extract_text_from_content(msg.get("content", ""))
        for label, pattern in _patterns.items():
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                value = match.group(1) if match.lastindex else match.group(0)
                entry = f"{label}:{value}"
                if entry not in keywords:
                    keywords.append(entry)

    return "、".join(keywords) if keywords else ""
