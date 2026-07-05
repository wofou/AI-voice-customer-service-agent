"""
RTC OpenAPI 公共请求函数
封装签名 + HTTP 请求逻辑，供 proxy / text_chat 等路由复用
"""

import json as _json
import logging
import datetime
from app.config import settings
from app.services.signer import Signer
from app.services.http_client import http_client

logger = logging.getLogger(__name__)

# 火山引擎 RTC OpenAPI 固定配置
RTC_API_HOST = "rtc.volcengineapi.com"


async def call_rtc_openapi(
    action: str,
    body: dict,
    version: str = "2024-12-01",
    timeout: float = 30.0,
) -> dict:
    """
    调用火山引擎 RTC OpenAPI（含签名）

    :param action: API Action，如 StartVoiceChat / StopVoiceChat / UpdateVoiceChat
    :param body: 请求体 dict
    :param version: API 版本，默认 2024-12-01
    :param timeout: 请求超时（秒）
    :return: API 返回的 JSON dict
    """
    open_api_request = {
        "method": "POST",
        "path": "/",
        "params": {"Action": action, "Version": version},
        "headers": {"Host": RTC_API_HOST, "Content-Type": "application/json"},
        "body": body,
    }

    signer = Signer(open_api_request, "rtc")
    signer.add_authorization(
        {"accessKeyId": settings.VOLC_AK, "secretKey": settings.VOLC_SK}
    )

    url = f"https://{RTC_API_HOST}?Action={action}&Version={version}"

    # 显式序列化 body（确保签名用的 body 和实际发送的完全一致）
    body_bytes = _json.dumps(body).encode("utf-8")

    # 调试日志：记录签名时间和关键信息
    logger.info(f"[RTC-API] {action} 签名时间 X-Date={open_api_request['headers'].get('X-Date')}, "
                f"系统UTC={datetime.datetime.utcnow().strftime('%Y%m%dT%H%M%SZ')}")

    try:
        resp = await http_client.post(
            url,
            headers=open_api_request["headers"],
            content=body_bytes,  # 使用 content= 代替 json=，确保字节级一致
            timeout=timeout,
        )
        result = resp.json()
        logger.info(f"[RTC-API] {action} 响应: {result}")

        # 检查火山引擎返回是否有错误
        meta = result.get("ResponseMetadata", {})
        if meta.get("Error"):
            logger.error(f"[RTC-API] {action} 错误: {meta['Error']}")

        return result

    except Exception as e:
        logger.error(f"[RTC-API] {action} 请求异常: {e}")
        return {
            "ResponseMetadata": {
                "Error": {"Code": "InternalError", "Message": str(e)}
            }
        }
