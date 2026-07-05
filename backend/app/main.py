"""
FastAPI 应用入口
"""

import os
import sys
import time
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.routes import scenes, proxy, callback, text_chat, feedback, auth, chat_history, points, preferences, image_chat, upload_image, share
from app.middleware.rate_limit import RateLimitMiddleware
from app.middleware.callback_auth import CallbackAuthMiddleware
from app.middleware.jwt_auth import JWTAuthMiddleware
from app.middleware.admin_auth import AdminAuthMiddleware
from app.services.http_client import http_client
from app.models.user import init_db, close_db
from app.models import chat as _chat_models  # noqa: F401  确保 ChatSession/ChatMessage 模型被 Base 发现
from app.models import points as _points_models  # noqa: F401  积分系统模型
from app.models import analysis_report as _analysis_report_models  # noqa: F401  运营日报模型

# ====== 统一日志配置 ======
# 强制 flush，确保 Docker/Serverless 环境下日志实时输出
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    stream=sys.stderr,  # 显式指定输出到 stderr
    force=True,         # 强制重新配置（避免被其他库覆盖）
)
# 降低第三方库的日志级别，减少噪音
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
# 注意：不再抑制 uvicorn.access，保留请求访问日志用于排查问题

logger = logging.getLogger(__name__)


# ====== 应用生命周期管理 ======
@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用启动/关闭时的资源管理"""
    # 启动
    logger.info("🚀 AI智能助手后端服务启动")
    logger.info(f"📡 SERVER_URL={settings.SERVER_URL}")
    logger.info(f"🔌 PORT={settings.PORT}")

    # ====== 诊断：记录所有 veFaaS 注入的环境变量 ======
    faas_vars = {k: v for k, v in os.environ.items() if k.startswith("_FAAS_") or k.startswith("FAAS_")}
    if faas_vars:
        for k, v in sorted(faas_vars.items()):
            logger.info(f"🔧 veFaaS 环境变量: {k}={v}")
    else:
        logger.warning("⚠️  未检测到 _FAAS_ 开头的环境变量，可能不在 veFaaS 环境中")
    # 特别关注 _FAAS_RUNTIME_PORT
    runtime_port = os.environ.get("_FAAS_RUNTIME_PORT", "未设置")
    logger.info(f"📌 _FAAS_RUNTIME_PORT={runtime_port}")
    sys.stderr.flush()

    missing = settings.validate()
    if missing:
        logger.warning(f"⚠️  缺失配置项: {missing}")
    else:
        logger.info("✅ 所有必填配置项已就绪")

    # 初始化数据库（用户认证）
    await init_db()

    yield
    # 关闭：释放资源
    await close_db()
    logger.info("🛑 正在关闭 HTTP 连接池...")
    await http_client.aclose()
    logger.info("✅ 服务已安全停止")


app = FastAPI(
    title="AI智能助手 Backend",
    description="AI智能助手 - 语音对话 H5 后端服务",
    version="1.0.0",
    lifespan=lifespan,
)


# ====== 请求日志中间件（最先添加，最后执行） ======
@app.middleware("http")
async def request_logging_middleware(request: Request, call_next):
    """记录每个请求的到达和响应，用于排查 Serverless 环境下的请求问题"""
    start_time = time.time()
    method = request.method
    path = request.url.path
    client_ip = request.headers.get("X-Forwarded-For", request.client.host if request.client else "unknown")

    logger.info(f"➡️  收到请求: {method} {path} | IP={client_ip}")
    sys.stderr.flush()  # 立即刷新，防止函数被终止前日志丢失

    try:
        response = await call_next(request)
        duration = (time.time() - start_time) * 1000
        logger.info(f"⬅️  响应完成: {method} {path} | status={response.status_code} | {duration:.0f}ms")
        sys.stderr.flush()
        return response
    except Exception as e:
        duration = (time.time() - start_time) * 1000
        logger.error(f"❌ 请求异常: {method} {path} | error={e} | {duration:.0f}ms")
        sys.stderr.flush()
        raise


# CORS 中间件
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# XSS 检测中间件（拦截包含恶意脚本的 JSON 请求体）
from app.middleware.xss_protection import XSSProtectionMiddleware
app.add_middleware(XSSProtectionMiddleware)

# 限流中间件（每个 IP 每分钟最多 30 次请求，保护 /proxy 和 /api/ 路径）
app.add_middleware(RateLimitMiddleware, max_requests=30, window_seconds=60)

# 回调鉴权中间件（生产环境请在 .env 中配置 CALLBACK_SECRET）
app.add_middleware(CallbackAuthMiddleware)

# 管理员鉴权中间件（保护 /api/admin/* 路由，需在 JWT 之前注册，LIFO 保证 JWT 先执行）
app.add_middleware(AdminAuthMiddleware)

# JWT 鉴权中间件（保护所有 API 接口，白名单路由放行）
app.add_middleware(JWTAuthMiddleware)

# 注册路由（带应用前缀，支持多项目共用域名）
_prefix = settings.APP_PREFIX
app.include_router(scenes.router, prefix=_prefix)
app.include_router(proxy.router, prefix=_prefix)
app.include_router(callback.router, prefix=_prefix)
app.include_router(text_chat.router, prefix=_prefix)
app.include_router(feedback.router, prefix=_prefix)
app.include_router(auth.router, prefix=_prefix)
app.include_router(chat_history.router, prefix=_prefix)
app.include_router(points.router, prefix=_prefix)
app.include_router(preferences.router, prefix=_prefix)
app.include_router(image_chat.router, prefix=_prefix)  # 图片聊天（Vision 双路由）
app.include_router(upload_image.router, prefix=_prefix)  # 内存图片暂存（双步走）
app.include_router(share.router, prefix=_prefix)  # 对话分享（公开只读）

# 对话体验增强路由
from app.routes import tool_feedback, interrupt
app.include_router(tool_feedback.router, prefix=_prefix)  # 工具调用反馈闭环
app.include_router(interrupt.router, prefix=_prefix)       # 对话打断

# Admin 路由
from app.routes.admin import users as admin_users, dashboard as admin_dashboard, conversations as admin_conversations
from app.routes.admin import feedbacks as admin_feedbacks
from app.routes.admin import ai_config as admin_ai_config
from app.routes.admin import knowledge as admin_knowledge
from app.routes.admin import token_usage as admin_token_usage
from app.routes.admin import analysis as admin_analysis
from app.routes.admin import crm_tags as admin_crm_tags
from app.routes.admin import crm_leads as admin_crm_leads
from app.routes.admin import crm_tasks as admin_crm_tasks
app.include_router(admin_users.router, prefix=_prefix)
app.include_router(admin_dashboard.router, prefix=_prefix)
app.include_router(admin_conversations.router, prefix=_prefix)
app.include_router(admin_feedbacks.router, prefix=_prefix)
app.include_router(admin_ai_config.router, prefix=_prefix)
app.include_router(admin_knowledge.router, prefix=_prefix)
app.include_router(admin_token_usage.router, prefix=_prefix)
app.include_router(admin_analysis.router, prefix=_prefix)
app.include_router(admin_crm_tags.router, prefix=_prefix)
app.include_router(admin_crm_leads.router, prefix=_prefix)
app.include_router(admin_crm_tasks.router, prefix=_prefix)
from app.routes.admin import rag_logs as admin_rag_logs
app.include_router(admin_rag_logs.router, prefix=_prefix)  # RAG 查询日志分析
from app.routes.admin import business_facts as admin_business_facts
app.include_router(admin_business_facts.router, prefix=_prefix)  # 关键业务事实管理
from app.routes.admin import handoff as admin_handoff
app.include_router(admin_handoff.router, prefix=_prefix)  # 人工转接管理
from app.routes.admin import daily_reports as admin_daily_reports
app.include_router(admin_daily_reports.router, prefix=_prefix)  # 运营日报

# 静态文件服务（头像上传等）
import os as _os
from starlette.staticfiles import StaticFiles
_static_dir = _os.path.join(_os.path.dirname(_os.path.dirname(__file__)), "static")
_os.makedirs(_static_dir, exist_ok=True)
app.mount(f"{_prefix}/static", StaticFiles(directory=_static_dir), name="static")


# ====== 健康检查（同时支持带/不带前缀，CLB 用根路径探活） ======
@app.get("/health")
@app.get(f"{_prefix}/health")
async def health_check():
    """健康检查"""
    logger.info("💓 收到健康检查请求")
    missing = settings.validate()
    return {
        "status": "ok" if not missing else "warning",
        "missing_config": missing,
    }


@app.get(f"{_prefix}/debug/outbound")
async def debug_outbound():
    """调试接口：测试 SAE 容器出网能力"""
    import socket
    results = {}

    # 1. 测试 DNS 解析
    try:
        ip = socket.gethostbyname("rtc.volcengineapi.com")
        results["dns_resolve"] = {"status": "ok", "ip": ip}
    except Exception as e:
        results["dns_resolve"] = {"status": "fail", "error": str(e)}

    # 2. 测试 HTTPS 连接
    try:
        resp = await http_client.get("https://rtc.volcengineapi.com/", timeout=5.0)
        results["https_connect"] = {"status": "ok", "http_code": resp.status_code}
    except Exception as e:
        results["https_connect"] = {"status": "fail", "error": str(e)}

    # 3. 测试普通 HTTP
    try:
        resp = await http_client.get("http://httpbin.org/ip", timeout=5.0)
        results["http_test"] = {"status": "ok", "response": resp.text[:200]}
    except Exception as e:
        results["http_test"] = {"status": "fail", "error": str(e)}

    return results


@app.get("/v1/ping")
async def vefaas_ping():
    """veFaaS 平台健康检查端点（平台会向 /v1/ping 发送探活请求）"""
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn

    print(f"[START] Server running at {settings.SERVER_URL}")
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=settings.PORT,
        reload=True,
        reload_dirs=["app"],
        reload_excludes=["*/__pycache__/*", "*.pyc", ".venv/*"],
    )
