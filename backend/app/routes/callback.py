"""
LLM 回调路由
POST /api/chat_callback — 接收 RTC 回调 → Pipeline(RAG + 策略 + LLM) → SSE 流式回答

重构说明：
  原 generate_sse() 闭包（~300 行）拆分为 Pipeline 架构，
  路由层仅负责 HTTP 请求解析 + Pipeline 调度 + StreamingResponse 组装。
  各阶段逻辑见 app/services/pipeline.py 及其子模块。
"""

import time
import logging
from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from app.services.pipeline import ChatPipeline
from app.services.rag_service import rag_service
from app.services.llm_service import llm_service
from app.services.voice_context_store import voice_context_store
from app.models.schemas import DebugChatRequest
from app.routes.upload_image import IMAGE_CACHE

logger = logging.getLogger(__name__)

router = APIRouter()


def _find_payload_value(data, candidate_keys: set[str]):
    """在 RTC callback payload 中宽松查找 RoomId/TaskId 等字段。"""
    if isinstance(data, dict):
        for key, value in data.items():
            if key.lower() in candidate_keys:
                return value
        for value in data.values():
            found = _find_payload_value(value, candidate_keys)
            if found is not None:
                return found
    elif isinstance(data, list):
        for item in data:
            found = _find_payload_value(item, candidate_keys)
            if found is not None:
                return found
    return None


@router.post("/api/chat_callback")
async def chat_callback(request: Request):
    """RTC 回调接口：接收用户语音转文字后的消息，经 Pipeline 处理后返回 SSE 流"""

    try:
        data = await request.json()
    except Exception:
        return {"text": ""}

    messages = data.get("messages", [])

    # 校验：仅处理用户主动发言
    if not messages or messages[-1].get("role") != "user":
        logger.debug("忽略：非用户主动发言")
        return {"text": ""}

    # 提取当前登录用户ID（RTC 回调可能不经过 JWT 中间件，需安全兜底）
    _user_id = None
    try:
        _user = getattr(request.state, "user", None)
        if _user and isinstance(_user, dict):
            _user_id = _user.get("id")
    except Exception:
        pass

    user_query = messages[-1].get("content", "")

    # RTC callback 不携带浏览器 JWT。用 RoomId/TaskId 恢复 StartVoiceChat 时登记的
    # 匿名/登录上下文，匿名试用仍允许 user_id/session_id 为空。
    _scene_id = "default"
    _session_id = None
    _room_id = _find_payload_value(data, {"roomid", "room_id", "roomid"})
    _task_id = _find_payload_value(data, {"taskid", "task_id", "taskid"})
    _voice_ctx = voice_context_store.get(_room_id, _task_id)
    if _voice_ctx:
        _scene_id = _voice_ctx.scene_id or "default"
        _session_id = _voice_ctx.session_id
        if _voice_ctx.user_id is not None:
            _user_id = _voice_ctx.user_id
        logger.info(
            f"[Callback] 语音上下文恢复: room={_room_id}, task={_task_id}, "
            f"scene={_scene_id}, user={_user_id}, session={_session_id}"
        )
    else:
        payload_scene = _find_payload_value(data, {"sceneid", "scene_id"})
        if payload_scene:
            _scene_id = str(payload_scene)
        if _room_id or _task_id:
            logger.warning(
                f"[Callback] 未找到语音上下文，降级 default: room={_room_id}, task={_task_id}"
            )

    # ========== 转人工拦截：检查是否有活跃的转接请求 ==========
    # 如果当前用户有活跃的 handoff（pending/claimed），
    # 则不走 Pipeline，而是：1) 保存用户消息 2) 返回管理员回复或等待提示
    if _user_id:
        try:
            from app.services.handoff_service import handoff_service
            active_handoff = await handoff_service.get_active_handoff_by_user(_user_id)
            if active_handoff:
                handoff_id = active_handoff["id"]
                logger.info(
                    f"📞 [Callback] 转人工拦截: user={_user_id}, "
                    f"handoff={handoff_id}, status={active_handoff['status']}"
                )

                # 1. 保存用户消息到 handoff_messages
                await handoff_service.send_message(
                    handoff_id=handoff_id,
                    sender_role="user",
                    content=user_query,
                )

                # 2. 检查是否有未读的管理员消息
                unread_msgs = await handoff_service.get_unread_agent_messages(handoff_id)

                if unread_msgs:
                    # 有管理员回复 → 拼接返回给用户，并标记已读
                    agent_reply = "\n".join(m["content"] for m in unread_msgs)
                    await handoff_service.mark_messages_read(handoff_id)
                    logger.info(
                        f"📞 [Callback] 推送管理员消息: {len(unread_msgs)} 条"
                    )
                else:
                    # 没有管理员回复 → 返回等待提示
                    agent_reply = "您的问题已转给客服，客服正在查看，请稍等～"

                # 构造 SSE 响应（不走 LLM）
                import json as _json

                async def handoff_sse():
                    fake_chunk = {
                        "choices": [{
                            "index": 0,
                            "delta": {"content": agent_reply, "role": "assistant"},
                            "finish_reason": "stop",
                        }]
                    }
                    yield f"data: {_json.dumps(fake_chunk, ensure_ascii=False)}\n\n"
                    yield "data: [DONE]\n\n"

                return StreamingResponse(
                    handoff_sse(),
                    media_type="text/event-stream",
                    headers={
                        "Cache-Control": "no-cache",
                        "Connection": "keep-alive",
                        "Access-Control-Allow-Origin": "*",
                    },
                )
        except Exception as e:
            logger.error(f"[Callback] 转人工拦截检查失败，降级走 Pipeline: {e}")

    # ========== 正常 Pipeline 流程 ==========
    async def generate_sse():
        # 构建并执行 Pipeline
        pipeline = ChatPipeline(
            messages=messages,
            user_query=user_query,
            user_id=_user_id,
            session_id=_session_id,
            scene_id=_scene_id,
            image_cache=IMAGE_CACHE,
        )

        # Stage 1-4: 准备上下文
        ctx = await pipeline.prepare()

        # Stage 5: 流式生成 + 过滤 + Token 记录
        async for sse_line in pipeline.stream(ctx):
            yield sse_line

    return StreamingResponse(
        generate_sse(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "Access-Control-Allow-Origin": "*",
        },
    )


@router.post("/debug/chat")
async def debug_chat(request: DebugChatRequest):
    """调试接口：直接文本对话（走完整 Pipeline，行为与生产一致）"""
    import json

    current_messages = []
    for msg in request.history or []:
        current_messages.append({"role": msg.role, "content": msg.content})
    current_messages.append({"role": "user", "content": request.question})

    async def generate_text():
        full_response = ""

        # 走完整 Pipeline
        pipeline = ChatPipeline(
            messages=current_messages,
            user_query=request.question,
        )
        ctx = await pipeline.prepare()

        # 简化流式输出（调试接口返回纯文本）
        stream = llm_service.chat_stream(
            current_messages, ctx.enriched_rag,
            user_id=ctx.user_id, has_image=ctx.has_image,
            image_urls=ctx.image_urls,
        )
        async for chunk in stream:
            if chunk and chunk.choices:
                delta = chunk.choices[0].delta
                if delta.content:
                    full_response += delta.content
                    yield delta.content

        logger.debug(
            f"完整对话历史: {json.dumps({'history': current_messages + [{'role': 'assistant', 'content': full_response}]}, ensure_ascii=False)}"
        )

    return StreamingResponse(generate_text(), media_type="text/plain")


@router.get("/debug/rag")
async def debug_rag(query: str = ""):
    """调试接口：测试知识库检索（含配置诊断）"""

    # 先输出 RAG 配置状态
    config_status = {
        "VOLC_AK": "✅ 已配置" if rag_service.ak else "❌ 未配置",
        "VOLC_SK": "✅ 已配置" if rag_service.sk else "❌ 未配置",
        "VOLC_ACCOUNT_ID": rag_service.account_id if rag_service.account_id else "❌ 未配置",
        "KB_COLLECTION_NAME": rag_service.collection_name,
        "KB_PROJECT_NAME": rag_service.project_name,
    }

    if not query:
        return {"error": "请提供 query 参数", "rag_config": config_status}

    # 捕获详细错误
    try:
        context, image_urls, metadata = await rag_service.retrieve(query)
    except Exception as e:
        return {
            "query": query,
            "error": str(e),
            "rag_config": config_status,
        }

    return {
        "query": query,
        "retrieved_context": context,
        "image_urls": image_urls,
        "metadata": metadata,
        "has_video": "[视频链接" in (context or ""),
        "length": len(context) if context else 0,
        "status": "success" if context else "no_results_or_error",
        "rag_config": config_status,
    }


@router.get("/api/handoff/poll")
async def handoff_poll(request: Request):
    """
    用户侧 handoff 消息轮询接口。

    H5 前端在转人工后每 3 秒调用此接口：
    - 有活跃 handoff + 有未读客服消息 → 返回消息内容
    - 有活跃 handoff + 无新消息 → 返回 waiting
    - 无活跃 handoff → 返回 inactive
    """
    # 从 JWT 获取 user_id
    user_info = getattr(request.state, "user", None)
    user_id = user_info.get("id") if user_info else None
    if not user_id:
        return {"status": "inactive"}

    try:
        from app.services.handoff_service import handoff_service
        active = await handoff_service.get_active_handoff_by_user(user_id)
        if not active:
            return {"status": "inactive"}

        # 检查未读管理员消息
        unread = await handoff_service.get_unread_agent_messages(active["id"])
        if unread:
            await handoff_service.mark_messages_read(active["id"])
            return {
                "status": "message",
                "handoff_id": active["id"],
                "messages": [{"content": m["content"], "time": m["created_at"]} for m in unread],
            }

        return {"status": "waiting", "handoff_id": active["id"]}
    except Exception as e:
        logger.error(f"[Handoff Poll] 异常: {e}")
        return {"status": "error"}
