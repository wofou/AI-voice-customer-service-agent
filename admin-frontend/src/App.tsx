import React from 'react';
import { BrowserRouter, Routes, Route, Navigate, useLocation } from 'react-router-dom';
import { AuthProvider, useAuth } from './contexts/AuthContext';
import { Spin } from 'antd';

// Layout & Pages
import BasicLayout from './layouts/BasicLayout';
import Login from './pages/Login';
import Dashboard from './pages/Dashboard';
import UserList from './pages/UserList';
import ConversationList from './pages/ConversationList';
import FeedbackList from './pages/FeedbackList';
import AiConfigList from './pages/AiConfigList';
import AiConfigEdit from './pages/AiConfigEdit';
import KnowledgeList from './pages/KnowledgeList';
import TokenUsageList from './pages/TokenUsageList';
import QualityAnalysis from './pages/QualityAnalysis';
import CrmTagRuleList from './pages/CrmTagRuleList';
import CrmLeadList from './pages/CrmLeadList';
import CrmTaskList from './pages/CrmTaskList';
import RagAnalysis from './pages/RagAnalysis';
import BusinessFacts from './pages/BusinessFacts';
import HandoffList from './pages/HandoffList';

// 路由守卫：未登录抛到 /login
const RequireAuth: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user, loading } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', height: '100vh' }}>
        <Spin size="large" />
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  return <>{children}</>;
};

const AppRoutes = () => {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      {/* 受保护的管理路由 */}
      <Route
        path="/"
        element={
          <RequireAuth>
            <BasicLayout />
          </RequireAuth>
        }
      >
        <Route index element={<Navigate to="/dashboard" replace />} />
        <Route path="dashboard" element={<Dashboard />} />
        <Route path="users" element={<UserList />} />
        <Route path="conversations" element={<ConversationList />} />
        <Route path="feedbacks" element={<FeedbackList />} />
        <Route path="ai-configs" element={<AiConfigList />} />
        <Route path="ai-config/new" element={<AiConfigEdit />} />
        <Route path="ai-config/edit/:id" element={<AiConfigEdit />} />
        <Route path="knowledge" element={<KnowledgeList />} />
        <Route path="token-usage" element={<TokenUsageList />} />
        <Route path="analysis" element={<QualityAnalysis />} />
        {/* CRM 相关路由 */}
        <Route path="crm/tag-rules" element={<CrmTagRuleList />} />
        <Route path="crm/leads" element={<CrmLeadList />} />
        <Route path="crm/tasks" element={<CrmTaskList />} />
        <Route path="crm/handoff" element={<HandoffList />} />
        {/* RAG 分析 */}
        <Route path="rag-analysis" element={<RagAnalysis />} />
        {/* 关键业务事实 */}
        <Route path="business-facts" element={<BusinessFacts />} />
      </Route>
    </Routes>
  );
};

function App() {
  return (
    <AuthProvider>
      <BrowserRouter basename="/ark-h5/admin">
        <AppRoutes />
      </BrowserRouter>
    </AuthProvider>
  );
}

export default App;
