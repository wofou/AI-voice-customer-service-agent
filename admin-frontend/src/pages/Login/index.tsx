import React, { useState } from 'react';
import { message } from 'antd';
import { useNavigate, useLocation } from 'react-router-dom';
import { authApi } from '../../api';
import { useAuth } from '../../contexts/AuthContext';
import { Smartphone, Lock, Eye, EyeOff } from 'lucide-react';
import logoImg from '../../assets/logo.png';

const Login: React.FC = () => {
    const [loading, setLoading] = useState(false);
    const [phone, setPhone] = useState('');
    const [password, setPassword] = useState('');
    const [showPassword, setShowPassword] = useState(false);

    const navigate = useNavigate();
    const location = useLocation();
    const { login } = useAuth();

    const from = location.state?.from?.pathname || '/dashboard';

    const handleSubmit = async (e: React.FormEvent) => {
        e.preventDefault();
        
        if (!phone || !password) {
            message.warning('请输入手机号和密码');
            return;
        }

        setLoading(true);
        try {
            const res: any = await authApi.login({ phone, password });
            if (res.success && res.token) {
                localStorage.setItem('admin_token', res.token);
                const meRes: any = await authApi.getMe();

                if (meRes.success && meRes.user) {
                    // 检查管理员权限
                    if (!meRes.user.is_admin) {
                        localStorage.removeItem('admin_token');
                        message.error('该账号无管理员权限，请使用管理员账号登录');
                        return;
                    }
                    login(res.token, meRes.user);
                    message.success('登录成功');
                    navigate(from, { replace: true });
                } else {
                    message.error('无法获取用户信息');
                }
            } else {
                message.error(res.error || '登录失败');
            }
        } catch (error) {
            // Error handling relies on axios interceptors
        } finally {
            setLoading(false);
        }
    };

    return (
        <div className="font-display text-slate-900 dark:text-slate-100 min-h-screen bg-background-light dark:bg-background-dark">
            <div className="flex min-h-screen">
                {/* Left Side: Illustration & Branding */}
                <div className="hidden lg:flex lg:w-1/2 flex-col justify-between p-12 bg-primary/10 relative overflow-hidden">
                    <div className="relative z-10">
                        <div className="flex items-center gap-3 text-primary">
                            <div className="size-10 rounded-xl bg-primary/10 flex items-center justify-center text-primary">
                                <img src={logoImg} alt="Logo" className="w-6 h-6 object-contain" />
                            </div>
                            <h1 className="text-2xl font-bold tracking-tight">AI助手</h1>
                        </div>
                    </div>
                    
                    <div className="relative z-10">
                        <h2 className="text-4xl font-extrabold leading-tight mb-6">
                            探索人工智能的<br />
                            无限可能性
                        </h2>
                        <p className="text-slate-600 dark:text-slate-400 text-lg max-w-md">
                            专为高效工作设计的 AI 助手，帮助您处理复杂任务，释放创造力。
                        </p>
                    </div>
                    
                    <div className="relative z-10 flex gap-6">
                        <div className="flex flex-col">
                            <span className="text-2xl font-bold">10M+</span>
                            <span className="text-sm text-slate-500">活跃用户</span>
                        </div>
                        <div className="flex flex-col">
                            <span className="text-2xl font-bold">99.9%</span>
                            <span className="text-sm text-slate-500">响应率</span>
                        </div>
                    </div>
                    
                    {/* Abstract Background Shapes */}
                    <div className="absolute top-[-10%] right-[-10%] w-96 h-96 bg-primary/20 rounded-full blur-3xl"></div>
                    <div className="absolute bottom-[-5%] left-[-5%] w-64 h-64 bg-primary/10 rounded-full blur-2xl"></div>
                </div>

                {/* Right Side: Login Form */}
                <div className="w-full lg:w-1/2 flex items-center justify-center p-6 sm:p-12">
                    <div className="w-full max-w-md space-y-8">
                        <div className="text-center lg:text-left">
                            <div className="lg:hidden flex justify-center mb-8">
                                <div className="flex items-center gap-2 text-primary">
                                    <img src={logoImg} alt="Logo" className="w-10 h-10 object-contain" />
                                    <span className="text-2xl font-bold">AI助手</span>
                                </div>
                            </div>
                            <h2 className="text-3xl font-bold text-slate-900 dark:text-white">欢迎回来</h2>
                            <p className="mt-2 text-slate-600 dark:text-slate-400">请输入您的账号信息以登录AI助手管理后台</p>
                        </div>

                        <form className="mt-8 space-y-6" onSubmit={handleSubmit}>
                            <div className="space-y-4">
                                <div>
                                    <label className="block text-sm font-medium text-slate-700 dark:text-slate-300 mb-1" htmlFor="phone">
                                        手机号
                                    </label>
                                    <div className="relative">
                                        <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                                            <Smartphone className="text-slate-400" size={20} />
                                        </div>
                                        <input
                                            id="phone"
                                            name="phone"
                                            type="tel"
                                            required
                                            value={phone}
                                            onChange={(e) => setPhone(e.target.value)}
                                            className="block w-full pl-10 pr-3 py-3 border border-solid border-slate-200 dark:border-slate-700 rounded-xl bg-white dark:bg-slate-800 text-slate-900 dark:text-white placeholder-slate-400 box-border outline-none m-0 focus:outline-none focus:ring-2 focus:ring-primary focus:border-transparent transition-all"
                                            placeholder="请输入管理员手机号"
                                        />
                                    </div>
                                </div>
                                
                                <div>
                                    <label className="block text-sm font-medium text-slate-700 dark:text-slate-300 mb-1" htmlFor="password">
                                        密码
                                    </label>
                                    <div className="relative">
                                        <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                                            <Lock className="text-slate-400" size={20} />
                                        </div>
                                        <input
                                            id="password"
                                            name="password"
                                            type={showPassword ? 'text' : 'password'}
                                            required
                                            value={password}
                                            onChange={(e) => setPassword(e.target.value)}
                                            className="block w-full pl-10 pr-12 py-3 border border-solid border-slate-200 dark:border-slate-700 rounded-xl bg-white dark:bg-slate-800 text-slate-900 dark:text-white placeholder-slate-400 box-border outline-none m-0 focus:outline-none focus:ring-2 focus:ring-primary focus:border-transparent transition-all"
                                            placeholder="请输入密码"
                                        />
                                        <button
                                            type="button"
                                            onClick={() => setShowPassword(!showPassword)}
                                            className="absolute inset-y-0 right-0 pr-3 flex items-center bg-transparent border-none outline-none shadow-none m-0 p-0 cursor-pointer text-slate-400 hover:text-primary transition-colors"
                                        >
                                            {showPassword ? <EyeOff size={20} /> : <Eye size={20} />}
                                        </button>
                                    </div>
                                </div>
                            </div>

                            <div className="flex items-center justify-between">
                                <div className="flex items-center">
                                    <input
                                        id="remember-me"
                                        name="remember-me"
                                        type="checkbox"
                                        className="h-4 w-4 text-primary focus:ring-primary border-slate-300 rounded cursor-pointer"
                                    />
                                    <label htmlFor="remember-me" className="ml-2 block text-sm text-slate-600 dark:text-slate-400 cursor-pointer">
                                        记住我
                                    </label>
                                </div>
                            </div>

                            <div>
                                <button
                                    type="submit"
                                    disabled={loading}
                                    className="group relative w-full flex justify-center py-3 px-4 border border-transparent border-none outline-none m-0 cursor-pointer text-sm font-bold rounded-xl text-white bg-primary hover:bg-primary/90 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-primary transition-all shadow-lg shadow-primary/20 disabled:opacity-70 disabled:cursor-not-allowed"
                                >
                                    {loading ? '登录中...' : '立即登录'}
                                </button>
                            </div>
                        </form>
                    </div>
                </div>
            </div>
        </div>
    );
};

export default Login;
