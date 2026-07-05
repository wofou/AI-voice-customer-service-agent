"""
Admin 知识库管理路由
GET    /api/admin/knowledge/docs           — 文档列表
POST   /api/admin/knowledge/docs           — 添加文档（URL / 纯文本）
DELETE /api/admin/knowledge/docs/{doc_id}  — 删除文档
POST   /api/admin/knowledge/search-test    — 检索测试
"""

import logging
from fastapi import APIRouter, Query
from pydantic import BaseModel, Field
from typing import Optional

from app.services.knowledge_service import knowledge_service
from app.services.sanitizer import sanitize_text, sanitize_url, sanitize_html

logger = logging.getLogger(__name__)

router = APIRouter()


# ========== 请求模型 ==========

class AddDocRequest(BaseModel):
    """添加文档请求"""
    type: str = Field("url", description="添加方式: url / text")
    url: Optional[str] = Field(None, description="文档 URL（type=url 时必填）")
    content: Optional[str] = Field(None, description="纯文本内容（type=text 时必填）")
    doc_name: str = Field("", description="文档名称")


class SearchTestRequest(BaseModel):
    """检索测试请求"""
    query: str = Field(..., min_length=1, max_length=500, description="查询语句")
    limit: int = Field(5, ge=1, le=10, description="返回结果数量")


# ========== 路由 ==========

@router.get("/api/admin/knowledge/docs")
async def list_docs(
    offset: int = Query(0, ge=0, description="起始位置"),
    limit: int = Query(20, ge=1, le=100, description="每页数量"),
):
    """获取知识库文档列表"""
    try:
        result = await knowledge_service.list_docs(offset=offset, limit=limit)
        return {"success": True, "data": result}
    except Exception as e:
        logger.error(f"[KB Admin] 获取文档列表失败: {e}")
        return {"success": False, "error": str(e)}


@router.post("/api/admin/knowledge/docs")
async def add_doc(body: AddDocRequest):
    """添加文档到知识库（支持 URL 和纯文本两种方式）"""
    try:
        if body.type == "url":
            if not body.url:
                return {"success": False, "error": "URL 不能为空"}
            try:
                safe_url = sanitize_url(body.url)
            except ValueError as e:
                return {"success": False, "error": str(e)}
            result = await knowledge_service.add_doc_by_url(
                url=safe_url,
                doc_name=sanitize_text(body.doc_name, max_length=200),
            )
        elif body.type == "text":
            if not body.content:
                return {"success": False, "error": "文本内容不能为空"}
            if not body.doc_name:
                return {"success": False, "error": "纯文本方式必须提供文档名称"}
            result = await knowledge_service.add_doc_by_text(
                content=sanitize_html(body.content, max_length=50000),
                doc_name=sanitize_text(body.doc_name, max_length=200),
            )
        else:
            return {"success": False, "error": f"不支持的添加方式: {body.type}"}

        return {"success": True, "data": result}
    except Exception as e:
        logger.error(f"[KB Admin] 添加文档失败: {e}")
        return {"success": False, "error": str(e)}


@router.delete("/api/admin/knowledge/docs/{doc_id}")
async def delete_doc(doc_id: str):
    """删除知识库中的文档"""
    try:
        result = await knowledge_service.delete_doc(doc_id=doc_id)
        return {"success": True, "data": result}
    except Exception as e:
        logger.error(f"[KB Admin] 删除文档失败: {e}")
        return {"success": False, "error": str(e)}


@router.post("/api/admin/knowledge/search-test")
async def search_test(body: SearchTestRequest):
    """检索测试（输入查询词，预览命中的知识片段）"""
    try:
        result = await knowledge_service.search_test(
            query=body.query,
            limit=body.limit,
        )
        return {"success": True, "data": result}
    except Exception as e:
        logger.error(f"[KB Admin] 检索测试失败: {e}")
        return {"success": False, "error": str(e)}
