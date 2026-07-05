/**
 * RTC 相关工具函数
 * TLV 编解码：用于 RTC 二进制消息的打包和解析
 *
 * TLV 格式（与火山引擎 RTC AIGC 一致）：
 *   | Type (4 bytes ASCII) | Length (4 bytes big-endian) | Value (N bytes UTF-8) |
 *   示例 type: "subv"(字幕), "conv"(状态), "tool"(Function Call), "ctrl"(控制), "func"(回复)
 */

/**
 * 字符串转 TLV 格式二进制
 * @param str JSON 字符串
 * @param type 4 字符 ASCII 类型（subv / conv / tool / ctrl / func）
 */
export function string2tlv(str: string, type: string): ArrayBuffer {
  // Type: 4 bytes ASCII
  const typeBuffer = new Uint8Array(4);
  for (let i = 0; i < type.length && i < 4; i++) {
    typeBuffer[i] = type.charCodeAt(i);
  }

  // Value: UTF-8 encoded
  const valueBuffer = new TextEncoder().encode(str);

  // Length: 4 bytes big-endian
  const len = valueBuffer.length;

  // Total: 4 (type) + 4 (length) + N (value) = 8 + N
  const tlvBuffer = new Uint8Array(8 + valueBuffer.length);

  // Set Type
  tlvBuffer.set(typeBuffer, 0);

  // Set Length (big-endian)
  tlvBuffer[4] = (len >> 24) & 0xff;
  tlvBuffer[5] = (len >> 16) & 0xff;
  tlvBuffer[6] = (len >> 8) & 0xff;
  tlvBuffer[7] = len & 0xff;

  // Set Value
  tlvBuffer.set(valueBuffer, 8);

  return tlvBuffer.buffer;
}

/**
 * TLV 格式二进制转字符串
 *
 * TLV 数据格式：
 *   | magic number (4 bytes ASCII) | length (4 bytes big-endian) | value (UTF-8) |
 *
 * @param tlvBuffer 二进制 TLV 数据
 * @returns { type: 'subv'|'conv'|'tool'|..., value: JSON字符串 }
 */
export function tlv2String(tlvBuffer: ArrayBuffer): { type: string; value: string } {
  // Type: 前 4 字节 ASCII
  const typeBytes = new Uint8Array(tlvBuffer, 0, 4);
  let type = '';
  for (let i = 0; i < typeBytes.length; i++) {
    type += String.fromCharCode(typeBytes[i]);
  }

  // Length: 4~7 字节 big-endian
  const lengthBytes = new Uint8Array(tlvBuffer, 4, 4);
  const length =
    (lengthBytes[0] << 24) | (lengthBytes[1] << 16) | (lengthBytes[2] << 8) | lengthBytes[3];

  // Value: 第 8 字节开始
  const valueBytes = new Uint8Array(tlvBuffer, 8);
  const value = new TextDecoder().decode(valueBytes.subarray(0, length));

  return { type, value };
}
