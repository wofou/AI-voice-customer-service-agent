import React from 'react';

interface BrandLogoProps {
  className?: string;
  size?: number;
}

/**
 * AI助手 品牌 Logo
 * 设计语言：简约皇冠(王) + 极简折线(AI/科技)
 */
export default function BrandLogo({ className, size = 32 }: BrandLogoProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 40 40"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
    >
      {/* 渐变定义 */}
      <defs>
        <linearGradient id="logoGradient" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#4361EE" />
          <stop offset="100%" stopColor="#4CC9F0" />
        </linearGradient>
      </defs>
      
      {/* 极简皇冠轮廓 - 代表 "王" */}
      <path
        d="M8 28L5 12L12 18L20 8L28 18L35 12L32 28H8Z"
        fill="url(#logoGradient)"
        opacity="0.9"
      />
      
      {/* AI 科技折线装饰 */}
      <path
        d="M10 32H30M15 36H25"
        stroke="url(#logoGradient)"
        strokeWidth="2"
        strokeLinecap="round"
      />
      
      {/* 中心科技亮点 */}
      <circle cx="20" cy="20" r="2.5" fill="white" />
    </svg>
  );
}
