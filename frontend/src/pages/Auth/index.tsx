/**
 * 登录/注册页面
 * 手机号 + 密码，支持注册/登录 Tab 切换
 */

import { useState, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { useDispatch } from 'react-redux';
import { Toast } from 'antd-mobile';
import { setAuth } from '@/store/authSlice';
import { registerUser, loginUser } from '@/api';
import styles from './index.module.less';

type AuthMode = 'login' | 'register';

export default function Auth() {
    const navigate = useNavigate();
    const dispatch = useDispatch();

    const [mode, setMode] = useState<AuthMode>('login');
    const [phone, setPhone] = useState('');
    const [password, setPassword] = useState('');
    const [loading, setLoading] = useState(false);

    const handleSubmit = useCallback(async () => {
        // 校验
        if (!/^1[3-9]\d{9}$/.test(phone)) {
            Toast.show({ content: '请输入正确的手机号', icon: 'fail' });
            return;
        }
        if (password.length < 6) {
            Toast.show({ content: '密码至少6位', icon: 'fail' });
            return;
        }

        setLoading(true);
        try {
            const result: any = mode === 'register'
                ? await registerUser(phone, password)
                : await loginUser(phone, password);

            if (result.success) {
                dispatch(setAuth({
                    token: result.token,
                    user: result.user,
                    maxFreeRounds: result.free_chat_rounds,
                }));
                Toast.show({ content: mode === 'register' ? '注册成功' : '登录成功', icon: 'success' });
                // 跳转回对话页或首页
                navigate(-1);
            } else {
                Toast.show({ content: result.error || '操作失败', icon: 'fail' });
            }
        } catch (err: any) {
            Toast.show({ content: err?.message || '网络错误', icon: 'fail' });
        } finally {
            setLoading(false);
        }
    }, [mode, phone, password, dispatch, navigate]);

    return (
        <div className={styles.container}>
            <div className={styles.card}>
                <h1 className={styles.title}>AI助手</h1>
                <p className={styles.subtitle}>
                    {mode === 'login' ? '登录解锁无限对话' : '注册新账号'}
                </p>

                {/* Tab 切换 */}
                <div className={styles.tabs}>
                    <button
                        className={`${styles.tab} ${mode === 'login' ? styles.tabActive : ''}`}
                        onClick={() => setMode('login')}
                    >
                        登录
                    </button>
                    <button
                        className={`${styles.tab} ${mode === 'register' ? styles.tabActive : ''}`}
                        onClick={() => setMode('register')}
                    >
                        注册
                    </button>
                </div>

                {/* 表单 */}
                <div className={styles.form}>
                    <input
                        className={styles.input}
                        type="tel"
                        placeholder="请输入手机号"
                        maxLength={11}
                        value={phone}
                        onChange={(e) => setPhone(e.target.value)}
                    />
                    <input
                        className={styles.input}
                        type="password"
                        placeholder="请输入密码（至少6位）"
                        value={password}
                        onChange={(e) => setPassword(e.target.value)}
                        onKeyDown={(e) => e.key === 'Enter' && handleSubmit()}
                    />
                    <button
                        className={styles.submitBtn}
                        onClick={handleSubmit}
                        disabled={loading}
                    >
                        {loading ? '处理中...' : mode === 'login' ? '登 录' : '注 册'}
                    </button>
                </div>

                {/* 底部链接 */}
                <button className={styles.backBtn} onClick={() => navigate(-1)}>
                    ← 返回
                </button>
            </div>
        </div>
    );
}
