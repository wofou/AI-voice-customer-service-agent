"""
Admin — 用户管理 API
GET  /api/admin/users          — 用户列表（分页 + 搜索）
PATCH /api/admin/users/{user_id} — 修改用户（封禁/解封、改配额、设管理员）
"""

import logging
from fastapi import APIRouter, Query

from sqlalchemy import select, func, or_
from app.models.user import get_session, User

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/api/admin/users")
async def list_users(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    keyword: str = Query("", description="按手机号或昵称搜索"),
):
    """用户列表（分页 + 搜索）"""
    db_session = get_session()
    if db_session is None:
        return {"success": False, "error": "数据库不可用"}

    async with db_session as db:
        # 基础查询
        base_query = select(User)
        count_query = select(func.count(User.id))

        # 搜索条件
        if keyword:
            filter_cond = or_(
                User.phone.contains(keyword),
                User.nickname.contains(keyword),
            )
            base_query = base_query.where(filter_cond)
            count_query = count_query.where(filter_cond)

        # 总数
        total = (await db.execute(count_query)).scalar() or 0

        # 分页
        result = await db.execute(
            base_query
            .order_by(User.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        users = result.scalars().all()

        return {
            "success": True,
            "data": {
                "items": [
                    {
                        "id": u.id,
                        "phone": u.phone,
                        "nickname": u.nickname,
                        "is_admin": u.is_admin,
                        "status": u.status,
                        "daily_limit": u.daily_limit,
                        "created_at": u.created_at.isoformat() if u.created_at else None,
                        "last_login": u.last_login.isoformat() if u.last_login else None,
                    }
                    for u in users
                ],
                "total": total,
                "page": page,
                "page_size": page_size,
            },
        }


@router.patch("/api/admin/users/{user_id}")
async def update_user(user_id: int, body: dict):
    """修改用户属性（封禁/解封、改配额、设管理员）"""
    db_session = get_session()
    if db_session is None:
        return {"success": False, "error": "数据库不可用"}

    # 允许修改的字段白名单
    allowed_fields = {"status", "daily_limit", "is_admin", "nickname"}
    updates = {k: v for k, v in body.items() if k in allowed_fields}

    if not updates:
        return {"success": False, "error": "无有效修改字段"}

    async with db_session as db:
        result = await db.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()

        if not user:
            return {"success": False, "error": "用户不存在"}

        for field, value in updates.items():
            setattr(user, field, value)

        await db.commit()
        logger.info(f"[Admin] 修改用户 id={user_id}: {updates}")

        return {
            "success": True,
            "data": {
                "id": user.id,
                "phone": user.phone,
                "nickname": user.nickname,
                "is_admin": user.is_admin,
                "status": user.status,
                "daily_limit": user.daily_limit,
            },
        }
