"""
TOS 对象存储服务封装
提供统一的文件上传接口，支持头像、图片等文件上传到火山引擎 TOS
"""

import logging
from io import BytesIO

from app.config import settings

logger = logging.getLogger(__name__)

# TOS 客户端（惰性初始化，避免启动时必须安装 tos 包）
_client = None


def _get_client():
    """惰性创建 TOS 客户端（单例）"""
    global _client
    if _client is not None:
        return _client

    try:
        import tos
    except ImportError:
        logger.error("❌ TOS SDK 未安装，请运行: pip install tos")
        raise RuntimeError("TOS SDK 未安装，请运行: pip install tos")

    if not settings.VOLC_AK or not settings.VOLC_SK:
        raise RuntimeError("TOS 上传需要配置 VOLC_ACCESS_KEY 和 VOLC_SECRET_KEY")

    _client = tos.TosClientV2(
        ak=settings.VOLC_AK,
        sk=settings.VOLC_SK,
        endpoint=settings.TOS_ENDPOINT,
        region=settings.TOS_REGION,
    )
    logger.info(f"✅ TOS 客户端已初始化: bucket={settings.TOS_BUCKET}, endpoint={settings.TOS_ENDPOINT}")
    return _client


class TosService:
    """TOS 对象存储服务"""

    def upload_bytes(self, data: bytes, key: str, content_type: str = "application/octet-stream") -> str:
        """
        将字节数据上传到 TOS

        :param data: 文件二进制内容
        :param key: 对象 Key（如 avatars/1_abc123.jpg）
        :param content_type: MIME 类型
        :return: 公网访问 URL
        """
        client = _get_client()
        bucket = settings.TOS_BUCKET

        client.put_object(
            bucket=bucket,
            key=key,
            content=BytesIO(data),
            content_type=content_type,
        )

        # 构建公网访问 URL（桶需为公共读）
        url = f"https://{bucket}.{settings.TOS_ENDPOINT}/{key}"
        logger.info(f"✅ TOS 上传成功: {key} → {url}")
        return url


# 全局单例
tos_service = TosService()
