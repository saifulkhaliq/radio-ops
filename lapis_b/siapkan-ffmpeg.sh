#!/usr/bin/env bash
# Pilih ffmpeg yang membawa Chromaprint (build Ubuntu) dan tulis lokasinya ke $GITHUB_ENV sebagai FFMPEG.
set -euo pipefail
for c in ffmpeg /usr/bin/ffmpeg; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -hide_banner -muxers 2>/dev/null | grep -q chromaprint; then
    p=$(command -v "$c"); echo "FFMPEG=$p" >> "$GITHUB_ENV"; "$p" -version | head -1; exit 0
  fi
done
sudo apt-get update -qq
sudo apt-get install -y -qq --no-install-recommends ffmpeg >/dev/null
/usr/bin/ffmpeg -hide_banner -muxers | grep -q chromaprint || { echo "ffmpeg tanpa Chromaprint"; exit 1; }
echo "FFMPEG=/usr/bin/ffmpeg" >> "$GITHUB_ENV"; /usr/bin/ffmpeg -version | head -1
