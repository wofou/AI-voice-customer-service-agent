"""
用户偏好服务层
提供偏好的查询与 UPSERT 更新
"""

import logging
from typing import Optional

from sqlalchemy import select

from app.models.user import get_session
from app.models.preference import UserPreference

logger = logging.getLogger(__name__)

# 默认偏好值（未创建记录时返回）
DEFAULT_PREFERENCES = {
    "speed_ratio": 1.0,
    "pitch_ratio": 1.0,
    "volume_ratio": 1.0,
    "voice_type": "",
    "show_subtitle": True,
}


class PreferenceService:
    """用户偏好 CRUD 服务"""

    async def get_preferences(self, user_id: int) -> dict:
        """
        获取用户偏好
        如果用户还没有偏好记录，返回默认值
        """
        session = get_session()
        if session is None:
            logger.warning("[Preference] 数据库不可用，返回默认偏好")
            return {**DEFAULT_PREFERENCES}

        async with session as db:
            result = await db.execute(
                select(UserPreference).where(UserPreference.user_id == user_id)
            )
            pref = result.scalar_one_or_none()

            if pref is None:
                return {**DEFAULT_PREFERENCES}

            return {
                "speed_ratio": pref.speed_ratio,
                "pitch_ratio": pref.pitch_ratio,
                "volume_ratio": pref.volume_ratio,
                "voice_type": pref.voice_type,
                "show_subtitle": pref.show_subtitle,
            }

    async def update_preferences(self, user_id: int, data: dict) -> dict:
        """
        更新用户偏好（UPSERT）
        存在则更新指定字段，不存在则创建新记录
        data 中只包含需要更新的字段
        """
        session = get_session()
        if session is None:
            return {"success": False, "error": "数据库不可用"}

        # 参数校验
        if "speed_ratio" in data:
            data["speed_ratio"] = max(0.5, min(2.0, float(data["speed_ratio"])))
        if "pitch_ratio" in data:
            data["pitch_ratio"] = max(0.5, min(2.0, float(data["pitch_ratio"])))
        if "volume_ratio" in data:
            data["volume_ratio"] = max(0.5, min(2.0, float(data["volume_ratio"])))

        async with session as db:
            result = await db.execute(
                select(UserPreference).where(UserPreference.user_id == user_id)
            )
            pref = result.scalar_one_or_none()

            if pref is None:
                # 创建新记录
                pref = UserPreference(user_id=user_id, **{
                    k: v for k, v in data.items()
                    if k in ("speed_ratio", "pitch_ratio", "volume_ratio", "voice_type", "show_subtitle")
                })
                db.add(pref)
            else:
                # 更新已有记录（仅更新传入的字段）
                allowed_fields = {"speed_ratio", "pitch_ratio", "volume_ratio", "voice_type", "show_subtitle"}
                for key, value in data.items():
                    if key in allowed_fields:
                        setattr(pref, key, value)

            await db.commit()
            await db.refresh(pref)

            logger.info(f"[Preference] 用户偏好已更新: user_id={user_id}, fields={list(data.keys())}")

            return {
                "success": True,
                "data": {
                    "speed_ratio": pref.speed_ratio,
                    "pitch_ratio": pref.pitch_ratio,
                    "volume_ratio": pref.volume_ratio,
                    "voice_type": pref.voice_type,
                    "show_subtitle": pref.show_subtitle,
                },
            }


# 单例
preference_service = PreferenceService()
