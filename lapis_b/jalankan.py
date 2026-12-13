"""Lapis B TASNIM.ID: dengarkan isi audio kanal radio, klasifikasikan, kirim ke API.

Dipicu oleh Worker TASNIM.ID lewat workflow_dispatch (bukan jadwal GitHub):
  ALASAN=sapuan  semua kanal radio (tiap 30 menit)
  ALASAN=curiga  hanya kanal yang diminta Worker (KANAL), mis. judul "Station Offline"
  ALASAN=manual  dijalankan dari tab Actions

Lingkungan: TASNIM_API, INGEST_TOKEN, ALASAN, KANAL (ID dipisah spasi), DETIK, DETIK_CURIGA, PARALEL.
Hanya pustaka standar Python + ffmpeg.
"""
import concurrent.futures as cf
import json, os, sys, tempfile, threading, time, urllib.error, urllib.parse, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fitur  # noqa: E402

API = os.environ.get('TASNIM_API', 'https://tasnim-api.tasnim-id.workers.dev').rstrip('/')
TOKEN = os.environ.get('INGEST_TOKEN', '')
ALASAN = os.environ.get('ALASAN', 'manual') or 'manual'
KANAL = (os.environ.get('KANAL') or '').split()
DETIK = int(os.environ.get('DETIK', '40'))
DETIK_CURIGA = int(os.environ.get('DETIK_CURIGA', '60'))  # cukup untuk pola ulang hingga ±36 detik
PARALEL = int(os.environ.get('PARALEL', '16'))
MAKS_PER_HOST = int(os.environ.get('MAKS_PER_HOST', '6'))  # satu server (mis. qurango.net) melayani banyak kanal
COBA = 3  # percobaan rekam per kanal
UA = 'TASNIM-probe/2 (+https://tasnim.id/tentang)'


def api(metode, jalur, data=None):
    req = urllib.request.Request(f'{API}{jalur}', method=metode,
                                 data=json.dumps(data).encode() if data is not None else None,
                                 headers={'authorization': f'Bearer {TOKEN}', 'content-type': 'application/json', 'user-agent': UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read() or b'{}')


_kunci = threading.Lock()
_per_host = {}


def _semafor(url):
    host = urllib.parse.urlsplit(url).hostname or ''
    with _kunci:
        return _per_host.setdefault(host, threading.BoundedSemaphore(MAKS_PER_HOST))


def rekam(url, detik, tujuan):
    """Rekam `detik` detik audio ke WAV mono 16 kHz. Mengembalikan (berhasil, alasan gagal)."""
    alasan = ''
    for coba in range(COBA):
        if coba:
            time.sleep(3 * coba)
        with _semafor(url):
            try:
                r = fitur.subprocess.run(
                    [fitur.FFMPEG, '-hide_banner', '-loglevel', 'error', '-nostdin', '-y', '-user_agent', UA,
                     '-rw_timeout', '15000000', '-reconnect', '1', '-reconnect_streamed', '1', '-reconnect_delay_max', '4',
                     '-i', url, '-t', str(detik), '-vn', '-ac', '1', '-ar', '16000', '-f', 'wav', tujuan],
                    capture_output=True, text=True, timeout=detik + 40)
                alasan = (r.stderr.strip().splitlines() or [''])[-1][-160:]
            except fitur.subprocess.TimeoutExpired:
                alasan = 'batas waktu'
        try:
            if (os.path.getsize(tujuan) - 44) / 32000 >= detik * 0.6:
                return True, ''
        except OSError:
            pass
    return False, alasan or 'audio terlalu pendek'


def dengar(k, pustaka, folder):
    curiga = bool(k.get('suspect_since')) or bool(k.get('butuh_b'))
    detik = DETIK_CURIGA if curiga else DETIK
    wav = os.path.join(folder, k['id'].replace(':', '_') + '.wav')
    mulai = int(time.time() * 1000)
    ok, alasan = rekam(k['stream_url'], detik, wav)
    if not ok:
        return {'id': k['id'], 'gagal': f'tidak bisa merekam ({alasan})'}
    f = fitur.ukur(wav)
    raw = fitur.sidik(wav)
    cocok = max((fitur.skor_cocok(raw, p['sidik']) for p in pustaka), default=0.0)
    periode = fitur.periode_ulang(raw)
    os.remove(wav)
    berulang = periode is not None or cocok >= fitur.AMBANG_COCOK
    kelas = 'STUCK' if berulang else fitur.klasifikasi(f)
    f.update({'sampel_s': detik, 'cocok_cadangan': round(cocok, 3), 'periode_ulang_s': periode and periode['detik'], 'alasan': ALASAN})
    hasil = {'station_id': k['id'], 'at': mulai, 'kelas': kelas, 'fitur': f, 'cocok_cadangan': round(cocok, 3)}
    if periode:
        hasil['periode_ulang_s'] = periode['detik']
    return {'id': k['id'], 'hasil': hasil}


def main():
    if not TOKEN:
        sys.exit('INGEST_TOKEN belum diisi di Settings > Secrets and variables > Actions')
    antrean = api('GET', '/api/v1/internal/antrean-b')
    pustaka = [{'nama': p['nama'], 'sidik': [int(x) & 0xFFFFFFFF for x in json.loads(p['fingerprint'])]}
               for p in antrean.get('sidik_cadangan', [])]
    semua = antrean.get('kanal', [])
    if KANAL:
        pilih = [k for k in semua if k['id'] in KANAL]
    elif ALASAN == 'curiga':
        pilih = [k for k in semua if k.get('butuh_b') or k.get('suspect_since')]
    else:
        # Kanal yang streamnya sedang mati (lapis A) dilewati: tidak ada yang bisa didengar.
        pilih = [k for k in semua if not (k.get('kelas') == 'OFFLINE' and k.get('alasan') == 'transport')]
    print(f'lapis B: alasan={ALASAN}, {len(pilih)} dari {len(semua)} kanal, pustaka sidik {len(pustaka)}', flush=True)

    t0 = time.time()
    keluaran = []
    with tempfile.TemporaryDirectory() as folder, cf.ThreadPoolExecutor(PARALEL) as ex:
        for r in ex.map(lambda k: dengar(k, pustaka, folder), pilih):
            keluaran.append(r)
            h = r.get('hasil')
            if h:
                f = h['fitur']
                print(f"  {r['id']:<40} {h['kelas']:<9} p50_M={f['p50_M']:>7} spread={f['spread_M']:>6} hening={f['silence']:<5} "
                      f"flat={f['flatness']} cocok={f['cocok_cadangan']}", flush=True)
            else:
                print(f"  {r['id']:<40} -         {r['gagal']}", flush=True)

    hasil = [r['hasil'] for r in keluaran if 'hasil' in r]
    diterima = 0
    for i in range(0, len(hasil), 50):
        diterima += api('POST', '/api/v1/internal/hasil-b', {'hasil': hasil[i:i + 50]}).get('diterima', 0)
    ringkas = {}
    for h in hasil:
        ringkas[h['kelas']] = ringkas.get(h['kelas'], 0) + 1
    print(f'selesai {time.time() - t0:.0f} detik: {len(hasil)} terukur, {len(keluaran) - len(hasil)} gagal rekam, '
          f'{diterima} diterima API, {ringkas}', flush=True)

    # Laporan mutu katalog di halaman ringkasan run.
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as s:
            s.write(f'### Lapis B ({ALASAN})\n\n{len(hasil)} kanal terukur, {len(keluaran) - len(hasil)} gagal rekam, '
                    f'{diterima} diterima API.\n\n| Kanal | Kelas | p50 M (LUFS) | Rentang (LU) | Hening | Kerataan | Cocok cadangan |\n'
                    '|---|---|---|---|---|---|---|\n')
            for r in keluaran:
                h = r.get('hasil')
                if h:
                    f = h['fitur']
                    s.write(f"| {r['id']} | {h['kelas']} | {f['p50_M']} | {f['spread_M']} | {f['silence']} | {f['flatness']} | {f['cocok_cadangan']} |\n")
                else:
                    s.write(f"| {r['id']} | — | {r['gagal']} | | | | |\n")


if __name__ == '__main__':
    try:
        main()
    except urllib.error.HTTPError as e:
        sys.exit(f'API menolak: {e.code} {e.read()[:200]!r}')
