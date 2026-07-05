import React, { useEffect, useState } from 'react';
import { ProCard, StatisticCard } from '@ant-design/pro-components';
import { adminApi } from '../../api';
import { message, Table, Tag } from 'antd';
import { Users, Activity, MessageSquare, ListTodo, ThumbsUp } from 'lucide-react';
import { Line, Pie } from '@ant-design/charts';

const Dashboard: React.FC = () => {
    const [data, setData] = useState<any>(null);
    const [loading, setLoading] = useState(true);

    useEffect(() => {
        fetchDashboard();
    }, []);

    const fetchDashboard = async () => {
        try {
            setLoading(true);
            const res: any = await adminApi.getDashboard();
            if (res.success) {
                setData(res.data);
            } else {
                message.error(res.error || '获取数据看板失败');
            }
        } catch (error) {
            console.error(error);
            message.error('请求异常');
        } finally {
            setLoading(false);
        }
    };

    const { users = {}, conversations = {}, daily_trend = [], top_active_users = [], feedback = {} } = data || {};

    // 格式化折线图数据（合并 session 和 message 到同一数组用于多折线，或者用双轴）
    const lineData: any[] = [];
    daily_trend.forEach((item: any) => {
        lineData.push({ date: item.date, type: '会话数', value: item.sessions });
        lineData.push({ date: item.date, type: '消息数', value: item.messages });
    });

    const lineConfig = {
        data: lineData,
        xField: 'date',
        yField: 'value',
        colorField: 'type',
        shapeField: 'smooth',
        point: {
            shapeField: 'circle',
            size: 4,
        },
        interaction: {
            tooltip: {
                marker: false,
            },
        },
        style: {
            lineWidth: 2,
        },
    };

    // 反馈饼图数据
    const pieData = [
        { type: '点赞', value: feedback.like || 0 },
        { type: '点踩', value: feedback.dislike || 0 },
    ].filter(item => item.value > 0);

    const pieConfig = {
        data: pieData,
        angleField: 'value',
        colorField: 'type',
        radius: 0.8,
        label: {
            text: (d: any) => `${d.type}: ${d.value}`,
            style: {
                fontWeight: 'bold',
            },
        },
        legend: {
            color: {
                title: false,
                position: 'right',
                rowPadding: 5,
            },
        },
        tooltip: {
            name: '数量',
            value: 'value',
        },
    };

    // 排行榜列
    const topUsersColumns = [
        {
            title: '排名',
            dataIndex: 'rank',
            key: 'rank',
            width: 60,
            render: (text: number) => {
                let color = 'default';
                if (text === 1) color = 'gold';
                if (text === 2) color = 'silver';
                if (text === 3) color = 'bronze';
                return <Tag color={color !== 'default' ? color : undefined}>{text}</Tag>;
            },
        },
        { title: '昵称', dataIndex: 'nickname', key: 'nickname' },
        { title: '手机号', dataIndex: 'phone', key: 'phone' },
        { title: '会话数', dataIndex: 'session_count', key: 'session_count', sorter: (a: any, b: any) => a.session_count - b.session_count },
        { title: '消息数', dataIndex: 'message_count', key: 'message_count', sorter: (a: any, b: any) => a.message_count - b.message_count },
    ];

    return (
        <div style={{ padding: 24, background: '#f5f5f5', minHeight: '100%' }}>
            {/* 1. 核心数据指标 */}
            <ProCard title="概况总览" gutter={16} ghost loading={loading}>
                <StatisticCard
                    statistic={{
                        title: '总用户数',
                        value: users.total || 0,
                        icon: <Users size={32} color="#1890ff" />,
                        description: `今日新增: ${users.today_new || 0} | 周活跃: ${users.weekly_active || 0}`
                    }}
                />
                <StatisticCard
                    statistic={{
                        title: '总会话数',
                        value: conversations.total_sessions || 0,
                        icon: <ListTodo size={32} color="#faad14" />,
                        description: `今日新增会话: ${conversations.today_sessions || 0}`
                    }}
                />
                <StatisticCard
                    statistic={{
                        title: '总消息数',
                        value: conversations.total_messages || 0,
                        icon: <MessageSquare size={32} color="#eb2f96" />,
                        description: `今日新增消息: ${conversations.today_messages || 0}`
                    }}
                />
                <StatisticCard
                    statistic={{
                        title: 'AI 满意率',
                        value: feedback.total > 0 ? `${feedback.satisfaction_rate}%` : '暂无',
                        icon: <ThumbsUp size={32} color="#52c41a" />,
                        description: `总反馈: ${feedback.total || 0} 次`
                    }}
                />
            </ProCard>

            {/* 2. 图表分析 */}
            <ProCard gutter={16} ghost style={{ marginTop: 24 }} loading={loading}>
                <ProCard colSpan={16} title="近 7 天对话趋势" bordered>
                    {daily_trend.length > 0 ? (
                        <div style={{ height: 300 }}>
                            <Line {...lineConfig} />
                        </div>
                    ) : (
                        <div style={{ height: 300, display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#999' }}>暂无数据</div>
                    )}
                </ProCard>
                <ProCard colSpan={8} title="用户反馈分布" bordered>
                    {pieData.length > 0 ? (
                        <div style={{ height: 300 }}>
                            <Pie {...pieConfig} />
                        </div>
                    ) : (
                        <div style={{ height: 300, display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#999' }}>暂无反馈数据</div>
                    )}
                </ProCard>
            </ProCard>

            {/* 3. 排行榜 */}
            <ProCard title="活跃用户排行 (Top 10)" style={{ marginTop: 24 }} loading={loading} bordered>
                <Table
                    columns={topUsersColumns}
                    dataSource={top_active_users}
                    rowKey="user_id"
                    pagination={false}
                    size="small"
                />
            </ProCard>
        </div>
    );
};

export default Dashboard;
