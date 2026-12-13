"""Uji mandiri klasifikasi lapis B dengan sinyal sintetis dari ffmpeg (tanpa berkas audio di repo).

python3 lapis_b/uji.py
"""
import os, subprocess, sys, tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fitur  # noqa: E402

# Wicara tiruan: nada yang dinyalakan-dimatikan 3x per detik dengan level berubah, seperti suku kata dan jeda.
WICARA = "aevalsrc='0.3*sin(2*PI*220*t)*gt(sin(2*PI*3*t),0)*(0.55+0.45*sin(2*PI*0.4*t))':s=16000"
# Pola berulang tiap 9 detik (seperti rekaman cadangan yang diputar terus).
ULANG = "aevalsrc='0.3*sin(2*PI*(300+120*mod(t,9))*mod(t,9))*(0.6+0.4*sin(2*PI*1.3*mod(t,9)))':s=16000"

KASUS = [
    ('hening', 'anullsrc=r=16000:cl=mono', 40, 'DEAD_AIR'),
    ('desis putih', 'anoisesrc=r=16000:color=white:amplitude=0.02', 40, 'NOISE'),
    ('desis pink', 'anoisesrc=r=16000:color=pink:amplitude=0.05', 40, 'NOISE'),
    ('dengung 50 Hz', 'sine=f=50:r=16000,volume=0.3', 40, 'NOISE'),
    ('wicara', WICARA, 40, 'LIVE'),
    ('wicara lirih', WICARA + ',volume=-30dB', 40, 'QUIET'),
    ('wicara nyaris hening', WICARA + ',volume=-55dB', 40, 'DEAD_AIR'),
]


def buat(folder, nama, sumber, detik):
    jalur = os.path.join(folder, nama.replace(' ', '_') + '.wav')
    subprocess.run([fitur.FFMPEG, '-hide_banner', '-loglevel', 'error', '-y', '-f', 'lavfi', '-i', sumber,
                    '-t', str(detik), '-ac', '1', '-ar', '16000', jalur], check=True)
    return jalur


def main():
    gagal = 0
    with tempfile.TemporaryDirectory() as d:
        for nama, sumber, detik, harap in KASUS:
            f = fitur.ukur(buat(d, nama, sumber, detik))
            dapat = fitur.klasifikasi(f)
            tanda = 'ok ' if dapat == harap else 'GAGAL'
            gagal += dapat != harap
            print(f'{tanda} {nama:<22} harap {harap:<9} dapat {dapat:<9} {f}')
        # Pola ulang terdeteksi dari sampel 60 detik, dan potongan lain dari pola yang sama cocok dengan pustaka.
        ulang = fitur.sidik(buat(d, 'ulang', ULANG, 60))
        p = fitur.periode_ulang(ulang)
        ok = p is not None and abs(p['detik'] - 9) <= 0.5
        gagal += not ok
        print(f"{'ok ' if ok else 'GAGAL'} pola ulang 9 detik        dapat {p}")
        potong = fitur.sidik(buat(d, 'ulang_potong', ULANG + ',atrim=start=13', 30))
        s = fitur.skor_cocok(potong, ulang)
        ok = s >= fitur.AMBANG_COCOK
        gagal += not ok
        print(f"{'ok ' if ok else 'GAGAL'} cocok pustaka             skor {s:.3f}")
        s = fitur.skor_cocok(fitur.sidik(buat(d, 'wicara2', WICARA, 40)), ulang)
        ok = s < fitur.AMBANG_COCOK
        gagal += not ok
        print(f"{'ok ' if ok else 'GAGAL'} audio lain tidak cocok    skor {s:.3f}")
        p = fitur.periode_ulang(fitur.sidik(buat(d, 'acak', 'anoisesrc=r=16000:color=pink:amplitude=0.1,lowpass=f=3000', 60)))
        ok = p is None
        gagal += not ok
        print(f"{'ok ' if ok else 'GAGAL'} desis tidak dianggap ulang dapat {p}")
    sys.exit(1 if gagal else 0)


if __name__ == '__main__':
    main()
