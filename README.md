# radio-ops

Repo publik untuk menjalankan job operasional Radio Dakwah tanpa VPS/Colab.

## Isi
- `.github/workflows/audio-probe.yml` — menjalankan `scripts/audio-probe.mjs` dari
  `saifulkhaliq/radio-islam` (default branch (HEAD) repo) tiap 10 menit: probe **level audio** tiap kanal
  via `ffmpeg -af volumedetect` (mendeteksi stream yang hidup tapi hening/mute), hasil ditulis
  ke tabel `audio_probes` di Turso. Sekaligus berfungsi sebagai **heartbeat** agar database
  free tier Turso tidak di-archive (batas 10 hari tanpa aktivitas).

## Secrets yang dibutuhkan (Settings → Secrets and variables → Actions)
| Secret | Cara dapat |
|---|---|
| `TURSO_DATABASE_URL` | `turso db show radio-dakwah --url` |
| `TURSO_AUTH_TOKEN` | `turso db tokens create radio-dakwah` (copy langsung dari terminal ke browser) |
| `RADIO_REPO_PAT` | fine-grained PAT, akses read-only ke `saifulkhaliq/radio-islam` |

## Jalan manual
Actions → `audio-probe` → **Run workflow**.

Hasil bisa dicek di app: `GET /api/stations` field `audioLive`/`signalDb`, badge **Hening** di UI,
atau `turso db shell radio-dakwah "SELECT slug, audio_live, signal_db, checked_at FROM audio_probes"`.
