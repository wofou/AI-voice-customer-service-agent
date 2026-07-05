"""
火山引擎 API 签名工具
"""

import json
import hashlib
import hmac
import datetime


class Signer:
    """V4 签名计算器"""

    def __init__(self, request_data: dict, service: str, region: str = "cn-north-1"):
        self.method = request_data.get("method", "POST").upper()
        self.path = request_data.get("path", "/")
        self.params = request_data.get("params", {})
        self.headers = request_data.get("headers", {})
        self.body = request_data.get("body", {})
        self.service = service
        self.region = region

    def add_authorization(self, account_config: dict):
        ak = account_config.get("accessKeyId")
        sk = account_config.get("secretKey")
        if not ak or not sk:
            return

        now = datetime.datetime.utcnow()
        date = now.strftime("%Y%m%d")
        ts = now.strftime("%Y%m%dT%H%M%SZ")
        self.headers["X-Date"] = ts

        # Body hash — 如果 body 是字符串则直接使用，否则 JSON 序列化
        # 特殊值 "UNSIGNED-PAYLOAD" 表示不对 body 签名（用于 multipart 上传）
        if isinstance(self.body, str) and self.body == "UNSIGNED-PAYLOAD":
            body_hash = "UNSIGNED-PAYLOAD"
        elif isinstance(self.body, str):
            body_str = self.body
            body_hash = hashlib.sha256(body_str.encode("utf-8")).hexdigest()
        elif self.body:
            body_str = json.dumps(self.body)
            body_hash = hashlib.sha256(body_str.encode("utf-8")).hexdigest()
        else:
            body_hash = hashlib.sha256(b"").hexdigest()
        self.headers["X-Content-Sha256"] = body_hash

        # Canonical request
        signed_headers = sorted(
            k.lower()
            for k in self.headers
            if k.lower() in ["content-type", "host", "x-content-sha256", "x-date"]
        )
        canonical_headers = "".join(
            f"{k}:{self._find_header(k).strip()}\n" for k in signed_headers
        )
        signed_headers_str = ";".join(signed_headers)
        query_str = "&".join(f"{k}={v}" for k, v in sorted(self.params.items()))

        canonical_request = (
            f"{self.method}\n{self.path}\n{query_str}\n"
            f"{canonical_headers}\n{signed_headers_str}\n{body_hash}"
        )

        # StringToSign
        credential_scope = f"{date}/{self.region}/{self.service}/request"
        string_to_sign = (
            f"HMAC-SHA256\n{ts}\n{credential_scope}\n"
            f"{hashlib.sha256(canonical_request.encode('utf-8')).hexdigest()}"
        )

        # Signing key
        k_date = _hmac_sha256(sk.encode("utf-8"), date)
        k_region = _hmac_sha256(k_date, self.region)
        k_service = _hmac_sha256(k_region, self.service)
        k_signing = _hmac_sha256(k_service, "request")

        # Signature
        signature = hmac.new(
            k_signing, string_to_sign.encode("utf-8"), hashlib.sha256
        ).hexdigest()

        # Authorization header
        self.headers["Authorization"] = (
            f"HMAC-SHA256 Credential={ak}/{credential_scope}, "
            f"SignedHeaders={signed_headers_str}, Signature={signature}"
        )

    def _find_header(self, lower_key: str) -> str:
        """根据小写 key 查找原始 header 值"""
        for k, v in self.headers.items():
            if k.lower() == lower_key:
                return v
        return ""


def _hmac_sha256(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()
