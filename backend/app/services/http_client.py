"""
全局 HTTP 客户端
复用连接池，避免每次请求都创建新的 httpx.AsyncClient
"""

import httpx

# 全局共享客户端（进程级单例，复用 TCP 连接池）
# 默认连接池：max_connections=100, max_keepalive_connections=20
http_client = httpx.AsyncClient(
    timeout=30.0,
    limits=httpx.Limits(
        max_connections=100,
        max_keepalive_connections=20,
    ),
)
