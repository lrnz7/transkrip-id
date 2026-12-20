// Run with Node.js, no package installation required.
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const root = new URL('../web/', import.meta.url);
const read = file => readFileSync(new URL(file, root), 'utf8');
for (const file of ['app.js', 'results.js', 'sw.js']) {
  execFileSync(process.execPath, ['--check', fileURLToPath(new URL(file, root))]);
}
const html = read('index.html');
assert.match(html, /<html lang="id">/);
const ids = [...html.matchAll(/\bid="([^"]+)"/g)].map(match => match[1]);
assert.equal(new Set(ids).size, ids.length, 'ID HTML ganda');
for (const [, id] of html.matchAll(/(?:href="#|for=")([^"]+)"/g)) {
  assert(ids.includes(id), 'Target HTML hilang: ' + id);
}
for (const [, file] of html.matchAll(/(?:href|src)="(?!#)([^"]+)"/g)) {
  assert(file.startsWith('./'), file);
  assert(readFileSync(new URL(file, root)).length, file);
}
const manifest = JSON.parse(read('manifest.json'));
for (const key of ['id', 'start_url', 'scope']) assert.equal(manifest[key], './');
for (const { src } of manifest.icons) {
  assert(src.startsWith('./'), src);
  assert(readFileSync(new URL(src, root)).length, src);
}
assert.equal(manifest.name, 'Notula');
assert.equal(manifest.short_name, 'Notula');
assert.match(html, /<title>Notula<\/title>/);
assert.equal(manifest.display, 'standalone');
for (const size of [180, 192, 512]) {
  const file = 'icon-' + size + '.png';
  const data = readFileSync(new URL(file, root));
  assert.equal(data.toString('ascii', 1, 4), 'PNG');
  assert.equal(data.readUInt32BE(16), size);
  assert.equal(data.readUInt32BE(20), size);
  if (size !== 180) assert(manifest.icons.some(icon => icon.src === './' + file && icon.sizes === size + 'x' + size));
}
console.log('OK: JavaScript, HTML, manifest.json, ikon PWA');
