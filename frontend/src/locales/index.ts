import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';
import LanguageDetector from 'i18next-browser-languagedetector';

// 引入翻译文件
import zh from './zh.json';
import en from './en.json';

i18n
  // 检测用户当前使用的语言
  // 按照优先级顺序从 localStorage -> sessionStorage -> navigator 中探测
  .use(LanguageDetector)
  // 将 i18n 实例传递给 react-i18next
  .use(initReactI18next)
  // 初始化 i18next
  .init({
    resources: {
      en: {
        translation: en,
      },
      zh: {
        translation: zh,
      },
    },
    fallbackLng: 'zh', // 默认语言失败时的回退语言
    debug: false,
    interpolation: {
      escapeValue: false, // React 已经自带防 XSS
    },
  });

export default i18n;
