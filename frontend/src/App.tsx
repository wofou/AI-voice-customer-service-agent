import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import ErrorBoundary from '@/components/ErrorBoundary';
import AppLayout from '@/components/AppLayout';
import Home from '@/pages/Home';
import Chat from '@/pages/Chat';
import Auth from '@/pages/Auth';
import Profile from '@/pages/Profile';
import ProfileEdit from '@/pages/ProfileEdit';
import Messages from '@/pages/Messages';
import Checkin from '@/pages/Checkin';
import Settings from '@/pages/Settings';
import SharedView from '@/pages/SharedView';
import MessageDetail from '@/pages/MessageDetail';
import { useEffect } from 'react';
import { Toast, Dialog } from 'antd-mobile';
import { useRegisterSW } from 'virtual:pwa-register/react';
import { useTranslation } from 'react-i18next'; // Added this import

function App() {
  const {
    needRefresh: [needRefresh, setNeedRefresh],
    updateServiceWorker,
  } = useRegisterSW({
    onRegistered(r: ServiceWorkerRegistration | undefined) {
      console.log('SW Registered:', r);
    },
    onRegisterError(error: any) {
      console.log('SW registration error', error);
    },
  });

  // 处理 PWA 更新提示
  useEffect(() => {
    if (needRefresh) {
      Dialog.confirm({
        title: '🌟 发现新版本',
        content: '应用后台已下载了最新资源，是否立即加载体验新功能？',
        confirmText: '立即更新',
        cancelText: '稍后再说',
        onConfirm: () => {
          updateServiceWorker(true);
        },
        onCancel: () => {
          setNeedRefresh(false);
        }
      });
    }
  }, [needRefresh, updateServiceWorker, setNeedRefresh]);

  // 处理全局网络切换提示
  useEffect(() => {
    const handleOnline = () => {
      Toast.show({ content: '网络已恢复连接', icon: 'success' });
    };
    const handleOffline = () => {
      Toast.show({
        content: '当前网络已断开，您正在离线使用。对话功能可能受限。',
        icon: 'fail',
        duration: 3000
      });
    };
    window.addEventListener('online', handleOnline);
    window.addEventListener('offline', handleOffline);
    return () => {
      window.removeEventListener('online', handleOnline);
      window.removeEventListener('offline', handleOffline);
    };
  }, []);

  return (
    <ErrorBoundary>
      <BrowserRouter basename="/ark-h5">
        <Routes>
          <Route element={<AppLayout />}>
            <Route path="/" element={<Navigate to="/home" replace />} />
            <Route path="/home" element={<Home />} /> {/* 场景选择页 */}
            <Route path="/profile" element={<Profile />} />
          </Route>

          {/* 独立页面（无底部 Tab） */}
          <Route path="/chat" element={<Chat />} />
          <Route path="/auth" element={<Auth />} />
          <Route path="/profile/edit" element={<ProfileEdit />} />
          <Route path="/profile/messages" element={<Messages />} />
          <Route path="/profile/messages/:sessionId" element={<MessageDetail />} />
          <Route path="/profile/checkin" element={<Checkin />} />
          <Route path="/profile/settings" element={<Settings />} />
          <Route path="/shared/:token" element={<SharedView />} />
        </Routes>
      </BrowserRouter>
    </ErrorBoundary>
  );
}

export default App;
