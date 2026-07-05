"""
SSE 流式 chunk 过滤器
封装 FunctionCall 标记过滤的状态机逻辑。
从 callback.py 抽取，消除路由层中的复杂状态管理。
"""

import re
import logging

logger = logging.getLogger(__name__)


class FunctionCallFilter:
    """
    过滤 LLM 输出中的 FunctionCall 原始标记。

    某些模型会在文本中输出 <|FunctionCallBegin|>...<|FunctionCallEnd|> 的原始标记，
    这些标记会泄露到语音合成中。此过滤器将其拦截。

    特别处理跨 chunk 拆分的标记（如 "<|" 恰好出现在 chunk 边界）。
    """

    def __init__(self):
        self._in_func_call = False  # 是否处于 <|FunctionCallBegin|>...<|FunctionCallEnd|> 块中
        self._marker_buf = ""       # 跨 chunk 缓冲：检测被拆分的特殊标记

    def filter_content(self, content: str) -> str | None:
        """
        过滤文本 content，移除 FunctionCall 标记。

        :param content: chunk 中的 delta.content
        :return: 过滤后的 content，或 None 表示整个 chunk 应被丢弃
        """
        # 将缓冲区内容拼接（处理跨 chunk 拆分的标记）
        if self._marker_buf:
            content = self._marker_buf + content
            self._marker_buf = ""

        # 检测 <|FunctionCallBegin|> 标记
        prefix = ""
        if "<|FunctionCallBegin|>" in content:
            prefix = content.split("<|FunctionCallBegin|>")[0]  # Begin 前面的有效文本
            remainder = "<|FunctionCallBegin|>".join(content.split("<|FunctionCallBegin|>")[1:])
            self._in_func_call = True
            content = remainder  # 后续处理 End 标记

        if self._in_func_call:
            if "<|FunctionCallEnd|>" in content:
                content = content.split("<|FunctionCallEnd|>")[-1]
                self._in_func_call = False
                content = prefix + content  # 拼接 Begin 前面的文本 + End 后面的文本
            else:
                # 在函数调用块内，丢弃块内内容，但 Begin 前面的文本仍需返回
                return prefix if prefix else None

        # 检测可能被拆分的特殊标记前缀（如 "<|" 出现在 chunk 末尾）
        if not self._in_func_call and (content.endswith("<") or content.endswith("<|")):
            buf_len = 2 if content.endswith("<|") else 1
            self._marker_buf = content[-buf_len:]
            content = content[:-buf_len]

        # 丢弃包含其他特殊标记的内容
        if "<|" in content:
            content = re.sub(r'<\|[^|]*\|>', '', content)

        # ---- 知识库元数据标记过滤 ----
        # 拦截 LLM 将知识库标记当文字输出的情况（如"[封面图:...]"、"AI助手封面图"）
        content = re.sub(r'\[封面图[:\uff1a][^\]]*\]', '', content)
        content = re.sub(r'\[视频链接[:\uff1a][^\]]*\]', '', content)
        content = re.sub(r'\[时长[:\uff1a][^\]]*\]', '', content)
        content = re.sub(r'\[可展示图片\]', '', content)
        # 匹配"xxx封面图"这类幻觉文本（独立出现的一行或一句）
        content = re.sub(r'[\u4e00-\u9fff]*封面图', '', content)

        # ---- 幻觉过滤（硬编码安全网） ----
        # LLM 可能无视 prompt 约束编造名，此处做最后兜底替换
        content = re.sub(
            r'[\u4e00-\u9fffA-Za-z0-9]{1,10}(?:)',
            '',
            content,
        )

        return content.strip() if content.strip() else None

    def process_chunk(self, chunk) -> tuple[bool, bool]:
        """
        处理一个完整的 SSE chunk。

        :param chunk: LLM 流式返回的 chunk 对象
        :return: (should_yield, has_tool_calls) —— 是否应该 yield 此 chunk, 是否包含 tool_calls
        """
        has_tool_calls = False

        try:
            delta = chunk.choices[0].delta if chunk.choices else None
            if delta:
                # tool_calls chunk 正常透传
                tool_calls = getattr(delta, 'tool_calls', None)
                if tool_calls:
                    has_tool_calls = True
                    logger.info("[StreamFilter] tool_calls chunk 透传到 RTC Agent")

                # 过滤文本中的 FunctionCall 标记
                if delta.content:
                    filtered = self.filter_content(delta.content)
                    if filtered is None:
                        return False, has_tool_calls  # 整个 chunk 被丢弃
                    delta.content = filtered
        except (IndexError, AttributeError):
            pass

        return True, has_tool_calls
