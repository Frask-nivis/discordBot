
!pip install -q moviepy pillow numpy
from PIL import Image, ImageSequence, ImageDraw
from moviepy.video.io.ImageSequenceClip import ImageSequenceClip
import numpy as np
import math
import os

# ==================================================
# AUTO-CREATE PLACEHOLDER ASSETS IF MISSING
# ==================================================
if not os.path.exists("/content/karakter.png"):
    # Membuat karakter dummy berwarna biru
    img = Image.new("RGBA", (250, 250), (100, 149, 237, 255))
    draw = ImageDraw.Draw(img)
    draw.ellipse([50, 50, 200, 200], fill=(70, 130, 180, 255))
    img.save("/content/karakter.png")
    print("Karakter placeholder dibuat di /content/karakter.png")

if not os.path.exists("/content/blush.png"):
    # Membuat blush merah muda transparan
    img = Image.new("RGBA", (250, 250), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.ellipse([60, 100, 190, 180], fill=(255, 182, 193, 180))
    img.save("/content/blush.png")
    print("Blush placeholder dibuat di /content/blush.png")

# ==================================================
# CONFIG: ATUR ANIMASI DI SINI
# ==================================================

CONFIG = { 
    "character": "/content/karakter.png",
    "blush": "/content/blush.png",
    "finger": "/content/boop_finger.gif",

    "output": "/content/boop_result.gif",

    # Kecepatan animasi jari:
    # 1.0 = normal, 2.0 = 2x cepat, 0.5 = setengah kecepatan
    "SPEED": 1.0,

    "FPS": 20,

    # Ukuran kanvas mengikuti karakter.
    # Atur posisi layer dengan koordinat x, y.
    "CHAR_POS": (0, 0),
    "FINGER_POS": (0, 0),
    "BLUSH_POS": (0, 0),

    # Skala aset. 1.0 = ukuran asli.
    "CHAR_SCALE": 1.0,
    "FINGER_SCALE": 1.0,
    "BLUSH_SCALE": 1.0,

    # Waktu kontak boop dalam detik pada timeline OUTPUT.
    # Sesuaikan dengan animasi jari milikmu.
    "CONTACT_TIMES": [0.65],

    # Blush muncul sesaat setelah kontak.
    "BLUSH_DELAY": 0.03,
    "BLUSH_DURATION": 0.42,
    "BLUSH_FADE": 0.12,

    # Physics karakter
    "PUSH_X": 18.0,       # Dorongan horizontal dalam pixel
    "PUSH_Y": 8.0,        # Dorongan vertikal
    "ROTATION": 4.0,      # Rotasi maksimal dalam derajat
    "SQUASH": 0.07,        # Squash/stretch
    "STIFFNESS": 65.0,    # Kekuatan pegas
    "DAMPING": 11.0,      # Redaman getaran
    "PHYSICS_DURATION": 1.0,

    # Tambahkan ke CONFIG
    "MAX_CHAR_SCALE": 1.0,

    # Posisi ujung jari pada GIF asli (koordinat referensi 498x374)
    "FINGER_TIP": (230, 260),

    # Ukuran karakter relatif terhadap kanvas GIF
    "CHAR_FIT": 0.90,
}

# ==================================================
# UTILITAS
# ==================================================

def load_rgba(path):
    if not os.path.exists(path):
        raise FileNotFoundError(
            f"File tidak ditemukan: {path}\n"
            "Periksa nama file di panel Files Colab."
        )
    return Image.open(path).convert("RGBA")


def scale_image(image, scale):
    if scale == 1.0:
        return image
    w = max(1, round(image.width * scale))
    h = max(1, round(image.height * scale))
    return image.resize((w, h), Image.Resampling.LANCZOS)


def alpha_composite_at(canvas, image, pos):
    """Tempel RGBA ke kanvas pada koordinat x, y."""
    canvas.alpha_composite(
        image,
        (round(pos[0]), round(pos[1]))
    )


# ==========================================
# LOAD ASET + AUTO SCALE
# ==========================================

cfg = CONFIG

finger_gif = Image.open(cfg["finger"]).convert("RGBA")
gif_w, gif_h = finger_gif.size

finger_frames = []
finger_durations = []

finger_gif = Image.open(cfg["finger"])

for frame in ImageSequence.Iterator(finger_gif):
    finger_frames.append(frame.convert("RGBA"))
    finger_durations.append(max(1, frame.info.get("duration", 100)))

# Ambil karakter dan blush
character = load_rgba(cfg["character"])
blush = load_rgba(cfg["blush"])

# Pertahankan rasio karakter dan sesuaikan ke kanvas GIF
fit = cfg["CHAR_FIT"]

scale = min(
    gif_w * fit / character.width,
    gif_h * fit / character.height
)

character = character.resize(
    (
        max(1, round(character.width * scale)),
        max(1, round(character.height * scale))
    ),
    Image.Resampling.LANCZOS
)

# Kanvas output mengikuti GIF jari, bukan ukuran karakter
W, H = gif_w, gif_h

# Skala titik ujung jari berdasarkan resolusi GIF aktual
tip_x = round(cfg["FINGER_TIP"][0] * W / 498)
tip_y = round(cfg["FINGER_TIP"][1] * H / 374)

print("Kanvas GIF:", W, "x", H)
print("Ukuran karakter:", character.size)
print("Ujung jari:", (tip_x, tip_y))

# ==================================================
# MOVIEPY: TIMELINE FRAME JARI
# ==================================================

# MoviePy membuat timeline berdasarkan durasi asli GIF.
# SPEED mengubah durasi playback.
source_duration = sum(finger_durations) / 1000
speed = max(0.05, float(cfg["SPEED"]))
duration = source_duration / speed

fps = cfg["FPS"]
total_frames = max(1, math.ceil(duration * fps))

# Ambil frame jari berdasarkan waktu sumber GIF.
cumulative = np.cumsum(finger_durations) / 1000

finger_clip = ImageSequenceClip(
    [np.array(f) for f in finger_frames],
    durations=[d / 1000 for d in finger_durations]
)

def get_finger_frame(t):
    source_t = (t * speed) % source_duration

    idx = min(
        int(np.searchsorted(cumulative, source_t, side="right")),
        len(finger_frames) - 1
    )

    return finger_frames[idx]


# ==================================================
# PHYSICS: SPRING + DAMPING
# ==================================================

# Hitung respons pegas terhadap setiap boop.
# Setiap kontak memberikan impuls lalu getaran mereda.

contacts = cfg["CONTACT_TIMES"]

def spring_response(t, contact):
    tau = t - contact

    if tau < 0 or tau > cfg["PHYSICS_DURATION"]:
        return 0.0, 0.0

    # Underdamped spring response
    k = cfg["STIFFNESS"]
    damping = cfg["DAMPING"]

    omega0 = math.sqrt(k)
    zeta = damping / (2 * omega0)

    if zeta < 1:
        omega_d = omega0 * math.sqrt(1 - zeta**2)
        response = (
            math.exp(-zeta * omega0 * tau)
            * math.sin(omega_d * tau)
            / max(omega_d, 0.001)
        )
    else:
        response = math.exp(-damping * tau / 2) * tau

    # Normalisasi supaya impuls awal terasa.
    return response * omega0, tau


def physics_at(t):
    dx = dy = angle = squash = 0.0

    for contact in contacts:
        response, tau = spring_response(t, contact)

        if tau < 0 or tau > cfg["PHYSICS_DURATION"]:
            continue

        dx += cfg["PUSH_X"] * response
        dy += cfg["PUSH_Y"] * response

        angle += cfg["ROTATION"] * response

        # Squash singkat saat tumbukan, lalu pulih.
        impact = math.exp(-tau * 16)
        squash += cfg["SQUASH"] * impact

    return dx, dy, angle, squash


# ==================================================
# RENDER LAYER
# Urutan: karakter -> blush -> jari
# ==================================================

def make_frame(t):
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))

    dx, dy, angle, squash = physics_at(t)

    # ---------- LAYER 1: CHARACTER ----------

    char_w = max(1, round(character.width * (1 + squash)))
    char_h = max(1, round(character.height * (1 - squash * 0.5)))

    char_frame = character.resize(
        (char_w, char_h),
        Image.Resampling.LANCZOS
    )

    char_frame = char_frame.rotate(
        angle,
        resample=Image.Resampling.BICUBIC,
        expand=True
    )

    # Pusat karakter ditempatkan tepat di ujung jari.
    # Physics tetap boleh menggeser karakter saat terjadi boop.
    px = tip_x - char_frame.width / 2 + dx
    py = tip_y - char_frame.height / 2 + dy

    alpha_composite_at(canvas, char_frame, (px, py))

    # ---------- LAYER 2: BLUSH ----------
    blush_alpha = 0.0

    for contact in contacts:
        bt = t - contact - cfg["BLUSH_DELAY"]

        if 0 <= bt <= cfg["BLUSH_DURATION"]:
            fade = min(
                1.0,
                bt / max(cfg["BLUSH_FADE"], 0.001),
                (cfg["BLUSH_DURATION"] - bt)
                / max(cfg["BLUSH_FADE"], 0.001)
            )
            blush_alpha = max(blush_alpha, max(0.0, fade))

    if blush_alpha > 0:
        blush_frame = blush.copy()
        alpha = blush_frame.getchannel("A").point(
            lambda a: round(a * blush_alpha)
        )
        blush_frame.putalpha(alpha)

        alpha_composite_at(
            canvas,
            blush_frame,
            cfg["BLUSH_POS"]
        )

    # ---------- LAYER 3: BOOP FINGER ----------
    finger_frame = get_finger_frame(t)

    alpha_composite_at(
         canvas,
         finger_frame,
         cfg["FINGER_POS"]
    )

    return canvas


# ==================================================
# RENDER SEMUA FRAME
# ==================================================

rgba_frames = []

for i in range(total_frames):
    t = i / fps
    rgba_frames.append(make_frame(t))

    if i % 20 == 0:
        print(f"Rendering: {i}/{total_frames}")

# ==================================================
# EXPORT TRANSPARENT GIF
# ================================================== 

# Buat palet bersama agar warna antarfame konsisten.
palette_source = rgba_frames[0].convert("RGB").quantize(
    colors=255,
    method=Image.Quantize.MEDIANCUT
)

palette = [0, 0, 0] + palette_source.getpalette()[:765]
palette += [0] * (768 - len(palette))

indexed_frames = []

for frame in rgba_frames:
    rgba = np.array(frame)

    rgb = Image.fromarray(rgba[:, :, :3], "RGB")
    indexed = np.array(
        rgb.quantize(palette=palette_source),
        dtype=np.uint8
    )

    indexed = (indexed.astype(np.uint16) + 1).astype(np.uint8)
    indexed[rgba[:, :, 3] < 128] = 0

    p = Image.fromarray(indexed, "P")
    p.putpalette(palette)
    indexed_frames.append(p)

indexed_frames[0].save(
    cfg["output"],
    save_all=True,
    append_images=indexed_frames[1:],
    duration=round(1000 / fps),
    loop=0,
    transparency=0,
    disposal=2,
    optimize=False
)

print("Selesai:", cfg["output"])

from IPython.display import display, Image as DisplayImage
display(DisplayImage(filename=cfg["output"]))
