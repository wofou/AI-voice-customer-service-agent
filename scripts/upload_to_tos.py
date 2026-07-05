"""
TOS 上传脚本 — 自动设置正确的 Content-Type
用法:
    pip install tos
    python scripts/upload_to_tos.py
"""

import os
import sys
import mimetypes

# 需要先安装: pip install tos
import tos

# ===== 配置区域（请根据实际情况修改）=====
# 火山引擎 AK/SK（也可以通过环境变量传入）
ACCESS_KEY = os.environ.get("VOLC_ACCESSKEY") or os.environ.get("VOLC_ACCESS_KEY", "")
SECRET_KEY = os.environ.get("VOLC_SECRETKEY") or os.environ.get("VOLC_SECRET_KEY", "")

# TOS 配置
REGION = "cn-beijing"
ENDPOINT = "tos-cn-beijing.volces.com"
BUCKET_NAME = "ark-h5-frontend"

# 前端构建产物目录（相对于项目根目录）
DIST_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "frontend", "dist")

# ===== MIME 类型映射（补充 mimetypes 库可能缺少的类型）=====
EXTRA_MIME_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".htm": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".mjs": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".ico": "image/x-icon",
    ".webp": "image/webp",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
    ".ttf": "font/ttf",
    ".eot": "application/vnd.ms-fontobject",
    ".map": "application/json",
    ".txt": "text/plain; charset=utf-8",
    ".xml": "application/xml; charset=utf-8",
    ".webmanifest": "application/manifest+json",
}


def get_content_type(filepath: str) -> str:
    """根据文件扩展名获取正确的 Content-Type"""
    ext = os.path.splitext(filepath)[1].lower()

    # 优先使用我们自定义的映射
    if ext in EXTRA_MIME_TYPES:
        return EXTRA_MIME_TYPES[ext]

    # 回退到 Python 内置的 mimetypes 库
    mime_type, _ = mimetypes.guess_type(filepath)
    return mime_type or "application/octet-stream"


def upload_directory(client: tos.TosClientV2, dist_dir: str, bucket: str):
    """递归上传目录下的所有文件到 TOS"""
    if not os.path.exists(dist_dir):
        print(f"[错误] 前端构建目录不存在: {dist_dir}")
        print(f"[提示] 请先执行 'cd frontend && npm run build'")
        sys.exit(1)

    # 收集所有文件
    files_to_upload = []
    for root, dirs, files in os.walk(dist_dir):
        for filename in files:
            local_path = os.path.join(root, filename)
            # 计算在 TOS 中的对象键（相对路径，使用 / 分隔符）
            relative_path = os.path.relpath(local_path, dist_dir).replace("\\", "/")
            files_to_upload.append((local_path, relative_path))

    if not files_to_upload:
        print(f"[错误] 目录为空: {dist_dir}")
        sys.exit(1)

    print(f"[信息] 准备上传 {len(files_to_upload)} 个文件到 TOS 桶 '{bucket}'")
    print(f"[信息] 源目录: {dist_dir}")
    print("-" * 60)

    # 上传计数
    success_count = 0
    fail_count = 0

    for local_path, object_key in files_to_upload:
        content_type = get_content_type(local_path)
        file_size = os.path.getsize(local_path)

        try:
            # 上传文件并设置 Content-Type 和 Content-Disposition
            client.put_object_from_file(
                bucket=bucket,
                key=object_key,
                file_path=local_path,
                content_type=content_type,
                content_disposition="inline",
            )
            success_count += 1
            # 格式化文件大小
            if file_size < 1024:
                size_str = f"{file_size}B"
            elif file_size < 1024 * 1024:
                size_str = f"{file_size / 1024:.1f}KB"
            else:
                size_str = f"{file_size / (1024 * 1024):.1f}MB"

            print(f"  ✅ {object_key:<40} {size_str:>8}  [{content_type}]")

        except Exception as e:
            fail_count += 1
            print(f"  ❌ {object_key:<40} 上传失败: {e}")

    print("-" * 60)
    print(f"[完成] 成功: {success_count}, 失败: {fail_count}")

    if fail_count == 0:
        print(f"\n🎉 所有文件上传成功！")
        print(f"🌐 访问地址: https://{bucket}.{ENDPOINT}/index.html")


def main():
    # 检查必要的密钥
    if not ACCESS_KEY or not SECRET_KEY:
        print("[错误] 请设置环境变量 VOLC_ACCESS_KEY 和 VOLC_SECRET_KEY")
        print("  Windows PowerShell:")
        print('    $env:VOLC_ACCESS_KEY="你的AccessKey"')
        print('    $env:VOLC_SECRET_KEY="你的SecretKey"')
        sys.exit(1)

    print(f"[信息] 连接 TOS: {ENDPOINT}")

    # 创建 TOS 客户端
    client = tos.TosClientV2(
        ak=ACCESS_KEY,
        sk=SECRET_KEY,
        endpoint=ENDPOINT,
        region=REGION,
    )

    # 上传文件
    upload_directory(client, DIST_DIR, BUCKET_NAME)


if __name__ == "__main__":
    main()
