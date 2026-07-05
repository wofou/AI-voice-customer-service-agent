"""
图片聊天路由
POST /api/image_chat — 接收图片(Base64) + 文本提问，走 Vision Endpoint 流式回答

工作原理：
  1. 前端将图片转为 Base64 + 用户文本一起发送
  2. 后端构建多模态消息格式（text + image_url）
  3. 路由到 Vision Endpoint（ARK_VISION_ENDPOINT_ID）
  4. 返回 SSE 流式响应
"""

import time
import logging
from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from app.services.llm_service import llm_service
from app.services.rag_service import rag_service
from app.services.usage_recorder import record_if_present
from app.models.schemas import ImageChatRequest
from app.services.auth_service import auth_service

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/api/image_chat")
async def image_chat(req: ImageChatRequest, request: Request):
    """
    图片聊天接口：接收 Base64 图片 + 文本提问，经 Vision 模型流式生成回答

    请求体示例:
    {
        "image_base64": "/9j/4AAQ...",     // 图片 Base64（不含 data:image 前缀）
        "text": "这张图片是什么内容？",       // 用户提问（可选）
        "history": [],                      // 对话历史
        "scene_id": "default"               // 场景
    }
    """

    # ====== 1. 校验图片数据 ======
    if not req.image_base64 or len(req.image_base64) < 100:
        return {"success": False, "error": "图片数据无效或过小"}

    # 图片大小限制：Base64 约为原图 4/3 倍，限制 10MB 原图 ≈ 13.3MB Base64
    if len(req.image_base64) > 13_000_000:
        return {"success": False, "error": "图片过大，请压缩后重试（最大 10MB）"}

    # ====== 2. 提取用户ID（如果已登录） ======
    _user_id = None
    try:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:]
            payload = auth_service.verify_token(token)
            if payload:
                _user_id = int(payload["sub"])
    except Exception:
        pass

    user_text = req.text.strip() or "请分析这张图片"

    async def generate_sse():
        t_start = time.time()
        usage_data = None

        # ====== 3. 构建多模态消息（OpenAI Vision 格式） ======
        # 历史消息保持纯文本格式
        history_messages = []
        for msg in req.history or []:
            history_messages.append({"role": msg.role, "content": msg.content})

        # 最新的用户消息：多模态格式（text + image_url）
        multimodal_content = [
            {"type": "text", "text": user_text},
            {
                "type": "image_url",
                "image_url": {
                    "url": f"data:image/jpeg;base64,{req.image_base64}",
                },
            },
        ]
        history_messages.append({"role": "user", "content": multimodal_content})

        # ====== 4. RAG 检索（基于文本部分） ======
        rag_content = ""
        try:
            rag_content, _, _ = await rag_service.retrieve(user_text)
        except Exception as e:
            logger.warning(f"[ImageChat] RAG 检索失败，不影响图片分析: {e}")

        t_rag = time.time()
        logger.info(
            f"⏱️ [ImageChat] RAG 完成 | 耗时={t_rag - t_start:.2f}s | "
            f"user={_user_id} | text={user_text[:50]}"
        )

        # ====== 5. 调用 LLM（has_image=True → 自动走 Vision Endpoint） ======
        stream_iterator = llm_service.chat_stream(
            history_messages,
            rag_content,
            scene_id=req.scene_id,
            force_no_tools=True,  # 图片场景禁用工具
            user_id=_user_id,
            has_image=True,  # 关键：触发双 Endpoint 路由
        )

        chunk_count = 0
        t_first_chunk = None

        async for chunk in stream_iterator:
            if chunk:
                if t_first_chunk is None:
                    t_first_chunk = time.time()
                    logger.info(f"⏱️ [ImageChat] Vision 首 token | 耗时={t_first_chunk - t_rag:.2f}s")
                chunk_count += 1
                chunk_json = chunk.model_dump_json()
                yield f"data: {chunk_json}\n\n"

            # 提取 usage 数据
            if chunk and hasattr(chunk, 'usage') and chunk.usage:
                usage_data = chunk.usage

        t_end = time.time()
        logger.info(
            f"⏱️ [ImageChat] 完成 | 总耗时={t_end - t_start:.2f}s | "
            f"chunks={chunk_count}"
        )

        # 结束标识
        yield "data: [DONE]\n\n"

        # 记录 Token 用量（复用公共方法）
        record_if_present(usage_data, user_id=_user_id, scene_id=req.scene_id, tag="ImageChat")

    return StreamingResponse(
        generate_sse(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "Access-Control-Allow-Origin": "*",
        },
    )
