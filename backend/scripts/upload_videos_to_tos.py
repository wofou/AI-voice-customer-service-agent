"""
TOS 批量上传工具
功能：将本地 videos/ 和 covers/ 目录下的文件批量上传到火山引擎 TOS，
      并自动生成包含 URL 的 CSV 文件，可直接导入知识库。

使用方法：
  1. pip install tos
  2. 将视频文件放入 backend/data/videos/ 目录
  3. 将封面图放入 backend/data/covers/ 目录（文件名需与视频文件名对应）
  4. 在 .env 中配置 TOS_ENDPOINT、TOS_BUCKET、TOS_REGION
  5. 运行：python -m scripts.upload_videos_to_tos
"""

import os
import csv
import sys
import mimetypes
from pathlib import Path
from dotenv import load_dotenv

# 加载环境变量
load_dotenv()

# ============ 配置区域 ============

# TOS 配置（从 .env 读取，复用已有的火山引擎 AK/SK）
VOLC_AK = os.getenv("VOLC_ACCESS_KEY", "")
VOLC_SK = os.getenv("VOLC_SECRET_KEY", "")
TOS_ENDPOINT = os.getenv("TOS_ENDPOINT", "tos-cn-beijing.volces.com")
TOS_BUCKET = os.getenv("TOS_BUCKET", "dw-ai-videos")
TOS_REGION = os.getenv("TOS_REGION", "cn-beijing")

# 本地文件目录
BASE_DIR = Path(__file__).parent.parent / "data"
VIDEO_DIR = BASE_DIR / "videos"
COVER_DIR = BASE_DIR / "covers"
OUTPUT_CSV = BASE_DIR / "video_knowledge_with_urls.csv"

# 支持的文件格式
VIDEO_EXTENSIONS = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".flv"}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}


def check_config():
    """检查必要配置"""
    if not VOLC_AK or not VOLC_SK:
        print("❌ 错误：请在 .env 中配置 VOLC_ACCESS_KEY 和 VOLC_SECRET_KEY")
        sys.exit(1)

    # 创建目录（如果不存在）
    VIDEO_DIR.mkdir(parents=True, exist_ok=True)
    COVER_DIR.mkdir(parents=True, exist_ok=True)

    video_files = [f for f in VIDEO_DIR.iterdir() if f.suffix.lower() in VIDEO_EXTENSIONS]
    if not video_files:
        print(f"❌ 错误：{VIDEO_DIR} 目录下没有视频文件")
        print(f"   请先将视频文件(.mp4等)放入该目录")
        sys.exit(1)

    return video_files


def create_tos_client():
    """创建 TOS 客户端"""
    try:
        import tos
    except ImportError:
        print("❌ 请先安装 TOS SDK：pip install tos")
        sys.exit(1)

    client = tos.TosClientV2(
        ak=VOLC_AK,
        sk=VOLC_SK,
        endpoint=TOS_ENDPOINT,
        region=TOS_REGION,
    )

    # 检查桶是否存在，不存在则创建
    try:
        client.head_bucket(TOS_BUCKET)
        print(f"✅ TOS 桶 [{TOS_BUCKET}] 已存在")
    except Exception:
        print(f"📦 创建 TOS 桶 [{TOS_BUCKET}]...")
        try:
            import tos
            client.create_bucket(
                bucket=TOS_BUCKET,
                acl=tos.ACLType.ACL_Public_Read,  # 公共读，前端可直接访问
            )
            print(f"✅ TOS 桶 [{TOS_BUCKET}] 创建成功")
        except Exception as e:
            print(f"❌ 创建桶失败: {e}")
            sys.exit(1)

    return client


def upload_file(client, local_path: Path, remote_key: str) -> str:
    """
    上传单个文件到 TOS

    :param client: TOS 客户端
    :param local_path: 本地文件路径
    :param remote_key: TOS 上的对象 Key（路径）
    :return: 文件的公网访问 URL
    """
    content_type = mimetypes.guess_type(str(local_path))[0] or "application/octet-stream"

    print(f"  ⬆️  上传: {local_path.name} → {remote_key} ({content_type})")

    client.put_object_from_file(
        bucket=TOS_BUCKET,
        key=remote_key,
        file_path=str(local_path),
        content_type=content_type,
    )

    # 构建公网访问 URL
    url = f"https://{TOS_BUCKET}.{TOS_ENDPOINT}/{remote_key}"
    return url


def find_cover(video_stem: str) -> Path | None:
    """根据视频文件名查找对应的封面图"""
    for ext in IMAGE_EXTENSIONS:
        cover_path = COVER_DIR / f"{video_stem}{ext}"
        if cover_path.exists():
            return cover_path
    return None


def main():
    print("=" * 50)
    print("🚀 TOS 批量上传工具 — AI助手视频回复")
    print("=" * 50)

    # 1. 检查配置和文件
    video_files = check_config()
    print(f"\n📁 发现 {len(video_files)} 个视频文件:")
    for f in video_files:
        print(f"   • {f.name} ({f.stat().st_size / 1024 / 1024:.1f} MB)")

    # 2. 创建 TOS 客户端
    print("\n🔗 连接 TOS...")
    client = create_tos_client()

    # 3. 批量上传
    print("\n📤 开始上传...\n")
    results = []

    for video_path in sorted(video_files):
        video_stem = video_path.stem  # 不含扩展名的文件名

        # 上传视频
        video_key = f"videos/{video_path.name}"
        video_url = upload_file(client, video_path, video_key)

        # 查找并上传封面
        cover_url = ""
        cover_path = find_cover(video_stem)
        if cover_path:
            cover_key = f"covers/{cover_path.name}"
            cover_url = upload_file(client, cover_path, cover_key)
        else:
            print(f"  ⚠️  未找到 {video_stem} 的封面图（可选）")

        results.append({
            "name": video_stem,
            "video_url": video_url,
            "cover_url": cover_url,
        })
        print()

    # 4. 生成 CSV
    print(f"📝 生成 CSV: {OUTPUT_CSV}")
    with open(OUTPUT_CSV, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["问题", "答案"])

        for item in results:
            # 生成问题（用文件名作为默认关键词，后续手动编辑）
            question = item["name"].replace("_", " ")

            # 生成答案（包含视频链接标记）
            answer_parts = [f"这是关于{question}的课程视频，来看看吧。"]
            answer_parts.append(f"[视频链接:{item['video_url']}]")
            if item["cover_url"]:
                answer_parts.append(f"[封面图:{item['cover_url']}]")

            writer.writerow([question, " ".join(answer_parts)])

    # 5. 打印结果汇总
    print("\n" + "=" * 50)
    print("✅ 全部完成！汇总如下：\n")
    for item in results:
        print(f"  📹 {item['name']}")
        print(f"     视频: {item['video_url']}")
        if item["cover_url"]:
            print(f"     封面: {item['cover_url']}")
        print()

    print(f"📄 CSV 文件已保存到: {OUTPUT_CSV}")
    print(f"   → 请手动编辑「问题」列，替换为实际的触发关键词")
    print(f"   → 编辑完成后上传到火山知识库即可")


if __name__ == "__main__":
    main()
