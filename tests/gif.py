import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageSequence

# ==========================================
# 1. PENGATURAN PATH (AMAN UNTUK COLAB)
# ==========================================

def temukan_file(nama_file: str, folder_utama: Path) -> Path | None:
    """Cari file persis atau case-insensitive di folder utama dan folder kerja saat ini."""
    kandidat_folder = [folder_utama]
    if Path.cwd() != folder_utama:
        kandidat_folder.append(Path.cwd())

    target_lower = nama_file.lower()
    for folder in kandidat_folder:
        if not folder.exists():
            continue
        exact = folder / nama_file
        if exact.exists():
            return exact
        for item in folder.iterdir():
            if item.is_file() and item.name.lower() == target_lower:
                return item
    return None


BASE_DIR = Path("/content") if Path("/content").exists() else Path.cwd()

KARAKTER_PATH = temukan_file("karakter.png", BASE_DIR) or (BASE_DIR / "karakter.png")
GIF_PATH = temukan_file("Pat.gif", BASE_DIR)
OUTPUT_PATH = BASE_DIR / "patpat.gif"

FPS = 20
SKALA_GEPENG = 0.3

SIKLUS_PAT = 12          # Pat GIF berulang 12 kali
GEPENG_PER_SIKLUS_PAT = 1  # 1 siklus gepeng per loop Pat
KECEPATAN = 20      # Kecepatan animasi

# Posisi dalam persentase canvas (0–100%)
KARAKTER_X = 50  # Horizontal karakter
KARAKTER_Y = 300  # Vertikal karakter

TANGAN_X = 0     # Horizontal tangan
TANGAN_Y = 0     # Vertikal tangan

# ==========================================
# 2. MEMBUAT GAMBAR DEFAULT JIKA BELUM ADA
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


if GIF_PATH is None or not GIF_PATH.exists():
    isi_folder = [p.name for p in BASE_DIR.iterdir()] if BASE_DIR.exists() else []
    raise FileNotFoundError(
        f"GIF 'Pat.gif' (atau 'pat.gif') tidak ditemukan di {BASE_DIR}. "
        f"Isi folder saat ini: {isi_folder}"
    )


# ==========================================
# 3. LOAD KARAKTER DAN GIF
# ==========================================

karakter = Image.open(KARAKTER_PATH).convert("RGBA")
UKURAN_KARAKTER = (100, 100)

karakter = karakter.resize(
    UKURAN_KARAKTER,
    Image.Resampling.LANCZOS,
)
gif = Image.open(GIF_PATH)

lebar, tinggi = gif.size

frames_gif = []
durasi_frames = []

for i in range(gif.n_frames):
    gif.seek(i)
    frame = gif.convert("RGBA").copy()

    if frame.size != (lebar, tinggi):
        canvas = Image.new("RGBA", (lebar, tinggi), (0, 0, 0, 0))
        canvas.alpha_composite(frame)
        frame = canvas

    frames_gif.append(frame)

    durasi_frame = gif.info.get("duration", 100)
    durasi_frames.append(max(20, durasi_frame or 100))

gif.close()


# ==========================================
# 4. DURASI LOOP YANG SINKRON
# ==========================================

from math import gcd

total_durasi_gif = sum(durasi_frames)

# Durasi satu frame hasil.
DURASI_FRAME_MS = round(1000 / FPS)

# Cari jumlah frame minimum agar batas loop output
# kembali tepat ke fase awal Pat.gif.
frame_per_siklus_pat = (
    total_durasi_gif
    // gcd(total_durasi_gif, DURASI_FRAME_MS)
)

# Durasi total otomatis mengikuti siklus Pat.
jumlah_frame = frame_per_siklus_pat * SIKLUS_PAT

DURASI = jumlah_frame / FPS

# Karakter menyelesaikan satu siklus gepeng
# setiap satu siklus Pat.gif.
JUMLAH_SIKLUS_GEPENG = (
    SIKLUS_PAT * GEPENG_PER_SIKLUS_PAT
)

print(f"Durasi Pat.gif: {total_durasi_gif} ms")
print(f"Jumlah siklus Pat: {SIKLUS_PAT}")
print(f"Durasi hasil: {DURASI:.2f} detik")
print(f"Jumlah frame hasil: {jumlah_frame}")


# ==========================================
# 5. ANIMASI KARAKTER PADA CANVAS TETAP
# ==========================================

def animasi_karakter(t):
    fase = (
        2 * math.pi
        * JUMLAH_SIKLUS_GEPENG
        * t / DURASI
    )

    faktor = SKALA_GEPENG * math.sin(fase)
    skala_y = max(0.1, 1.0 - faktor)

    lebar_baru = karakter.width
    tinggi_baru = max(
        1,
        round(karakter.height * skala_y),
    )

    karakter_resize = karakter.resize(
        (lebar_baru, tinggi_baru),
        Image.Resampling.LANCZOS,
    )

    canvas_karakter = Image.new(
        "RGBA",
        karakter.size,
        (0, 0, 0, 0),
    )

    x = (karakter.width - lebar_baru) // 2
    y = (karakter.height - tinggi_baru) // 2

    canvas_karakter.alpha_composite(
        karakter_resize,
        (x, y),
    )

    return canvas_karakter



# ==========================================
# 6. KOMPOSIT GAMBAR DAN GIF
# ==========================================

jumlah_frame = round(DURASI * FPS)
hasil_frames = []

for i in range(jumlah_frame):
    t = i / FPS

    frame_final = Image.new(
        "RGBA",
        (lebar, tinggi),
        (0, 0, 0, 0),
    )

    # 1. Animasi karakter
    frame_karakter = animasi_karakter(t)

    # Posisi karakter berdasarkan persen canvas
    x = round((lebar - frame_karakter.width) * KARAKTER_X / 100)
    y = round((tinggi - frame_karakter.height) * KARAKTER_Y / 100)
    print(f"Posisi karakter: ({x}, {y})")


    frame_final.alpha_composite(
        frame_karakter,
        (x, y),
    )

    # 2. AMBIL FRAME PAT TERBARU PADA SETIAP ITERASI
    frame_tangan = ambil_frame_gif(round(t * 1000))

    # Posisi Pat berdasarkan persen canvas
    tx = round((lebar - frame_tangan.width) * TANGAN_X / 100)
    ty = round((tinggi - frame_tangan.height) * TANGAN_Y / 100)

    frame_final.alpha_composite(
        frame_tangan,
        (tx, ty),
    )

    hasil_frames.append(frame_final)

print(f"Total frame selesai dirender: {len(hasil_frames)}")

# ==========================================
# 7. SIMPAN GIF DENGAN TRANSPARANSI
# ==========================================

def rgba_ke_palette(frame):
    rgba = frame.convert("RGBA")
    alpha = rgba.getchannel("A")

    rgb = Image.new("RGB", rgba.size, (0, 0, 0))
    rgb.paste(rgba, mask=alpha)

    palette_img = rgb.quantize(
        colors=255,
        method=Image.Quantize.MEDIANCUT,
    )

    alpha_mask = alpha.point(lambda a: 255 if a < 128 else 0)
    palette_img.paste(255, mask=alpha_mask)

    palette = palette_img.getpalette() or []
    if len(palette) < 768:
        palette.extend([0] * (768 - len(palette)))

    palette_img.putpalette(palette)
    palette_img.info["transparency"] = 255

    return palette_img


frames_palette = [rgba_ke_palette(frame) for frame in hasil_frames]

frames_palette[0].save(
    OUTPUT_PATH,
    save_all=True,
    append_images=frames_palette[1:],
    duration=DURASI_FRAME_MS,
    loop=0,
    disposal=2,
    transparency=255,
    optimize=False,
)

print(f"GIF berhasil dibuat: {OUTPUT_PATH}")
print(f"Sumber GIF: {GIF_PATH}")
print(f"Resolusi: {lebar} x {tinggi}")
print(f"Jumlah frame: {jumlah_frame}")
print(f"Durasi: {DURASI} detik")