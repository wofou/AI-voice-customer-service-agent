"""
Pydantic 数据模型
"""

from typing import List, Optional
from pydantic import BaseModel


class ChatMessage(BaseModel):
    """对话消息"""
    role: str
    content: str


class DebugChatRequest(BaseModel):
    """调试聊天请求"""
    history: Optional[List[ChatMessage]] = []
    question: str


class SendTextRequest(BaseModel):
    """文本发送请求 — 通过 RTC UpdateVoiceChat 将文本发送给 AI Agent"""
    text: str
    room_id: Optional[str] = "ChatRoom01"
    task_id: Optional[str] = "ChatTask01"


class FeedbackRequest(BaseModel):
    """消息反馈请求 — 用户对 AI 回答的点赞/踩"""
    message_text: str
    feedback: str  # "like" | "dislike"
    room_id: Optional[str] = None
    user_query: Optional[str] = None


class RegisterRequest(BaseModel):
    """注册请求"""
    phone: str
    password: str


class LoginRequest(BaseModel):
    """登录请求"""
    phone: str
    password: str


class PreferenceUpdate(BaseModel):
    """用户偏好更新请求（所有字段可选，部分更新）"""
    speed_ratio: Optional[float] = None
    pitch_ratio: Optional[float] = None
    volume_ratio: Optional[float] = None
    voice_type: Optional[str] = None
    show_subtitle: Optional[bool] = None


class PreferenceResponse(BaseModel):
    """用户偏好响应"""
    speed_ratio: float
    pitch_ratio: float
    volume_ratio: float
    voice_type: str
    show_subtitle: bool


class ImageChatRequest(BaseModel):
    """图片聊天请求 — 支持图片 + 文本混合提问"""
    image_base64: str  # 图片的 Base64 编码（不含 data:image/xxx;base64, 前缀）
    text: Optional[str] = ""  # 用户的文字提问（可选，默认"请分析这张图片"）
    history: Optional[List[ChatMessage]] = []  # 对话历史
    scene_id: Optional[str] = "default"  # 场景标识

