import React, { createContext, useContext, useState, useEffect, ReactNode } from 'react';
import { authApi } from '../api';
import { message } from 'antd';

interface User {
    id: number;
    phone: string;
    nickname: string;
    is_admin?: boolean;
}

interface AuthContextType {
    user: User | null;
    loading: boolean;
    login: (token: string, user: User) => void;
    logout: () => void;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export const AuthProvider: React.FC<{ children: ReactNode }> = ({ children }) => {
    const [user, setUser] = useState<User | null>(null);
    const [loading, setLoading] = useState(true);

    useEffect(() => {
        const initAuth = async () => {
            const token = localStorage.getItem('admin_token');
            if (token) {
                try {
                    const res: any = await authApi.getMe();
                    if (res.success && res.user) {
                        // 检查是否为管理员 (可通过 /api/auth/me 返回或在请求错误拦截中处理，这里简单直接保存)
                        // 注意：当前后端的 /me 接口暂时没返回 is_admin，后续可以补充。
                        // 即使前端放行，服务端接口也会拦截非 admin 的请求。
                        setUser(res.user);
                    } else {
                        localStorage.removeItem('admin_token');
                    }
                } catch (error) {
                    localStorage.removeItem('admin_token');
                }
            }
            setLoading(false);
        };

        initAuth();
    }, []);

    const login = (token: string, userData: User) => {
        localStorage.setItem('admin_token', token);
        setUser(userData);
    };

    const logout = () => {
        localStorage.removeItem('admin_token');
        setUser(null);
        window.location.href = '/ark-h5/admin/login';
    };

    return (
        <AuthContext.Provider value={{ user, loading, login, logout }}>
            {children}
        </AuthContext.Provider>
    );
};

export const useAuth = () => {
    const context = useContext(AuthContext);
    if (context === undefined) {
        throw new Error('useAuth must be used within an AuthProvider');
    }
    return context;
};
