import asyncio
import logging
import math
from bisect import bisect_right
from io import BytesIO
from itertools import accumulate
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import commands
from PIL import Image, ImageChops, ImageDraw, ImageSequence


logger = logging.getLogger("discord_bot.boop")
FINGER_GIF_PATH = Path(__file__).resolve().parent.parent / "media" / "boop_finger.gif"
BLUSH_PATH = Path(__file__).resolve().parent.parent / "media" / "blush.png"
FPS = 20
FRAME_DURATION_MS = 1000 // FPS
FINGER_TIP = (267, 197)
CHARACTER_FIT = 0.9
CHARACTER_MARGIN = 12
CONTACT_TIME = 0.65
JIGGLE_DURATION = 0.9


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


def _generate_boop_gif(
    avatar_data: bytes,
    finger_gif_path: Path,
    blush_path: Path = BLUSH_PATH,
) -> bytes:
    with Image.open(finger_gif_path) as source_gif:
        width, height = source_gif.size
        finger_frames: list[Image.Image] = []
        frame_durations: list[int] = []
        for frame in ImageSequence.Iterator(source_gif):
            finger_frames.append(frame.convert("RGBA").copy())
            duration = frame.info.get("duration", 100)
            frame_durations.append(max(20, int(duration or 100)))

    if not finger_frames:
        raise ValueError("GIF boop tidak memiliki frame.")

    with Image.open(BytesIO(avatar_data)) as avatar_source:
        avatar = avatar_source.convert("RGBA")
    with Image.open(blush_path) as blush_source:
        blush = blush_source.convert("RGBA").resize(
            avatar.size,
            Image.Resampling.LANCZOS,
        )
    avatar.thumbnail(
        (round(width * CHARACTER_FIT), round(height * CHARACTER_FIT)),
        Image.Resampling.LANCZOS,
    )
    avatar_mask = Image.new("L", avatar.size, 0)
    ImageDraw.Draw(avatar_mask).ellipse(
        (0, 0, avatar.width - 1, avatar.height - 1),
        fill=255,
    )
    avatar.putalpha(ImageChops.multiply(avatar.getchannel("A"), avatar_mask))
    canvas_width = avatar.width + CHARACTER_MARGIN * 2
    canvas_tip_x = canvas_width // 2
    finger_crop_left = FINGER_TIP[0] - canvas_tip_x
    finger_frames = [
        frame.crop((finger_crop_left, 0, finger_crop_left + canvas_width, height))
        for frame in finger_frames
    ]
    avatar_position = (
        round(canvas_tip_x - avatar.width / 2),
        round(FINGER_TIP[1] - avatar.height / 2),
    )

    total_duration = sum(frame_durations)
    frame_boundaries = list(accumulate(frame_durations))
    total_frames = total_duration // math.gcd(total_duration, FRAME_DURATION_MS)
    output_frames: list[Image.Image] = []
    angular_frequency = 18.0
    damping = 4.5

    for frame_index in range(total_frames):
        timestamp = frame_index * FRAME_DURATION_MS
        frame_index_in_source = bisect_right(frame_boundaries, timestamp)
        finger_frame = finger_frames[frame_index_in_source]
        cycle_time = timestamp % total_duration / 1000

        response = 0.0
        for cycle_offset in (-2, -1, 0):
            elapsed = cycle_time - (CONTACT_TIME + cycle_offset * total_duration / 1000)
            if 0 <= elapsed <= JIGGLE_DURATION:
                response += (
                    math.exp(-damping * elapsed)
                    * math.sin(angular_frequency * elapsed)
                )

        scale = 1 + 0.035 * response
        avatar_frame = avatar.resize(
            (
                max(1, round(avatar.width * scale)),
                max(1, round(avatar.height * (1 - 0.025 * response))),
            ),
            Image.Resampling.LANCZOS,
        )
        blush_elapsed = (cycle_time - CONTACT_TIME) % (total_duration / 1000)
        blush_opacity = (
            max(0.0, math.sin(math.pi * blush_elapsed / 0.42))
            if blush_elapsed <= 0.42
            else 0.0
        )
        if blush_opacity > 0:
            blush_frame = blush.resize(
                avatar_frame.size,
                Image.Resampling.LANCZOS,
            )
            blush_alpha = blush_frame.getchannel("A").point(
                lambda alpha: round(alpha * blush_opacity)
            )
            blush_frame.putalpha(blush_alpha)
            avatar_frame = Image.alpha_composite(avatar_frame, blush_frame)

        avatar_frame = avatar_frame.rotate(
            2.0 * response,
            resample=Image.Resampling.BICUBIC,
            expand=True,
        )
        character_layer = Image.new("RGBA", avatar.size, (0, 0, 0, 0))
        character_layer.alpha_composite(
            avatar_frame,
            (
                (avatar.width - avatar_frame.width) // 2,
                (avatar.height - avatar_frame.height) // 2,
            ),
        )

        canvas = Image.new("RGBA", (canvas_width, height), (0, 0, 0, 0))
        canvas.alpha_composite(character_layer, avatar_position)
        canvas.alpha_composite(finger_frame)
        output_frames.append(_rgba_to_palette(canvas))

    output = BytesIO()
    output_frames[0].save(
        output,
        format="GIF",
        save_all=True,
        append_images=output_frames[1:],
        duration=FRAME_DURATION_MS,
        loop=0,
        disposal=2,
        transparency=255,
        optimize=False,
    )
    return output.getvalue()


class Boop(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(
        name="boop",
        description="Boop pengguna lain dengan GIF.",
    )
    @app_commands.allowed_contexts(guilds=True, dms=True, private_channels=True)
    @app_commands.allowed_installs(guilds=True, users=True)
    @app_commands.describe(target="Pilih pengguna yang ingin di-boop.")
    async def boop(
        self,
        interaction: discord.Interaction,
        target: discord.User,
    ) -> None:
        await interaction.response.defer()

        if target.id == interaction.user.id:
            await interaction.followup.send("Pilih pengguna lain, bukan dirimu sendiri.")
            return

        if not FINGER_GIF_PATH.is_file() or not BLUSH_PATH.is_file():
            await interaction.followup.send(
                "Aset boop `media/boop_finger.gif` atau `media/blush.png` tidak ditemukan."
            )
            return

        try:
            avatar_data = await target.display_avatar.read()
        except discord.HTTPException:
            await interaction.followup.send("Avatar pengguna tidak bisa diunduh.")
            return

        try:
            gif_data = await asyncio.to_thread(
                _generate_boop_gif,
                avatar_data,
                FINGER_GIF_PATH,
            )
        except (OSError, ValueError) as exc:
            logger.exception("Gagal membuat GIF boop untuk user %s", target.id)
            await interaction.followup.send(f"Gagal membuat GIF boop: {exc}")
            return

        embed = discord.Embed(
            description=f"{target.mention} booped by {interaction.user.mention}",
            colour=discord.Colour.blurple(),
        )
        embed.set_image(url="attachment://boop_result.gif")
        await interaction.followup.send(
            embed=embed,
            file=discord.File(BytesIO(gif_data), filename="boop_result.gif"),
            allowed_mentions=discord.AllowedMentions(
                users=[interaction.user, target],
                roles=False,
                everyone=False,
            ),
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Boop(bot))
