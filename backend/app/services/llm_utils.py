"""
LLM 公共工具函数

提供各 LLM 调用服务共用的工具方法，避免每个服务重复实现。
"""

import json
import re
import logging
from typing import Optional

logger = logging.getLogger(__name__)


def extract_json_from_llm(text: str) -> Optional[list | dict]:
    """
    从 LLM 返回的文本中提取 JSON 对象/数组。

    兼容以下常见情况：
    1. 纯 JSON 文本
    2. ```json ... ``` code fence 包裹
    3. 夹杂文字说明的 JSON

    :param text: LLM 返回的原始文本
    :return: 解析后的 dict/list，失败返回 None
    """
    if not text or not text.strip():
        return None

    text = text.strip()

    # 尝试 1: 直接解析
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # 尝试 2: 提取 ```json ... ``` 或 ``` ... ``` 中的内容
    fence_match = re.search(r'```(?:json)?\s*\n?([\s\S]*?)\n?```', text)
    if fence_match:
        try:
            return json.loads(fence_match.group(1).strip())
        except json.JSONDecodeError:
            pass

    # 尝试 3: 找到第一个 [ 和最后一个 ] 之间的内容（JSON 数组）
    bracket_match = re.search(r'\[[\s\S]*\]', text)
    if bracket_match:
        try:
            return json.loads(bracket_match.group(0))
        except json.JSONDecodeError:
            pass

    # 尝试 4: 找到第一个 { 和最后一个 } 之间的内容（JSON 对象）
    brace_match = re.search(r'\{[\s\S]*\}', text)
    if brace_match:
        try:
            return json.loads(brace_match.group(0))
        except json.JSONDecodeError:
            pass

    logger.warning(f"[LLMUtils] 无法从 LLM 回复中提取 JSON: {text[:200]}...")
    return None
