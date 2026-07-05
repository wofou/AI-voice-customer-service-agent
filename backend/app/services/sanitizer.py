"""
输入清洗与 XSS 防御模块

提供统一的文本清洗函数，用于：
1. 移除或转义 HTML/JS 标签（防 XSS）
2. 过滤控制字符（防注入）
3. 长度截断（防资源滥用）

使用方式：
    from app.services.sanitizer import sanitize_text, sanitize_html, check_xss_payload
"""

import re
import html
import logging
from typing import Optional

logger = logging.getLogger(__name__)

# ===== XSS 危险模式匹配（用于检测而非清洗） =====

# 常见 XSS 攻击向量的正则模式
_XSS_PATTERNS = [
    re.compile(r"<\s*script", re.IGNORECASE),                 # <script> 标签
    re.compile(r"javascript\s*:", re.IGNORECASE),              # javascript: 协议
    re.compile(r"on\w+\s*=", re.IGNORECASE),                   # 事件处理器 (onclick=, onerror= 等)
    re.compile(r"<\s*iframe", re.IGNORECASE),                  # <iframe> 标签
    re.compile(r"<\s*object", re.IGNORECASE),                  # <object> 标签
    re.compile(r"<\s*embed", re.IGNORECASE),                   # <embed> 标签
    re.compile(r"<\s*form", re.IGNORECASE),                    # <form> 标签
    re.compile(r"<\s*img[^>]+onerror", re.IGNORECASE),         # <img onerror=...>
    re.compile(r"expression\s*\(", re.IGNORECASE),             # CSS expression()
    re.compile(r"url\s*\(\s*['\"]?\s*javascript:", re.IGNORECASE),  # url(javascript:)
    re.compile(r"data\s*:\s*text/html", re.IGNORECASE),        # data:text/html
    re.compile(r"vbscript\s*:", re.IGNORECASE),                # vbscript: 协议
]

# 需要清除的 HTML 标签（保守列表：清除已知危险标签）
_DANGEROUS_TAGS = re.compile(
    r"<\s*/?\s*(script|iframe|object|embed|form|link|style|meta|base|applet)\b[^>]*>",
    re.IGNORECASE,
)

# 不可见控制字符（保留常用的 \n \r \t）
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def sanitize_text(
    text: Optional[str],
    max_length: int = 5000,
    strip: bool = True,
) -> str:
    """
    通用文本清洗（适用于聊天消息、反馈内容等纯文本场景）

    处理顺序：
    1. 空值处理
    2. 去除前后空白
    3. 移除不可见控制字符
    4. HTML 实体编码（<, >, &, ", '）
    5. 长度截断

    :param text: 原始文本
    :param max_length: 最大长度，超出自动截断
    :param strip: 是否去除前后空白
    :return: 清洗后的安全文本
    """
    if not text:
        return ""

    result = text

    # 去除前后空白
    if strip:
        result = result.strip()

    # 移除不可见控制字符（保留换行、回车、制表符）
    result = _CONTROL_CHARS.sub("", result)

    # HTML 实体编码：将 < > & " ' 转义为安全字符
    result = html.escape(result, quote=True)

    # 长度截断
    if len(result) > max_length:
        result = result[:max_length]

    return result


def sanitize_html(
    text: Optional[str],
    max_length: int = 10000,
) -> str:
    """
    HTML 清洗（适用于可能包含 HTML 的内容，如知识库文档）

    只移除危险标签，保留普通文本和安全标签。

    :param text: 可能包含 HTML 的文本
    :param max_length: 最大长度
    :return: 移除危险标签后的文本
    """
    if not text:
        return ""

    result = text.strip()

    # 移除不可见控制字符
    result = _CONTROL_CHARS.sub("", result)

    # 移除危险 HTML 标签
    result = _DANGEROUS_TAGS.sub("", result)

    # 移除事件处理器属性（如 onclick="..."）
    result = re.sub(r"\s+on\w+\s*=\s*[\"'][^\"']*[\"']", "", result, flags=re.IGNORECASE)
    result = re.sub(r"\s+on\w+\s*=\s*\S+", "", result, flags=re.IGNORECASE)

    # 长度截断
    if len(result) > max_length:
        result = result[:max_length]

    return result


def check_xss_payload(text: Optional[str]) -> bool:
    """
    检测文本是否包含 XSS 攻击向量

    用于中间件层的快速检测，不做清洗。

    :param text: 待检测文本
    :return: True = 检测到潜在 XSS 攻击, False = 安全
    """
    if not text:
        return False

    for pattern in _XSS_PATTERNS:
        if pattern.search(text):
            logger.warning(f"[XSS] 检测到可疑 payload: pattern={pattern.pattern}, text={text[:100]}...")
            return True

    return False


def sanitize_phone(phone: Optional[str]) -> str:
    """
    手机号清洗：只保留数字

    :param phone: 原始手机号
    :return: 仅包含数字的字符串
    """
    if not phone:
        return ""
    return re.sub(r"[^\d]", "", phone)


def sanitize_url(url: Optional[str], max_length: int = 2048) -> str:
    """
    URL 清洗：检测并拒绝 javascript: / data: 等危险协议

    :param url: 原始 URL
    :param max_length: 最大长度
    :return: 安全的 URL 或空字符串
    :raises ValueError: 当 URL 包含危险协议时
    """
    if not url:
        return ""

    result = url.strip()

    # 检测危险协议
    lower = result.lower().replace(" ", "").replace("\t", "")
    if any(lower.startswith(proto) for proto in ["javascript:", "vbscript:", "data:text/html"]):
        raise ValueError(f"URL 包含不安全协议: {result[:50]}")

    # 长度限制
    if len(result) > max_length:
        raise ValueError(f"URL 长度超出限制 ({len(result)} > {max_length})")

    return result
