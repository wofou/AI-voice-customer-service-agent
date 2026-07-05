"""
配置管理 — 使用 pydantic-settings 做类型安全校验
自动读取 .env 文件，缺失必填项时启动即报错
"""

from pydantic_settings import BaseSettings
from pydantic import Field

DEFAULT_JWT_SECRET = "change-me-in-production"


class Settings(BaseSettings):
    """应用配置（从 .env 自动加载）"""

    # 火山引擎账号
    VOLC_AK: str = Field("", alias="VOLC_ACCESS_KEY")
    VOLC_SK: str = Field("", alias="VOLC_SECRET_KEY")

    # RTC 应用
    RTC_APP_ID: str = Field("", alias="RTC_APP_ID")
    RTC_APP_KEY: str = Field("", alias="RTC_APP_KEY")

    # ASR（语音识别）配置
    ASR_APP_ID: str = Field("4401230105", alias="ASR_APP_ID")
    ASR_CLUSTER: str = Field("volcengine_streaming_common", alias="ASR_CLUSTER")
    ASR_TOKEN: str = Field("", alias="ASR_TOKEN")

    # TTS（语音合成）配置
    TTS_APP_ID: str = Field("4401230105", alias="TTS_APP_ID")
    TTS_CLUSTER: str = Field("volcano_tts", alias="TTS_CLUSTER")
    TTS_VOICE_TYPE: str = Field("BV001_streaming", alias="TTS_VOICE_TYPE")
    TTS_TOKEN: str = Field("", alias="TTS_TOKEN")

    # 方舟大模型
    ARK_API_KEY: str = Field("", alias="ARK_API_KEY")
    ARK_ENDPOINT_ID: str = Field("", alias="ARK_ENDPOINT_ID")
    # Vision 多模态模型 Endpoint（图片识别路由专用，不影响纯文本对话）
    ARK_VISION_ENDPOINT_ID: str = Field("", alias="ARK_VISION_ENDPOINT_ID")

    # RAG 知识库
    KB_COLLECTION_NAME: str = Field("dw_ai", alias="KB_COLLECTION_NAME")
    KB_PROJECT_NAME: str = Field("default", alias="KB_PROJECT_NAME")
    VOLC_ACCOUNT_ID: str = Field("", alias="VOLC_ACCOUNT_ID")

    # 服务地址（用于 LLM 回调）
    SERVER_URL: str = Field("http://localhost:3001", alias="SERVER_URL")

    # 服务端口
    PORT: int = Field(3001, alias="PORT")

    # 应用路径前缀（多项目共用域名时区分不同应用）
    APP_PREFIX: str = Field("/ark-h5", alias="APP_PREFIX")

    # TOS 对象存储
    TOS_BUCKET: str = Field("dw-ai-videos", alias="TOS_BUCKET")
    TOS_ENDPOINT: str = Field("tos-cn-beijing.volces.com", alias="TOS_ENDPOINT")
    TOS_REGION: str = Field("cn-beijing", alias="TOS_REGION")

    # 数据库（用户认证）
    DATABASE_URL: str = Field("", alias="DATABASE_URL")

    # JWT 认证
    JWT_SECRET: str = Field(DEFAULT_JWT_SECRET, alias="JWT_SECRET")
    JWT_EXPIRE_HOURS: int = Field(72, alias="JWT_EXPIRE_HOURS")

    # 游客免费对话轮次上限
    FREE_CHAT_ROUNDS: int = Field(5, alias="FREE_CHAT_ROUNDS")

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "populate_by_name": True,  # 允许通过字段名和别名访问
        "extra": "ignore",  # 忽略 .env 中多余的变量（如 DATABASE_URL、JWT 等）
    }

    def validate(self) -> list[str]:
        """校验必填配置，返回缺失项"""
        required = {
            "VOLC_ACCESS_KEY": self.VOLC_AK,
            "VOLC_SECRET_KEY": self.VOLC_SK,
            "RTC_APP_ID": self.RTC_APP_ID,
            "RTC_APP_KEY": self.RTC_APP_KEY,
            "JWT_SECRET": self.JWT_SECRET if self.JWT_SECRET != DEFAULT_JWT_SECRET else "",
        }
        return [k for k, v in required.items() if not v]


settings = Settings()
