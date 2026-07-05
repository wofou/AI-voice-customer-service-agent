# AI助手 智能助手 — H5 语音对话系统

基于火山引擎 RTC + AIGC 的移动端 H5 智能语音对话应用，支持实时语音对话、文字输入、RAG 知识库检索、AI 视频回复（Function Calling）等功能。



## ✨ 功能特性

### 🎙️ AI 智能对话
- **实时语音对话** — 火山 RTC + ASR + TTS，全双工语音交互
- **文字消息输入** — 支持文字替代语音，兼顾静音场景
- **图片识别对话** — 双 Endpoint 路由，用户上传图片后自动走 Vision 模型分析
- **RAG 知识库检索** — 对话自动召回知识库文档，提升回答专业性
- **业务事实强覆盖 (Business Facts)** — 独立于 RAG 的内存缓存层，管理员可配置高优政策（如退款规则），强制注入 AI 上下文，杜绝幻觉
- **知识库图片穿透** — 自动识别知识库 Markdown 中的图片，通过 Function Calling `show_image` 投递给前端直接展示
- **AI 视频推荐** — Function Calling 推送视频卡片（点击直接播放）
- **推荐问题气泡** — AI 回答后自动生成下一步引导问题
- **Markdown 富文本渲染** — AI 回复支持加粗、列表、表格、代码块等格式（react-markdown + remark-gfm）
- **长期记忆系统** — 对话结束后 LLM 自动提取用户画像，下次对话注入个性化 System Prompt
- **长上下文管理** — 自动 Token 计数 + 滑动窗口截断，防止超出模型上下文限制
- **智能意图识别** — 轻量正则分类（闲聊/知识问答），闲聊跳过 RAG + 禁用工具降低延迟
- **多轮上下文感知** — 最近 2-3 轮对话拼接做 Query 理解，解决指代不明的追问
- **多轮实体追踪** — 纯规则零延迟从对话历史中提取，增强 RAG 检索和 Prompt 上下文
- **Pipeline 编排架构** — 对话处理拆分为 InputParser -> ContentGuard -> IntentClassifier -> EntityTracker -> RAGRetriever -> StrategyInjector -> StreamGenerator 七阶段管道
- **Pipeline 容错降级** — 每个 Stage 独立 try/except，单点故障自动降级不影响整链路
- **LLM 全局并发控制** — asyncio.Semaphore 限制 LLM API 并发数（默认 10），防止突增流量打爆 API 配额
- **内容安全护栏** — Prompt 注入检测 + 敏感话题拦截 + 竞品提及应对策略（纯正则零延迟，不调 LLM）
- **人工转接机制** — 用户说"转人工"时 AI 安抚后触发 transfer_to_human Function Calling，自动创建转接请求
- **多场景 AI 人设** — 后台可配置不同 AI 角色的 prompt / 头像 / 参数

### 👤 用户体系
- **手机号注册登录** — JWT 认证，72 小时免登录
- **个人资料编辑** — 头像上传 + 昵称修改
- **对话历史记录** — 会话持久化，登录后可回看
- **对话分享** — 生成分享链接，外部用户可只读查看完整对话记录
- **用户偏好存储** — 语速、音调、音量、音色、字幕开关等配置持久化，跨设备同步
- **积分签到系统** — 每日签到攒积分，兑换额外对话轮次
- **游客试用机制** — 未登录可免费对话 5 轮，引导注册

### 🌐 多语言 & 移动端体验
- **i18n 国际化** — 中/英文一键切换（i18next + react-i18next），语言偏好自动记忆
- **PWA 支持** — 添加到主屏幕、离线提示、Service Worker 缓存
- **手势交互** — 滑动删除会话、下拉加载更早的历史消息
- **键盘适配** — 移动端输入法弹出时布局自动适配（`visualViewport` + `100dvh`）

### 📊 运营工具
- **CRM 线索自动打标** — 对话结束后 LLM 分析意向，自动归类线索
- **CRM 跟进任务** — 高意向线索自动创建跟进提醒
- **人工转接工作台** — 转接请求列表（urgent 高亮）+ 统计面板 + 对话上下文查看 + 认领/解决操作
- **对话质量评分** — 自动分析用户满意度和 AI 回答质量
- **RAG 日志分析** — 记录每次检索的 query/意图/得分/耗时，数据驱动调优检索质量

### 🖥️ 管理后台
- **数据看板** — 用户数 / 对话数 / Token 用量一览
- **AI 人设配置** — 在线编辑 System Prompt、调整 temperature 等参数
- **关键事实管理** — 管理全局或针对特定意图的高优先级业务规则（增删改查），实时拦截覆盖 RAG 幻觉
- **知识库管理** — 文档新增 / 删除 / 检索测试
- **RAG 日志分析** — 检索质量看板，意图分布/得分分布/Bad Case 筛选
- **Token 用量监控** — 按日 / 按场景统计 LLM 消耗
- **人工转接工作台** — 转接请求列表、统计面板、对话上下文、认领/解决操作（30 秒自动刷新）
- **用户 / 反馈 / CRM** — 全链路运营管理

## 📐 系统架构

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              客户端层 (Client)                              │
│                                                                             │
│  ┌─── H5 用户端 (React 18 + TS) ───┐  ┌─── 管理后台 (React 19 + Antd) ──┐ │
│  │ Auth   │ Home   │ Chat           │  │ Dashboard    │ UserList          │ │
│  │ Profile│ ProfileEdit             │  │ Conversations│ AI Config         │ │
│  │ Messages       │ MessageDetail   │  │ Knowledge    │ TokenUsage        │ │
│  │ Checkin        │ Settings        │  │ Feedbacks    │ QualityAnalysis   │ │
│  │                                  │  │ BusinessFacts│ Login             │ │
│  │                                  │  │ CRM Leads/Tags/Tasks               │ │
│  │                                  │  │ HandoffList  │ RagAnalysis       │ │
│  │ RTC SDK ──→ 火山引擎云端         │  │              │                   │ │
│  │ (ASR → LLM → TTS → 语音播放)     │  │              │                   │ │
│  └──────────────────────────────────┘  └─────────────────────────────────-┘ │
└────────────────────────┬───────────────────────────────┬────────────────────┘
                         │ HTTPS                         │ HTTPS
┌────────────────────────▼───────────────────────────────▼────────────────────┐
│                          后端 API 层 (FastAPI + Uvicorn)                     │
│                                                                             │
│  中间件栈: CORS → XSS → RateLimit → CallbackAuth → AdminAuth → JWTAuth     │
│                                                                             │
│  ┌── 公共路由 ──────────────────┐  ┌── 管理路由 (/api/admin) ────────────┐  │
│  │ /getScenes    场景+Token签发 │  │ dashboard    数据看板               │  │
│  │ /proxy        RTC API 代理   │  │ users        用户管理               │  │
│  │ /api/callback LLM 回调      │  │ conversations 对话记录              │  │
│  │ /api/send_text 文本消息     │  │ feedbacks    反馈管理               │  │
│  │ /api/image_chat 图片聊天   │  │ ai_config    AI人设配置             │  │
│  │ /api/auth     认证(注册/登录)│  │ knowledge    知识库管理             │  │
│  │ /api/feedback 消息反馈      │  │ token_usage  Token用量统计          │  │
│  │ /api/history  聊天记录      │  │ analysis     对话质量分析           │  │
│  │ /health       健康检查      │  │ upload       TOS 图片上传           │  │
│  └──────────────────────────────┘  │ business_facts 关键事实管理         │  │
│                                     │ rag_logs     RAG 查询日志分析       │  │
│                                     │ crm_tags     CRM标签规则           │  │
│                                     │ crm_leads    CRM线索管理           │  │
│                                     │ crm_tasks    CRM任务管理           │  │
│                                     │ handoff      人工转接管理          │  │
│                                     └────────────────────────────────────┘  │
│  ┌── Pipeline 编排 ─────────────────────────────────────────────────────-┐  │
│  │ InputParser → ContentGuard → IntentClassifier → EntityTracker        │  │
│  │ → RAGRetriever → StrategyInjector → StreamGenerator (FunctionCall)   │  │
│  └───────────────────────────────────────────────────────────────────────┘  │
│  ┌── 服务层 ────────────────────────────────────────────────────────────-┐  │
│  │ llm_service     │ rag_service      │ auth_service   │ chat_service   │  │
│  │ llm_client      │ llm_utils        │ ai_config_svc  │ feedback_svc   │  │
│  │ pipeline         │ intent_classifier│ entity_tracker │ input_parser   │  │
│  │ stream_filter   │ usage_recorder   │ strategy_injctr│ sanitizer      │  │
│  │ knowledge_svc   │ token_usage_svc  │ quality_svc    │ token_service  │  │
│  │ crm_lead_svc    │ crm_tag_svc      │ crm_task_svc   │ crm_event_svc  │  │
│  │ memory_svc      │ points_svc       │ tos_service    │ preference_svc│  │
│  │ business_fact_svc│ handoff_service │ http_client    │                │  │
│  │ content_guard   │ rtc_api          │ signer         │                │  │
│  └───────────────────────────────────────────────────────────────────────┘  │
└────────────────────────┬───────────────────────────────┬────────────────────┘
                         │                               │
┌────────────────────────▼───────────┐  ┌────────────────▼────────────────────┐
│         数据层 (Data)               │  │        外部服务 (External)           │
│                                     │  │                                     │
│  PostgreSQL (阿里云 RDS Serverless) │  │  火山引擎 RTC   — 实时音视频         │
│  ├─ users / user_preferences       │  │  火山引擎方舟   — LLM 大模型         │
│  ├─ chat_sessions / chat_messages   │  │  火山引擎 RAG   — 知识库检索         │
│  ├─ ai_configs                      │  │  火山引擎 TOS   — 对象存储           │
│  ├─ business_facts                  │  │  火山引擎 ASR   — 语音识别           │
│  ├─ crm_leads / crm_tags / crm_tasks│  │  火山引擎 TTS   — 语音合成           │
│  ├─ handoff_requests                │  │  阿里云 SAE     — 容器部署           │
│  ├─ points_accounts / checkin       │  │  阿里云 OSS+CDN — 前端托管           │
│  ├─ user_memories                   │  │                                     │
│  ├─ rag_query_logs                  │  │                                     │
│  └─ token_usage                     │  │                                     │
└─────────────────────────────────────┘  └─────────────────────────────────────┘
```

## 🛠 技术栈

| 模块       | 技术选型                                                   |
| ---------- | ---------------------------------------------------------- |
| 前端       | React 18 + TypeScript + Vite 6 + Ant Design Mobile         |
| 国际化     | i18next + react-i18next + i18next-browser-languagedetector |
| PWA        | vite-plugin-pwa + Workbox                                  |
| 后端       | Python 3.11+ + FastAPI + Uvicorn                           |
| 实时音视频 | 火山引擎 RTC SDK (`@volcengine/rtc`)                       |
| 大模型     | 火山引擎方舟 Ark SDK（Doubao 文本 + Vision 图片双端点）    |
| 知识库     | 火山引擎知识库 RAG API                                     |
| 对象存储   | 火山引擎 TOS（视频/图片托管）                              |
| 部署平台   | 阿里云 SAE + OSS + CDN + NAT 网关                          |

## 📁 项目结构

```
ark_h5/
├── start_all.bat                # ⚡ 一键启动 3 个服务
├── start_backend.bat            # 后端启动脚本
├── start_frontend.bat           # 前端启动脚本
├── deploy.sh                    # 🚀 部署脚本
│
├── frontend/                    # H5 用户端（React 18 + TypeScript + Vite）
│   ├── src/
│   │   ├── pages/
│   │   │   ├── Home/            # 首页（场景选择）
│   │   │   ├── Chat/            # 对话主页面（语音+文字+字幕）
│   │   │   ├── Auth/            # 登录/注册
│   │   │   ├── Profile/         # 个人中心
│   │   │   ├── ProfileEdit/     # 资料编辑（头像+昵称）
│   │   │   ├── Settings/        # 偏好设置（语速/音色/字幕/语言切换）
│   │   │   ├── Messages/        # 消息列表（滑动删除）
│   │   │   ├── MessageDetail/   # 消息详情（分享按钮 + 下拉加载）
│   │   │   ├── SharedView/      # 公开分享页面（只读对话查看）
│   │   │   └── Checkin/         # 积分签到
│   │   ├── locales/             # 🌐 多语言资源
│   │   │   ├── zh.json          # 简体中文
│   │   │   ├── en.json          # English
│   │   │   └── index.ts         # i18next 初始化配置
│   │   ├── hooks/
│   │   │   ├── useRtc.ts        # RTC 引擎管理
│   │   │   ├── useAgent.ts      # AI Agent 启停
│   │   │   ├── useMessage.ts    # 二进制消息解析（字幕/状态/Function Call）
│   │   │   ├── useReconnect.ts  # 断线自动重连（指数退避）
│   │   │   ├── useSessionTimeout.ts  # 会话超时自动断开
│   │   │   └── usePermission.ts # 权限检测
│   │   ├── components/
│   │   │   ├── ChatMessages/    # 对话字幕列表（含 Markdown 渲染 + 图片占位优化）
│   │   │   ├── MarkdownRenderer/ # Markdown 富文本渲染器
│   │   │   ├── AiStatus/        # AI 状态动画
│   │   │   ├── VideoCard/       # 视频推荐卡片
│   │   │   ├── SuggestedQuestions/  # 推荐问题气泡
│   │   │   ├── LoginGate/       # 登录引导浮层
│   │   │   ├── BrandLogo/       # 品牌 Logo 组件
│   │   │   ├── BottomTabBar/    # 底部导航栏
│   │   │   ├── AppLayout/       # 全局布局
│   │   │   └── ErrorBoundary/   # 全局错误兜底
│   │   ├── store/               # Redux 状态管理（roomSlice / authSlice / preferenceSlice）
│   │   ├── api/                 # API 请求封装
│   │   ├── types/               # TypeScript 类型定义
│   │   ├── styles/              # 全局样式
│   │   └── utils/               # 工具函数（TLV 解析、日志等）
│   └── .env.production          # 生产环境变量
│
├── admin-frontend/              # 管理后台（React 19 + Ant Design Pro）
│   └── src/pages/
│       ├── Dashboard/           # 数据看板
│       ├── UserList/            # 用户管理
│       ├── ConversationList/    # 对话记录
│       ├── AiConfigList/Edit/   # AI 人设配置
│       ├── KnowledgeList/       # 知识库文档管理
│       ├── BusinessFacts/       # 关键事实管理（RAG 内容强制覆盖）
│       ├── RagAnalysis/         # 📊 RAG 查询日志分析（检索质量看板）
│       ├── FeedbackList/        # 反馈管理
│       ├── TokenUsageList/      # Token 用量统计
│       ├── QualityAnalysis/     # 对话质量分析
│       ├── CrmLeadList/         # CRM 线索管理
│       ├── CrmTagRuleList/      # CRM 标签规则
│       ├── CrmTaskList/         # CRM 跟进任务
│       ├── HandoffList/         # 🎧 人工转接工作台（统计面板+请求列表+对话详情+认领/解决）
│       └── Login/               # 管理员登录
│
├── backend/                     # 后端服务（FastAPI + Uvicorn）
│   ├── app/
│   │   ├── main.py              # 入口（路由前缀 + 生命周期管理）
│   │   ├── config.py            # 配置管理（pydantic-settings）
│   │   ├── models/
│   │   │   ├── user.py          # 用户 + init_db
│   │   │   ├── preference.py    # 用户偏好配置
│   │   │   ├── chat.py          # 会话 + 消息
│   │   │   ├── ai_config.py     # AI 人设配置
│   │   │   ├── points.py        # 积分账户 + 交易 + 签到
│   │   │   ├── memory.py        # 用户长期记忆
│   │   │   ├── crm.py           # CRM 线索 + 标签 + 任务
│   │   │   ├── handoff.py       # 🎧 人工转接请求（pending→claimed→resolved）
│   │   │   ├── business_fact.py # 关键业务事实
│   │   │   ├── rag_log.py       # RAG 查询日志
│   │   │   ├── token_usage.py   # Token 用量记录
│   │   │   └── schemas.py       # Pydantic 请求/响应模型
│   │   ├── routes/
│   │   │   ├── scenes.py        # 场景配置 + Token 签发
│   │   │   ├── proxy.py         # RTC OpenAPI 代理
│   │   │   ├── callback.py      # LLM 回调（Pipeline 编排）
│   │   │   ├── text_chat.py     # 文本消息发送
│   │   │   ├── image_chat.py    # 📷 图片聊天（Vision Endpoint 流式回答）
│   │   │   ├── auth.py          # 认证（注册/登录/资料）
│   │   │   ├── chat_history.py  # 会话持久化（含删除）
│   │   │   ├── share.py         # 🔗 对话分享（公开只读链接）
│   │   │   ├── feedback.py      # 消息反馈
│   │   │   ├── points.py        # 积分签到
│   │   │   ├── preferences.py   # 用户偏好设置
│   │   │   ├── upload_image.py  # 图片暂存（双步走上传）
│   │   │   └── admin/           # 管理后台路由（15 个模块）
│   │   │       ├── dashboard.py     # 数据看板
│   │   │       ├── users.py         # 用户管理
│   │   │       ├── conversations.py # 对话记录
│   │   │       ├── ai_config.py     # AI 人设配置
│   │   │       ├── knowledge.py     # 知识库管理
│   │   │       ├── business_facts.py # 关键事实管理
│   │   │       ├── rag_logs.py      # 📊 RAG 日志分析
│   │   │       ├── feedbacks.py     # 反馈管理
│   │   │       ├── token_usage.py   # Token 用量统计
│   │   │       ├── analysis.py      # 对话质量分析
│   │   │       ├── crm_tags.py      # CRM 标签规则
│   │   │       ├── crm_leads.py     # CRM 线索管理
│   │   │       ├── crm_tasks.py     # CRM 任务管理
│   │   │       └── handoff.py       # 🎧 人工转接管理
│   │   ├── services/
│   │   │   ├── pipeline.py      # 🔄 对话 Pipeline 编排器（7 阶段管道，含容错降级）
│   │   │   ├── input_parser.py  # Stage 1: 图片标记解析
│   │   │   ├── content_guard.py # 🛡️ Stage 1.5: 内容安全护栏（Prompt注入/敏感话题/竞品）
│   │   │   ├── intent_classifier.py # Stage 2: 意图分类（正则零延迟，含 human_handoff）
│   │   │   ├── entity_tracker.py # Stage 2.5: 多轮实体追踪（城市/课程/职业/学历）
│   │   │   ├── strategy_injector.py # Stage 4: RAG 上下文增强 + 策略注入
│   │   │   ├── stream_filter.py # Stage 5: FunctionCall 标记过滤状态机
│   │   │   ├── usage_recorder.py # Pipeline 公共用量记录
│   │   │   ├── llm_service.py   # LLM 流式对话（Function Calling + 记忆注入 + transfer_to_human）
│   │   │   ├── llm_client.py    # LLM 客户端统一工厂（AsyncArk 单例 + Semaphore 并发控制）
│   │   │   ├── llm_utils.py     # LLM 公共工具（JSON 提取等）
│   │   │   ├── rag_service.py   # RAG 知识库检索（Query 理解 + Re-ranking + 缓存）
│   │   │   ├── memory_service.py  # 长期记忆（提取+注入+管理）
│   │   │   ├── preference_service.py  # 用户偏好（语速/音色/字幕等）
│   │   │   ├── chat_service.py  # 会话管理（含异步记忆/CRM 触发）
│   │   │   ├── auth_service.py  # 用户认证
│   │   │   ├── points_service.py  # 积分业务逻辑
│   │   │   ├── ai_config_service.py  # AI 人设配置
│   │   │   ├── knowledge_service.py  # 知识库文档管理
│   │   │   ├── business_fact_service.py # 业务事实缓存管理机制
│   │   │   ├── handoff_service.py # 🎧 人工转接（CRUD + 状态机 + 统计）
│   │   │   ├── crm_*_service.py # CRM 四件套（event/lead/tag/task）
│   │   │   ├── feedback_service.py  # 反馈统计
│   │   │   ├── quality_analysis_service.py  # 对话质量分析
│   │   │   ├── token_usage_service.py  # Token 用量统计
│   │   │   ├── token_service.py  # RTC Token 签发
│   │   │   ├── rtc_api.py       # RTC OpenAPI 调用
│   │   │   ├── tos_service.py   # TOS 对象存储
│   │   │   ├── http_client.py   # 全局 HTTP 客户端（httpx）
│   │   │   ├── sanitizer.py     # XSS 过滤 + 输入清洗
│   │   │   └── signer.py        # 火山 API V4 签名
│   │   ├── utils/
│   │   │   └── token_counter.py  # Token 估算 + 滑动窗口截断
│   │   └── middleware/
│   │       ├── jwt_auth.py      # JWT 认证
│   │       ├── admin_auth.py    # 管理员权限
│   │       ├── callback_auth.py # 回调鉴权（HMAC-SHA256）
│   │       ├── rate_limit.py    # IP 限流（滑动窗口）
│   │       └── xss_protection.py  # XSS 防护
│   ├── tests/                   # 单元测试 + RAG 评测
│   │   ├── test_core.py         # 核心功能测试
│   │   ├── test_signer.py       # 签名验证测试
│   │   ├── test_pipeline.py     # Pipeline 管道测试
│   │   ├── test_rag_eval.py     # RAG 评测体系（30 个用例）
│   │   ├── test_live_rag.py     # RAG 线上验证
│   │   └── rag_testcases.json   # RAG 评测用例库
│   └── .env.example             # 环境变量模板
│
├── docs/                        # 📖 技术文档
│   ├── ARCHITECTURE.md          # 系统架构设计文档
│   └── system_prompt_v2.txt     # AI System Prompt 模板
│
├── FEATURE.md                   # 功能清单 + RAG 优化路线图
├── DEPLOYMENT_ALIYUN.md         # 阿里云 SAE 部署指南
├── DEPLOYMENT_CHECKLIST.md      # 部署检查清单
├── DEPLOYMENT_SERVERLESS.md     # 火山引擎 veFaaS 部署指南
├── nginx-ark-h5.conf            # Nginx 反代配置
└── README.md                    # 本文件
```

## 🚀 快速开始

### 环境要求

- **Node.js** 18+（前端 H5 + 管理后台）
- **Python** 3.11+（后端 FastAPI）
- **uv**（Python 包管理器，替代 pip/conda，[安装方式](https://docs.astral.sh/uv/getting-started/installation/)）
- **PostgreSQL** 14+（阿里云 RDS Serverless 或本地实例，用于用户/会话/积分/记忆等持久化）
- **火山引擎账号**（需开通 RTC、方舟大模型、知识库、TOS 对象存储）

核心 Python 依赖：

| 包                           | 版本   | 用途                     |
| ---------------------------- | ------ | ------------------------ |
| `fastapi`                    | ≥0.115 | Web 框架                 |
| `uvicorn[standard]`          | ≥0.32  | ASGI 服务器              |
| `SQLAlchemy[asyncio]`        | ≥2.0   | 异步 ORM                 |
| `asyncpg`                    | ≥0.29  | PostgreSQL 异步驱动      |
| `volcengine-python-sdk[ark]` | ≥5.0   | 火山引擎 RTC / LLM / RAG |
| `tos`                        | ≥2.7   | 火山引擎 TOS 对象存储    |
| `PyJWT` / `bcrypt`           | —      | 用户认证                 |

### 一键启动（推荐）

```bash
# 双击或在项目根目录运行，自动关闭旧服务后在 3 个窗口中启动前后端
.\start_all.bat
```

启动后会自动开启 3 个服务：

| 服务     | 地址                                | 端口 |
| -------- | ----------------------------------- | ---- |
| 后端 API | http://localhost:3001/ark-h5/health | 3001 |
| H5 前端  | http://localhost:5173/ark-h5/       | 5173 |
| 管理后台 | http://localhost:5174               | 5174 |

> ⚠️ **首次启动前**需完成以下准备：
> ```bash
> # 1. 安装 uv（如未安装）
> # macOS / Linux:
> curl -LsSf https://astral.sh/uv/install.sh | sh
> # Windows:
> powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
>
> # 2. 创建虚拟环境 + 安装依赖
> cd backend
> uv venv .venv --python 3.11
> uv pip install -r requirements.txt
>
> # 3. 配置环境变量
> cp .env.example .env   # 填写火山引擎密钥 + 数据库连接
>
> # 4. 创建 PostgreSQL 数据库（⚠️ 必须，否则启动报错）
> psql -U postgres -c "CREATE DATABASE rtc_demo;"
> ```

### 数据库准备

后端使用 PostgreSQL 存储数据，**首次启动前必须手动创建数据库**，否则会报 `asyncpg.exceptions.InvalidCatalogNameError` 错误。

```bash
# 确保 PostgreSQL 服务已启动，然后创建数据库：
psql -U postgres -c "CREATE DATABASE rtc_demo;"

# 如果 PostgreSQL 配置了密码认证，需要输入密码：
psql -U postgres -W -c "CREATE DATABASE rtc_demo;"

# 验证数据库是否创建成功：
psql -U postgres -c "\l" | grep rtc_demo
```

> 💡 **说明**：
> - 数据库名称 `rtc_demo` 对应 `.env` 中 `DATABASE_URL` 配置的数据库名
> - 如需使用其他数据库名，请同步修改 `.env` 中的 `DATABASE_URL`
> - 应用启动时会**自动创建所有表**（通过 SQLAlchemy `create_all`），无需手动建表
> - `DATABASE_URL` 格式：`postgresql://用户名:密码@主机:端口/数据库名`

### 数据库迁移

在不同机器或环境之间迁移数据库数据，使用 PostgreSQL 自带的 `pg_dump` / `pg_restore` 工具。

#### 导出数据库

```bash
# 导出为 custom 二进制格式（推荐，体积小、恢复灵活）
pg_dump -U postgres -Fc -d rtc_demo -f rtc_demo.dump

# 导出为纯 SQL 文本格式（可读性好，方便检查）
pg_dump -U postgres -d rtc_demo -f rtc_demo.sql

# 仅导出表结构（不含数据）
pg_dump -U postgres -Fc -s -d rtc_demo -f rtc_demo_schema.dump

# 仅导出数据（不含表结构）
pg_dump -U postgres -Fc -a -d rtc_demo -f rtc_demo_data.dump
```

#### 导入数据库

```bash
# ❶ 先确保目标数据库已创建
psql -U postgres -c "CREATE DATABASE rtc_demo;"

# ❷ 导入 custom 格式（.dump 文件）
pg_restore -U postgres -d rtc_demo \
  --clean --if-exists \
  --no-owner --no-privileges \
  rtc_demo.dump

# 导入纯 SQL 格式（.sql 文件）
psql -U postgres -d rtc_demo -f rtc_demo.sql
```

> 参数说明：
> | 参数 | 说明 |
> |------|------|
> | `--clean --if-exists` | 恢复前先删除已有对象（幂等操作） |
> | `--no-owner` | 忽略原始所有者，使用当前用户 |
> | `--no-privileges` | 忽略权限设置，避免权限错误 |

#### 跨版本兼容性

`pg_dump` 导出的 custom 格式与 PostgreSQL 版本绑定，**高版本导出的 dump 文件低版本无法恢复**。

| 场景 | 解决方案 |
|------|----------|
| 导出端 PG 17，目标端 PG 16 | 安装 PG 17 客户端工具：`brew install postgresql@17`，使用 `/opt/homebrew/opt/postgresql@17/bin/pg_restore` 导入 |
| 导出端 PG 16，目标端 PG 17 | 直接使用目标端自带的 `pg_restore` 即可 |
| 不确定版本 | 导出时使用纯 SQL 格式（`pg_dump -d rtc_demo -f rtc_demo.sql`），兼容性最好 |

```bash
# 示例：用 PG 17 客户端工具恢复高版本 dump
/opt/homebrew/opt/postgresql@17/bin/pg_restore -U postgres -d rtc_demo \
  --clean --if-exists --no-owner --no-privileges rtc_demo.dump
```

> ⚠️ 恢复时如果出现 `unrecognized configuration parameter "transaction_timeout"` 警告可安全忽略，这是 PG 17 新增参数，不影响数据完整性。

### 手动启动

**1. 后端：**

```bash
cd backend
uv venv .venv --python 3.11          # 首次创建虚拟环境
uv pip install -r requirements.txt   # 安装/更新依赖
cp .env.example .env                 # 首次需配置
# 激活虚拟环境
source .venv/bin/activate            # macOS / Linux (bash/zsh)
source .venv/bin/activate.fish       # macOS / Linux (fish)
.venv\Scripts\activate               # Windows cmd
python -m app.main                   # 启动后自动创建所有数据表
```

**2. H5 前端：**

```bash
cd frontend
npm install
npm run dev             # http://localhost:5173
```

**3. 管理后台：**

```bash
cd admin-frontend
npm install
npm run dev             # http://localhost:5174
```

### 内网穿透（开发必需）

RTC 云端回调需要能访问到后端 `/api/chat_callback` 接口：

```bash
ngrok http 3001
```

将获得的公网地址填入 `.env` 的 `SERVER_URL` 字段。

## ⚙️ 环境变量配置

在 `backend/.env` 中配置（参考 `.env.example`）：

### 火山引擎（必填）

| 变量名                   | 说明                                               |
| ------------------------ | -------------------------------------------------- |
| `VOLC_ACCESS_KEY`        | 火山引擎 Access Key                                |
| `VOLC_SECRET_KEY`        | 火山引擎 Secret Key                                |
| `RTC_APP_ID`             | RTC 应用 ID                                        |
| `RTC_APP_KEY`            | RTC 应用密钥                                       |
| `ARK_API_KEY`            | 方舟大模型 API Key                                 |
| `ARK_ENDPOINT_ID`        | 方舟推理接入点 ID（纯文本对话）                    |
| `ARK_VISION_ENDPOINT_ID` | 方舟 Vision 接入点 ID（图片识别，需支持多模态）    |
| `SERVER_URL`             | 后端公网地址（RTC 回调必须能访问到，开发用 ngrok） |

### 数据库 + 认证

| 变量名             | 默认值                    | 说明                                                           |
| ------------------ | ------------------------- | -------------------------------------------------------------- |
| `DATABASE_URL`     | —                         | PostgreSQL 连接串，如 `postgresql+asyncpg://user:pass@host/db` |
| `JWT_SECRET`       | `change-me-in-production` | JWT 签名密钥（**生产必改**）                                   |
| `JWT_EXPIRE_HOURS` | `72`                      | Token 过期时间（小时）                                         |
| `FREE_CHAT_ROUNDS` | `5`                       | 游客免费对话轮次上限                                           |

### 知识库 + TOS 对象存储（可选）

| 变量名               | 默认值                      | 说明                          |
| -------------------- | --------------------------- | ----------------------------- |
| `VOLC_ACCOUNT_ID`    | —                           | 火山账号 ID（知识库检索需要） |
| `KB_COLLECTION_NAME` | `dw_ai`                     | 知识库集合名称                |
| `KB_PROJECT_NAME`    | `default`                   | 知识库项目名称                |
| `TOS_BUCKET`         | `dw-ai-videos`              | TOS 存储桶名称                |
| `TOS_ENDPOINT`       | `tos-cn-beijing.volces.com` | TOS 终端节点                  |
| `TOS_REGION`         | `cn-beijing`                | TOS 区域                      |

### 服务 + 安全（可选）

| 变量名            | 默认值    | 说明                             |
| ----------------- | --------- | -------------------------------- |
| `PORT`            | `3001`    | 服务端口                         |
| `APP_PREFIX`      | `/ark-h5` | 路由前缀（多项目共用域名时区分） |
| `CALLBACK_SECRET` | —         | 回调签名密钥（**生产建议配置**） |

## 📡 API 接口

> 💡 所有路由带 `/ark-h5` 前缀，通过 `APP_PREFIX` 环境变量可配置。

### 公共接口

| 接口                           | 方法 | 说明                                              |
| ------------------------------ | ---- | ------------------------------------------------- |
| `/getScenes`                   | POST | 获取场景配置 + 签发 RTC Token                     |
| `/proxy?Action=StartVoiceChat` | POST | 启动 AI 语音对话                                  |
| `/proxy?Action=StopVoiceChat`  | POST | 停止 AI 语音对话                                  |
| `/api/chat_callback`           | POST | LLM 回调（Pipeline 编排 → 意图判断 + RAG + 流式生成） |
| `/api/send_text`               | POST | 发送文本消息给 AI Agent                           |
| `/api/image_chat`              | POST | 图片聊天（Base64 + 文本，走 Vision 模型流式回答） |
| `/api/shared/{token}`          | GET  | 公开分享对话查看（无需登录）                      |
| `/health`                      | GET  | 健康检查                                          |

### 认证接口 (`/api/auth`)

| 接口                 | 方法 | 说明                 |
| -------------------- | ---- | -------------------- |
| `/api/auth/register` | POST | 用户注册             |
| `/api/auth/login`    | POST | 用户登录（返回 JWT） |
| `/api/auth/profile`  | GET  | 获取当前用户信息     |
| `/api/auth/profile`  | PUT  | 更新用户昵称/头像    |

### 用户功能接口

| 接口                               | 方法     | 说明                             |
| ---------------------------------- | -------- | -------------------------------- |
| `/api/feedback`                    | POST     | 消息反馈（点赞/踩）              |
| `/api/chat/sessions`               | POST/GET | 创建/查询会话                    |
| `/api/chat/sessions/{id}/end`      | POST     | 结束会话（触发 CRM + 记忆提取）  |
| `/api/chat/sessions/{id}`          | DELETE   | 删除会话及其所有消息             |
| `/api/chat/sessions/{id}/share`    | POST     | 生成分享链接（返回 share_token） |
| `/api/chat/sessions/{id}/messages` | GET/POST | 查询/保存会话消息（支持分页）    |
| `/api/points/account`              | GET      | 积分账户信息                     |
| `/api/points/checkin`              | POST     | 每日签到                         |
| `/api/points/exchange`             | POST     | 积分兑换对话轮次                 |
| `/api/points/transactions`         | GET      | 积分流水记录                     |
| `/api/preferences`                 | GET      | 获取用户偏好设置                 |
| `/api/preferences`                 | PUT      | 更新用户偏好（语速/音色/字幕等） |

### 管理后台接口 (`/api/admin`)

| 接口                               | 方法            | 说明                                 |
| ---------------------------------- | --------------- | ------------------------------------ |
| `/api/admin/dashboard`             | GET             | 数据看板（用户数/对话数/Token 用量） |
| `/api/admin/users`                 | GET             | 用户列表管理                         |
| `/api/admin/conversations`         | GET             | 对话记录查询                         |
| `/api/admin/ai_config`             | CRUD            | AI 人设配置管理                      |
| `/api/admin/knowledge/docs`        | GET/POST/DELETE | 知识库文档管理                       |
| `/api/admin/knowledge/search-test` | POST            | 知识库检索测试                       |
| `/api/admin/token-usage/stats`     | GET             | Token 用量统计                       |
| `/api/admin/analysis`              | GET             | 对话质量分析                         |
| `/api/admin/business_facts`        | CRUD            | 关键事实管理（RAG 内容强制覆盖）     |
| `/api/admin/rag-logs`              | GET             | RAG 查询日志分析                     |
| `/api/admin/feedbacks`             | GET             | 反馈管理                             |
| `/api/admin/crm/tags`              | CRUD            | CRM 标签规则                         |
| `/api/admin/crm/leads`             | GET             | CRM 线索管理                         |
| `/api/admin/crm/tasks`             | GET             | CRM 跟进任务                         |
| `/api/admin/handoff/requests`      | GET             | 转接请求列表（分页+状态/优先级筛选） |
| `/api/admin/handoff/requests/{id}` | GET             | 转接请求详情 + 对话上下文            |
| `/api/admin/handoff/requests/{id}/claim` | PUT       | 客服认领转接请求                     |
| `/api/admin/handoff/requests/{id}/resolve` | PUT     | 标记转接请求已解决                   |
| `/api/admin/handoff/stats`         | GET             | 转接统计（今日待处理/已解决/响应时间）|
| `/api/admin/upload`                | POST            | TOS 图片上传                         |

## 🔄 Pipeline 编排架构

后端对话处理采用 Pipeline 编排模式（`pipeline.py`），将整个流程拆分为 7 个独立 Stage，通过 `PipelineContext` 数据类共享状态。每个 Stage 独立 try/except 容错，单点故障自动降级不影响整链路：

```
用户消息 ──→ Pipeline.prepare()                     ──→ Pipeline.stream()
             │                                          │
             ├─ Stage 1: InputParser                    ├─ Stage 5: StreamGenerator
             │  检测 [img:xxx] 标记                      │  安全拦截短路（BLOCK→预设回复）
             │  转换为多模态消息格式                       │  LLM 流式生成（Semaphore 限流）
             │                                          │  FunctionCallFilter 过滤
             ├─ Stage 1.5: ContentGuard 🛡️              │  transfer_to_human 检测
             │  Prompt 注入检测（11种模式）               │  SSE 编码输出
             │  敏感话题拦截                              │  Token 用量记录
             │  竞品提及标记（WARN）                      │
             │  BLOCK → 短路返回安全回复                  └─→ SSE 流 ──→ 前端
             │
             ├─ Stage 2: IntentClassifier
             │  正则零延迟分类
             │  闲聊/知识/追问 粗分类
             │  pricing/career/human_handoff 等细分类
             │
             ├─ Stage 2.5: EntityTracker
             │  从对话历史提取实体
             │  城市/课程/职业/学历/关注点
             │
             ├─ Stage 3: RAGRetriever
             │  Query 理解（改写+意图分类）
             │  Re-ranking 精排（LLM 打分）
             │  热门 Query 缓存（5min/128条）
             │
             └─ Stage 4: StrategyInjector
                业务事实覆盖
                意图驱动回答策略
                竞品提及应对策略
                闲聊→咨询过渡引导
```

### 性能指标

Pipeline 在每次请求结束后输出完整性能报告：

```
⏱️ [Pipeline] 完成 | 总耗时=2.15s | 准备=0.85s | 意图=0.001s | RAG=0.82s | LLM首token=0.45s | LLM流式=0.83s | chunks=42
```

### ⚡ 性能优化记录（2026-04-23）

线上实测发现端到端延迟 9-11s（目标 ≤ 2s），瓶颈分析与优化：

**瓶颈定位（优化前）：**

| 阶段 | 耗时 | 原因 |
|------|------|------|
| RAG 检索 | 0.22s ~ **5.76s** | Query 理解每次调 LLM（~800-1500ms），波动极大 |
| LLM 首 token | **3.41 ~ 4.33s** | System Prompt 过大（~3749 tokens），max_tokens=800 |
| 端到端总耗时 | **9.47 ~ 11.24s** | 两次串行 LLM 调用 + Prompt 膨胀 |

**已实施优化：**

#### 1. RAG 快速意图分析（`rag_service.py`）

在 `_understand_query` 中新增规则快速路径 `_try_fast_understand`，直球问题（学费、案例、就业等 ~70% 用户提问）跳过 LLM Query 理解调用，零延迟返回意图+检索词。追问/指代消解仍走 LLM，功能不变。

```
直球问题: RAG 5.76s → ~0.5s（节省 ~800-1500ms LLM 调用）
追问/指代: 不变（仍走 LLM 上下文消解）
```

#### 2. System Prompt 按需组装（`llm_service.py`）

`_build_messages` 中的 Prompt 块改为条件组装：无图片时不加 show_image 规则，无案例时不加学历匹配规则，无 RAG 结果时使用精简版拒答规则。合并重复的反幻觉指令。

| 场景 | 优化前 | 优化后 | 节省 |
|------|--------|--------|------|
| 有 RAG + 有图片 | 780 tokens | 584 tokens | -25% |
| 有 RAG + 无图片 | 780 tokens | 492 tokens | -37% |
| 无 RAG 结果 | 722 tokens | 418 tokens | -42% |

#### 3. 降低 max_tokens（`llm_service.py` + `token_counter.py`）

语音场景实际回复 50-150 tokens，将 `_MAX_TOKENS_HARD_LIMIT` 从 800 降至 400，同步调整 `OUTPUT_RESERVE`。释放 400 tokens 给历史消息预算（4892 → 5292）。

**预期优化效果：**

| 指标 | 优化前 | 优化后（预估） |
|------|--------|----------------|
| RAG 检索（直球） | 5.76s | ~0.5s |
| Prompt tokens | ~3749 | ~2700-3000 |
| LLM 首 token | 3-4s | ~2-2.5s |
| **端到端总耗时** | **9-11s** | **~3-5s** |

> 💡 部署后通过日志 `grep "Pipeline" | grep "总耗时"` 验证实际效果。快速路径命中率通过 `grep "快速意图分析"` 确认。

## 🎬 AI 视频回复功能

当用户提到特定关键词时，AI 通过 Function Calling 推送视频预览卡片。

### 工作原理

1. 用户语音/文字 → ASR 转文字 → 触发 LLM 回调
2. RAG 知识库检索到包含视频信息的文档
3. LLM 通过 Function Calling 调用 `recommend_video` 工具
4. 前端解析 Function Call → 渲染视频预览卡片 → 返回工具结果

### 视频资源管理

```bash
cd backend
python -m scripts.upload_videos_to_tos
```

## 🧠 长期记忆系统

AI 助手能跨对话记住用户信息（偏好、需求、画像），实现个性化体验。

### 工作流程

```
对话进行中                            对话结束后（异步）
┌──────────┐                         ┌──────────────────────────────┐
│ 用户发消息 │                         │ chat_service.end_session()  │
└────┬─────┘                         │   ↓                          │
     │                               │ memory_service               │
     ▼                               │   .extract_from_session()    │
┌──────────────────┐                 │   ↓                          │
│ callback.py      │                 │ LLM 分析对话 → 提取记忆片段   │
│ ↓                │                 │   ↓                          │
│ memory_service   │                 │ UPSERT → user_memories 表    │
│ .format_memories │                 └──────────────────────────────┘
│ ↓                │
│ 注入 System      │
│ Prompt 前缀      │
│ ↓                │
│ LLM 生成回复     │
└──────────────────┘
```

### 记忆数据结构 (`user_memories` 表)

| 字段                | 类型    | 说明                                                   |
| ------------------- | ------- | ------------------------------------------------------ |
| `user_id`           | INT     | 关联用户                                               |
| `category`          | VARCHAR | 分类（`preference` / `need` / `profile` / `behavior`） |
| `key`               | VARCHAR | 记忆键（如 `学习兴趣`、`预算范围`）                    |
| `value`             | TEXT    | 记忆值（如 `对 Python 感兴趣`）                        |
| `confidence`        | FLOAT   | 置信度（0~1），低置信度记忆可被覆盖                    |
| `source_session_id` | INT     | 来源会话 ID                                            |

> 💡 相同 `user_id + key` 的记忆会自动合并（UPSERT），新提取的高置信度记忆覆盖旧记忆。

## 🏆 积分签到系统

通过签到和连续签到激励用户留存，积分可兑换额外对话轮次。

### 签到规则

- 每日签到获得 **10 积分**
- 连续签到可获得额外加成：

| 连续天数 | 基础积分 | 额外加成 | 合计 |
| -------- | -------- | -------- | ---- |
| 1~2 天   | 10       | —        | 10   |
| 3 天+    | 10       | +5       | 15   |
| 7 天+    | 10       | +10      | 20   |
| 14 天+   | 10       | +15      | 25   |
| 30 天+   | 10       | +20      | 30   |

- 断签后连续天数归零，重新累计

### 积分兑换

- **50 积分 = 1 次额外对话**（汇率可配置）
- 单次最多兑换 10 次
- 兑换后对话额度立即生效

### 流程图

```
用户点击签到 → 判断今日是否已签 → 计算连续天数 → 计算加成积分
    ↓                                                    ↓
  已签到 → 提示明天再来                          写签到记录 + 积分流水
                                                         ↓
                                              更新积分账户余额 → 返回结果
```

## 📊 CRM 线索系统

对话结束后，系统自动分析用户意向，生成线索并创建跟进任务。整个流程异步执行，不影响对话性能。

### 自动打标流程

```
对话结束 → chat_service.end_session()
               ↓
         crm_event_service.handle_conversation_closed()
               ↓
       ┌───────────────────────────────┐
       │  1. 拉取会话消息（最近 30 条）   │
       │  2. 过滤：用户发言 ＜ 2 轮则跳过  │
       └───────────┬───────────────────┘
                   ↓
       ┌───────────────────────────────┐
       │  crm_tag_service.analyze()    │
       │  遍历所有活跃规则进行匹配       │
       └───────────┬───────────────────┘
                   ↓
         ┌────────┴────────┐
         ▼                 ▼
   keyword 规则        llm 规则
   (正则关键词匹配)    (大模型语义分类)
   零延迟/轻量         复杂意图判定
         └────────┬────────┘
                  ↓
       ┌───────────────────────────────┐
       │  命中标签 → 创建 CRM 线索       │
       │  (UPSERT，同一 session 幂等)    │
       │         ↓                      │
       │  为每个标签创建跟进任务          │
       └───────────────────────────────┘
```

### 双引擎规则

| 类型      | 说明                              | 示例配置                                             |
| --------- | --------------------------------- | ---------------------------------------------------- |
| `keyword` | 正则关键词匹配，零延迟            | `{"keywords": ["加盟", "合作"], "min_hits": 1}`      |
| `llm`     | 大模型语义分类，支持自定义 Prompt | `{"prompt_template": "...", "model_override": null}` |

> 💡 规则在管理后台 `/admin/crm/tags` 页面可视化配置，支持启用/禁用、优先级排序。

## 📈 RAG 日志分析

每次 RAG 检索自动记录完整日志（`rag_query_logs` 表），用于数据驱动调优：

| 字段               | 类型    | 说明                                  |
| ------------------ | ------- | ------------------------------------- |
| `original_query`   | VARCHAR | 用户原始问题                          |
| `rewritten_query`  | VARCHAR | LLM 改写后的检索 query               |
| `intent`           | VARCHAR | 意图分类（pricing/career/case_study…）|
| `result_count`     | INT     | 原始命中数                            |
| `filtered_count`   | INT     | 过滤后结果数                          |
| `top_score`        | FLOAT   | 最高向量相似度分                      |
| `results_json`     | JSON    | 检索结果详情                          |
| `latency_ms`       | INT     | 总耗时（毫秒）                        |
| `query_latency_ms` | INT     | Query 理解耗时（毫秒）                |

管理后台 `RagAnalysis` 页面提供可视化看板，支持按时间/意图/得分筛选 Bad Case。

## 🖥 管理后台

独立部署的运营管理平台（React 19 + Ant Design），地址 `http://localhost:5174`。

### 功能模块

| 模块           | 页面                        | 说明                                              |
| -------------- | --------------------------- | ------------------------------------------------- |
| **数据看板**   | Dashboard                   | 用户增长、对话量、Token 消耗等核心指标可视化      |
| **用户管理**   | UserList                    | 用户列表、角色分配、状态管理                      |
| **对话记录**   | ConversationList            | 查看所有用户的对话详情和消息记录                  |
| **AI 人设**    | AiConfigList / AiConfigEdit | 配置 AI 角色的 System Prompt、Temperature、欢迎语 |
| **知识库**     | KnowledgeList               | 文档新增 / 删除 / 检索测试                        |
| **关键事实**   | BusinessFacts                | 管理高优业务规则，强制覆盖 RAG 幻觉              |
| **RAG 分析**   | RagAnalysis                  | 检索质量看板：意图分布/得分分布/Bad Case 筛选     |
| **Token 用量** | TokenUsageList               | 按日 / 按场景统计 LLM Token 消耗趋势              |
| **对话质量**   | QualityAnalysis              | AI 自动评分，发现低质量回复                       |
| **反馈管理**   | FeedbackList                 | 用户点赞 / 踩数据汇总                             |
| **CRM 标签**   | CrmTagRuleList               | 可视化配置 keyword / llm 标签规则                 |
| **CRM 线索**   | CrmLeadList                  | 自动生成的线索列表，含标签、证据、摘要            |
| **CRM 任务**   | CrmTaskList                  | 跟进任务列表，支持状态流转                        |

### 权限控制

- 管理后台接口全部受 `AdminAuthMiddleware` 保护
- 需要用户表 `is_admin=True` 的账号登录
- JWT Token 在前端通过 `localStorage` 持久化

## 🧪 测试

### 单元测试

```bash
cd backend
python -m pytest tests/ -v
```

当前测试文件包括：

| 测试文件            | 内容                                                |
| ------------------- | --------------------------------------------------- |
| `test_core.py`      | 核心功能（签名验证、Token 生成、场景路由、限流等）  |
| `test_signer.py`    | 火山 API V4 签名验证                                |
| `test_pipeline.py`  | Pipeline 管道编排测试                                |
| `test_rag_eval.py`  | RAG 评测体系                                        |
| `test_live_rag.py`  | RAG 线上验证                                        |

### RAG 评测体系

30 个测试用例覆盖 8 种意图分类 + 多轮追问 + 边界情况，自动化量化每次改动的效果。

```bash
cd backend

# 快速模式：仅评测 Query 理解（意图准确率 + 改写命中率），不调知识库 API
.venv/bin/python tests/test_rag_eval.py --mode query

# 全链路模式：Query 理解 + 知识库检索命中率
.venv/bin/python tests/test_rag_eval.py --mode full

# 只跑指定分类的用例
.venv/bin/python tests/test_rag_eval.py --mode query --category 多轮追问

# 保存评测结果（用于历史比对）
.venv/bin/python tests/test_rag_eval.py --mode full --save tests/eval_result.json
```

评测报告示例：

```
📊 RAG 评测报告  2026-04-14 22:10  (mode=query)
============================================================
  用例总数:      30
  意图准确率:    28/30 (93.3%)
  改写命中率:    25/30 (83.3%)
  平均耗时:      320ms

  📁 分类统计
  课程信息      意图=3/3  改写=3/3
  多轮追问      意图=4/5  改写=4/5
  闲聊          意图=3/3  改写=3/3
```

> 每次修改 Prompt、调整 score 阈值或更新知识库后，跑一次评测即可量化效果并防止回退。测试用例文件：`tests/rag_testcases.json`，可按需新增。

## 🔒 安全特性

| 层级         | 机制        | 说明                                                             |
| ------------ | ----------- | ---------------------------------------------------------------- |
| **认证**     | JWT Token   | 用户登录后签发，72 小时过期，中间件自动注入 `request.state.user` |
| **权限**     | 管理员鉴权  | `/api/admin/*` 路由需 `is_admin=True`，双层中间件校验            |
| **密码**     | bcrypt 哈希 | 密码存储使用 bcrypt 加盐哈希，不可逆                             |
| **限流**     | IP 滑动窗口 | 30 次/分钟速率限制，自动清理不活跃 IP                            |
| **回调鉴权** | HMAC-SHA256 | RTC 回调签名验证（生产环境配置 `CALLBACK_SECRET`）               |
| **XSS 防护** | 全局中间件  | 安全响应头（`X-XSS-Protection`、`Content-Security-Policy` 等）   |
| **输入清洗** | sanitizer   | HTML 标签过滤、URL 白名单校验、长度限制                          |
| **密钥隔离** | .gitignore  | `.env` 文件不入库，生产密钥通过环境变量注入                      |
| **游客限制** | 轮次上限    | 未登录用户默认 5 轮对话后引导注册                                |


