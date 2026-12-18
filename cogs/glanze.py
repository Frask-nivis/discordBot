import asyncio
import logging
from functools import lru_cache
from io import BytesIO
from pathlib import Path

import cv2
import discord
import numpy as np
from discord import app_commands
from discord.ext import commands
from PIL import Image, ImageChops, ImageDraw, ImageSequence


logger = logging.getLogger("discord_bot.glanze")
GLANCE_GIF_PATH = Path(__file__).resolve().parent.parent / "media" / "glance.gif"
AVATAR_SIZE = 100
EYE_HEIGHT = 28
EYE_GAP = 5
EYE_TOP = 32
MIN_EYE_HEIGHT = 12
MAX_EYE_HEIGHT = 32
DETECTION_IMAGE_SIZE = 512
SYMMETRY_IMAGE_SIZE = 128


def _rgba_to_palette(frame: Image.Image) -> Image.Image:
    rgba = frame.convert("RGBA")
    alpha = rgba.getchannel("A")
    rgb = Image.new("RGB", rgba.size, (0, 0, 0))
    rgb.paste(rgba, mask=alpha)
    palette_frame = rgb.quantize(
        colors=255,
        method=Image.Quantize.MEDIANCUT,
    )
    transparent_mask = alpha.point(lambda value: 255 if value < 128 else 0)
    palette_frame.paste(255, mask=transparent_mask)
    palette = palette_frame.getpalette() or []
    if len(palette) < 768:
        palette.extend([0] * (768 - len(palette)))
    palette_frame.putpalette(palette)
    palette_frame.info["transparency"] = 255
    return palette_frame


@lru_cache(maxsize=1)
def _load_face_detectors() -> tuple[
    tuple[cv2.CascadeClassifier, ...],
    cv2.CascadeClassifier | None,
]:
    cascade_directory = Path(cv2.data.haarcascades)
    face_cascades: list[cv2.CascadeClassifier] = []
    for filename in (
        "haarcascade_frontalface_default.xml",
        "haarcascade_frontalcatface.xml",
        "haarcascade_frontalcatface_extended.xml",
    ):
        cascade_path = cascade_directory / filename
        if cascade_path.is_file():
            cascade = cv2.CascadeClassifier(str(cascade_path))
            if not cascade.empty():
                face_cascades.append(cascade)

    eye_path = cascade_directory / "haarcascade_eye_tree_eyeglasses.xml"
    eye_cascade = (
        cv2.CascadeClassifier(str(eye_path))
        if eye_path.is_file()
        else None
    )
    if eye_cascade is not None and eye_cascade.empty():
        eye_cascade = None
    if not face_cascades and eye_cascade is None:
        raise RuntimeError("Model deteksi OpenCV tidak tersedia.")
    return tuple(face_cascades), eye_cascade


def _select_eye_pair(
    eye_boxes: list[tuple[int, int, int, int]],
    region_width: int,
    region_height: int,
) -> tuple[tuple[float, float], tuple[float, float], float] | None:
    candidates = [
        (x + width / 2, y + height / 2, width, height)
        for x, y, width, height in eye_boxes
        if y + height / 2 <= region_height * 0.78
    ]
    best_pair = None
    best_score = float("inf")

    for first_index, first in enumerate(candidates):
        for second in candidates[first_index + 1 :]:
            left, right = sorted((first, second), key=lambda eye: eye[0])
            separation = right[0] - left[0]
            midpoint_x = (left[0] + right[0]) / 2
            midpoint_y = (left[1] + right[1]) / 2
            vertical_difference = abs(left[1] - right[1])
            width_difference = abs(left[2] - right[2]) / max(left[2], right[2])

            if not region_width * 0.15 <= separation <= region_width * 0.8:
                continue
            if vertical_difference > region_height * 0.2:
                continue
            if not region_width * 0.2 <= midpoint_x <= region_width * 0.8:
                continue
            if midpoint_y > region_height * 0.72:
                continue

            score = (
                vertical_difference / max(1, region_height)
                + abs(midpoint_x - region_width / 2) / max(1, region_width)
                + width_difference * 0.2
            )
            if score < best_score:
                best_score = score
                best_pair = (
                    (left[0], left[1]),
                    (right[0], right[1]),
                    separation,
                )

    return best_pair


def _find_symmetric_eye_pair(
    grayscale: np.ndarray,
) -> tuple[tuple[float, float], tuple[float, float], float] | None:
    resized = cv2.resize(
        grayscale,
        (SYMMETRY_IMAGE_SIZE, SYMMETRY_IMAGE_SIZE),
        interpolation=cv2.INTER_AREA,
    )
    edges = cv2.Canny(cv2.equalizeHist(resized), 35, 100)
    patch_width = 10
    patch_height = 14
    best_score = 0.56
    best_pair = None

    for center_y in range(28, 79, 3):
        top = center_y - patch_height // 2
        bottom = top + patch_height
        for left_x in range(18, 60, 3):
            left_patch = edges[
                top:bottom,
                left_x - patch_width // 2 : left_x + patch_width // 2,
            ]
            for right_x in range(68, 110, 3):
                separation = right_x - left_x
                if not 28 <= separation <= 76:
                    continue
                right_patch = edges[
                    top:bottom,
                    right_x - patch_width // 2 : right_x + patch_width // 2,
                ][:, ::-1]
                energy = (float(left_patch.mean()) + float(right_patch.mean())) / 2
                if energy < 8:
                    continue

                similarity = 1 - float(
                    cv2.absdiff(left_patch, right_patch).mean()
                ) / 255
                prior = (
                    abs((left_x + right_x) / 2 - SYMMETRY_IMAGE_SIZE / 2)
                    / SYMMETRY_IMAGE_SIZE
                    + abs(center_y - SYMMETRY_IMAGE_SIZE * 0.41)
                    / SYMMETRY_IMAGE_SIZE
                ) * 0.08
                score = similarity * min(1.0, energy / 45) - prior
                if score > best_score:
                    best_score = score
                    best_pair = (
                        (
                            left_x / SYMMETRY_IMAGE_SIZE,
                            center_y / SYMMETRY_IMAGE_SIZE,
                        ),
                        (
                            right_x / SYMMETRY_IMAGE_SIZE,
                            center_y / SYMMETRY_IMAGE_SIZE,
                        ),
                        separation * 0.55 / SYMMETRY_IMAGE_SIZE,
                    )

    return best_pair


def _detect_eye_layout(
    avatar: Image.Image,
) -> tuple[tuple[float, float], tuple[float, float], float] | None:
    detection_image = avatar.convert("RGB")
    detection_image.thumbnail(
        (DETECTION_IMAGE_SIZE, DETECTION_IMAGE_SIZE),
        Image.Resampling.LANCZOS,
    )
    grayscale = cv2.cvtColor(
        np.asarray(detection_image),
        cv2.COLOR_RGB2GRAY,
    )
    grayscale = cv2.equalizeHist(grayscale)
    face_cascades, eye_cascade = _load_face_detectors()
    face_boxes: list[tuple[int, int, int, int]] = []

    for cascade in face_cascades:
        detected_faces = cascade.detectMultiScale(
            grayscale,
            scaleFactor=1.1,
            minNeighbors=4,
            minSize=(24, 24),
        )
        face_boxes.extend(
            tuple(int(value) for value in box)
            for box in detected_faces
        )

    image_width, image_height = detection_image.size
    face_layout = None
    face_estimate = None
    if face_boxes:
        face_x, face_y, face_width, face_height = max(
            face_boxes,
            key=lambda box: box[2] * box[3],
        )
        eye_pair = None
        if eye_cascade is not None:
            upper_face = grayscale[
                face_y : face_y + round(face_height * 0.78),
                face_x : face_x + face_width,
            ]
            if upper_face.size:
                detected_eyes = eye_cascade.detectMultiScale(
                    upper_face,
                    scaleFactor=1.1,
                    minNeighbors=3,
                    minSize=(
                        max(5, round(face_width * 0.08)),
                        max(5, round(face_height * 0.08)),
                    ),
                )
                eye_boxes = [
                    tuple(int(value) for value in box)
                    for box in detected_eyes
                ]
                eye_pair = _select_eye_pair(
                    eye_boxes,
                    face_width,
                    upper_face.shape[0],
                )

        if eye_pair is not None:
            first, second, separation = eye_pair
            first = (first[0] + face_x, first[1] + face_y)
            second = (second[0] + face_x, second[1] + face_y)
            eye_height = separation * 0.75
        else:
            first = (face_x + face_width * 0.32, face_y + face_height * 0.4)
            second = (face_x + face_width * 0.68, face_y + face_height * 0.4)
            eye_height = face_width * 0.28
            face_estimate = (first, second, eye_height)
        if eye_pair is not None:
            face_layout = (first, second, eye_height)

    if face_layout is None and eye_cascade is not None:
        detected_eyes = eye_cascade.detectMultiScale(
            grayscale,
            scaleFactor=1.1,
            minNeighbors=3,
            minSize=(
                max(5, round(image_width * 0.04)),
                max(5, round(image_height * 0.04)),
            ),
        )
        eye_boxes = [
            tuple(int(value) for value in box)
            for box in detected_eyes
        ]
        face_layout = _select_eye_pair(
            eye_boxes,
            image_width,
            image_height,
        )

    if face_layout is None:
        symmetric_pair = _find_symmetric_eye_pair(grayscale)
        if symmetric_pair is not None:
            first, second, eye_height = symmetric_pair
            face_layout = (
                (first[0] * image_width, first[1] * image_height),
                (second[0] * image_width, second[1] * image_height),
                eye_height * image_height,
            )
    if face_layout is None and face_estimate is not None:
        first, _, _ = face_estimate
        if first[1] / image_height <= 0.58:
            face_layout = face_estimate

    if face_layout is None:
        return None

    first, second, eye_height = face_layout
    return (
        (first[0] / image_width, first[1] / image_height),
        (second[0] / image_width, second[1] / image_height),
        eye_height / image_height,
    )


def _generate_glanze_gif(avatar_data: bytes, glance_gif_path: Path) -> bytes:
    with Image.open(glance_gif_path) as source_gif:
        eye_frames = [
            frame.convert("RGBA").copy()
            for frame in ImageSequence.Iterator(source_gif)
        ]
        frame_durations = [
            max(20, int(frame.info.get("duration", 100) or 100))
            for frame in ImageSequence.Iterator(source_gif)
        ]

    if not eye_frames:
        raise ValueError("GIF glance tidak memiliki frame.")

    with Image.open(BytesIO(avatar_data)) as avatar_source:
        avatar = avatar_source.convert("RGBA")
    eye_layout = _detect_eye_layout(avatar)
    avatar.thumbnail(
        (AVATAR_SIZE, AVATAR_SIZE),
        Image.Resampling.LANCZOS,
    )
    avatar_mask = Image.new("L", avatar.size, 0)
    ImageDraw.Draw(avatar_mask).ellipse(
        (0, 0, avatar.width - 1, avatar.height - 1),
        fill=255,
    )
    avatar.putalpha(ImageChops.multiply(avatar.getchannel("A"), avatar_mask))

    if eye_layout is None:
        eye_height = EYE_HEIGHT
    else:
        eye_height = round(eye_layout[2] * avatar.height)
    eye_height = max(MIN_EYE_HEIGHT, min(MAX_EYE_HEIGHT, eye_height))
    eye_width = max(1, round(eye_frames[0].width * eye_height / eye_frames[0].height))
    eye_frames = [
        frame.resize((eye_width, eye_height), Image.Resampling.LANCZOS)
        for frame in eye_frames
    ]
    avatar_position = (
        (AVATAR_SIZE - avatar.width) // 2,
        (AVATAR_SIZE - avatar.height) // 2,
    )
    if eye_layout is None:
        eyes_left = (AVATAR_SIZE - (eye_width * 2 + EYE_GAP)) // 2
        eye_centers = (
            (eyes_left + eye_width / 2, EYE_TOP + eye_height / 2),
            (
                eyes_left + eye_width * 1.5 + EYE_GAP,
                EYE_TOP + eye_height / 2,
            ),
        )
    else:
        first, second, _ = eye_layout
        eye_centers = (
            (
                avatar_position[0] + first[0] * avatar.width,
                avatar_position[1] + first[1] * avatar.height,
            ),
            (
                avatar_position[0] + second[0] * avatar.width,
                avatar_position[1] + second[1] * avatar.height,
            ),
        )
    eye_positions = tuple(
        (
            round(
                max(
                    eye_width / 2,
                    min(AVATAR_SIZE - eye_width / 2, center_x),
                )
                - eye_width / 2
            ),
            round(
                max(
                    eye_height / 2,
                    min(AVATAR_SIZE - eye_height / 2, center_y),
                )
                - eye_height / 2
            ),
        )
        for center_x, center_y in eye_centers
    )

    output_frames: list[Image.Image] = []
    for eye_frame in eye_frames:
        canvas = Image.new("RGBA", (AVATAR_SIZE, AVATAR_SIZE), (0, 0, 0, 0))
        canvas.alpha_composite(avatar, avatar_position)
        canvas.alpha_composite(eye_frame, eye_positions[0])
        canvas.alpha_composite(eye_frame, eye_positions[1])
        output_frames.append(_rgba_to_palette(canvas))

    output = BytesIO()
    output_frames[0].save(
        output,
        format="GIF",
        save_all=True,
        append_images=output_frames[1:],
        duration=frame_durations,
        loop=0,
        disposal=2,
        transparency=255,
        optimize=False,
    )
    return output.getvalue()


class Glanze(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(
        name="glanze",
        description="Glance awkwardly at another user's avatar.",
    )
    @app_commands.allowed_contexts(guilds=True, dms=True, private_channels=True)
    @app_commands.allowed_installs(guilds=True, users=True)
    @app_commands.describe(target="Pilih pengguna yang ingin di-glance.")
    async def glanze(
        self,
        interaction: discord.Interaction,
        target: discord.User,
    ) -> None:
        await interaction.response.defer()

        if target.id == interaction.user.id:
            await interaction.followup.send("Pilih pengguna lain, bukan dirimu sendiri.")
            return

        if not GLANCE_GIF_PATH.is_file():
            await interaction.followup.send(
                "GIF sumber `media/glance.gif` tidak ditemukan."
            )
            return

        try:
            avatar_data = await target.display_avatar.read()
        except discord.HTTPException:
            await interaction.followup.send("Avatar pengguna tidak bisa diunduh.")
            return

        try:
            gif_data = await asyncio.to_thread(
                _generate_glanze_gif,
                avatar_data,
                GLANCE_GIF_PATH,
            )
        except (OSError, RuntimeError, ValueError) as exc:
            logger.exception("Gagal membuat GIF glanze untuk user %s", target.id)
            await interaction.followup.send(f"Gagal membuat GIF glanze: {exc}")
            return

        embed = discord.Embed(
            description=f"{target.mention} glaze awkwardly",
            colour=discord.Colour.blurple(),
        )
        embed.set_image(url="attachment://userglanze.gif")
        await interaction.followup.send(
            embed=embed,
            file=discord.File(BytesIO(gif_data), filename="userglanze.gif"),
            allowed_mentions=discord.AllowedMentions(
                users=[interaction.user, target],
                roles=False,
                everyone=False,
            ),
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Glanze(bot))
