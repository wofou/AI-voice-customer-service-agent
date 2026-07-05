/**
 * 错误边界组件
 *
 * 捕获子组件树中的 JavaScript 错误，防止整个应用白屏崩溃。
 * 显示友好的错误提示界面，支持用户点击重试。
 */

import React, { Component, ErrorInfo } from 'react';
import logger from '@/utils/logger';

interface Props {
    children: React.ReactNode;
    /** 自定义回退 UI（可选） */
    fallback?: React.ReactNode;
}

interface State {
    hasError: boolean;
    error: Error | null;
}

class ErrorBoundary extends Component<Props, State> {
    constructor(props: Props) {
        super(props);
        this.state = { hasError: false, error: null };
    }

    static getDerivedStateFromError(error: Error): State {
        return { hasError: true, error };
    }

    componentDidCatch(error: Error, errorInfo: ErrorInfo) {
        logger.error('[ErrorBoundary] 捕获到未处理错误:', error);
        logger.error('[ErrorBoundary] 组件堆栈:', errorInfo.componentStack);
    }

    /** 重置错误状态并重试 */
    handleRetry = () => {
        this.setState({ hasError: false, error: null });
    };

    /** 返回首页 */
    handleGoHome = () => {
        window.location.href = '/';
    };

    render() {
        if (this.state.hasError) {
            // 如果传入了自定义 fallback，使用它
            if (this.props.fallback) {
                return this.props.fallback;
            }

            // 默认错误提示 UI
            return (
                <div style={styles.container}>
                    <div style={styles.card}>
                        <div style={styles.icon}>😵</div>
                        <h2 style={styles.title}>哎呀，出问题了</h2>
                        <p style={styles.message}>
                            页面遇到了一个意外错误，请尝试刷新或返回首页。
                        </p>
                        {this.state.error && (
                            <p style={styles.errorDetail}>
                                {this.state.error.message}
                            </p>
                        )}
                        <div style={styles.actions}>
                            <button style={styles.retryBtn} onClick={this.handleRetry}>
                                🔄 重试
                            </button>
                            <button style={styles.homeBtn} onClick={this.handleGoHome}>
                                🏠 返回首页
                            </button>
                        </div>
                    </div>
                </div>
            );
        }

        return this.props.children;
    }
}

/** 内联样式 — 错误边界不依赖外部 CSS，确保在任何情况下都能正常渲染 */
const styles: Record<string, React.CSSProperties> = {
    container: {
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        minHeight: '100vh',
        background: 'linear-gradient(135deg, #1a1a2e 0%, #16213e 100%)',
        padding: '20px',
    },
    card: {
        background: 'rgba(255,255,255,0.08)',
        borderRadius: '16px',
        padding: '40px 32px',
        textAlign: 'center' as const,
        maxWidth: '380px',
        width: '100%',
        backdropFilter: 'blur(12px)',
        border: '1px solid rgba(255,255,255,0.1)',
    },
    icon: {
        fontSize: '48px',
        marginBottom: '16px',
    },
    title: {
        color: '#fff',
        fontSize: '20px',
        fontWeight: 600,
        margin: '0 0 8px',
    },
    message: {
        color: 'rgba(255,255,255,0.6)',
        fontSize: '14px',
        lineHeight: '1.6',
        margin: '0 0 16px',
    },
    errorDetail: {
        color: 'rgba(255,100,100,0.8)',
        fontSize: '12px',
        background: 'rgba(255,0,0,0.1)',
        borderRadius: '8px',
        padding: '8px 12px',
        margin: '0 0 20px',
        wordBreak: 'break-all' as const,
    },
    actions: {
        display: 'flex',
        gap: '12px',
        justifyContent: 'center',
    },
    retryBtn: {
        padding: '10px 24px',
        borderRadius: '8px',
        border: 'none',
        background: 'linear-gradient(135deg, #667eea 0%, #764ba2 100%)',
        color: '#fff',
        fontSize: '14px',
        fontWeight: 600,
        cursor: 'pointer',
    },
    homeBtn: {
        padding: '10px 24px',
        borderRadius: '8px',
        border: '1px solid rgba(255,255,255,0.2)',
        background: 'transparent',
        color: '#fff',
        fontSize: '14px',
        fontWeight: 600,
        cursor: 'pointer',
    },
};

export default ErrorBoundary;
