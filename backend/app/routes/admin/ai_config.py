"""
Admin — AI 场景配置管理 API
GET    /api/admin/ai-configs          — 场景列表
GET    /api/admin/ai-configs/:id      — 场景详情
POST   /api/admin/ai-configs          — 创建场景
PUT    /api/admin/ai-configs/:id      — 更新场景
DELETE /api/admin/ai-configs/:id      — 删除场景
PUT    /api/admin/ai-configs/:id/default — 设为默认场景
"""

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from typing import Optional

from sqlalchemy import select, update
from app.models.user import get_session
from app.models.ai_config import AiConfig

logger = logging.getLogger(__name__)

router = APIRouter()


# ====== 请求 Schema ======
class AiConfigCreate(BaseModel):
    """创建 / 更新场景的请求体"""
    scene_id: str = Field(..., min_length=1, max_length=50, description="场景唯一标识")
    name: str = Field(..., min_length=1, max_length=100, description="场景名称")
    bot_name: str = Field("AiAgent", max_length=50)
    icon: Optional[str] = None
    welcome_msg: Optional[str] = None
    system_prompt: str = Field(..., min_length=10, description="System Prompt（人设）")
    tts_voice: str = Field("BV001_streaming", max_length=100)
    temperature: float = Field(0.3, ge=0, le=2)
    max_tokens: int = Field(4096, ge=100, le=32000)
    enable_tools: bool = True
    is_default: bool = False
    is_active: bool = True


def _row_to_dict(row: AiConfig) -> dict:
    """将 ORM 对象序列化为字典"""
    return {
        "id": row.id,
        "scene_id": row.scene_id,
        "name": row.name,
        "bot_name": row.bot_name,
        "icon": row.icon,
        "welcome_msg": row.welcome_msg,
        "system_prompt": row.system_prompt,
        "tts_voice": row.tts_voice,
        "temperature": row.temperature,
        "max_tokens": row.max_tokens,
        "enable_tools": row.enable_tools,
        "is_default": row.is_default,
        "is_active": row.is_active,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


@router.get("/api/admin/ai-configs")
async def list_configs():
    """获取所有 AI 场景配置"""
    db_session = get_session()
    if db_session is None:
        return {"success": False, "error": "数据库不可用"}

    async with db_session as db:
        result = await db.execute(
            select(AiConfig).order_by(AiConfig.is_default.desc(), AiConfig.id)
        )
        configs = result.scalars().all()
        return {
            "success": True,
            "data": [_row_to_dict(c) for c in configs],
        }


@router.get("/api/admin/ai-configs/{config_id}")
async def get_config(config_id: int):
    """获取单个场景配置详情"""
    db_session = get_session()
    if db_session is None:
        return {"success": False, "error": "数据库不可用"}

    async with db_session as db:
        result = await db.execute(
            select(AiConfig).where(AiConfig.id == config_id)
        )
        config = result.scalar_one_or_none()
        if not config:
            return {"success": False, "error": "场景不存在"}
        return {"success": True, "data": _row_to_dict(config)}


@router.post("/api/admin/ai-configs")
async def create_config(body: AiConfigCreate):
    """创建新的 AI 场景"""
    db_session = get_session()
    if db_session is None:
        return {"success": False, "error": "数据库不可用"}

    async with db_session as db:
        # 检查 scene_id 是否重复
        existing = await db.execute(
            select(AiConfig).where(AiConfig.scene_id == body.scene_id)
        )
        if existing.scalar_one_or_none():
            return {"success": False, "error": f"场景ID '{body.scene_id}' 已存在"}

        # 如果设为默认，先清除其他默认标记
        if body.is_default:
            await db.execute(
                update(AiConfig).values(is_default=False)
            )

        config = AiConfig(
            scene_id=body.scene_id,
            name=body.name,
            bot_name=body.bot_name,
            icon=body.icon,
            welcome_msg=body.welcome_msg,
            system_prompt=body.system_prompt,
            tts_voice=body.tts_voice,
            temperature=body.temperature,
            max_tokens=body.max_tokens,
            enable_tools=body.enable_tools,
            is_default=body.is_default,
            is_active=body.is_active,
        )
        db.add(config)
        await db.commit()
        await db.refresh(config)

        logger.info(f"[AiConfig] 创建场景: {config.scene_id} ({config.name})")
        return {"success": True, "data": _row_to_dict(config)}


@router.put("/api/admin/ai-configs/{config_id}")
async def update_config(config_id: int, body: AiConfigCreate):
    """更新 AI 场景配置"""
    db_session = get_session()
    if db_session is None:
        return {"success": False, "error": "数据库不可用"}

    async with db_session as db:
        result = await db.execute(
            select(AiConfig).where(AiConfig.id == config_id)
        )
        config = result.scalar_one_or_none()
        if not config:
            return {"success": False, "error": "场景不存在"}

        # 检查 scene_id 修改后是否与其他行重复
        if body.scene_id != config.scene_id:
            dup = await db.execute(
                select(AiConfig).where(AiConfig.scene_id == body.scene_id)
            )
            if dup.scalar_one_or_none():
                return {"success": False, "error": f"场景ID '{body.scene_id}' 已被占用"}

        # 如果设为默认，先清除其他
        if body.is_default and not config.is_default:
            await db.execute(
                update(AiConfig).where(AiConfig.id != config_id).values(is_default=False)
            )

        # 更新字段
        config.scene_id = body.scene_id
        config.name = body.name
        config.bot_name = body.bot_name
        config.icon = body.icon
        config.welcome_msg = body.welcome_msg
        config.system_prompt = body.system_prompt
        config.tts_voice = body.tts_voice
        config.temperature = body.temperature
        config.max_tokens = body.max_tokens
        config.enable_tools = body.enable_tools
        config.is_default = body.is_default
        config.is_active = body.is_active
        config.updated_at = datetime.now(timezone.utc)

        await db.commit()
        await db.refresh(config)

        logger.info(f"[AiConfig] 更新场景: {config.scene_id} ({config.name})")
        return {"success": True, "data": _row_to_dict(config)}


@router.delete("/api/admin/ai-configs/{config_id}")
async def delete_config(config_id: int):
    """删除 AI 场景（默认场景不可删除）"""
    db_session = get_session()
    if db_session is None:
        return {"success": False, "error": "数据库不可用"}

    async with db_session as db:
        result = await db.execute(
            select(AiConfig).where(AiConfig.id == config_id)
        )
        config = result.scalar_one_or_none()
        if not config:
            return {"success": False, "error": "场景不存在"}
        if config.is_default:
            return {"success": False, "error": "默认场景不可删除，请先将其他场景设为默认"}

        await db.delete(config)
        await db.commit()

        logger.info(f"[AiConfig] 删除场景: {config.scene_id}")
        return {"success": True, "message": "删除成功"}


@router.put("/api/admin/ai-configs/{config_id}/default")
async def set_default(config_id: int):
    """将指定场景设为默认"""
    db_session = get_session()
    if db_session is None:
        return {"success": False, "error": "数据库不可用"}

    async with db_session as db:
        result = await db.execute(
            select(AiConfig).where(AiConfig.id == config_id)
        )
        config = result.scalar_one_or_none()
        if not config:
            return {"success": False, "error": "场景不存在"}

        # 清除所有默认标记，再设置当前
        await db.execute(update(AiConfig).values(is_default=False))
        config.is_default = True
        config.updated_at = datetime.now(timezone.utc)
        await db.commit()

        logger.info(f"[AiConfig] 设为默认场景: {config.scene_id}")
        return {"success": True, "message": f"'{config.name}' 已设为默认场景"}


@router.post("/api/admin/upload")
async def admin_upload_image(request: Request):
    """管理后台通用图片上传（存储到 TOS）"""
    import uuid
    from starlette.responses import JSONResponse

    # 解析 multipart form
    form = await request.form()
    file = form.get("file")
    if not file:
        return {"success": False, "error": "请选择要上传的文件"}

    # 校验文件类型
    content_type = getattr(file, "content_type", "") or ""
    if not content_type.startswith("image/"):
        return {"success": False, "error": "只允许上传图片文件"}

    # 校验文件大小（最大 5MB）
    contents = await file.read()
    if len(contents) > 5 * 1024 * 1024:
        return {"success": False, "error": "图片大小不能超过 5MB"}

    # 确定文件扩展名
    ext = content_type.split("/")[-1]
    if ext not in ("jpeg", "jpg", "png", "gif", "webp", "svg+xml"):
        ext = "jpg"
    if ext == "svg+xml":
        ext = "svg"
    filename = f"{uuid.uuid4().hex[:12]}.{ext}"
    # 上传路径前缀可通过 form 传入（默认 admin-uploads）
    prefix = (form.get("prefix") or "admin-uploads").strip("/")
    object_key = f"{prefix}/{filename}"

    # 上传到 TOS
    try:
        from app.services.tos_service import tos_service
        url = tos_service.upload_bytes(contents, object_key, content_type)
    except Exception as e:
        logger.error(f"[Admin] TOS 上传失败: {e}")
        return {"success": False, "error": "上传失败，请稍后重试"}

    logger.info(f"[Admin] 图片上传成功: {object_key}")
    return {
        "success": True,
        "data": {"url": url, "key": object_key},
    }

