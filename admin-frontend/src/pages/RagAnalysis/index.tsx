import React, { useState, useEffect } from 'react';
import { PageContainer } from '@ant-design/pro-components';
import {
  Card, Row, Col, Statistic, Table, Tag, Select, Space, message,
  Progress, Tooltip, Collapse, Alert, Descriptions, Badge,
} from 'antd';
import {
  Search, Target, Clock, AlertTriangle, TrendingUp, BarChart,
} from 'lucide-react';
import { ragLogApi } from '../../api';

const { Option } = Select;

// 意图颜色映射
const INTENT_COLORS: Record<string, string> = {
  course_info: 'blue',
  pricing: 'gold',
  career: 'green',
  case_study: 'magenta',
  learning: 'cyan',
  background: 'purple',
  policy: 'orange',
  greeting: 'default',
  unknown: 'red',
};

const INTENT_LABELS: Record<string, string> = {
  course_info: '课程咨询',
  pricing: '价格咨询',
  career: '就业前景',
  case_study: '学员案例',
  learning: '学习方式',
  background: '转行背景',
  policy: '退款售后',
  greeting: '闲聊',
  unknown: '未识别',
};

const RagAnalysis: React.FC = () => {
  const [days, setDays] = useState(7);
  const [analysis, setAnalysis] = useState<any>(null);
  const [logs, setLogs] = useState<any[]>([]);
  const [logTotal, setLogTotal] = useState(0);
  const [logPage, setLogPage] = useState(1);
  const [intentFilter, setIntentFilter] = useState<string | undefined>(undefined);
  const [loading, setLoading] = useState(false);
  const [logLoading, setLogLoading] = useState(false);

  // 加载分析数据
  const fetchAnalysis = async () => {
    setLoading(true);
    try {
      const res = await ragLogApi.getAnalysis(days);
      setAnalysis(res.data || res);
    } catch {
      message.error('加载分析数据失败');
    } finally {
      setLoading(false);
    }
  };

  // 加载日志列表
  const fetchLogs = async (page = 1) => {
    setLogLoading(true);
    try {
      const res = await ragLogApi.getList({ page, page_size: 15, days, intent: intentFilter });
      const data = res.data || res;
      setLogs(data.items || []);
      setLogTotal(data.total || 0);
      setLogPage(page);
    } catch {
      message.error('加载日志失败');
    } finally {
      setLogLoading(false);
    }
  };

  useEffect(() => { fetchAnalysis(); fetchLogs(1); }, [days]);
  useEffect(() => { fetchLogs(1); }, [intentFilter]);

  // 日志表格列
  const logColumns = [
    {
      title: '用户问题',
      dataIndex: 'original_query',
      width: 200,
      ellipsis: true,
    },
    {
      title: '改写 Query',
      dataIndex: 'rewritten_query',
      width: 200,
      ellipsis: true,
      render: (v: string) => <span style={{ color: '#1677ff' }}>{v}</span>,
    },
    {
      title: '意图',
      dataIndex: 'intent',
      width: 100,
      render: (v: string) => (
        <Tag color={INTENT_COLORS[v] || 'default'}>{INTENT_LABELS[v] || v}</Tag>
      ),
    },
    {
      title: 'Top Score',
      dataIndex: 'top_score',
      width: 100,
      render: (v: number) => {
        if (v == null) return <Tag>—</Tag>;
        const color = v >= 0.4 ? '#52c41a' : v >= 0.25 ? '#faad14' : '#ff4d4f';
        return <span style={{ color, fontWeight: 600 }}>{v.toFixed(3)}</span>;
      },
      sorter: (a: any, b: any) => (a.top_score || 0) - (b.top_score || 0),
    },
    {
      title: '结果',
      width: 80,
      render: (_: any, r: any) => (
        <span>{r.filtered_count}/{r.result_count}</span>
      ),
    },
    {
      title: '耗时',
      dataIndex: 'latency_ms',
      width: 80,
      render: (v: number) => `${v}ms`,
      sorter: (a: any, b: any) => a.latency_ms - b.latency_ms,
    },
    {
      title: '时间',
      dataIndex: 'created_at',
      width: 150,
      render: (v: string) => v ? new Date(v).toLocaleString('zh-CN') : '',
    },
  ];

  // 展开行显示检索结果详情
  const expandedRowRender = (record: any) => {
    const results = record.results_json || [];
    if (results.length === 0) return <Alert message="无检索结果" type="info" />;
    return (
      <Descriptions bordered size="small" column={1}>
        {results.map((r: any, i: number) => (
          <Descriptions.Item
            key={i}
            label={
              <Space>
                <span>结果 {i + 1}</span>
                <Tag color={r.score >= 0.3 ? 'green' : r.score >= 0.2 ? 'orange' : 'red'}>
                  {r.score?.toFixed(3)}
                </Tag>
              </Space>
            }
          >
            <span style={{ fontSize: 12, color: '#666' }}>{r.content}</span>
          </Descriptions.Item>
        ))}
      </Descriptions>
    );
  };

  const stats = analysis;
  const intentStats = stats?.intent_stats || [];
  const suggestions = stats?.threshold_suggestions || {};
  const badCases = stats?.bad_cases || [];

  return (
    <PageContainer title="RAG 检索分析" subTitle="检索质量监控与阈值调优">
      {/* 时间选择 */}
      <Space style={{ marginBottom: 16 }}>
        <span>分析周期：</span>
        <Select value={days} onChange={setDays} style={{ width: 120 }}>
          <Option value={1}>最近 1 天</Option>
          <Option value={3}>最近 3 天</Option>
          <Option value={7}>最近 7 天</Option>
          <Option value={30}>最近 30 天</Option>
        </Select>
      </Space>

      {/* 总览卡片 */}
      <Row gutter={16} style={{ marginBottom: 16 }}>
        <Col span={6}>
          <Card>
            <Statistic
              title="总查询数"
              value={stats?.total_queries || 0}
              prefix={<Search size={16} />}
            />
          </Card>
        </Col>
        <Col span={6}>
          <Card>
            <Statistic
              title="意图类型数"
              value={intentStats.length}
              prefix={<Target size={16} />}
            />
          </Card>
        </Col>
        <Col span={6}>
          <Card>
            <Statistic
              title="Bad Cases"
              value={badCases.length}
              prefix={<AlertTriangle size={16} />}
              valueStyle={{ color: badCases.length > 5 ? '#ff4d4f' : '#52c41a' }}
            />
          </Card>
        </Col>
        <Col span={6}>
          <Card>
            <Statistic
              title="分析周期"
              value={days}
              suffix="天"
              prefix={<Clock size={16} />}
            />
          </Card>
        </Col>
      </Row>

      {/* 意图分布 + 阈值建议 */}
      <Row gutter={16} style={{ marginBottom: 16 }}>
        <Col span={14}>
          <Card title={<><BarChart size={16} style={{ marginRight: 8 }} />意图分布统计</>} loading={loading}>
            <Table
              dataSource={intentStats}
              rowKey="intent"
              pagination={false}
              size="small"
              columns={[
                {
                  title: '意图',
                  dataIndex: 'intent',
                  render: (v: string) => (
                    <Tag color={INTENT_COLORS[v]}>{INTENT_LABELS[v] || v}</Tag>
                  ),
                },
                {
                  title: '次数',
                  dataIndex: 'count',
                  sorter: (a: any, b: any) => a.count - b.count,
                },
                {
                  title: '占比',
                  dataIndex: 'pct',
                  render: (v: number) => <Progress percent={v} size="small" style={{ width: 100 }} />,
                },
                {
                  title: '平均 Score',
                  dataIndex: 'avg_score',
                  render: (v: number) => v != null ? v.toFixed(3) : '—',
                },
                {
                  title: '零结果率',
                  dataIndex: 'zero_result_rate',
                  render: (v: number) => (
                    <span style={{ color: v > 50 ? '#ff4d4f' : v > 20 ? '#faad14' : '#52c41a' }}>
                      {v}%
                    </span>
                  ),
                },
                {
                  title: '平均耗时',
                  dataIndex: 'avg_latency_ms',
                  render: (v: number) => v ? `${v}ms` : '—',
                },
              ]}
            />
          </Card>
        </Col>

        <Col span={10}>
          <Card title={<><TrendingUp size={16} style={{ marginRight: 8 }} />阈值调优建议</>} loading={loading}>
            {Object.keys(suggestions).length === 0 ? (
              <Alert message="暂无数据，等待更多查询日志" type="info" />
            ) : (
              Object.entries(suggestions).map(([intent, s]: [string, any]) => (
                <div key={intent} style={{ marginBottom: 12, padding: 8, background: '#fafafa', borderRadius: 6 }}>
                  <Space>
                    <Tag color={INTENT_COLORS[intent]}>{INTENT_LABELS[intent] || intent}</Tag>
                    <span>当前: <strong>{s.current}</strong></span>
                    <span>→</span>
                    <span style={{
                      color: s.suggested !== s.current ? '#1677ff' : '#999',
                      fontWeight: s.suggested !== s.current ? 700 : 400,
                    }}>
                      建议: {s.suggested}
                    </span>
                  </Space>
                  <div style={{ fontSize: 12, color: '#888', marginTop: 4 }}>{s.reason}</div>
                </div>
              ))
            )}
          </Card>
        </Col>
      </Row>

      {/* Bad Cases */}
      {badCases.length > 0 && (
        <Card
          title={<><AlertTriangle size={16} style={{ marginRight: 8, color: '#ff4d4f' }} />低分 Bad Cases（top_score &lt; 0.4）</>}
          style={{ marginBottom: 16 }}
        >
          <Table
            dataSource={badCases}
            rowKey={(_, i) => String(i)}
            pagination={false}
            size="small"
            columns={[
              { title: '用户问题', dataIndex: 'original_query', ellipsis: true },
              { title: '改写 Query', dataIndex: 'rewritten_query', ellipsis: true },
              {
                title: '意图',
                dataIndex: 'intent',
                width: 100,
                render: (v: string) => <Tag color={INTENT_COLORS[v]}>{INTENT_LABELS[v] || v}</Tag>,
              },
              {
                title: 'Top Score',
                dataIndex: 'top_score',
                width: 100,
                render: (v: number) => (
                  <Badge status="error" text={<span style={{ color: '#ff4d4f' }}>{v?.toFixed(3)}</span>} />
                ),
              },
              {
                title: '时间',
                dataIndex: 'created_at',
                width: 150,
                render: (v: string) => v ? new Date(v).toLocaleString('zh-CN') : '',
              },
            ]}
          />
        </Card>
      )}

      {/* 查询日志明细 */}
      <Card
        title={<><Search size={16} style={{ marginRight: 8 }} />查询日志明细</>}
        extra={
          <Select
            value={intentFilter}
            onChange={setIntentFilter}
            style={{ width: 140 }}
            allowClear
            placeholder="按意图筛选"
          >
            {Object.entries(INTENT_LABELS).map(([k, v]) => (
              <Option key={k} value={k}>{v}</Option>
            ))}
          </Select>
        }
      >
        <Table
          dataSource={logs}
          rowKey="id"
          columns={logColumns}
          loading={logLoading}
          size="small"
          expandable={{ expandedRowRender }}
          pagination={{
            current: logPage,
            total: logTotal,
            pageSize: 15,
            showTotal: (t) => `共 ${t} 条`,
            onChange: (p) => fetchLogs(p),
          }}
        />
      </Card>
    </PageContainer>
  );
};

export default RagAnalysis;
