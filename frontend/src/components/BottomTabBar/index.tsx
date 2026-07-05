/**
 * 底部通用 Tab 导航栏
 * - 首页 / 开始对话(中间突出) / 个人中心
 * - 在对话页面时隐藏"开始对话"Tab
 * - 点击"开始对话"会先拉取场景配置、解锁 AudioContext，再跳转
 */
import { useCallback, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { useDispatch, useSelector } from 'react-redux';
import { Toast } from 'antd-mobile';
import type { RootState } from '@/store';
import { updateScene, updateSceneConfig, updateRTCConfig } from '@/store/roomSlice';
import { useTranslation } from 'react-i18next';
import Apis from '@/api';
import type { SceneConfig, RTCConfig } from '@/types';
import styles from './index.module.less';

// ====== 精美品牌化图标组件 ======

/** 首页图标：房屋轮廓 */
const HomeIcon = () => (
    <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" />
        <polyline points="9 22 9 12 15 12 15 22" />
    </svg>
);

/** 开始对话图标：品牌皇冠 + 核心脉冲（中间大图标使用） */
const ChatTabIcon = () => (
    <svg width="32" height="32" viewBox="0 0 40 40" fill="none" xmlns="http://www.w3.org/2000/svg">
        <defs>
            <linearGradient id="chatTabGradient" x1="0%" y1="0%" x2="100%" y2="100%">
                <stop offset="0%" stopColor="#FFFFFF" />
                <stop offset="100%" stopColor="#A5B4FC" />
            </linearGradient>
        </defs>
        {/* 极简皇冠变体 */}
        <path
            d="M10 25L8 14L14 19L20 11L26 19L32 14L30 25H10Z"
            fill="url(#chatTabGradient)"
        />
        {/* 科技点缀 */}
        <circle cx="20" cy="27" r="3" fill="#6366F1" />
        <circle cx="20" cy="27" r="6" stroke="#6366F1" strokeOpacity="0.3" strokeWidth="2" />
    </svg>
);

/** 个人中心图标：六边形徽章 + 用户剪影 */
const ProfileIcon = () => (
    <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <path d="M12 2l9 4.5V17.5L12 22 3 17.5V6.5L12 2z" />
        <circle cx="12" cy="10" r="3" />
        <path d="M7 18c0-2 2-3 5-3s5 1 5 3" />
    </svg>
);

export default function BottomTabBar() {
    const location = useLocation();
    const navigate = useNavigate();
    const dispatch = useDispatch();
    const currentPath = location.pathname;
    const { scene } = useSelector((state: RootState) => state.room);
    const [starting, setStarting] = useState(false);
    const { t } = useTranslation();

    /** 点击"开始对话"：拉取场景 → 解锁音频 → 跳转 */
    const handleStartChat = useCallback(async () => {
        if (starting) return;
        setStarting(true);

        try {
            // 如果 Redux 中已有场景数据，跳过 API 拉取
            if (!scene) {
                const { scenes } = await Apis.getScenes();
                if (!scenes?.length) {
                    Toast.show({ content: t('common.error'), icon: 'fail' });
                    return;
                }

                dispatch(updateScene(scenes[0].scene.id));
                dispatch(
                    updateSceneConfig(
                        scenes.reduce<Record<string, SceneConfig>>((map, item) => {
                            map[item.scene.id] = item.scene;
                            return map;
                        }, {})
                    )
                );
                dispatch(
                    updateRTCConfig(
                        scenes.reduce<Record<string, RTCConfig>>((map, item) => {
                            map[item.scene.id] = item.rtc;
                            return map;
                        }, {})
                    )
                );
            }

            // 在用户点击上下文中解锁 AudioContext（浏览器 autoplay policy）
            try {
                const ctx = new AudioContext();
                ctx.resume().then(() => ctx.close()).catch(() => { });
            } catch { }

            navigate('/chat');
        } catch (err) {
            Toast.show({ content: t('common.error'), icon: 'fail' });
            console.error(err);
        } finally {
            setStarting(false);
        }
    }, [starting, scene, dispatch, navigate]);

    // 预定义的 3 个 Tab (2+1 布局)
    const tabs = [
        { key: '/home', label: t('nav.home', '首页'), icon: <HomeIcon /> },
        { key: '/chat', label: t('nav.chat', '开始对话'), icon: <ChatTabIcon />, isCenter: true },
        { key: '/profile', label: t('nav.profile', '个人中心'), icon: <ProfileIcon /> },
    ];

    // 如果在对话页面，隐藏"开始对话"Tab
    const visibleTabs = currentPath === '/chat'
        ? tabs.filter(t => !t.isCenter)
        : tabs;

    const handleTabClick = (tab: typeof tabs[0]) => {
        if (tab.isCenter) {
            handleStartChat();
        } else {
            navigate(tab.key);
        }
    };

    return (
        <div className={styles.tabBar}>
            {visibleTabs.map(tab => (
                <div
                    key={tab.key}
                    className={`${styles.tabItem}
            ${currentPath === tab.key ? styles.active : ''}
            ${tab.isCenter ? styles.centerTab : ''}
            ${tab.isCenter && starting ? styles.loading : ''}
          `}
                    onClick={() => handleTabClick(tab)}
                >
                    <div className={styles.icon}>
                        {tab.isCenter && starting ? '⏳' : tab.icon}
                    </div>
                    <div className={styles.label}>
                        {tab.isCenter && starting ? t('common.loading') : tab.label}
                    </div>
                </div>
            ))}
        </div>
    );
}
