import React, { useEffect, useState } from 'react';
import { PageContainer, ProCard, ProTable, ProColumns } from '@ant-design/pro-components';
import { Row, Col, Statistic, Card, message, Radio } from 'antd';
import { Line } from '@ant-design/charts';
import { tokenUsageApi } from '../../api';

const TokenUsageList: React.FC = () => {
    const [overview, setOverview] = useState<any>({});
    const [dailyData, setDailyData] = useState<any[]>([]);
    const [userStats, setUserStats] = useState<any[]>([]);
    const [loading, setLoading] = useState(false);
    const [days, setDays] = useState(30);

    const fetchData = async () => {
        setLoading(true);
        try {
            const [overviewRes, dailyRes, usersRes] = await Promise.all([
                tokenUsageApi.getOverview(),
                tokenUsageApi.getDailyStats(days),
                tokenUsageApi.getUserStats(days, 50),
            ]);

            if (overviewRes.success) setOverview(overviewRes.data);
            // 图表需要按时间正序（旧 -> 新）所以 reverse() 一下
            if (dailyRes.success) {
                const reversed = [...dailyRes.data].reverse();
                setDailyData(reversed);
            }
            if (usersRes.success) setUserStats(usersRes.data);

        } catch (error: any) {
            message.error(error.message || '获取数据失败');
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => {
        fetchData();
    }, [days]);

    // 用户排行表格列定义
    const columns: ProColumns<any>[] = [
        {
            title: '排名',
            dataIndex: 'index',
            valueType: 'indexBorder',
            width: 80,
        },
        {
            title: 'User ID',
            dataIndex: 'user_id',
            width: 100,
            render: (dom, entity) => entity.user_id ? entity.user_id : <span style={{ color: '#999' }}>游客</span>
        },
        {
            title: '用户昵称/手机',
            dataIndex: 'user_name',
            copyable: true,
            ellipsis: true,
        },
        {
            title: '总消耗 Tokens',
            dataIndex: 'total_tokens',
            valueType: 'digit',
            sorter: (a, b) => a.total_tokens - b.total_tokens,
            width: 150,
        },
        {
            title: 'Prompt Tokens',
            dataIndex: 'prompt_tokens',
            valueType: 'digit',
            width: 150,
        },
        {
            title: 'Completion Tokens',
            dataIndex: 'completion_tokens',
            valueType: 'digit',
            width: 160,
        },
        {
            title: '调用次数',
            dataIndex: 'request_count',
            valueType: 'digit',
            sorter: (a, b) => a.request_count - b.request_count,
            width: 120,
        },
        {
            title: '首次使用',
            dataIndex: 'first_date',
            valueType: 'date',
            width: 120,
        },
        {
            title: '最近使用',
            dataIndex: 'last_date',
            valueType: 'date',
            width: 120,
        },
    ];

    // 折线图配置
    const config = {
        data: dailyData,
        xField: 'date',
        yField: 'total_tokens',
        point: {
            size: 4,
            shape: 'diamond',
        },
        tooltip: {
            showMarkers: true,
            customContent: (title: string, items: any[]) => {
                const item = items?.[0]?.data;
                if (!item) return '';
                return `
                    <div style="padding: 8px">
                        <div style="margin-bottom: 8px; font-weight: bold">${title}</div>
                        <div>总消耗: <b>${item.total_tokens.toLocaleString()}</b> Tokens</div>
                        <div>输入/输出: ${item.prompt_tokens.toLocaleString()} / ${item.completion_tokens.toLocaleString()}</div>
                        <div>调用次数: ${item.request_count.toLocaleString()} 次</div>
                        <div>活跃用户: ${item.user_count} 人</div>
                    </div>
                `;
            }
        },
        smooth: true,
        slider: {
            start: 0,
            end: 1,
        },
    };

    return (
        <PageContainer
            title="Token 消耗统计"
            extra={
                <Radio.Group value={days} onChange={(e) => setDays(e.target.value)}>
                    <Radio.Button value={7}>最近 7 天</Radio.Button>
                    <Radio.Button value={30}>最近 30 天</Radio.Button>
                    <Radio.Button value={90}>最近 90 天</Radio.Button>
                </Radio.Group>
            }
        >
            <ProCard ghost gutter={16} style={{ marginBottom: 16 }}>
                <ProCard colSpan={8}>
                    <Statistic
                        title="今日消耗 Tokens (含游客)"
                        value={overview?.today?.total_tokens || 0}
                        suffix={`/ ${overview?.today?.request_count || 0}次`}
                    />
                </ProCard>
                <ProCard colSpan={8}>
                    <Statistic
                        title="本月累计 Tokens"
                        value={overview?.month?.total_tokens || 0}
                        valueStyle={{ color: '#cf1322' }}
                        suffix={`/ ${overview?.month?.request_count || 0}次`}
                    />
                </ProCard>
                <ProCard colSpan={8}>
                    <Statistic
                        title="历史总计 Tokens"
                        value={overview?.all_time?.total_tokens || 0}
                        suffix={`/ ${overview?.all_time?.request_count || 0}次`}
                    />
                </ProCard>
            </ProCard>

            <Card title="每日消耗趋势" bordered={false} style={{ marginBottom: 16 }} loading={loading}>
                {dailyData.length > 0 ? (
                    <div style={{ height: 350 }}>
                        <Line {...config} />
                    </div>
                ) : (
                    <div style={{ height: 350, display: 'flex', justifyContent: 'center', alignItems: 'center', color: '#999' }}>
                        尚无数据
                    </div>
                )}
            </Card>

            <ProTable
                headerTitle="用户消耗排行 (TOP 50)"
                rowKey="user_id"
                columns={columns}
                dataSource={userStats}
                loading={loading}
                search={false}
                options={false}
                pagination={false}
                cardBordered
            />
        </PageContainer>
    );
};

export default TokenUsageList;
