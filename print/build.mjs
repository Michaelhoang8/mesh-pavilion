// Pack the page into one file that opens anywhere: node print/build.mjs
import { readFileSync, writeFileSync } from 'node:fs';
import { readStl } from './slice.js';

const at = (name) => new URL(name, import.meta.url);
const text = (name) => readFileSync(at(name), 'utf8').replaceAll('\r\n', '\n');
const base64 = (name) => readFileSync(at(name)).toString('base64');

/** The NIST part with each corner written once: how many corners, the corners, then three corner numbers a triangle. */
function squash() {
  const file = readFileSync(at('../sources/nist/artifact.stl')), tri = readStl(file.buffer.slice(file.byteOffset, file.byteOffset + file.length));
  const seen = new Map(), corners = [], faces = [];
  for (let i = 0; i < tri.length; i += 3) {
    const key = `${tri[i]},${tri[i + 1]},${tri[i + 2]}`;
    if (!seen.has(key)) { seen.set(key, seen.size); corners.push(tri[i], tri[i + 1], tri[i + 2]); }
    faces.push(seen.get(key));
  }
  const out = Buffer.alloc(4 + corners.length * 4 + faces.length * 2);
  out.writeUInt32LE(seen.size, 0);
  corners.forEach((v, i) => out.writeFloatLE(v, 4 + i * 4));
  faces.forEach((v, i) => out.writeUInt16LE(v, 4 + corners.length * 4 + i * 2));
  return out.toString('base64');
}

let page = text('page/source.html');
for (const [key, value] of Object.entries({
  '@@LINES@@': base64('page/Lines.woff2'),
  '@@TEXT@@': base64('page/Text400.woff2'),
  '@@BOLD@@': base64('page/Text700.woff2'),
  '@@AGAINST@@': JSON.stringify(JSON.parse(text('against.json'))),
  '@@PART@@': squash(),
  '@@CODE@@': (text('slice.js') + text('page/page.js')).replace(/^export /gm, ''),
}))
  page = page.replace(key, () => value);
writeFileSync(at('index.html'), page);
