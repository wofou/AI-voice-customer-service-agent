import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

let passed = 0;
let failed = 0;

function assert(condition, message) {
  if (condition) {
    console.log(`  ✅ ${message}`);
    passed += 1;
    return;
  }

  console.log(`  ❌ ${message}`);
  failed += 1;
}

function read(relativePath) {
  return readFileSync(resolve(process.cwd(), relativePath), 'utf8');
}

function expectMatch(source, pattern, message) {
  assert(pattern.test(source), message);
}

function expectNoMatch(source, pattern, message) {
  assert(!pattern.test(source), message);
}

console.log('\n=== Test 1: Dialog 暗色主题变量 ===');
const globalLess = read('src/styles/global.less');

expectMatch(
  globalLess,
  /--adm-color-background:\s*@bg-secondary;/,
  'Dialog 背景应绑定到暗色面板变量'
);
expectMatch(
  globalLess,
  /--adm-color-text:\s*@text-secondary;/,
  'Dialog 正文应使用可读的浅色文字变量'
);
expectMatch(
  globalLess,
  /--adm-color-border:\s*@border-color;/,
  'Dialog 分隔线应绑定到暗色边框变量'
);
expectMatch(
  globalLess,
  /\.adm-dialog-title\s*\{[\s\S]*color:\s*@text-primary;/,
  'Dialog 标题应显式使用高对比文字颜色'
);

console.log('\n=== Test 2: 消息列表卡片文案对比度 ===');
const messagesLess = read('src/pages/Messages/index.module.less');

expectMatch(
  messagesLess,
  /\.timeStr\s*\{[\s\S]*color:\s*@text-secondary;/,
  '时间文案应提升到次级文字色'
);
expectMatch(
  messagesLess,
  /\.label\s*\{[\s\S]*color:\s*@text-secondary;/,
  '字段标签应提升到次级文字色'
);
expectMatch(
  messagesLess,
  /\.statusEnded\s*\{[\s\S]*color:\s*@text-secondary;/,
  '已结束状态文案应保持清晰可读'
);
expectNoMatch(
  messagesLess,
  /rgba\(255,\s*255,\s*255,\s*0\.(45|5)\)/,
  '消息列表不应继续使用过暗的 0.45/0.5 文本透明度'
);

console.log('\n=== Test 3: 分享弹窗链接颜色继承暗色主题 ===');
const messageDetail = read('src/pages/MessageDetail/index.tsx');
const chatPage = read('src/pages/Chat/index.tsx');

expectNoMatch(
  messageDetail,
  /color:\s*'#666'/,
  '消息详情分享弹窗不应写死深灰链接颜色'
);
expectNoMatch(
  chatPage,
  /color:\s*'#666'/,
  '聊天页分享弹窗不应写死深灰链接颜色'
);

console.log(`\n=== 结果: ${passed} passed, ${failed} failed ===\n`);
process.exit(failed > 0 ? 1 : 0);
