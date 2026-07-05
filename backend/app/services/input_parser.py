"""
输入解析器
从用户消息中检测并处理图片标记 [img:img_xxxxx]，转换为多模态消息格式。
从 callback.py 抽取，独立可测试。
"""

import re
import logging

logger = logging.getLogger(__name__)


def parse_image_markers(
    messages: list[dict],
    user_query: str,
    image_cache: dict,
) -> tuple[str, bool, list[dict]]:
    """
    解析用户消息中的图片标记，转换为多模态格式。

    :param messages: 原始消息列表（会被就地修改）
    :param user_query: 当前用户文本
    :param image_cache: 图片缓存字典 {img_id: {"base64": ...}}
    :return: (清理后的文本, 是否包含图片, 更新后的消息列表)
    """
    has_image = False

    img_match = re.search(r"\[img:(img_[a-zA-Z0-9]+)\]", user_query)
    if img_match:
        img_id = img_match.group(1)
        cached_data = image_cache.get(img_id)
        if cached_data:
            # 命中缓存，转换为多模态消息
            has_image = True
            clean_text = user_query.replace(img_match.group(0), "").strip() or "请分析这张图片"
            messages[-1]["content"] = [
                {"type": "text", "text": clean_text},
                {
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:image/jpeg;base64,{cached_data['base64']}",
                    },
                },
            ]
            logger.info(f"[InputParser] 检测到图片标记 {img_id}，已转换为多模态消息")
            return clean_text, has_image, messages

    return user_query, has_image, messages
