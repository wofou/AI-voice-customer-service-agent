"""
认证服务
用户注册（密码 bcrypt 哈希）、登录（密码校验 → JWT 签发）、Token 解析
"""

import logging
from datetime import datetime, timezone, timedelta

import jwt
import bcrypt
from sqlalchemy import select

from app.config import settings
from app.models.user import User, get_session

logger = logging.getLogger(__name__)


class AuthService:
    """用户认证服务"""

    # ====== 密码工具 ======

    @staticmethod
    def hash_password(password: str) -> str:
        """bcrypt 哈希密码"""
        return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

    @staticmethod
    def verify_password(password: str, password_hash: str) -> bool:
        """校验密码"""
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))

    # ====== JWT 工具 ======

    @staticmethod
    def create_token(user_id: int, phone: str) -> str:
        """签发 JWT"""
        payload = {
            "sub": str(user_id),
            "phone": phone,
            "exp": datetime.now(timezone.utc) + timedelta(hours=settings.JWT_EXPIRE_HOURS),
            "iat": datetime.now(timezone.utc),
        }
        return jwt.encode(payload, settings.JWT_SECRET, algorithm="HS256")

    @staticmethod
    def verify_token(token: str) -> dict | None:
        """解析 JWT，返回 payload 或 None"""
        try:
            payload = jwt.decode(token, settings.JWT_SECRET, algorithms=["HS256"])
            return payload
        except jwt.ExpiredSignatureError:
            logger.debug("[Auth] Token 已过期")
            return None
        except jwt.InvalidTokenError as e:
            logger.debug(f"[Auth] Token 无效: {e}")
            return None

    # ====== 业务逻辑 ======

    async def register(self, phone: str, password: str) -> dict:
        """
        注册新用户
        :return: {"success": True, "token": ..., "user": ...} 或 {"success": False, "error": ...}
        """
        session = get_session()
        if session is None:
            return {"success": False, "error": "数据库未配置"}

        async with session as db:
            # 检查手机号是否已注册
            result = await db.execute(select(User).where(User.phone == phone))
            existing = result.scalar_one_or_none()
            if existing:
                return {"success": False, "error": "该手机号已注册，请直接登录"}

            # 创建用户
            user = User(
                phone=phone,
                password_hash=self.hash_password(password),
                nickname=f"用户{phone[-4:]}",
            )
            db.add(user)
            await db.commit()
            await db.refresh(user)

            token = self.create_token(user.id, user.phone)
            logger.info(f"[Auth] 新用户注册: phone={phone}, id={user.id}")

            return {
                "success": True,
                "token": token,
                "user": {
                    "id": user.id,
                    "phone": user.phone,
                    "nickname": user.nickname,
                    "avatar_url": user.avatar_url,
                },
            }

    async def login(self, phone: str, password: str) -> dict:
        """
        用户登录
        :return: {"success": True, "token": ..., "user": ...} 或 {"success": False, "error": ...}
        """
        session = get_session()
        if session is None:
            return {"success": False, "error": "数据库未配置"}

        async with session as db:
            result = await db.execute(select(User).where(User.phone == phone))
            user = result.scalar_one_or_none()

            if not user:
                return {"success": False, "error": "手机号未注册"}

            if not self.verify_password(password, user.password_hash):
                return {"success": False, "error": "密码错误"}

            # 更新最近登录时间
            user.last_login = datetime.now(timezone.utc)
            await db.commit()

            token = self.create_token(user.id, user.phone)
            logger.info(f"[Auth] 用户登录: phone={phone}, id={user.id}")

            return {
                "success": True,
                "token": token,
                "user": {
                    "id": user.id,
                    "phone": user.phone,
                    "nickname": user.nickname,
                    "avatar_url": user.avatar_url,
                },
            }

    async def get_user_by_token(self, token: str) -> dict | None:
        """根据 token 获取用户信息"""
        payload = self.verify_token(token)
        if not payload:
            return None

        session = get_session()
        if session is None:
            return None

        async with session as db:
            result = await db.execute(select(User).where(User.id == int(payload["sub"])))
            user = result.scalar_one_or_none()
            if not user:
                return None

            return {
                "id": user.id,
                "phone": user.phone,
                "nickname": user.nickname,
                "avatar_url": user.avatar_url,
                "is_admin": bool(user.is_admin),
            }


# 单例
auth_service = AuthService()
