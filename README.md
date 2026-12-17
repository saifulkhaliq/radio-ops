# radio-ops

Repo publik untuk pekerjaan operasional radio TASNIM.ID yang butuh ffmpeg, tanpa VPS.
Menit GitHub Actions gratis karena repo publik. Tidak ada rahasia di kode; token hanya di Secrets.

## Lapis B TASNIM.ID (`lapis_b/`, workflow `lapis-b`)

Mendengarkan isi audio kanal radio dan mengirim **fitur ringkasnya** (bukan audio) ke API TASNIM.ID:

| Kelas | Arti | Aturan awal (wajib dikalibrasi) |
|---|---|---|
| `DEAD_AIR` | Hening | ≥ 90% sampel di bawah −60 dB, atau p95 loudness < −60 LUFS |
| `NOISE` | Desis/dengung | Rentang loudness < 2 LU, fluks stabil, spektrum rata (> 0,35) atau centroid < 250 Hz |
| `QUIET` | Siaran pelan | Median loudness < −45 LUFS |
| `STUCK` | Rekaman cadangan / berulang | Sidik Chromaprint cocok dengan pustaka (≥ 0,85) atau berulang |
| `LIVE` | Siaran | Selain di atas |

- Dipicu oleh Worker TASNIM.ID (`workflow_dispatch`): **sapuan tiap 30 menit** dan **saat ada kanal dicurigai**. Jadwal GitHub tidak dipakai karena sering tertunda atau terlewat.
- Satu kelas belum mengubah status: hening/desis/berulang butuh dua bukti beruntun (atau satu bukti + laporan pendengar).
- Sidik suara memakai Chromaprint bawaan ffmpeg Ubuntu, identik dengan `fpcalc -raw`.
- Hasil tiap run tampil sebagai tabel di halaman ringkasan run.

Jalan manual: Actions → **lapis-b** → *Run workflow* (isi `kanal`, mis. `radio:dcs`, atau kosongkan).
Uji lokal: `python3 lapis_b/uji.py` (butuh ffmpeg).

Secret: `INGEST_TOKEN` (nilai sama dengan rahasia Worker). Variabel opsional `TASNIM_API` (bawaan: workers.dev).

## Pemantau TASNIM.ID (`pantau/`, workflow `pantau-tasnim`)

Tiap 15 menit (jadwal GitHub, bisa tertunda) memeriksa dari luar Cloudflare: halaman `/radio`, `/api/v1/sehat`, `/api/v1/katalog`,
dan `/api/v1/live` (status basi > 15 menit, atau radio berstatus siaran di bawah `AMBANG_SIARAN`). Masalah dicek ulang
60 detik kemudian; bila masih ada, issue **Gangguan TASNIM.ID** (label `gangguan`) dibuka dan GitHub mengirim surel ke pemilik repo.
Komentar baru hanya bila jenis masalah berubah; issue ditutup otomatis saat pulih.

Variabel opsional: `TASNIM_SITUS` (bawaan `https://beta.tasnim.id`, ganti ke `https://tasnim.id` setelah F3), `AMBANG_SIARAN` (bawaan 0.35).
Uji lokal: `node pantau/uji.mjs` (tiruan API GitHub), `KERING=1 TASNIM_SITUS=https://beta.tasnim.id node pantau/pantau.mjs`.

## Probe lama (`audio-probe`, situs Vercel)

`.github/workflows/audio-probe.yml` menjalankan `scripts/audio-probe.mjs` dari `saifulkhaliq/radio-islam`:
level audio via `ffmpeg -af volumedetect`, hasil ke Turso (sekaligus heartbeat agar database Turso tidak di-archive).
Tetap dipakai sampai situs Vercel pensiun (F2), lalu dimatikan.

| Secret | Cara dapat |
|---|---|
| `TURSO_DATABASE_URL` | `turso db show radio-dakwah --url` |
| `TURSO_AUTH_TOKEN` | `turso db tokens create radio-dakwah` |
| `RADIO_REPO_PAT` | fine-grained PAT, akses read-only ke `saifulkhaliq/radio-islam` |
