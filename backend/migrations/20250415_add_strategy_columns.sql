-- AI 对话质量优化：为 ai_configs 表增加策略配置字段
-- 执行时间：2026-04-15
-- 回滚：ALTER TABLE ai_configs DROP COLUMN intent_strategies, DROP COLUMN chat_strategies;

ALTER TABLE ai_configs ADD COLUMN intent_strategies JSON DEFAULT NULL COMMENT '意图驱动策略 {"pricing": "策略文本", "career": "策略文本", ...}';
ALTER TABLE ai_configs ADD COLUMN chat_strategies JSON DEFAULT NULL COMMENT '对话策略参数 {"chitchat_transition_rounds": 3, "proactive_care_rounds": 6, ...}';
