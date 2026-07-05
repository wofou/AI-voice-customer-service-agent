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

console.log('\n=== Test 1: 页面关闭清理请求路径 ===');
const chatPage = read('src/pages/Chat/index.tsx');

assert(
  /const url = ['"]\/ark-h5\/proxy\?Action=StopVoiceChat&Version=2024-12-01['"]/.test(chatPage),
  'StopVoiceChat sendBeacon 应使用带应用前缀的 /ark-h5/proxy'
);
assert(
  !/const url = ['"]\/proxy\?Action=StopVoiceChat&Version=2024-12-01['"]/.test(chatPage),
  'StopVoiceChat sendBeacon 不应请求根路径 /proxy'
);

console.log(`\n=== 结果: ${passed} passed, ${failed} failed ===\n`);
process.exit(failed > 0 ? 1 : 0);
