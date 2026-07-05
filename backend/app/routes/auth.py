"""
认证 API 路由
POST /api/auth/register — 手机号+密码注册
POST /api/auth/login    — 手机号+密码登录
GET  /api/auth/me       — 获取当前用户信息（需 Bearer Token）
"""

import re
import logging
from fastapi import APIRouter, Request

from app.models.schemas import RegisterRequest, LoginRequest
from app.services.auth_service import auth_service
from app.config import settings
from app.services.sanitizer import sanitize_phone

logger = logging.getLogger(__name__)

router = APIRouter()

# 手机号正则（中国大陆11位）
PHONE_REGEX = re.compile(r"^1[3-9]\d{9}$")


@router.post("/api/auth/register")
async def register(req: RegisterRequest):
    """注册：手机号 + 密码"""

    # 输入清洗
    phone = sanitize_phone(req.phone)

    # 校验手机号格式
    if not PHONE_REGEX.match(phone):
        return {"success": False, "error": "手机号格式不正确"}

    # 校验密码长度
    if len(req.password) < 6:
        return {"success": False, "error": "密码至少6位"}

    result = await auth_service.register(phone, req.password)

    # 如果注册成功，附带免费轮次配置
    if result.get("success"):
        result["free_chat_rounds"] = settings.FREE_CHAT_ROUNDS

    return result


@router.post("/api/auth/login")
async def login(req: LoginRequest):
    """登录：手机号 + 密码 → JWT"""

    phone = sanitize_phone(req.phone)
    if not PHONE_REGEX.match(phone):
        return {"success": False, "error": "手机号格式不正确"}

    result = await auth_service.login(phone, req.password)

    if result.get("success"):
        result["free_chat_rounds"] = settings.FREE_CHAT_ROUNDS

    return result


@router.get("/api/auth/me")
async def get_me(request: Request):
    """获取当前用户信息（需 Authorization: Bearer xxx）"""

    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        return {"success": False, "error": "未登录"}

    token = auth_header[7:]
    user = await auth_service.get_user_by_token(token)

    if not user:
        return {"success": False, "error": "Token 无效或已过期"}

    return {
        "success": True,
        "user": user,
        "free_chat_rounds": settings.FREE_CHAT_ROUNDS,
    }


@router.post("/api/auth/change-password")
async def change_password(request: Request):
    """修改密码（需登录）"""
    # 从 JWT 中间件注入的用户信息获取 user_id
    user_info = getattr(request.state, "user", None)
    if not user_info:
        return {"success": False, "error": "未登录，请先登录"}

    body = await request.json()
    old_password = body.get("old_password", "").strip()
    new_password = body.get("new_password", "").strip()

    if not old_password or not new_password:
        return {"success": False, "error": "请填写旧密码和新密码"}

    if len(new_password) < 6:
        return {"success": False, "error": "新密码至少6位"}

    if old_password == new_password:
        return {"success": False, "error": "新密码不能与旧密码相同"}

    # 查库校验旧密码
    from app.models.user import User, get_session
    from sqlalchemy import select

    db_session = get_session()
    if db_session is None:
        return {"success": False, "error": "数据库不可用"}

    async with db_session as db:
        result = await db.execute(select(User).where(User.id == user_info["id"]))
        user = result.scalar_one_or_none()
        if not user:
            return {"success": False, "error": "用户不存在"}

        if not auth_service.verify_password(old_password, user.password_hash):
            return {"success": False, "error": "旧密码错误"}

        # 更新密码
        user.password_hash = auth_service.hash_password(new_password)
        await db.commit()

    logger.info(f"[Auth] 用户修改密码: id={user_info['id']}")
    return {"success": True, "message": "密码修改成功"}


@router.put("/api/auth/profile")
async def update_profile(request: Request):
    """修改个人资料（昵称等）"""
    user_info = getattr(request.state, "user", None)
    if not user_info:
        return {"success": False, "error": "未登录，请先登录"}

    body = await request.json()
    nickname = body.get("nickname", "").strip()

    if not nickname:
        return {"success": False, "error": "昵称不能为空"}
    if len(nickname) > 20:
        return {"success": False, "error": "昵称不能超过20个字符"}

    from app.models.user import User, get_session
    from sqlalchemy import select

    db_session = get_session()
    if db_session is None:
        return {"success": False, "error": "数据库不可用"}

    async with db_session as db:
        result = await db.execute(select(User).where(User.id == user_info["id"]))
        user = result.scalar_one_or_none()
        if not user:
            return {"success": False, "error": "用户不存在"}

        user.nickname = nickname
        await db.commit()

    logger.info(f"[Auth] 用户修改昵称: id={user_info['id']}, nickname={nickname}")
    return {
        "success": True,
        "message": "个人资料已更新",
        "data": {"nickname": nickname},
    }


@router.post("/api/auth/avatar")
async def upload_avatar(request: Request):
    """上传头像图片 (multipart/form-data) → 存储到火山引擎 TOS"""
    import uuid
    from starlette.responses import JSONResponse

    user_info = getattr(request.state, "user", None)
    if not user_info:
        return JSONResponse(status_code=401, content={"success": False, "error": "未登录"})

    # 解析 multipart form
    form = await request.form()
    file = form.get("file")
    if not file:
        return {"success": False, "error": "请选择要上传的图片"}

    # 校验文件类型
    content_type = getattr(file, "content_type", "") or ""
    if not content_type.startswith("image/"):
        return {"success": False, "error": "只允许上传图片文件"}

    # 校验文件大小（最大 2MB）
    contents = await file.read()
    if len(contents) > 2 * 1024 * 1024:
        return {"success": False, "error": "图片大小不能超过 2MB"}

    # 确定文件扩展名
    ext = content_type.split("/")[-1]
    if ext not in ("jpeg", "jpg", "png", "gif", "webp"):
        ext = "jpg"
    filename = f"{user_info['id']}_{uuid.uuid4().hex[:8]}.{ext}"
    object_key = f"avatars/{filename}"

    # 上传到 TOS
    try:
        from app.services.tos_service import tos_service
        avatar_url = tos_service.upload_bytes(contents, object_key, content_type)
    except Exception as e:
        logger.error(f"[Auth] TOS 上传头像失败: {e}")
        return {"success": False, "error": "头像上传失败，请稍后重试"}

    # 更新数据库
    from app.models.user import User, get_session
    from sqlalchemy import select

    db_session = get_session()
    if db_session is None:
        return {"success": False, "error": "数据库不可用"}

    async with db_session as db:
        result = await db.execute(select(User).where(User.id == user_info["id"]))
        user = result.scalar_one_or_none()
        if user:
            user.avatar_url = avatar_url
            await db.commit()

    logger.info(f"[Auth] 用户上传头像: id={user_info['id']}, url={avatar_url}")
    return {
        "success": True,
        "message": "头像上传成功",
        "data": {"avatar_url": avatar_url},
    }

