"""
RAG service based on Volcano Engine Knowledge Base API
"""

import re
import asyncio
import time as _time
import logging
import httpx
from collections import OrderedDict
from app.config import settings
from app.services.signer import Signer
from app.services.http_client import http_client
from app.services.llm_client import get_ark_client, get_endpoint, get_llm_semaphore

logger = logging.getLogger(__name__)


class _TTLCache:
    """Simple TTL in-memory cache (sufficient for async scenarios)"""

    def __init__(self, maxsize: int = 128, ttl: int = 300):
        self._cache: OrderedDict = OrderedDict()
        self._maxsize = maxsize
        self._ttl = ttl

    def get(self, key: str):
        """Get from cache, return None if expired"""
        if key not in self._cache:
            return None
        value, ts = self._cache[key]
        if _time.time() - ts > self._ttl:
            del self._cache[key]
            return None
        # Move to end (LRU)
        self._cache.move_to_end(key)
        return value

    def set(self, key: str, value):
        """Set cache"""
        if key in self._cache:
            self._cache.move_to_end(key)
        self._cache[key] = (value, _time.time())
        # Evict oldest entries
        while len(self._cache) > self._maxsize:
            self._cache.popitem(last=False)

# Query understanding prompt
_QUERY_UNDERSTAND_PROMPT = """You are a search query optimizer. Based on the conversation history, analyze the user's latest question and output the result in JSON format.

## Output Format (strict JSON, no other content)
{"query": "rewritten search query", "intent": "intent category"}
"""

# Regex to extract image URLs from text
_IMAGE_URL_PATTERN = re.compile(
    r'https?://[^\s\'"<>)]+?\.(?:jpg|jpeg|png|gif|webp|bmp|svg)(?:\?[^\s\'"<>)]*)?',
    re.IGNORECASE,
)

# Re-ranking prompt
_RERANK_PROMPT = """
## Scoring Rules
- 10: Directly answers the user's question, content fully matches
- 7-9: Highly relevant, contains core information the user needs
- 4-6: Partially relevant, some content useful but not precise
- 1-3: Weakly relevant, only a keyword matches but topic is off
- 0: Completely irrelevant

## Output Format (strict JSON array, no other content)
[{"index": 0, "score": 8}, {"index": 1, "score": 3}, ...]

Where index is the document number (0-based), score is an integer 0-10."""


class RagService:
    def __init__(self):
        self.ak = settings.VOLC_AK
        self.sk = settings.VOLC_SK
        self.collection_name = settings.KB_COLLECTION_NAME
        self.project_name = settings.KB_PROJECT_NAME
        self.account_id = settings.VOLC_ACCOUNT_ID

        # RAG result cache
        self._cache = _TTLCache(maxsize=128, ttl=300)
        # Query rewrite cache
        self._query_cache = _TTLCache(maxsize=64, ttl=600)

        self.host = "api-knowledgebase.mlp.cn-beijing.volces.com"
        self.region = "cn-north-1"
        self.service = "air"

    @staticmethod
    def _extract_metadata(item: dict) -> dict:
        """Extract structured metadata fields from RAG retrieval result item"""
        meta = {}
        for field in ('type', 'education', 'region', 'city', 'background', 'salary', 'tags'):
            val = item.get(field, '')
            if val and isinstance(val, str) and val.strip():
                meta[field] = val.strip()

        raw_urls = item.get('image_urls', '')
        if raw_urls and isinstance(raw_urls, str):
            meta['image_urls'] = [u.strip() for u in raw_urls.split('|') if u.strip().startswith('http')]
        else:
            meta['image_urls'] = []

        return meta

    @staticmethod
    def _extract_image_urls(result_list: list) -> list[str]:
        """Extract image URLs from RAG retrieval results"""
        seen = set()
        urls = []

        for item in result_list:
            raw_urls = item.get('image_urls', '')
            if raw_urls and isinstance(raw_urls, str):
                for u in raw_urls.split('|'):
                    u = u.strip()
                    if u.startswith('http') and u not in seen:
                        seen.add(u)
                        urls.append(u)

            for field in ("attachment_url", "image_url", "img_url"):
                val = item.get(field)
                if val and isinstance(val, str) and val.startswith("http") and val not in seen:
                    seen.add(val)
                    urls.append(val)

            content = item.get("content", "")
            for match in _IMAGE_URL_PATTERN.finditer(content):
                url = match.group(0)
                if url in seen:
                    continue
                seen.add(url)
                urls.append(url)

        return urls

    # Education group mapping (same group considered matched)
    _EDU_GROUPS = {
        "",
    }

    _EDU_PATTERN = re.compile(
        r""
    )

    @classmethod
    def _filter_results_by_education(cls, result_list: list, user_edu: str) -> tuple[list, list]:
        """Filter results by education"""
        user_group = cls._EDU_GROUPS.get(user_edu, user_edu)

        matched = []
        mismatched = []

        for item in result_list:
            meta_edu = item.get('education', '').strip()
            if meta_edu:
                meta_group = cls._EDU_GROUPS.get(meta_edu, meta_edu)
                if meta_group == user_group:
                    matched.append(item)
                else:
                    mismatched.append(item)
                continue

            content = item.get("content", "")
            found_edus = set(cls._EDU_PATTERN.findall(content))

            if not found_edus:
                matched.append(item)
                continue

            found_groups = {cls._EDU_GROUPS.get(e, e) for e in found_edus}
            if user_group in found_groups:
                matched.append(item)
            else:
                mismatched.append(item)

        return matched, mismatched

    # ====== Fast intent analysis (pure rules, zero LLM latency) ======

    # Context-dependent patterns
    _CONTEXT_DEPENDENT = re.compile(
        r"",
    )

    # Direct intent rules: (keyword regex, intent label, supplementary search terms)
    _FAST_RULES: list[tuple[re.Pattern, str, str]] = [
        (re.compile(r""),
         "pricing", ""),
        (re.compile(r""),
         "policy", ""),
        (re.compile(r""),
         "case_study", ""),
        (re.compile(r""),
         "career", ""),
        (re.compile(r""),
         "course_info", ""),
        (re.compile(r""),
         "learning", ""),
        (re.compile(r""),
         "background", ""),
        (re.compile(r""),
         "background", ""),
        (re.compile(r"", re.IGNORECASE),
         "greeting", ""),
    ]

    _AUTO_IMAGE_INTENTS = {"case_study", "career", "background", "learning"}
    _EXPLICIT_IMAGE_REQUEST = re.compile(r"")

    @staticmethod
    def _should_extract_images(intent: str, query: str) -> bool:
        """Determine whether to extract images this round"""
        if intent in RagService._AUTO_IMAGE_INTENTS:
            return True
        return bool(RagService._EXPLICIT_IMAGE_REQUEST.search(query or ""))

    @staticmethod
    def _try_fast_understand(query: str, has_context: bool) -> tuple[str, str] | None:
        """Fast intent analysis (pure rules, zero LLM latency)"""
        q = query.strip()

        if has_context:
            if RagService._CONTEXT_DEPENDENT.search(q):
                return None
            if len(q) <= 6:
                return None
            matched_intents = set()
            for pattern, intent, _ in RagService._FAST_RULES:
                if pattern.search(q):
                    matched_intents.add(intent)
            if len(matched_intents) > 1:
                return None

        for pattern, intent, supplement in RagService._FAST_RULES:
            if pattern.search(q):
                if intent == "greeting":
                    return q, "greeting"
                enriched = f"{q} {supplement}".strip()
                return enriched, intent

        return None

    async def _understand_query(self, query: str, chat_history: list[dict] = None) -> tuple[str, str]:
        """Query understanding: rewrite + intent classification"""
        context_text = ""
        has_context = False
        if chat_history:
            recent = chat_history[-6:]
            lines = []
            for msg in recent:
                role_label = "User" if msg.get("role") == "user" else "AI"
                content = msg.get("content", "")
                if isinstance(content, str) and content.strip():
                    lines.append(f"{role_label}: {content[:100]}")
            if lines:
                context_text = "\n".join(lines)
                has_context = True

        if not has_context:
            cached = self._query_cache.get(query)
            if cached is not None:
                logger.info(f"[RAG] Query rewrite cache hit: '{query}' -> {cached}")
                return cached

        fast_result = self._try_fast_understand(query, has_context)
        if fast_result is not None:
            logger.info(
                f"[RAG] Fast intent: '{query}' -> query='{fast_result[0]}', "
                f"intent={fast_result[1]} (skip LLM)"
            )
            if not has_context:
                self._query_cache.set(query, fast_result)
            return fast_result

        if len(query.strip()) <= 4 and not has_context:
            return query, "greeting"

        client = get_ark_client()
        if not client:
            return query, "unknown"

        try:
            if has_context:
                user_content = f"## Conversation History\n{context_text}\n\n## Latest User Question\n{query}"
                try:
                    from app.services.entity_tracker import EntityTracker
                    entities = EntityTracker.extract(chat_history)
                    entity_text = EntityTracker.format_for_rag(entities)
                    if entity_text:
                        user_content += f"\n\n## {entity_text}"
                except Exception:
                    pass
            else:
                user_content = query

            async with get_llm_semaphore():
                response = await client.chat.completions.create(
                    model=get_endpoint(),
                    messages=[
                        {"role": "system", "content": _QUERY_UNDERSTAND_PROMPT},
                        {"role": "user", "content": user_content},
                    ],
                    temperature=0,
                    max_tokens=150,
                )
            raw = response.choices[0].message.content.strip()

            import json as _json
            if raw.startswith("```"):
                raw = re.sub(r"```(?:json)?\n?", "", raw).rstrip("`").strip()

            parsed = _json.loads(raw)
            rewritten = parsed.get("query", query)
            intent = parsed.get("intent", "unknown")

            if rewritten and len(rewritten) >= 2:
                logger.info(
                    f"[RAG] Query understand: '{query}' -> query='{rewritten}', intent={intent}"
                )
                result = (rewritten, intent)
                if not has_context:
                    self._query_cache.set(query, result)
                return result
        except Exception as e:
            logger.warning(f"[RAG] Query understand failed, use original: {e}")

        return query, "unknown"

    @staticmethod
    def _filter_by_relevance(result_list: list, query: str, intent: str) -> list:
        """Filter results by relevance score"""
        _INTENT_THRESHOLDS = {
            "greeting": 0.0,
            "case_study": 0.20,
            "pricing": 0.35,
            "policy": 0.35,
            "course_info": 0.25,
            "career": 0.20,
            "learning": 0.25,
            "background": 0.22,
        }

        threshold = _INTENT_THRESHOLDS.get(intent, 0.20)

        if intent == "greeting":
            return []

        filtered = []
        for item in result_list:
            score = item.get("score", 0)
            if score >= threshold:
                filtered.append(item)
            else:
                logger.debug(
                    f"[RAG] Filter low relevance: score={score:.3f} < {threshold} "
                    f"(intent={intent}), content={item.get('content', '')[:50]}..."
                )

        return filtered

    # City -> region mapping (for fallback search)
    _CITY_TO_REGION = {
        "": "",
    }

    @staticmethod
    def _build_fallback_query(search_query: str, intent: str) -> str | None:
        """Build fallback query"""
        if intent not in ("case_study", "career"):
            return None

        for city, region in RagService._CITY_TO_REGION.items():
            if city in search_query:
                if region:
                    fallback = search_query.replace(city, region)
                else:
                    fallback = search_query.replace(city, "").strip()
                if fallback and fallback != search_query:
                    return fallback
        return None

    async def _rerank(self, query: str, candidates: list, top_k: int = 3) -> list:
        """LLM Re-ranking"""
        if len(candidates) <= top_k:
            return candidates

        client = get_ark_client()
        if not client:
            logger.warning("[RAG] Re-rank: LLM client unavailable, skip")
            return candidates[:top_k]

        try:
            doc_summaries = []
            for i, item in enumerate(candidates):
                content = item.get("content", "")[:200]
                doc_summaries.append(f"[{i}] {content}")
            docs_text = "\n\n".join(doc_summaries)

            user_content = f"User question: {query}\n\nCandidate docs:\n{docs_text}"

            async with get_llm_semaphore():
                response = await client.chat.completions.create(
                    model=get_endpoint(),
                    messages=[
                        {"role": "system", "content": _RERANK_PROMPT},
                        {"role": "user", "content": user_content},
                    ],
                    temperature=0,
                    max_tokens=200,
                )
            raw = response.choices[0].message.content.strip()

            import json as _json
            if raw.startswith("```"):
                raw = re.sub(r"```(?:json)?\n?", "", raw).rstrip("`").strip()

            scores = _json.loads(raw)

            scored_items = []
            for s in scores:
                idx = s.get("index", -1)
                llm_score = s.get("score", 0)
                if 0 <= idx < len(candidates):
                    scored_items.append((idx, llm_score))

            scored_items.sort(key=lambda x: x[1], reverse=True)

            _RERANK_MIN_SCORE = 4
            reranked = []
            dropped = 0
            for idx, llm_score in scored_items[:top_k]:
                if llm_score < _RERANK_MIN_SCORE:
                    dropped += 1
                    logger.debug(
                        f"[RAG] Re-rank: [{idx}] score={llm_score}/10 < {_RERANK_MIN_SCORE}, dropped"
                    )
                    continue
                item = candidates[idx]
                item["rerank_score"] = llm_score
                reranked.append(item)
                logger.debug(
                    f"[RAG] Re-rank: [{idx}] score={llm_score}/10, "
                    f"content={item.get('content', '')[:50]}..."
                )

            if reranked:
                logger.info(
                    f"[RAG] Re-rank: {len(candidates)}->{len(reranked)} | "
                    f"top_scores={[s[1] for s in scored_items[:top_k]]} | "
                    f"dropped={dropped}"
                )
                return reranked
            else:
                logger.info(f"[RAG] Re-rank: all low score, return empty")
                return []

        except Exception as e:
            logger.warning(f"[RAG] Re-rank failed: {e}")

        return candidates[:top_k]

    async def retrieve(self, query: str, user_id: str = None, session_id: str = None, chat_history: list[dict] = None, entities: dict = None) -> tuple[str, list[str], dict]:
        """Retrieve from knowledge base"""
        import time
        t_start = time.time()
        _perf = {}

        if not self.ak or not self.sk or not self.account_id:
            logger.warning("RAG config incomplete, skip retrieval")
            return "", [], {}

        cache_key = f"{query}|{hash(str(chat_history[-2:]) if chat_history else '')}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            logger.info(f"[RAG] Cache hit: '{query}' ({int((time.time() - t_start) * 1000)}ms)")
            return cached

        import json as _json
        path = "/api/knowledge/collection/search_knowledge"
        headers = {
            "Host": self.host,
            "Content-Type": "application/json",
            "V-Account-Id": self.account_id,
        }
        url = f"http://{self.host}{path}"

        has_context_for_fast = False
        if chat_history:
            for msg in chat_history[-6:]:
                content = msg.get("content", "") if isinstance(msg, dict) else ""
                if isinstance(content, str) and content.strip():
                    has_context_for_fast = True
                    break

        fast_result = self._try_fast_understand(query, has_context_for_fast)
        if fast_result is not None:
            search_query, intent = fast_result
            query_latency_ms = 0
            _perf["query_understand"] = 0
            if intent == "greeting":
                logger.info(f"[RAG] Greeting intent, skip retrieval: '{query}'")
                asyncio.create_task(self._save_log(
                    original_query=query, rewritten_query=search_query, intent=intent,
                    result_count=0, filtered_count=0, top_score=None, results_json=[],
                    latency_ms=int((time.time() - t_start) * 1000),
                    query_latency_ms=query_latency_ms,
                    user_id=user_id, session_id=session_id,
                ))
                return "", [], {"intent": intent, "cache_hit": False}

            t_main_search = time.time()
            result_list = await self._search_kb(search_query, path, headers, url)
            _perf["main_search"] = int((time.time() - t_main_search) * 1000)
            t_parallel_end = time.time()
            logger.info(
                f"[RAG] Fast intent hit: '{query}' -> '{search_query}' ({_perf['main_search']}ms)"
            )
        else:
            # Query understanding + KB main search: parallel
            t_parallel_start = time.time()
            (search_query, intent), raw_result_list = await asyncio.gather(
                self._understand_query(query, chat_history=chat_history),
                self._search_kb(query, path, headers, url),
            )
            t_parallel_end = time.time()
            parallel_ms = int((t_parallel_end - t_parallel_start) * 1000)
            _perf['parallel_understand+kb'] = parallel_ms

            if intent == "greeting":
                logger.info(f"[RAG] Greeting intent, skip retrieval: '{query}'")
                asyncio.create_task(self._save_log(
                    original_query=query, rewritten_query=search_query, intent=intent,
                    result_count=0, filtered_count=0, top_score=None, results_json=[],
                    latency_ms=int((time.time() - t_start) * 1000),
                    query_latency_ms=parallel_ms,
                    user_id=user_id, session_id=session_id,
                ))
                return "", [], {"intent": intent, "cache_hit": False}

            if search_query != query:
                t_research = time.time()
                result_list = await self._search_kb(search_query, path, headers, url)
                research_ms = int((time.time() - t_research) * 1000)
                _perf['kb_research'] = research_ms
                logger.info(
                    f"[RAG] Query rewritten, re-search: '{query}' -> '{search_query}' ({research_ms}ms)"
                )
            else:
                result_list = raw_result_list
                logger.info(f"[RAG] Query not rewritten, use prefetch result")

            query_latency_ms = parallel_ms

        try:
            filtered_results = self._filter_by_relevance(result_list, query, intent)
            t_filter = time.time()
            _perf['filter'] = int((t_filter - t_parallel_end) * 1000)

            reranked = False
            if len(filtered_results) > 3:
                filtered_results = sorted(
                    filtered_results, key=lambda x: x.get("score", 0), reverse=True
                )[:3]
            t_rerank = time.time()

            contents = [
                item.get("content", "")
                for item in filtered_results
                if item.get("content")
            ]

            user_edu = (entities or {}).get("education")
            edu_mismatch_info = None

            if intent in ("case_study", "career", "background") and user_edu:
                edu_matched, edu_mismatched = self._filter_results_by_education(
                    result_list, user_edu
                )
                if edu_matched and any(self._extract_image_urls([item]) for item in edu_matched):
                    image_urls = self._extract_image_urls(edu_matched)
                    logger.info(
                        f"[RAG] Edu filter: user={user_edu}, "
                        f"matched={len(edu_matched)}, mismatched={len(edu_mismatched)}, "
                        f"images={len(image_urls)}"
                    )
                elif edu_mismatched and not edu_matched:
                    image_urls = []
                    mismatched_edus = set()
                    for item in edu_mismatched:
                        mismatched_edus.update(self._EDU_PATTERN.findall(item.get("content", "")))

                    edu_group = self._EDU_GROUPS.get(user_edu, user_edu)
                    edu_fallback_query = f"{edu_group}"
                    logger.info(
                        f"[RAG] Edu mismatch, fallback search: '{edu_fallback_query}'"
                    )
                    t_edu_fb = time.time()
                    try:
                        edu_fb_body = {
                            "project": self.project_name,
                            "name": self.collection_name,
                            "query": edu_fallback_query,
                            "limit": 4,
                            "pre_processing": {
                                "need_instruction": True,
                                "return_token_usage": True,
                                "messages": [{"role": "user", "content": edu_fallback_query}],
                            },
                            "post_processing": {"get_attachment_link": True},
                        }
                        edu_fb_bytes = _json.dumps(edu_fb_body).encode("utf-8")
                        edu_fb_request = {
                            "method": "POST", "path": path,
                            "headers": dict(headers), "body": edu_fb_body, "params": {},
                        }
                        edu_fb_signer = Signer(edu_fb_request, service=self.service, region=self.region)
                        edu_fb_signer.add_authorization({"accessKeyId": self.ak, "secretKey": self.sk})
                        edu_fb_resp = await http_client.post(
                            url, headers=edu_fb_request["headers"],
                            content=edu_fb_bytes, timeout=8.0,
                        )
                        if edu_fb_resp.status_code == 200:
                            edu_fb_data = edu_fb_resp.json()
                            edu_fb_results = edu_fb_data.get("data", {}).get("result_list", [])
                            edu_fb_matched, _ = self._filter_results_by_education(
                                edu_fb_results, user_edu
                            )
                            if edu_fb_matched:
                                image_urls = self._extract_image_urls(edu_fb_matched)
                                for fb_item in edu_fb_matched:
                                    fb_content = fb_item.get("content", "")
                                    if fb_content and fb_content not in contents:
                                        contents.append(fb_content)
                                logger.info(
                                    f"[RAG] Edu fallback hit: {len(edu_fb_matched)} matched, "
                                    f"{len(image_urls)} images"
                                )
                                edu_mismatch_info = None
                            else:
                                logger.info(
                                    f"[RAG] Edu fallback no match"
                                )
                    except Exception as edu_fb_e:
                        logger.warning(f"[RAG] Edu fallback failed: {edu_fb_e}")
                    _perf['edu_fallback'] = int((time.time() - t_edu_fb) * 1000)

                    if edu_mismatch_info is None and not image_urls:
                        edu_mismatch_info = {
                            "user_edu": user_edu,
                            "rag_edus": list(mismatched_edus),
                        }

                    if edu_mismatch_info:
                        logger.warning(
                            f"[RAG] Edu final mismatch: user={user_edu}, "
                            f"rag={mismatched_edus}"
                        )
                else:
                    if edu_mismatched:
                        image_urls = self._extract_image_urls(edu_matched)
                        logger.info(
                            f"[RAG] Edu filter: matched no image, "
                            f"filter out {len(edu_mismatched)} mismatched"
                        )
                    else:
                        image_urls = self._extract_image_urls(result_list) if intent == "case_study" else self._extract_image_urls(filtered_results)
            elif intent in ("case_study", "career", "background", "learning"):
                image_urls = self._extract_image_urls(result_list)
            elif self._should_extract_images(intent, query):
                image_urls = self._extract_image_urls(filtered_results)
            else:
                image_urls = []

            # Supplementary search (poster + video) - parallel
            _VIDEO_MARKER = "["
            has_video_in_contents = any(_VIDEO_MARKER in c for c in contents)
            need_poster = intent in ("case_study", "career") and not image_urls
            _video_keywords: tuple = ()
            _user_mentions_video = any(kw in query for kw in _video_keywords)
            need_video = (
                not has_video_in_contents
                and bool(contents)
                and _user_mentions_video
            )

            async def _poster_search() -> tuple[list, list]:
                """Poster supplementary search"""
                try:
                    poster_query = ""
                    poster_body = {
                        "project": self.project_name,
                        "name": self.collection_name,
                        "query": poster_query,
                        "limit": 4,
                        "pre_processing": {
                            "need_instruction": True,
                            "return_token_usage": True,
                            "messages": [{"role": "user", "content": poster_query}],
                        },
                        "post_processing": {"get_attachment_link": True},
                    }
                    poster_body_bytes = _json.dumps(poster_body).encode("utf-8")
                    poster_request_data = {
                        "method": "POST", "path": path,
                        "headers": dict(headers), "body": poster_body, "params": {},
                    }
                    poster_signer = Signer(poster_request_data, service=self.service, region=self.region)
                    poster_signer.add_authorization({"accessKeyId": self.ak, "secretKey": self.sk})
                    poster_resp = await http_client.post(
                        url, headers=poster_request_data["headers"],
                        content=poster_body_bytes, timeout=8.0,
                    )
                    if poster_resp.status_code == 200:
                        poster_data = poster_resp.json()
                        poster_results = poster_data.get("data", {}).get("result_list", [])
                        poster_images = self._extract_image_urls(poster_results)
                        if poster_images:
                            extra = [pr.get("content", "") for pr in poster_results if pr.get("content")]
                            return poster_images, extra
                except Exception as e:
                    logger.warning(f"[RAG] Poster search failed: {e}")
                return [], []

            async def _video_search() -> list:
                """Video supplementary search"""
                try:
                    video_query = f"{search_query}"
                    video_body = {
                        "project": self.project_name,
                        "name": self.collection_name,
                        "query": video_query,
                        "limit": 3,
                        "pre_processing": {
                            "need_instruction": True,
                            "return_token_usage": True,
                            "messages": [{"role": "user", "content": video_query}],
                        },
                        "post_processing": {"get_attachment_link": True},
                    }
                    video_body_bytes = _json.dumps(video_body).encode("utf-8")
                    video_request_data = {
                        "method": "POST", "path": path,
                        "headers": dict(headers), "body": video_body, "params": {},
                    }
                    video_signer = Signer(video_request_data, service=self.service, region=self.region)
                    video_signer.add_authorization({"accessKeyId": self.ak, "secretKey": self.sk})
                    video_resp = await http_client.post(
                        url, headers=video_request_data["headers"],
                        content=video_body_bytes, timeout=8.0,
                    )
                    if video_resp.status_code == 200:
                        video_data = video_resp.json()
                        video_results = video_data.get("data", {}).get("result_list", [])
                        return [
                            vr.get("content", "") for vr in video_results
                            if _VIDEO_MARKER in vr.get("content", "")
                        ]
                except Exception as e:
                    logger.warning(f"[RAG] Video search failed: {e}")
                return []

            if need_poster or need_video:
                t_supplement = time.time()
                if need_poster and need_video:
                    (poster_imgs, poster_ctns), video_ctns = await asyncio.gather(
                        _poster_search(), _video_search()
                    )
                elif need_poster:
                    poster_imgs, poster_ctns = await _poster_search()
                    video_ctns = []
                else:
                    poster_imgs, poster_ctns = [], []
                    video_ctns = await _video_search()

                if poster_imgs:
                    image_urls = poster_imgs
                    for pc in poster_ctns:
                        if pc and pc not in contents:
                            contents.append(pc)
                    logger.info(
                        f"[RAG] Poster search hit: {len(poster_imgs)} images, "
                        f"{len(poster_ctns)} contents"
                    )

                if video_ctns:
                    for vc in video_ctns:
                        if vc and vc not in contents:
                            contents.append(vc)
                    logger.info(
                        f"[RAG] Video search hit: {len(video_ctns)} videos"
                    )

                supplement_ms = int((time.time() - t_supplement) * 1000)
                _perf['supplement_parallel'] = supplement_ms
                if need_poster and need_video:
                    logger.info(f"[RAG] Poster+video parallel: {supplement_ms}ms")

            has_video_in_contents = any(_VIDEO_MARKER in c for c in contents)

            t_end = time.time()
            total_latency_ms = int((t_end - t_start) * 1000)
            rerank_ms = int((t_rerank - t_filter) * 1000) if reranked else 0

            log_results = [
                {
                    "content": item.get("content", "")[:200],
                    "score": item.get("score", 0),
                    "rerank_score": item.get("rerank_score"),
                }
                for item in result_list
            ]
            top_score = max((r["score"] for r in log_results), default=None)

            pre_rerank_count = len(filtered_results)
            rerank_label = f"{rerank_ms}ms" if reranked else "skip"

            perf_parts = [f"{k}={v}ms" for k, v in _perf.items()]
            perf_str = " | ".join(perf_parts)
            logger.info(
                f"[RAG] Total={total_latency_ms}ms | "
                f"intent={intent} | query='{search_query}' | "
                f"raw={len(result_list)} | filtered={pre_rerank_count} | "
                f"rerank={rerank_label} | "
                f"final={len(filtered_results)} | top_score={top_score} | "
                f"images={len(image_urls)} | video={'yes' if has_video_in_contents else 'no'}\n"
                f"  [RAG perf] {perf_str}"
            )

            asyncio.create_task(self._save_log(
                original_query=query, rewritten_query=search_query, intent=intent,
                result_count=len(result_list), filtered_count=len(filtered_results),
                top_score=top_score, results_json=log_results,
                latency_ms=total_latency_ms, query_latency_ms=query_latency_ms,
                user_id=user_id, session_id=session_id,
            ))

            if not contents:
                fallback_query = self._build_fallback_query(search_query, intent)
                if fallback_query:
                    logger.info(
                        f"[RAG] Fallback search: '{search_query}' -> '{fallback_query}' (intent={intent})"
                    )
                    fallback_body = {
                        "project": self.project_name,
                        "name": self.collection_name,
                        "query": fallback_query,
                        "limit": 6,
                        "pre_processing": {
                            "need_instruction": True,
                            "return_token_usage": True,
                            "messages": [{"role": "user", "content": fallback_query}],
                        },
                        "post_processing": {"get_attachment_link": True},
                    }
                    try:
                        fb_body_bytes = _json.dumps(fallback_body).encode("utf-8")
                        fb_request_data = {
                            "method": "POST", "path": path,
                            "headers": dict(headers), "body": fallback_body, "params": {},
                        }
                        fb_signer = Signer(fb_request_data, service=self.service, region=self.region)
                        fb_signer.add_authorization({"accessKeyId": self.ak, "secretKey": self.sk})

                        fb_resp = await http_client.post(
                            url, headers=fb_request_data["headers"],
                            content=fb_body_bytes, timeout=10.0,
                        )
                        if fb_resp.status_code == 200:
                            fb_data = fb_resp.json()
                            fb_result_list = fb_data.get("data", {}).get("result_list", [])
                            fb_filtered = self._filter_by_relevance(fb_result_list, fallback_query, intent)

                            if fb_filtered:
                                if len(fb_filtered) > 3:
                                    fb_filtered = await self._rerank(fallback_query, fb_filtered, top_k=3)
                                fb_contents = [item.get("content", "") for item in fb_filtered if item.get("content")]
                                fb_images = self._extract_image_urls(fb_result_list) if intent == "case_study" else self._extract_image_urls(fb_filtered)

                                if fb_contents:
                                    logger.info(
                                        f"[RAG] Fallback hit: {len(fb_contents)} contents, {len(fb_images)} images"
                                    )
                                    context_text = "\n\n".join(fb_contents)
                                    image_urls = fb_images or image_urls
                                    _city_name = ""
                                    for c in self._CITY_TO_REGION:
                                        if c in search_query:
                                            _city_name = c
                                            break
                                    if _city_name:
                                        context_text += (
                                            f"\n\nNote: above are cases from regions close to {_city_name}."
                                        )

                                    fb_top_score = max((item.get("score", 0) for item in fb_result_list), default=None)
                                    metadata = {
                                        "intent": intent, "top_score": fb_top_score,
                                        "result_count": len(fb_filtered), "reranked": len(fb_filtered) > 3,
                                        "avg_rerank_score": None, "fallback": True,
                                        "latency_ms": int((time.time() - t_start) * 1000),
                                        "perf": dict(_perf),
                                        "image_count": len(image_urls),
                                        "has_video": any(_VIDEO_MARKER in c for c in fb_contents),
                                    }
                                    result = (context_text, image_urls, metadata)
                                    self._cache.set(cache_key, result)
                                    return result
                    except Exception as fb_e:
                        logger.warning(f"[RAG] Fallback search failed: {fb_e}")

                logger.info(f"[RAG] No match after rerank (intent={intent})")
                return "", image_urls, {
                    "intent": intent,
                    "top_score": top_score,
                    "latency_ms": int((time.time() - t_start) * 1000),
                    "perf": dict(_perf),
                    "image_count": len(image_urls),
                    "has_video": has_video_in_contents,
                }

            context_text = "\n\n".join(contents)

            avg_rerank = None
            if reranked:
                rerank_scores = [item.get("rerank_score", 0) for item in filtered_results if item.get("rerank_score") is not None]
                avg_rerank = sum(rerank_scores) / len(rerank_scores) if rerank_scores else None

            metadata = {
                "intent": intent,
                "top_score": top_score,
                "result_count": len(filtered_results),
                "reranked": reranked,
                "avg_rerank_score": avg_rerank,
                "latency_ms": total_latency_ms,
                "perf": dict(_perf),
                "image_count": len(image_urls),
                "has_video": has_video_in_contents,
            }
            if edu_mismatch_info:
                metadata["edu_mismatch"] = edu_mismatch_info

            result = (context_text, image_urls, metadata)

            if context_text:
                self._cache.set(cache_key, result)

            return result

        except Exception as e:
            logger.error(f"RAG error: {e} | latency={time.time() - t_start:.2f}s")
            return "", [], {}

    async def _search_kb(self, query: str, path: str, headers: dict, url: str, limit: int = 6) -> list:
        """Knowledge base search helper: sign + HTTP POST + parse results"""
        import json as _json
        body = {
            "project": self.project_name,
            "name": self.collection_name,
            "query": query,
            "limit": limit,
            "pre_processing": {
                "need_instruction": True,
                "return_token_usage": True,
                "messages": [{"role": "user", "content": query}],
            },
            "post_processing": {"get_attachment_link": True},
        }
        request_data = {
            "method": "POST",
            "path": path,
            "headers": dict(headers),
            "body": body,
            "params": {},
        }
        try:
            body_bytes = _json.dumps(body).encode("utf-8")
            signer = Signer(request_data, service=self.service, region=self.region)
            signer.add_authorization({"accessKeyId": self.ak, "secretKey": self.sk})
            resp = await http_client.post(
                url,
                headers=request_data["headers"],
                content=body_bytes,
                timeout=10.0,
            )
            if resp.status_code != 200:
                logger.error(f"RAG KB search failed: {resp.status_code}")
                return []
            data = resp.json()
            return data.get("data", {}).get("result_list", [])
        except Exception as e:
            logger.error(f"RAG KB search error: {e}")
            return []

    @staticmethod
    async def _save_log(**kwargs):
        """Save RAG query log to db asynchronously (failure does not affect main flow)"""
        try:
            from app.models.user import get_session
            from app.models.rag_log import RagQueryLog

            session = get_session()
            if not session:
                return

            async with session as db:
                log = RagQueryLog(**kwargs)
                db.add(log)
                await db.commit()
        except Exception as e:
            logger.debug(f"[RAG] Log save failed: {e}")

    async def search_video(self, query: str) -> str | None:
        """Search video entries directly. Returns raw content string or None."""
        if not self.ak or not self.sk:
            return None
        try:
            path = "/api/knowledge/collection/search_knowledge"
            headers = {
                "Host": self.host,
                "Content-Type": "application/json",
                "V-Account-Id": self.account_id,
            }
            url = f"http://{self.host}{path}"
            video_query = f"{search_query}"
            results = await self._search_kb(video_query, path, headers, url, limit=3)
            _VIDEO_MARKER = "["
            for r in results:
                content = r.get("content", "")
                if _VIDEO_MARKER in content:
                    logger.info(f"[RAG] search_video hit: {content[:80]}...")
                    return content
            logger.info(f"[RAG] search_video no hit (query={query})")
        except Exception as e:
            logger.warning(f"[RAG] search_video error: {e}")
        return None


# Singleton
rag_service = RagService()
