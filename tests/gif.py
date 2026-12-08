
import math
from pathlib import Path
from math import gcd
from PIL import Image, ImageDraw

# ==========================================
# 1. PENGATURAN
# ==========================================

BASE_DIR = Path("/content") if Path("/content").exists() else Path.cwd()

KARAKTER_PATH = BASE_DIR / "karakter.png"
GIF_PATH = next(
    (p for p in BASE_DIR.iterdir()
     if p.is_file() and p.name.lower() == "eject1.gif"),
    None
)
OUTPUT_PATH = BASE_DIR / "hasil_tweening.gif"

FPS = 20
SKALA_GEPENG = 0.3
SKALA_X_GEPENG = 0.1

SIKLUS_PAT = 12
GEPENG_PER_SIKLUS_PAT = 1

# Posisi Y karakter (0 = atas, 100 = bawah)
KARAKTER_Y = 5

# Gerakan horizontal karakter, persen lebar canvas.
# -10 = mulai di luar kiri, 110 = berakhir di luar kanan.
START_POS = -10
END_POS = 110

# Jumlah putaran penuh selama animasi
cycle = 3

# Ukuran karakter
UKURAN_KARAKTER = (100, 100)

# ==========================================
# 2. PERIKSA FILE
# ==========================================

if not KARAKTER_PATH.exists():
    img = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.ellipse(
        (10, 10, 190, 190),
        fill=(255, 215, 0, 255),
        outline=(255, 165, 0, 255),
        width=6,
    )
    img.save(KARAKTER_PATH)
    print("karakter.png belum ada; gambar lingkaran contoh dibuat.")

if GIF_PATH is None:
    raise FileNotFoundError(
        f"Tidak menemukan eject1.gif di {BASE_DIR}. "
        "Upload eject1.gif ke panel Files Colab."
    )

# ==========================================
# 3. BACA GAMBAR DAN GIF
# ==========================================

karakter = Image.open(KARAKTER_PATH).convert("RGBA")
karakter = karakter.resize(
    UKURAN_KARAKTER,
    Image.Resampling.LANCZOS,
)

with Image.open(GIF_PATH) as gif:
    lebar, tinggi = gif.size
    frames_gif = []
    durasi_frames = []

    for i in range(gif.n_frames):
        gif.seek(i)
        frames_gif.append(gif.convert("RGBA").copy())

        durasi = gif.info.get("duration", 100)
        durasi_frames.append(max(20, durasi or 100))

# Pastikan semua frame GIF memiliki ukuran canvas yang sama
frames_normal = []

for frame in frames_gif:
    if frame.size != (lebar, tinggi):
        kanvas = Image.new(
            "RGBA", (lebar, tinggi), (0, 0, 0, 0)
        )
        kanvas.alpha_composite(frame)
        frame = kanvas

    frames_normal.append(frame)

frames_gif = frames_normal
del frames_normal

# ==========================================
# 4. HITUNG DURASI ANIMASI
# ==========================================

total_durasi_gif = sum(durasi_frames)
DURASI_FRAME_MS = round(1000 / FPS)

frame_per_siklus_pat = (
    total_durasi_gif // gcd(total_durasi_gif, DURASI_FRAME_MS)
)

jumlah_frame = frame_per_siklus_pat * SIKLUS_PAT
DURASI = jumlah_frame / FPS

JUMLAH_SIKLUS_GEPENG = (
    SIKLUS_PAT * GEPENG_PER_SIKLUS_PAT
)

print(f"Resolusi canvas: {lebar} x {tinggi}")
print(f"Durasi GIF sumber: {total_durasi_gif} ms")
print(f"Jumlah frame hasil: {jumlah_frame}")
print(f"Durasi hasil: {DURASI:.2f} detik")

# Peringatan awal jika output terlalu besar
if jumlah_frame > 1500:
    print(
        "PERINGATAN: jumlah frame besar. "
        "Kurangi SIKLUS_PAT atau FPS jika Colab kehabisan RAM."
    )

# ==========================================
# 5. AMBIL FRAME GIF SESUAI WAKTU
# ==========================================

def ambil_frame_gif(waktu_ms):
    waktu_ms %= total_durasi_gif
    akumulasi = 0

    for i, durasi in enumerate(durasi_frames):
        akumulasi += durasi

        if waktu_ms < akumulasi:
            return frames_gif[i]

    return frames_gif[-1]

# ==========================================
# 6. ANIMASI KARAKTER
# ==========================================

def animasi_karakter(t):
    fase = (
        2 * math.pi
        * JUMLAH_SIKLUS_GEPENG
        * t / DURASI
    )

    faktor = SKALA_GEPENG * math.sin(fase)
    skala_y = max(0.1, 1.0 - faktor)
    skala_x = 1.0 + faktor * SKALA_X_GEPENG

    lebar_baru = max(
        1, round(karakter.width * skala_x)
    )
    tinggi_baru = max(
        1, round(karakter.height * skala_y)
    )

    gambar = karakter.resize(
        (lebar_baru, tinggi_baru),
        Image.Resampling.LANCZOS,
    )

    return gambar

def animasi_gerak(t, tinggi_karakter):
    progres = min(1.0, t / DURASI)

    # Posisi X menggunakan persen seluruh lebar canvas
    posisi_x = START_POS + (END_POS - START_POS) * progres
    x = round(lebar * posisi_x / 100)

    # Posisi Y menggunakan persen ruang yang tersedia
    y = round(
        (tinggi - karakter.height) * KARAKTER_Y / 100
    )
    y += (karakter.height - tinggi_karakter) // 2

    sudut = 360 * cycle * progres

    return x, y, sudut

# ==========================================
# 7. RENDER DAN SIMPAN SECARA BERTAHAP
#    Tidak menampung seluruh frame di RAM.
# ==========================================

import tempfile
import os

def rgba_ke_palette(frame):
    # GIF hanya mendukung transparansi 1-bit.
    rgba = frame.convert("RGBA")
    alpha = rgba.getchannel("A")

    rgb = Image.new("RGB", rgba.size, (0, 0, 0))
    rgb.paste(rgba, mask=alpha)

    palette_img = rgb.quantize(
        colors=255,
        method=Image.Quantize.MEDIANCUT,
    )

    # Indeks 255 dipakai untuk transparansi
    alpha_mask = alpha.point(
        lambda a: 255 if a < 128 else 0
    )
    palette_img.paste(255, mask=alpha_mask)

    palette = palette_img.getpalette() or []
    palette.extend([0] * (768 - len(palette)))
    palette_img.putpalette(palette[:768])
    palette_img.info["transparency"] = 255

    return palette_img

# Gunakan file sementara untuk menyimpan frame satu per satu
with tempfile.TemporaryDirectory(dir=str(BASE_DIR)) as temp_dir:
    daftar_frame = []

    for i in range(jumlah_frame):
        t = i / FPS

        frame_final = Image.new(
            "RGBA", (lebar, tinggi), (0, 0, 0, 0)
        )

        # Ambil frame GIF sumber
        frame_tangan = ambil_frame_gif(round(t * 1000))

        # Tempel GIF sebagai latar
        frame_final.alpha_composite(frame_tangan, (0, 0))

        # Buat dan putar karakter
        frame_karakter = animasi_karakter(t)
        x, y, sudut = animasi_gerak(t, frame_karakter.height)

        frame_karakter = frame_karakter.rotate(
            sudut,
            resample=Image.Resampling.BICUBIC,
            expand=True,
        )

        # Koreksi posisi agar pusat karakter mengikuti jalur
        x -= (frame_karakter.width - karakter.width) // 2
        y -= (frame_karakter.height - karakter.height) // 2

        # Tempel karakter; koordinat negatif aman dan terpotong canvas
        frame_final.alpha_composite(frame_karakter, (x, y))

        # Simpan frame palet ke disk, bukan menahan semuanya di RAM
        frame_palette = rgba_ke_palette(frame_final)
        path_frame = Path(temp_dir) / f"frame_{i:06d}.png"
        frame_palette.save(path_frame)
        daftar_frame.append(path_frame)

        if (i + 1) % 50 == 0 or i + 1 == jumlah_frame:
            print(f"Render: {i + 1}/{jumlah_frame} frame")

        del frame_final, frame_karakter, frame_palette

    # Buka frame satu per satu untuk membuat GIF
    gambar_pertama = Image.open(daftar_frame[0])
    gambar_berikutnya = []

    try:
        for path_frame in daftar_frame[1:]:
            gambar_berikutnya.append(Image.open(path_frame))

        gambar_pertama.save(
            OUTPUT_PATH,
            save_all=True,
            append_images=gambar_berikutnya,
            duration=DURASI_FRAME_MS,
            loop=0,
            disposal=2,
            transparency=255,
            optimize=False,
        )
    finally:
        gambar_pertama.close()
        for gambar in gambar_berikutnya:
            gambar.close()

print(f"\nGIF berhasil dibuat: {OUTPUT_PATH}")
print(f"Resolusi: {lebar} x {tinggi}")
print(f"Jumlah frame: {jumlah_frame}")
print(f"Durasi: {DURASI:.2f} detik")
