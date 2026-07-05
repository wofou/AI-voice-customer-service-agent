-- 关键业务事实表（BusinessFact）
-- 管理员可配置的"金牌知识"，优先级高于 RAG 检索结果
-- 用于纠正过时/错误的知识库内容

CREATE TABLE IF NOT EXISTS business_facts (
    id SERIAL PRIMARY KEY,
    intent VARCHAR(50) NOT NULL,          -- 关联意图，ALL 表示全局注入
    title VARCHAR(200) NOT NULL,          -- 标题（管理用）
    content TEXT NOT NULL,                -- 事实正文（注入到 LLM 上下文）
    priority INTEGER DEFAULT 0,           -- 优先级（越高越靠前）
    is_active BOOLEAN DEFAULT TRUE NOT NULL, -- 是否启用
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- 索引：按意图+活跃快速查询
CREATE INDEX IF NOT EXISTS idx_business_facts_intent_active
    ON business_facts (intent, is_active);

-- 初始数据示例：退款政策（根据实际情况修改）
INSERT INTO business_facts (intent, title, content, priority, is_active) VALUES
('policy', '退款政策', ' 7 天内可无理由退款，超过 7 天，不支持退款。退款处理时间一般 1-3 个工作日。', 10, true);
