// Pemantau luar TASNIM.ID: memeriksa situs dan API dari luar Cloudflare, lalu membuka issue "Gangguan TASNIM.ID"
// di repo ini saat ada masalah (GitHub mengirim surel ke pemilik repo) dan menutupnya saat pulih.
// Tanpa dependensi (Node 20+). Dijalankan oleh .github/workflows/pantau-tasnim.yml.
//
// Lingkungan: TASNIM_SITUS (bawaan https://beta.tasnim.id), AMBANG_SIARAN (porsi minimal kanal radio yang siaran, bawaan 0.35),
// GITHUB_TOKEN + GITHUB_REPOSITORY (untuk issue; tanpa itu hanya mencetak hasil), KERING=1 (jangan sentuh issue).

const SITUS = (process.env.TASNIM_SITUS || 'https://beta.tasnim.id').replace(/\/+$/, '');
const AMBANG_SIARAN = Number(process.env.AMBANG_SIARAN || 0.35);
const JUDUL_ISSUE = 'Gangguan TASNIM.ID';
const LABEL = 'gangguan';
const UA = { 'user-agent': 'TASNIM.ID-pantau/1 (+https://github.com/saifulkhaliq/radio-ops)' };

async function ambil(jalur, batas = 15000) {
  const mulai = Date.now();
  try {
    const r = await fetch(SITUS + jalur, { headers: UA, signal: AbortSignal.timeout(batas), redirect: 'manual' });
    const teks = await r.text();
    return { status: r.status, teks, ms: Date.now() - mulai, headers: r.headers };
  } catch (e) {
    return { status: 0, teks: '', ms: Date.now() - mulai, galat: e?.name === 'TimeoutError' ? 'waktu habis' : String(e?.message || e) };
  }
}
const json = (t) => { try { return JSON.parse(t); } catch { return null; } };

/** Periksa semua; kembalikan daftar masalah (kosong = sehat) dan ringkasan. */
export async function periksa() {
  const masalah = [];
  const catat = [];
  const [beranda, sehat, katalog, live] = await Promise.all([ambil('/radio'), ambil('/api/v1/sehat'), ambil('/api/v1/katalog'), ambil('/api/v1/live')]);
  const ket = (r) => (r.status ? `HTTP ${r.status}` : r.galat);

  if (beranda.status !== 200 || !beranda.teks.includes('TASNIM')) masalah.push(`Halaman /radio tidak terbuka (${ket(beranda)})`);
  catat.push(`/radio ${ket(beranda)} ${beranda.ms} ms`);

  const s = json(sehat.teks);
  if (!s) masalah.push(`/api/v1/sehat tidak menjawab JSON (${ket(sehat)})`);
  else if (!s.ok) masalah.push(`Worker melaporkan masalah: ${(s.masalah || []).join('; ') || ket(sehat)}`);
  if (s?.sinkron_quran && s.sinkron_quran.ok === false) masalah.push(`Sinkron katalog Qur'an gagal: ${s.sinkron_quran.galat ?? 'tanpa keterangan'}`);
  catat.push(`/sehat ${ket(sehat)} lapis A ${s?.lapis_a_umur_detik ?? '-'} dtk, lapis B ${s?.lapis_b_umur_detik ?? '-'} dtk`);

  const k = json(katalog.teks);
  const kanal = Array.isArray(k?.kanal) ? k.kanal : [];
  if (katalog.status !== 200 || kanal.length < 30) masalah.push(`/api/v1/katalog bermasalah (${ket(katalog)}, ${kanal.length} kanal)`);
  catat.push(`/katalog ${ket(katalog)} ${kanal.length} kanal`);

  const l = json(live.teks);
  if (live.status !== 200 || !l?.kanal) masalah.push(`/api/v1/live bermasalah (${ket(live)})`);
  else {
    const umur = Math.round((Date.now() - l.t) / 60000);
    if (umur > 15) masalah.push(`Status kanal basi: diperbarui ${umur} menit lalu`);
    const radio = kanal.filter((x) => x.jenis === 'radio').map((x) => l.kanal[x.id]).filter(Boolean);
    const siaran = radio.filter((x) => x.k === 'LIVE' || x.k === 'QUIET').length;
    const porsi = radio.length ? siaran / radio.length : 0;
    // Banyak kanal mati bersamaan biasanya berarti masalah di sisi kita (cek Worker diblokir, proksi rusak), bukan di penyiar.
    if (radio.length && porsi < AMBANG_SIARAN) masalah.push(`Hanya ${siaran} dari ${radio.length} radio berstatus siaran (${Math.round(porsi * 100)}%, ambang ${Math.round(AMBANG_SIARAN * 100)}%)`);
    catat.push(`/live ${umur} menit lalu, radio siaran ${siaran}/${radio.length}`);
  }
  return { masalah, catat };
}

/** Sidik jenis masalah: angka dibuang, jadi "basi 16 menit" dan "basi 31 menit" dianggap sama. */
export const sidik = (m) => m.map((x) => x.replace(/\d+/g, '#')).sort().join('|');

async function gh(jalur, opsi = {}) {
  const r = await fetch(`${process.env.GITHUB_API_URL || 'https://api.github.com'}/repos/${process.env.GITHUB_REPOSITORY}${jalur}`, {
    ...opsi, headers: { accept: 'application/vnd.github+json', authorization: `Bearer ${process.env.GITHUB_TOKEN}`, 'content-type': 'application/json', ...UA },
  });
  if (!r.ok) throw new Error(`GitHub ${jalur} ${r.status}: ${await r.text()}`);
  return r.status === 204 ? null : r.json();
}

export async function laporkan({ masalah, catat }) {
  const terbuka = (await gh(`/issues?state=open&labels=${LABEL}&per_page=10`)).filter((i) => !i.pull_request);
  const waktu = new Date().toLocaleString('id-ID', { timeZone: 'Asia/Jakarta', dateStyle: 'medium', timeStyle: 'short' }) + ' WIB';
  const rincian = `\n\n<details><summary>Hasil cek</summary>\n\n${catat.map((c) => `- ${c}`).join('\n')}\n</details>`;
  const run = process.env.GITHUB_RUN_ID ? `\n\nRun: ${process.env.GITHUB_SERVER_URL}/${process.env.GITHUB_REPOSITORY}/actions/runs/${process.env.GITHUB_RUN_ID}` : '';
  if (masalah.length) {
    const isi = `**${waktu}**, ${SITUS}\n\n${masalah.map((m) => `- ${m}`).join('\n')}${rincian}${run}`;
    const tanda = `<!-- sidik:${sidik(masalah)} -->`;
    if (terbuka.length) {
      // Komentar hanya bila jenis masalah berubah, supaya kotak masuk tidak dibanjiri tiap 15 menit.
      const komentar = await gh(`/issues/${terbuka[0].number}/comments?per_page=100`);
      const terakhir = komentar.at(-1)?.body ?? terbuka[0].body ?? '';
      const sama = terakhir.includes(tanda);
      if (!sama) await gh(`/issues/${terbuka[0].number}/comments`, { method: 'POST', body: JSON.stringify({ body: `Masalah berubah:\n\n${isi}\n${tanda}` }) });
      return `masih terbuka #${terbuka[0].number}${sama ? ' (tanpa komentar baru)' : ''}`;
    }
    const i = await gh('/issues', { method: 'POST', body: JSON.stringify({ title: JUDUL_ISSUE, labels: [LABEL], body: `${isi}\n${tanda}\n\nIssue ini ditutup otomatis saat cek berikutnya sehat. Langkah pemulihan: \`docs/runbook-pemulihan.md\` di repo tasnim.` }) });
    return `issue baru #${i.number}`;
  }
  for (const i of terbuka) {
    await gh(`/issues/${i.number}/comments`, { method: 'POST', body: JSON.stringify({ body: `Pulih, **${waktu}**.${rincian}` }) });
    await gh(`/issues/${i.number}`, { method: 'PATCH', body: JSON.stringify({ state: 'closed', state_reason: 'completed' }) });
  }
  return terbuka.length ? `ditutup ${terbuka.map((i) => `#${i.number}`).join(', ')}` : 'sehat';
}

if (import.meta.url === `file://${process.argv[1]}`) {
  // Satu cek ulang setelah 60 detik sebelum melapor, supaya gangguan sesaat (deploy, jaringan runner) tidak membuka issue.
  let h = await periksa();
  if (h.masalah.length) { await new Promise((t) => setTimeout(t, 60_000)); h = await periksa(); }
  for (const c of h.catat) console.log(c);
  for (const m of h.masalah) console.log(`MASALAH: ${m}`);
  if (process.env.GITHUB_TOKEN && process.env.KERING !== '1') console.log(await laporkan(h));
  if (process.env.GITHUB_STEP_SUMMARY) {
    const { appendFileSync } = await import('node:fs');
    appendFileSync(process.env.GITHUB_STEP_SUMMARY, `## ${h.masalah.length ? 'Bermasalah' : 'Sehat'}: ${SITUS}\n\n${[...h.masalah.map((m) => `- **${m}**`), ...h.catat.map((c) => `- ${c}`)].join('\n')}\n`);
  }
}
