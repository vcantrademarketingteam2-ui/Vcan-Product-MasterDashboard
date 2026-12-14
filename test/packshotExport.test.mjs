import test from 'node:test';
import assert from 'node:assert/strict';
import { writeFileSync } from 'node:fs';
import { crc32, makeZip } from '../src/packshotExport.js';

test('crc32 matches the known value for "hello"', () => {
  assert.equal(crc32(new TextEncoder().encode('hello')), 0x3610a686);
});

test('makeZip writes signatures, entry count and a readable layout', () => {
  const a = new TextEncoder().encode('AAA'), b = new Uint8Array([1, 2, 3, 4]);
  const z = makeZip([{ name: 'a.txt', data: a }, { name: 'b.bin', data: b }]);
  const v = new DataView(z.buffer);
  assert.equal(v.getUint32(0, true), 0x04034b50);
  const end = z.length - 22;
  assert.equal(v.getUint32(end, true), 0x06054b50);
  assert.equal(v.getUint16(end + 10, true), 2);
  assert.equal(v.getUint32(v.getUint32(end + 16, true), true), 0x02014b50);
  if (process.env.ZIP_OUT) writeFileSync(process.env.ZIP_OUT, z);
});
