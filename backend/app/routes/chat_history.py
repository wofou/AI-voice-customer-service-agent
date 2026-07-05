"""
用户侧对话历史 API
GET /api/chat/sessions — 当前登录用户的会话列表
GET /api/chat/sessions/:id — 某个会话的消息列表
POST /api/chat/sessions — 创建新会话（供前端在进入聊天页时调用）
"""

import logging
from fastapi import APIRouter, Request
from starlette.responses import JSONResponse

from app.services.chat_service import chat_service

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/api/chat/sessions")
async def list_my_sessions(request: Request, page: int = 1, page_size: int = 20):
    """获取当前登录用户的历史会话列表"""
    user = getattr(request.state, "user", None)
    if not user:
        return JSONResponse(status_code=401, content={"success": False, "error": "未登录"})

    user_id = user["id"]
    data = await chat_service.get_user_sessions(user_id, page, page_size)
    return {"success": True, "data": data}


@router.get("/api/chat/sessions/{session_id}")
async def get_my_session_messages(request: Request, session_id: int, page: int = 1, page_size: int = 50):
    """获取某个会话的全部消息（仅限自己的会话）"""
    user = getattr(request.state, "user", None)
    if not user:
        return JSONResponse(status_code=401, content={"success": False, "error": "未登录"})

    # 安全校验：确认该会话属于当前用户
    from app.models.user import get_session as get_db_session
    from app.models.chat import ChatSession
    from sqlalchemy import select

    db_session = get_db_session()
    if db_session is None:
        return {"success": False, "error": "数据库未初始化"}

    async with db_session as db:
        result = await db.execute(
            select(ChatSession).where(ChatSession.id == session_id)
        )
        session = result.scalar_one_or_none()
        if not session or session.user_id != user["id"]:
            return JSONResponse(
                status_code=403,
                content={"success": False, "error": "无权访问此会话"},
            )

    messages = await chat_service.get_session_messages(session_id, page, page_size)
    return {
        "success": True, 
        "data": {
            "session_id": session_id, 
            "messages": messages,
            "has_more": len(messages) == page_size
        }
    }


@router.post("/api/chat/sessions")
async def create_session(request: Request):
    """创建新会话（前端进入聊天页时调用）"""
    user = getattr(request.state, "user", None)
    if not user:
        return JSONResponse(status_code=401, content={"success": False, "error": "未登录"})

    body = await request.json()
    scene_id = body.get("scene_id")
    room_id = body.get("room_id")

    session_id = await chat_service.create_session(
        user_id=user["id"],
        scene_id=scene_id,
        room_id=room_id,
    )

    if session_id is None:
        return {"success": False, "error": "创建会话失败"}

    return {"success": True, "data": {"session_id": session_id}}


@router.post("/api/chat/messages")
async def save_message(request: Request):
    """保存一条消息（前端在发送/收到消息后调用）"""
    user = getattr(request.state, "user", None)
    if not user:
        return JSONResponse(status_code=401, content={"success": False, "error": "未登录"})

    body = await request.json()
    session_id = body.get("session_id")
    role = body.get("role")       # "user" 或 "assistant"
    content = body.get("content")
    tokens_used = body.get("tokens_used", 0)

    if not session_id or not role or not content:
        return {"success": False, "error": "参数不完整"}

    # 安全校验：确认该会话属于当前用户，避免向他人会话写入消息
    from app.models.user import get_session as get_db_session
    from app.models.chat import ChatSession
    from sqlalchemy import select

    db_session = get_db_session()
    if db_session is None:
        return {"success": False, "error": "数据库未初始化"}

    async with db_session as db:
        result = await db.execute(
            select(ChatSession).where(ChatSession.id == session_id)
        )
        session = result.scalar_one_or_none()
        if not session or session.user_id != user["id"]:
            return JSONResponse(
                status_code=403,
                content={"success": False, "error": "无权操作此会话"},
            )

    msg_id = await chat_service.save_message(session_id, role, content, tokens_used)
    return {"success": True, "data": {"message_id": msg_id}}


@router.post("/api/chat/sessions/{session_id}/end")
async def end_session(request: Request, session_id: int):
    """结束会话 → 触发 CRM 线索分析（前端挂断时调用）"""
    user = getattr(request.state, "user", None)
    if not user:
        return JSONResponse(status_code=401, content={"success": False, "error": "未登录"})

    # 安全校验：确认会话属于当前用户
    from app.models.user import get_session as get_db_session
    from app.models.chat import ChatSession
    from sqlalchemy import select

    db_session = get_db_session()
    if db_session is None:
        return {"success": False, "error": "数据库未初始化"}

    async with db_session as db:
        result = await db.execute(
            select(ChatSession).where(ChatSession.id == session_id)
        )
        session = result.scalar_one_or_none()
        if not session or session.user_id != user["id"]:
            return JSONResponse(
                status_code=403,
                content={"success": False, "error": "无权操作此会话"},
            )

    await chat_service.end_session(session_id, source="h5")
    logger.info(f"[ChatHistory] 会话结束: session_id={session_id}, user={user['id']}")
    return {"success": True, "message": "会话已结束，CRM 分析已触发"}


@router.delete("/api/chat/sessions/{session_id}")
async def delete_my_session(request: Request, session_id: int):
    """删除指定的会话与消息记录"""
    user = getattr(request.state, "user", None)
    if not user:
        return JSONResponse(status_code=401, content={"success": False, "error": "未登录"})

    # 安全校验：确认会话属于当前用户
    from app.models.user import get_session as get_db_session
    from app.models.chat import ChatSession
    from sqlalchemy import select

    db_session = get_db_session()
    if db_session is None:
        return {"success": False, "error": "数据库未初始化"}

    async with db_session as db:
        result = await db.execute(
            select(ChatSession).where(ChatSession.id == session_id)
        )
        session = result.scalar_one_or_none()
        if not session or session.user_id != user["id"]:
            return JSONResponse(
                status_code=403,
                content={"success": False, "error": "无权操作此会话"},
            )

    success = await chat_service.delete_session(session_id)
    return {"success": success}


@router.post("/api/chat/sessions/{session_id}/share")
async def share_my_session(request: Request, session_id: int):
    """为指定会话生成分享令牌（仅限本人操作）"""
    user = getattr(request.state, "user", None)
    if not user:
        return JSONResponse(status_code=401, content={"success": False, "error": "未登录"})

    # 安全校验：确认会话属于当前用户
    from app.models.user import get_session as get_db_session
    from app.models.chat import ChatSession
    from sqlalchemy import select

    db_session = get_db_session()
    if db_session is None:
        return {"success": False, "error": "数据库未初始化"}

    async with db_session as db:
        result = await db.execute(
            select(ChatSession).where(ChatSession.id == session_id)
        )
        session = result.scalar_one_or_none()
        if not session or session.user_id != user["id"]:
            return JSONResponse(
                status_code=403,
                content={"success": False, "error": "无权操作此会话"},
            )

    token = await chat_service.create_share_token(session_id)
    if not token:
        return {"success": False, "error": "生成分享链接失败"}

    # 拼装完整的分享 URL
    share_url = f"/ark-h5/shared/{token}"
    logger.info(f"[ChatHistory] 会话已分享: session_id={session_id}, token={token}")
    return {"success": True, "data": {"share_token": token, "share_url": share_url}}
