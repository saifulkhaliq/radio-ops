// Uji laporkan() dengan tiruan API GitHub: buka issue, tidak berkomentar bila masalah sama, berkomentar bila berubah, tutup saat pulih.
import { createServer } from 'node:http';
import assert from 'node:assert/strict';
const issues = []; const komentar = {};
const srv = createServer(async (req, res) => {
  let b = ''; for await (const c of req) b += c;
  const u = new URL(req.url, 'http://x'); const j = b ? JSON.parse(b) : null;
  const kirim = (o, s = 200) => { res.writeHead(s, { 'content-type': 'application/json' }); res.end(JSON.stringify(o)); };
  let m;
  if (req.method === 'GET' && u.pathname === '/repos/a/b/issues') return kirim(issues.filter((i) => i.state === 'open'));
  if (req.method === 'POST' && u.pathname === '/repos/a/b/issues') { const i = { number: issues.length + 1, state: 'open', ...j }; issues.push(i); komentar[i.number] = []; return kirim(i, 201); }
  if ((m = u.pathname.match(/^\/repos\/a\/b\/issues\/(\d+)\/comments$/))) {
    if (req.method === 'GET') return kirim(komentar[m[1]]);
    komentar[m[1]].push(j); return kirim(j, 201);
  }
  if (req.method === 'PATCH' && (m = u.pathname.match(/^\/repos\/a\/b\/issues\/(\d+)$/))) { Object.assign(issues[m[1] - 1], j); return kirim(issues[m[1] - 1]); }
  kirim({ message: 'tidak dikenal' }, 404);
});
await new Promise((r) => srv.listen(0, r));
Object.assign(process.env, { GITHUB_API_URL: `http://127.0.0.1:${srv.address().port}`, GITHUB_REPOSITORY: 'a/b', GITHUB_TOKEN: 't' });
const { laporkan } = await import('./pantau.mjs');
const catat = ['/radio HTTP 200'];
assert.match(await laporkan({ masalah: ['Status kanal basi: diperbarui 16 menit lalu'], catat }), /issue baru #1/);
assert.match(await laporkan({ masalah: ['Status kanal basi: diperbarui 31 menit lalu'], catat }), /tanpa komentar baru/);
assert.match(await laporkan({ masalah: ['Status kanal basi: diperbarui 46 menit lalu', '/api/v1/live bermasalah (HTTP 503)'], catat }), /masih terbuka #1$/);
assert.equal(komentar[1].length, 1);
assert.match(await laporkan({ masalah: [], catat }), /ditutup #1/);
assert.equal(issues[0].state, 'closed');
assert.equal(await laporkan({ masalah: [], catat }), 'sehat');
srv.close();
console.log('uji pantau: lulus');
