import React, { useMemo, useState, useCallback } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import styles from './index.module.less';

interface MarkdownRendererProps {
  content: string;
}

const MarkdownRenderer: React.FC<MarkdownRendererProps> = ({ content }) => {
  // 全屏查看的图片 URL
  const [viewingImage, setViewingImage] = useState<string | null>(null);

  // 处理一键复制代码块
  const handleCopyCode = useCallback((text: string) => {
    try {
      if (navigator.clipboard) {
        navigator.clipboard.writeText(text);
      } else {
        const textarea = document.createElement('textarea');
        textarea.value = text;
        textarea.style.cssText = 'position:fixed;left:-9999px;top:-9999px;opacity:0';
        document.body.appendChild(textarea);
        textarea.select();
        document.execCommand('copy');
        document.body.removeChild(textarea);
      }
    } catch {} // 忽略静默错误
  }, []);

  const components = useMemo(
    () => ({
      // 重写代码块渲染，添加一键复制并且区分行内代码与块级代码
      code({ node, inline, className, children, ...props }: any) {
        const match = /language-(\w+)/.exec(className || '');
        const codeText = String(children).replace(/\n$/, '');

        if (!inline) {
          return (
            <div className={styles.codeBlockWrapper}>
              {match && match[1] && (
                <div className={styles.codeBlockHeader}>
                  <span className={styles.codeLang}>{match[1]}</span>
                  <button 
                    className={styles.codeCopyBtn} 
                    onClick={() => handleCopyCode(codeText)}
                  >
                    复制
                  </button>
                </div>
              )}
              {!match && (
                 <div className={styles.codeBlockHeader}>
                  <span className={styles.codeLang}>code</span>
                  <button 
                    className={styles.codeCopyBtn} 
                    onClick={() => handleCopyCode(codeText)}
                  >
                    复制
                  </button>
                </div>
              )}
              <pre className={styles.pre}>
                <code className={`${className} ${styles.codeBlock}`} {...props}>
                  {children}
                </code>
              </pre>
            </div>
          );
        }
        return (
          <code className={styles.inlineCode} {...props}>
            {children}
          </code>
        );
      },
      // 表格增加横向滚动外壳防溢出
      table({ children, ...props }: any) {
        return (
          <div className={styles.tableWrapper}>
            <table className={styles.table} {...props}>
              {children}
            </table>
          </div>
        );
      },
      a({ node, children, ...props }: any) {
        return (
          <a target="_blank" rel="noopener noreferrer" className={styles.link} {...props}>
            {children}
          </a>
        );
      },
      // 图片渲染：自适应宽度 + 点击放大
      img({ node, src, alt, ...props }: any) {
        if (!src) return null;
        return (
          <span
            className={styles.imageWrapper}
            onClick={() => setViewingImage(src)}
          >
            <img
              src={src}
              alt={alt || '图片'}
              className={styles.inlineImage}
              loading="lazy"
              onError={(e) => {
                const target = e.currentTarget;
                target.style.display = 'none';
                const fallback = target.nextElementSibling as HTMLElement;
                if (fallback) fallback.style.display = 'flex';
              }}
            />
            <span className={styles.imageFallback}>
              <span className={styles.imageIcon}>🖼️</span>
              <span>图片加载失败</span>
            </span>
            {alt && <span className={styles.imageCaption}>{alt}</span>}
          </span>
        );
      },
    }),
    [handleCopyCode]
  );

  return (
    <div className={styles.markdownContainer}>
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
        {content}
      </ReactMarkdown>
      {/* 全屏图片查看弹层 */}
      {viewingImage && (
        <div
          className={styles.imageOverlay}
          onClick={() => setViewingImage(null)}
        >
          <img
            src={viewingImage}
            alt="查看大图"
            className={styles.imageOverlayImg}
            onClick={(e) => e.stopPropagation()}
          />
          <button
            className={styles.imageOverlayClose}
            onClick={() => setViewingImage(null)}
          >
            ✕
          </button>
        </div>
      )}
    </div>
  );
};

export default React.memo(MarkdownRenderer);
