"""
管理员 CLI 工具
用法: python -m scripts.create_admin --phone 13800001111
功能: 将指定手机号的用户提升为管理员
"""

import asyncio
import argparse
import sys
import os

# 确保项目根目录在 sys.path 中
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.models.user import init_db, close_db, get_session, User
from sqlalchemy import select


async def set_admin(phone: str):
    """将指定手机号用户设为管理员"""
    await init_db()

    session = get_session()
    if session is None:
        print("❌ 数据库未配置")
        return

    async with session as db:
        result = await db.execute(select(User).where(User.phone == phone))
        user = result.scalar_one_or_none()

        if not user:
            print(f"❌ 用户 {phone} 不存在，请先注册")
            return

        if user.is_admin:
            print(f"ℹ️  用户 {phone} ({user.nickname}) 已经是管理员")
            return

        user.is_admin = True
        await db.commit()
        print(f"✅ 已将 {phone} ({user.nickname}) 设为管理员")

    await close_db()


def main():
    parser = argparse.ArgumentParser(description="管理员 CLI 工具")
    parser.add_argument("--phone", required=True, help="用户手机号")
    args = parser.parse_args()
    asyncio.run(set_admin(args.phone))


if __name__ == "__main__":
    main()
