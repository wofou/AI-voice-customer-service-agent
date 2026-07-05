"""
知识库文档管理服务
代理火山方舟知识库 API，提供文档的增删查和检索测试功能
"""

import json
import time
import logging
from typing import Optional

from app.config import settings
from app.services.signer import Signer
from app.services.http_client import http_client

logger = logging.getLogger(__name__)


class KnowledgeService:
    """知识库文档管理服务（代理火山方舟知识库 API）"""

    def __init__(self):
        self.ak = settings.VOLC_AK
        self.sk = settings.VOLC_SK
        self.collection_name = settings.KB_COLLECTION_NAME
        self.project_name = settings.KB_PROJECT_NAME
        self.account_id = settings.VOLC_ACCOUNT_ID

        # 火山方舟知识库 API 固定配置
        self.host = "api-knowledgebase.mlp.cn-beijing.volces.com"
        self.region = "cn-north-1"
        self.service = "air"

    async def _call_kb_api(self, path: str, body: dict) -> dict:
        """
        通用知识库 API 调用（V4 签名 + httpx）

        :param path: API 路径，如 /api/knowledge/doc/list
        :param body: 请求体
        :return: 响应 JSON
        :raises Exception: 请求失败时抛出异常
        """
        t_start = time.time()

        if not self.ak or not self.sk or not self.account_id:
            raise ValueError("知识库配置不完整: 缺少 VOLC_AK / VOLC_SK / VOLC_ACCOUNT_ID")

        headers = {
            "Host": self.host,
            "Content-Type": "application/json",
            "V-Account-Id": self.account_id,
        }

        request_data = {
            "method": "POST",
            "path": path,
            "headers": headers,
            "body": body,
            "params": {},
        }

        # 预序列化 body 为 bytes，确保签名和请求体字节一致
        body_bytes = json.dumps(body).encode("utf-8")

        # V4 签名
        signer = Signer(request_data, service=self.service, region=self.region)
        signer.add_authorization(
            {"accessKeyId": self.ak, "secretKey": self.sk}
        )

        url = f"http://{self.host}{path}"
        resp = await http_client.post(
            url,
            headers=request_data["headers"],
            content=body_bytes,
            timeout=15.0,
        )

        elapsed = time.time() - t_start
        logger.info(f"[KB API] {path} 耗时={elapsed:.2f}s 状态码={resp.status_code}")

        if resp.status_code != 200:
            error_text = resp.text
            logger.error(f"[KB API] 请求失败: {resp.status_code}, {error_text}")
            raise Exception(f"知识库 API 错误 ({resp.status_code}): {error_text}")

        return resp.json()

    # ========== 文档列表 ==========

    async def list_docs(
        self,
        offset: int = 0,
        limit: int = 20,
        doc_id_list: Optional[list[str]] = None,
    ) -> dict:
        """
        查询知识库文档列表

        :param offset: 起始位置
        :param limit: 每页数量（最大 100）
        :param doc_id_list: 可选，按文档 ID 过滤
        :return: { "total": int, "docs": [...] }
        """
        body: dict = {
            "project": self.project_name,
            "collection_name": self.collection_name,
            "offset": offset,
            "limit": min(limit, 100),
        }
        if doc_id_list:
            body["doc_id_list"] = doc_id_list

        result = await self._call_kb_api("/api/knowledge/doc/list", body)

        # 标准化返回格式
        data = result.get("data", {})
        doc_list = data.get("doc_info_list", [])
        total = data.get("total", len(doc_list))

        return {
            "total": total,
            "docs": [
                {
                    "doc_id": doc.get("doc_id", ""),
                    "doc_name": doc.get("doc_name", ""),
                    "doc_type": doc.get("doc_type", ""),
                    "status": doc.get("status", ""),
                    "create_time": doc.get("create_time", ""),
                    "update_time": doc.get("update_time", ""),
                    "chunk_num": doc.get("chunk_num", 0),
                    "token_num": doc.get("token_num", 0),
                    "char_num": doc.get("char_num", 0),
                }
                for doc in doc_list
            ],
        }

    # ========== 添加文档（URL 方式） ==========

    async def add_doc_by_url(self, url: str, doc_name: str = "") -> dict:
        """
        通过 URL 添加文档到知识库

        :param url: 文档 URL（支持网页、PDF 等）
        :param doc_name: 文档名称（可选，为空则由知识库自动命名）
        :return: 添加结果
        """
        import uuid
        doc_id = f"doc_{uuid.uuid4().hex}"  # 必须以字母开头，只能含字母/数字/-/_

        body: dict = {
            "project": self.project_name,
            "collection_name": self.collection_name,
            "add_type": "url",
            "doc_id": doc_id,
            "doc_type": "txt",  # 文件扩展名格式（txt/pdf/docx/markdown 等）
            "url": url,
        }
        if doc_name:
            body["doc_name"] = doc_name

        result = await self._call_kb_api("/api/knowledge/doc/add", body)
        logger.info(f"[KB] 添加文档(URL): name={doc_name}, doc_id={doc_id}, url={url[:60]}...")

        # 确保返回结果中包含 doc_id
        data = result.get("data", result)
        if isinstance(data, dict) and "doc_id" not in data:
            data["doc_id"] = doc_id
        return data

    # ========== 添加文档（纯文本方式 — 先上传 TOS 再调 add_by_url） ==========

    async def add_doc_by_text(self, content: str, doc_name: str) -> dict:
        """
        通过纯文本添加文档到知识库

        策略：
        1. 将文本内容上传到 TOS 对象存储，获取公网 URL
        2. 调用 add_doc_by_url() 以 URL 方式添加到知识库
        （因为 /api/knowledge/doc/add 的 add_type 不支持 text，
         且 /api/knowledge/doc/upload 的 multipart 签名有兼容问题）

        :param content: 文档内容
        :param doc_name: 文档名称
        :return: 添加结果
        """
        import hashlib as _hashlib

        # 1. 上传文本到 TOS
        from app.services.tos_service import tos_service

        file_bytes = content.encode("utf-8")
        # 用内容 hash 前 8 位避免文件名冲突
        content_hash = _hashlib.md5(file_bytes).hexdigest()[:8]
        safe_name = doc_name.replace(" ", "_").replace("/", "_")[:50]
        object_key = f"rag-docs/{safe_name}_{content_hash}.txt"

        tos_url = tos_service.upload_bytes(
            data=file_bytes,
            key=object_key,
            content_type="text/plain; charset=utf-8",
        )
        logger.info(f"[KB] 文本已上传 TOS: {tos_url}")

        # 2. 用 URL 方式添加到知识库
        result = await self.add_doc_by_url(url=tos_url, doc_name=doc_name)
        logger.info(f"[KB] 添加文档(文本→TOS→URL): name={doc_name}, 字数={len(content)}")
        return result

    # ========== 删除文档 ==========

    async def delete_doc(self, doc_id: str) -> dict:
        """
        删除知识库中的文档

        :param doc_id: 文档 ID
        :return: 删除结果
        """
        body = {
            "project": self.project_name,
            "collection_name": self.collection_name,
            "doc_id": doc_id,
        }

        result = await self._call_kb_api("/api/knowledge/doc/delete", body)
        logger.info(f"[KB] 删除文档: doc_id={doc_id}")
        return result.get("data", result)

    # ========== 检索测试 ==========

    async def search_test(self, query: str, limit: int = 5) -> dict:
        """
        检索测试（输入查询词，返回命中的知识片段）

        :param query: 查询语句
        :param limit: 返回结果数量
        :return: { "results": [...], "total": int }
        """
        body = {
            "project": self.project_name,
            "name": self.collection_name,
            "query": query,
            "limit": min(limit, 10),
            "pre_processing": {
                "need_instruction": True,
                "return_token_usage": True,
                "messages": [{"role": "user", "content": query}],
            },
            "post_processing": {"get_attachment_link": True},
        }

        result = await self._call_kb_api(
            "/api/knowledge/collection/search_knowledge", body
        )

        data = result.get("data", {})
        result_list = data.get("result_list", [])

        return {
            "total": len(result_list),
            "results": [
                {
                    "content": item.get("content", ""),
                    "score": item.get("score", 0),
                    "doc_id": item.get("doc_id", ""),
                    "doc_name": item.get("doc_name", ""),
                    "chunk_id": item.get("chunk_id", ""),
                }
                for item in result_list
            ],
        }


# 单例
knowledge_service = KnowledgeService()
