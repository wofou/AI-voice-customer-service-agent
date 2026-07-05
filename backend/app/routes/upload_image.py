"""
图片临时上传路由（解决图片聊天 RTC 语音支持问题）
POST /api/upload_image

工作原理：
  因为图片过大无法直接通过 RTC UpdateVoiceChat 协议发送，
  所以采用“先上传暂存，后发消息”的两步走策略。
  1. Frontend 发送图片 Base64 到此接口
  2. 此接口将 Base64 暂存到内存字典，返回一个短 UUID（如 img_12345）
  3. Frontend 调用原有的 send_text 发送特殊标记文本： "[img:img_12345] 这张图片是什么"
  4. callback.py 收到回调时，解析 [img:...] 取回暂存的 Base64，调用 Vision 模型
"""

import uuid
import time
import logging
from fastapi import APIRouter
from pydantic import BaseModel

logger = logging.getLogger(__name__)

router = APIRouter()

# 内存缓存，暂存用户上传的图片 Base64（定期清理，避免内存泄漏）
# 结构: { "img_xxxx": { "base64": "...", "expires": 1700000000 } }
IMAGE_CACHE = {}


class UploadImageRequest(BaseModel):
    image_base64: str


def _clean_expired_cache():
    """清理过期的图片缓存（默认保留 1 小时）"""
    now = time.time()
    expired_keys = [k for k, v in IMAGE_CACHE.items() if v["expires"] < now]
    for k in expired_keys:
        del IMAGE_CACHE[k]
    if expired_keys:
        logger.debug(f"[ImageCache] 已清理 {len(expired_keys)} 张过期图片")


@router.post("/api/upload_image")
async def upload_image(req: UploadImageRequest):
    """
    接收前端传来的图片 Base64，暂存于内存，返回可路由的短 ID
    """
    if not req.image_base64 or len(req.image_base64) < 100:
        return {"success": False, "error": "图片数据无效"}

    # 最大允许约 10MB 的基地64数据
    if len(req.image_base64) > 13_000_000:
        return {"success": False, "error": "图片过大，请压缩后重试"}

    _clean_expired_cache()

    img_id = f"img_{uuid.uuid4().hex[:8]}"
    # 默认缓存保留 60 分钟
    IMAGE_CACHE[img_id] = {
        "base64": req.image_base64,
        "expires": time.time() + 3600
    }
    
    logger.info(f"✅ 图片已暂存内存缓存: {img_id}")

    return {"success": True, "data": {"image_id": img_id}}
