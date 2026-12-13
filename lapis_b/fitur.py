"""Fitur audio dan klasifikasi lapis B (rencana induk TASNIM.ID, bagian "Pemantauan").

Hanya pustaka standar Python + ffmpeg (build Ubuntu, sudah membawa Chromaprint).
"""
import json, math, os, re, statistics, struct, subprocess

# Workflow mengisi FFMPEG dengan ffmpeg yang membawa Chromaprint (build Ubuntu).
FFMPEG = os.environ.get('FFMPEG', 'ffmpeg')

# Satu nilai sidik Chromaprint = 4096/3 sampel pada 11025 Hz (sama dengan rekam_cadangan.py dan @tasnim/core).
DETIK_PER_NILAI = 4096 / 3 / 11025
AMBANG_COCOK = 0.85
LANTAI_DB = -120.0
FLUKS_DIAM = 1e-4


def _ffmpeg(args, timeout=60):
    return subprocess.run([FFMPEG, '-hide_banner', '-nostats', '-nostdin', *args],
                          capture_output=True, text=True, timeout=timeout)


def _persentil(xs, p):
    xs = sorted(xs)
    if not xs:
        return LANTAI_DB
    k = (len(xs) - 1) * p / 100
    f, c = math.floor(k), math.ceil(k)
    return xs[f] if f == c else xs[f] + (xs[c] - xs[f]) * (k - f)


def _angka(s):
    try:
        v = float(s)
    except ValueError:
        return None
    return v if math.isfinite(v) else None


def ukur(wav):
    """Fitur ringkas dari WAV mono 16 kHz. Mengembalikan dict angka (tanpa audio)."""
    # Lintasan 1: momentary loudness EBU R128 (tiap 100 ms, jendela 400 ms).
    r = _ffmpeg(['-i', wav, '-af', 'ebur128=metadata=1,ametadata=print:key=lavfi.r128.M:file=-', '-f', 'null', '-'])
    m = [max(LANTAI_DB, v) for v in (_angka(x) for x in re.findall(r'lavfi\.r128\.M=(\S+)', r.stdout)) if v is not None]
    m = m[4:] or m  # 400 ms pertama belum berisi jendela penuh
    # Lintasan 2: spektrum per jendela 2048 sampel + RMS/entropi per detik + hening.
    r = _ffmpeg(['-i', wav, '-af',
                 'asetnsamples=n=2048:p=0,aspectralstats=win_size=2048:measure=flatness+flux+centroid,'
                 'astats=metadata=1:reset=1:measure_perchannel=RMS_level+Entropy:measure_overall=none,'
                 'silencedetect=n=-60dB:d=2,ametadata=print:file=-', '-f', 'null', '-'])
    per_detik = {}
    detik = 0
    for baris in r.stdout.splitlines():
        if baris.startswith('frame:'):
            t = re.search(r'pts_time:(\S+)', baris)
            detik = int(float(t.group(1))) if t else detik
            continue
        k, _, v = baris.partition('=')
        nilai = _angka(v)
        if nilai is None:
            continue
        nama = k.rsplit('.', 1)[-1]
        if nama in ('flatness', 'flux', 'centroid', 'RMS_level', 'Entropy'):
            per_detik.setdefault(detik, {}).setdefault(nama, []).append(nilai)
    durasi = max(len(per_detik), 1)
    rata = lambda nama: [statistics.fmean(d[nama]) for d in per_detik.values() if d.get(nama)]
    flat, flux, cen, rms, ent = rata('flatness'), rata('flux'), rata('centroid'), rata('RMS_level'), rata('Entropy')
    # silencedetect menulis ke stderr; hening yang belum selesai di akhir sampel dihitung sampai akhir.
    mulai = [float(x) for x in re.findall(r'silence_start: (\S+)', r.stderr)]
    selesai = [float(x) for x in re.findall(r'silence_end: (\S+)', r.stderr)]
    hening = sum(e - s for s, e in zip(mulai, selesai)) + (durasi - mulai[-1] if len(mulai) > len(selesai) else 0)
    cv_flux = (statistics.pstdev(flux) / statistics.fmean(flux)) if len(flux) > 1 and statistics.fmean(flux) > 0 else 0.0
    return {
        'durasi_s': durasi,
        'p10_M': round(_persentil(m, 10), 2), 'p50_M': round(_persentil(m, 50), 2), 'p95_M': round(_persentil(m, 95), 2),
        'spread_M': round(_persentil(m, 95) - _persentil(m, 10), 2),
        'silence': round(min(1.0, hening / durasi), 3),
        'flatness': round(statistics.median(flat), 4) if flat else None,
        'cv_flux': round(cv_flux, 3),
        'flux_rata': round(statistics.fmean(flux), 6) if flux else 0.0,
        'centroid': round(statistics.median(cen), 1) if cen else None,
        'rms_db': round(statistics.median(rms), 2) if rms else None,
        'entropy': round(statistics.median(ent), 4) if ent else None,
    }


def klasifikasi(f):
    """Aturan awal rencana induk (wajib dikalibrasi dengan korpus berlabel)."""
    if f['silence'] >= 0.90 or f['p95_M'] < -60:
        return 'DEAD_AIR'
    # Nada murni (dengung) punya fluks ~0 sehingga cv-nya tidak bermakna: fluks sangat kecil dihitung stabil.
    fluks_stabil = f['cv_flux'] < 0.25 or f.get('flux_rata', 1) < FLUKS_DIAM
    if f['spread_M'] < 2.0 and fluks_stabil and (
            (f['flatness'] or 0) > 0.35 or (f['centroid'] is not None and f['centroid'] < 250)):
        return 'NOISE'
    if f['p50_M'] < -45:
        return 'QUIET'
    return 'LIVE'


# ---------- sidik suara ----------

def sidik(wav):
    """Sidik Chromaprint mentah (identik dengan `fpcalc -raw`)."""
    r = subprocess.run([FFMPEG, '-hide_banner', '-loglevel', 'error', '-nostdin', '-i', wav,
                        '-f', 'chromaprint', '-fp_format', 'raw', '-'], capture_output=True, timeout=60)
    b = r.stdout
    return list(struct.unpack('<%dI' % (len(b) // 4), b[:len(b) // 4 * 4]))


def _sama(x, y):
    return 32 - ((x ^ y) & 0xFFFFFFFF).bit_count()


def skor_cocok(a, b, min_tumpang=160):
    """Kecocokan bit terbaik (0..1) antara dua sidik pada geseran mana pun."""
    mn = min(min_tumpang, len(a) // 2, len(b) // 2)
    if mn <= 0:
        return 0.0
    terbaik = 0.0
    for off in range(-(len(b) - mn), len(a) - mn + 1):
        i0, i1 = max(0, off), min(len(a), len(b) + off)
        if i1 - i0 < mn:
            continue
        s = sum(_sama(a[i], b[i - off]) for i in range(i0, i1))
        terbaik = max(terbaik, s / (32 * (i1 - i0)))
    return terbaik


def periode_ulang(raw, min_tumpang=160):
    """Periode ulang dasar (detik) bila sidik berulang; None bila tidak jelas."""
    skor = []
    for lag in range(16, max(17, len(raw) - min_tumpang)):
        n = len(raw) - lag
        skor.append((lag, sum(_sama(raw[i], raw[i + lag]) for i in range(n)) / (32 * n)))
    if not skor:
        return None
    terbaik = max(s for _, s in skor)
    if terbaik < AMBANG_COCOK:
        return None
    lag, s = next(x for x in skor if x[1] >= max(AMBANG_COCOK, terbaik - 0.05))
    return {'detik': round(lag * DETIK_PER_NILAI, 1), 'skor': round(s, 3)}
