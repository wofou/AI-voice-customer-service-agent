import React from 'react';
import { Outlet, useNavigate, useLocation } from 'react-router-dom';
import { ProLayout } from '@ant-design/pro-components';
import { LayoutDashboard, Users, MessageSquare, LogOut, ThumbsUp, Bot, Database, BarChart, Brain, Search, Shield } from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';
import { Dropdown } from 'antd';
import logoImg from '../assets/logo.png';

const BasicLayout: React.FC = () => {
    const navigate = useNavigate();
    const location = useLocation();
    const { user, logout } = useAuth();

    const menuData = [
        {
            path: '/dashboard',
            name: '数据看板',
            icon: <LayoutDashboard size={18} />,
        },
        {
            path: '/users',
            name: '用户管理',
            icon: <Users size={18} />,
        },
        {
            path: '/conversations',
            name: '对话记录',
            icon: <MessageSquare size={18} />,
        },
        {
            path: '/feedbacks',
            name: '反馈管理',
            icon: <ThumbsUp size={18} />,
        },
        {
            path: '/ai-configs',
            name: 'AI 设置',
            icon: <Bot size={18} />,
        },
        {
            path: '/knowledge',
            name: '知识库管理',
            icon: <Database size={18} />,
        },
        {
            path: '/business-facts',
            name: '关键事实',
            icon: <Shield size={18} />,
        },
        {
            path: '/token-usage',
            name: 'Token 消耗统计',
            icon: <BarChart size={18} />,
        },
        {
            path: '/analysis',
            name: '质量分析',
            icon: <Brain size={18} />,
        },
        {
            path: '/rag-analysis',
            name: 'RAG 检索分析',
            icon: <Search size={18} />,
        },
        {
            path: '/crm',
            name: '客户跟进管理',
            icon: <Users size={18} />, 
            routes: [
                { path: '/crm/handoff', name: '人工转接工作台' },
                { path: '/crm/tasks', name: '销售任务跟进' },
                { path: '/crm/leads', name: '线索公海大厅' },
                { path: '/crm/tag-rules', name: '自动鉴客标签规则' },
            ]
        },
    ];

    return (
        <ProLayout
            title="AI 管理后台"
            logo={<img src={logoImg} alt="logo" style={{ borderRadius: '4px' }} />}
            layout="mix"
            navTheme="light"
            fixSiderbar
            fixedHeader
            route={{
                routes: menuData,
            }}
            location={{
                pathname: location.pathname,
            }}
            menuItemRender={(item, dom) => (
                <a
                    onClick={(e) => {
                        e.preventDefault();
                        navigate(item.path || '/');
                    }}
                >
                    {dom}
                </a>
            )}
            avatarProps={{
                src: 'https://api.dicebear.com/7.x/bottts/svg?seed=admin',
                size: 'small',
                title: user?.nickname || user?.phone || 'Admin',
                render: (props, dom) => {
                    return (
                        <Dropdown
                            menu={{
                                items: [
                                    {
                                        key: 'logout',
                                        icon: <LogOut size={16} />,
                                        label: '退出登录',
                                        onClick: () => logout(),
                                    },
                                ],
                            }}
                        >
                            <div style={{ padding: '0 12px', cursor: 'pointer' }}>{dom}</div>
                        </Dropdown>
                    );
                },
            }}
        >
            <div style={{ minHeight: 'calc(100vh - 120px)' }}>
                <Outlet />
            </div>
        </ProLayout>
    );
};

export default BasicLayout;
