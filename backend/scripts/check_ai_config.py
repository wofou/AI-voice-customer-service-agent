"""
临时脚本：查看数据库中 ai_configs 表的 system_prompt 状态
并用 system_prompt_v2.txt 的最新内容更新

用法:
  查看:   python scripts/check_ai_config.py
  更新:   python scripts/check_ai_config.py --update
"""
import asyncio
import sys
import os

# 添加项目路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.chdir(os.path.join(os.path.dirname(__file__), ".."))

from dotenv import load_dotenv
load_dotenv()


async def main():
    from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy import text

    db_url = os.getenv("DATABASE_URL", "")
    if not db_url:
        print("❌ DATABASE_URL 未配置")
        return

    # 同步 URL → 异步 URL
    if db_url.startswith("postgresql://"):
        db_url = db_url.replace("postgresql://", "postgresql+asyncpg://", 1)

    engine = create_async_engine(db_url)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with async_session() as db:
        # 查询 ai_configs 表
        result = await db.execute(text("SELECT id, scene_id, name, is_default, is_active, LENGTH(system_prompt) as prompt_len, LEFT(system_prompt, 200) as prompt_preview FROM ai_configs ORDER BY id"))
        rows = result.fetchall()

        if not rows:
            print("✅ ai_configs 表为空，系统使用代码中的 _FALLBACK_PROMPT（已含防编造规则）")
            print("   无需额外操作。")
            return

        print(f"⚠️  ai_configs 表有 {len(rows)} 条记录：\n")
        for row in rows:
            print(f"  ID={row[0]} | scene_id='{row[1]}' | name='{row[2]}' | "
                  f"default={row[3]} | active={row[4]} | prompt长度={row[5]}字")
            print(f"  prompt前200字: {row[6]}")
            
            # 检查是否包含防编造规则
            full_result = await db.execute(
                text("SELECT system_prompt FROM ai_configs WHERE id = :id"),
                {"id": row[0]}
            )
            full_prompt = full_result.scalar_one()
            has_anti_hallucination = "防编造铁律" in full_prompt or "禁止编造课程名称" in full_prompt
            if has_anti_hallucination:
                print(f"  ✅ 已包含防编造规则")
            else:
                print(f"  ❌ 未包含防编造规则 ← 这是幻觉问题的根因！")
            print()

        # 如果传了 --update 参数，执行更新
        if "--update" in sys.argv:
            # 读取最新的 system_prompt_v2.txt
            prompt_path = os.path.join(os.path.dirname(__file__), "..", "docs", "system_prompt_v2.txt")
            if not os.path.exists(prompt_path):
                print(f"❌ 未找到 {prompt_path}")
                return
            
            with open(prompt_path, "r", encoding="utf-8") as f:
                new_prompt = f.read().strip()
            
            print(f"📝 准备用 system_prompt_v2.txt ({len(new_prompt)}字) 更新所有记录...")
            
            for row in rows:
                await db.execute(
                    text("UPDATE ai_configs SET system_prompt = :prompt WHERE id = :id"),
                    {"prompt": new_prompt, "id": row[0]}
                )
                print(f"  ✅ 已更新 ID={row[0]} ({row[2]})")
            
            await db.commit()
            print("\n🎉 更新完成！新的 system prompt 将在 60 秒内生效（缓存 TTL）。")
        else:
            print("💡 如需更新，运行: python scripts/check_ai_config.py --update")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
