"""
RTC Token 签发服务
"""

import time
import struct
import hmac
import hashlib
import base64
import random
from io import BytesIO

VERSION = "001"

PRIVILEGES = {
    "PrivPublishStream": 0,
    "privPublishAudioStream": 1,
    "privPublishVideoStream": 2,
    "privPublishDataStream": 3,
    "PrivSubscribeStream": 4,
}


class ByteBuf:
    def __init__(self, data=None):
        self.buffer = BytesIO(data) if data else BytesIO()

    def pack(self):
        return self.buffer.getvalue()

    def put_uint16(self, v):
        self.buffer.write(struct.pack("<H", v))
        return self

    def put_uint32(self, v):
        self.buffer.write(struct.pack("<I", v))
        return self

    def put_bytes(self, b):
        self.put_uint16(len(b))
        self.buffer.write(b)
        return self

    def put_string(self, s):
        return self.put_bytes(s.encode("utf-8"))

    def put_tree_map_uint32(self, m):
        if not m:
            self.put_uint16(0)
            return self
        # 关键：必须按 key 排序后 pack，否则签名不一致
        sorted_m = sorted(m.items(), key=lambda x: int(x[0]))
        self.put_uint16(len(sorted_m))
        for k, v in sorted_m:
            self.put_uint16(int(k))
            self.put_uint32(int(v))
        return self


class AccessToken:
    def __init__(self, app_id: str, app_key: str, room_id: str, user_id: str):
        self.app_id = app_id
        self.app_key = app_key
        self.room_id = room_id
        self.user_id = user_id
        self.issued_at = int(time.time())
        self.nonce = random.randint(0, 0xFFFFFFFF)
        self.expire_at = 0
        self.privileges: dict = {}

    def add_privilege(self, privilege: int, expire_timestamp: int):
        self.privileges[privilege] = expire_timestamp
        if privilege == PRIVILEGES["PrivPublishStream"]:
            self.privileges[PRIVILEGES["privPublishVideoStream"]] = expire_timestamp
            self.privileges[PRIVILEGES["privPublishAudioStream"]] = expire_timestamp
            self.privileges[PRIVILEGES["privPublishDataStream"]] = expire_timestamp

    def expire_time(self, expire_timestamp: int):
        self.expire_at = expire_timestamp

    def pack_msg(self) -> bytes:
        buf = ByteBuf()
        buf.put_uint32(self.nonce)
        buf.put_uint32(self.issued_at)
        buf.put_uint32(self.expire_at)
        buf.put_string(self.room_id)
        buf.put_string(self.user_id)
        buf.put_tree_map_uint32(self.privileges)
        return buf.pack()

    def serialize(self) -> str:
        msg = self.pack_msg()
        signature = hmac.new(
            self.app_key.encode("utf-8"), msg, hashlib.sha256
        ).digest()
        content = ByteBuf().put_bytes(msg).put_bytes(signature).pack()
        return VERSION + self.app_id + base64.b64encode(content).decode("utf-8")


def generate_rtc_token(
    app_id: str, app_key: str, room_id: str, user_id: str, ttl: int = 86400
) -> str:
    """
    生成 RTC Token

    :param app_id: RTC 应用 ID
    :param app_key: RTC 应用 Key
    :param room_id: 房间 ID
    :param user_id: 用户 ID
    :param ttl: Token 有效期（秒），默认 24 小时
    :return: Token 字符串
    """
    token_builder = AccessToken(app_id, app_key, room_id, user_id)
    token_builder.add_privilege(PRIVILEGES["PrivSubscribeStream"], 0)
    token_builder.add_privilege(PRIVILEGES["PrivPublishStream"], 0)
    token_builder.expire_time(int(time.time()) + ttl)
    return token_builder.serialize()
