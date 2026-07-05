import React, { useState, useEffect, useRef } from 'react';
import { PageContainer } from '@ant-design/pro-components';
import { Card, Button, Select, Row, Col, Statistic, Table, Space, message, Modal, Tag, Alert } from 'antd';
import { Brain, ThumbsDown, Activity, Play, Database, BarChart3 } from 'lucide-react';
import MDEditor from '@uiw/react-md-editor';
import { analysisApi } from '../../api';

const { Option } = Select;

// 分析模式枚举
type AnalysisMode = 'prompt' | 'daily';

const QualityAnalysis: React.FC = () => {
    const [days, setDays] = useState<number>(7);
    const [loading, setLoading] = useState(false);
    const [stats, setStats] = useState<any>({});
    const [cases, setCases] = useState<any[]>([]);

    // 诊断弹窗相关
    const [modalVisible, setModalVisible] = useState(false);
    const [analyzing, setAnalyzing] = useState(false);
    const [reportContent, setReportContent] = useState('');
    const [analysisError, setAnalysisError] = useState('');
    const [analysisMode, setAnalysisMode] = useState<AnalysisMode>('prompt');
    const [progressStep, setProgressStep] = useState('');

    // AbortController 用于中断流式请求
    const abortControllerRef = useRef<AbortController | null>(null);

    const fetchData = async () => {
        setLoading(true);
        try {
            const res = await analysisApi.getBadCases(days);
            if (res.success) {
                setStats(res.data.stats || {});
                setCases(res.data.cases || []);
            } else {
                message.error('获取质量分析数据失败');
            }
        } catch (error) {
            message.error('网络请求错误');
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => {
        fetchData();
    }, [days]);

    // 通用 SSE 流式处理
    const handleStreamAnalysis = async (mode: AnalysisMode) => {
        setModalVisible(true);
        setReportContent('');
        setAnalysisError('');
        setAnalyzing(true);
        setAnalysisMode(mode);
        setProgressStep('');

        abortControllerRef.current = new AbortController();

        try {
            const url = mode === 'daily'
                ? analysisApi.getDailyReportStreamUrl(days)
                : analysisApi.getAnalysisStreamUrl(days);

            const token = localStorage.getItem('admin_token');
            const headers: Record<string, string> = {};
            if (token) {
                headers['Authorization'] = `Bearer ${token}`;
            }

            const response = await fetch(url, {
                headers,
                signal: abortControllerRef.current.signal,
            });

            if (!response.ok) {
                throw new Error(`HTTP error! status: ${response.status}`);
            }

            const reader = response.body?.getReader();
            const decoder = new TextDecoder('utf-8');
            let done = false;

            while (!done) {
                if (!reader) break;
                const { value, done: readerDone } = await reader.read();
                done = readerDone;
                if (value) {
                    const chunk = decoder.decode(value, { stream: true });
                    const lines = chunk.split('\n');
                    for (const line of lines) {
                        if (line.startsWith('data: ')) {
                            const dataStr = line.substring(6).trim();
                            if (!dataStr) continue;
                            try {
                                const dataObj = JSON.parse(dataStr);
                                if (dataObj.type === 'start') {
                                    if (mode === 'daily') {
                                        setProgressStep(dataObj.message || '正在采集数据...');
                                    } else {
                                        setReportContent(prev => prev + `> **系统提示**：开始分析最新的 ${dataObj.analyzing_cases} 条典型差评案例...\n\n`);
                                    }
                                } else if (dataObj.type === 'progress') {
                                    setProgressStep(dataObj.step || '');
                                } else if (dataObj.type === 'content') {
                                    setProgressStep(''); // 清除进度提示
                                    setReportContent(prev => prev + dataObj.content);
                                } else if (dataObj.done || dataObj.type === 'done') {
                                    if (dataObj.content) {
                                        setReportContent(prev => prev + dataObj.content);
                                    }
                                    setAnalyzing(false);
                                    setProgressStep('');
                                } else if (dataObj.type === 'error') {
                                    setAnalysisError(dataObj.message);
                                    setAnalyzing(false);
                                    setProgressStep('');
                                }
                            } catch (e) {
                                // 不完整的 JSON，忽略
                            }
                        }
                    }
                }
            }
        } catch (error: any) {
            if (error.name === 'AbortError') {
                setReportContent(prev => prev + '\n\n**[分析已手动终止]**');
            } else {
                setAnalysisError(error.message || '诊断过程发生未知错误');
            }
            setAnalyzing(false);
            setProgressStep('');
        } finally {
            setAnalyzing(false);
        }
    };

    // 差评诊断
    const handleStartAnalysis = () => {
        if (cases.length === 0) {
            message.warning(`近 ${days} 天内没有差评记录，无需分析`);
            return;
        }
        handleStreamAnalysis('prompt');
    };

    // 运营全景分析
    const handleStartDailyReport = () => {
        handleStreamAnalysis('daily');
    };

    const handleStopAnalysis = () => {
        if (abortControllerRef.current) {
            abortControllerRef.current.abort();
            setAnalyzing(false);
        }
    };

    const columns = [
        {
            title: '反馈时间',
            dataIndex: 'timestamp',
            key: 'timestamp',
            width: 180,
            render: (text: string) => text ? new Date(text).toLocaleString() : '-',
        },
        {
            title: '用户问题',
            dataIndex: 'user_query',
            key: 'user_query',
            width: '30%',
            ellipsis: true,
        },
        {
            title: 'AI 回答',
            dataIndex: 'ai_answer',
            key: 'ai_answer',
            width: '40%',
            ellipsis: true,
        },
        {
            title: '上下文',
            dataIndex: 'context_count',
            key: 'context_count',
            width: 100,
            render: (count: number) => count > 0 ? <Tag color="blue">{count} 条</Tag> : <Tag>无</Tag>,
        },
    ];

    const modalTitle = analysisMode === 'daily' ? '📊 运营全景分析报告' : 'AI 深度质量诊断与 Prompt 优化建议';

    return (
        <PageContainer
            title="对话质量分析"
            subTitle="基于用户差评的自动化 Prompt 诊断反馈"
            extra={[
                <Select key="days" value={days} onChange={setDays} style={{ width: 120 }}>
                    <Option value={7}>最近 7 天</Option>
                    <Option value={30}>最近 30 天</Option>
                    <Option value={90}>最近 90 天</Option>
                </Select>,
                <Button key="refresh" onClick={fetchData} loading={loading}>
                    刷新数据
                </Button>,
                <Button
                    key="daily"
                    type="primary"
                    icon={<BarChart3 size={16} style={{ marginRight: 6 }} />}
                    onClick={handleStartDailyReport}
                    style={{ background: 'linear-gradient(135deg, #667eea 0%, #764ba2 100%)', border: 'none' }}
                >
                    📊 运营全景分析
                </Button>,
                <Button
                    key="analyze"
                    type="primary"
                    icon={<Brain size={16} style={{ marginRight: 6 }} />}
                    onClick={handleStartAnalysis}
                    disabled={cases.length === 0}
                >
                    差评诊断报告
                </Button>,
            ]}
        >
            <Row gutter={[16, 16]} style={{ marginBottom: 16 }}>
                <Col span={8}>
                    <Card size="small">
                        <Statistic
                            title="期间差评总数"
                            value={stats.recent_dislike_count || 0}
                            prefix={<ThumbsDown size={18} style={{ marginRight: 8, color: '#ff4d4f' }} />}
                        />
                    </Card>
                </Col>
                <Col span={8}>
                    <Card size="small">
                        <Statistic
                            title="总体差评率"
                            value={stats.dislike_rate || 0}
                            precision={1}
                            suffix="%"
                            prefix={<Activity size={18} style={{ marginRight: 8, color: '#faad14' }} />}
                        />
                    </Card>
                </Col>
                <Col span={8}>
                    <Card size="small">
                        <Statistic
                            title="纳入分析的有效案例"
                            value={Math.min(cases.length, 20)}
                            suffix={`/ ${cases.length}`}
                            prefix={<Database size={18} style={{ marginRight: 8, color: '#1890ff' }} />}
                        />
                    </Card>
                </Col>
            </Row>

            <Card title="典型 Bad Cases 预览" size="small" style={{ marginBottom: 16 }}>
                <Table
                    dataSource={cases}
                    columns={columns}
                    rowKey={(record, index) => index?.toString() || ''}
                    pagination={{ pageSize: 5 }}
                    size="small"
                />
            </Card>

            <Modal
                title={
                    <Space>
                        {analysisMode === 'daily'
                            ? <BarChart3 size={20} color="#764ba2" />
                            : <Brain size={20} color="#1890ff" />
                        }
                        <span>{modalTitle}</span>
                        {analyzing && <Tag color="processing" icon={<Play size={12} />}>分析中...</Tag>}
                    </Space>
                }
                open={modalVisible}
                onCancel={() => {
                    handleStopAnalysis();
                    setModalVisible(false);
                }}
                width={800}
                footer={
                    analyzing ? (
                        <Button danger onClick={handleStopAnalysis}>停止分析</Button>
                    ) : (
                        <Button type="primary" onClick={() => setModalVisible(false)}>完成</Button>
                    )
                }
            >
                {analysisError && (
                    <Alert message="诊断发生错误" description={analysisError} type="error" showIcon style={{ marginBottom: 16 }} />
                )}

                {progressStep && analyzing && (
                    <Alert message={progressStep} type="info" showIcon style={{ marginBottom: 16 }} />
                )}

                <div style={{ backgroundColor: '#f6f8fa', padding: '16px', borderRadius: '8px', minHeight: '300px', maxHeight: '600px', overflowY: 'auto' }}>
                    {reportContent ? (
                        <MDEditor.Markdown source={reportContent} style={{ backgroundColor: 'transparent' }} />
                    ) : (
                        <div style={{ textAlign: 'center', color: '#888', marginTop: '100px' }}>
                            {analyzing ? '正在读取运营数据并调用诊断大模型，请稍候...' : '暂无诊断结果'}
                        </div>
                    )}
                </div>
            </Modal>

        </PageContainer>
    );
};

export default QualityAnalysis;
