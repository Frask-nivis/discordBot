import asyncio
import logging
import math
from bisect import bisect_right
from io import BytesIO
from itertools import accumulate
from math import gcd
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import commands
from PIL import Image, ImageChops, ImageDraw, ImageSequence


logger = logging.getLogger("discord_bot.pat")
PAT_GIF_PATH = Path(__file__).resolve().parent.parent / "media" / "pat.gif"
FPS = 20
FRAME_DURATION_MS = round(1000 / FPS)
PAT_CYCLES = 12
AVATAR_SIZE = 100
SQUASH_AMOUNT = 0.3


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


def _generate_pat_gif(avatar_data: bytes, pat_gif_path: Path) -> bytes:
    with Image.open(pat_gif_path) as source_gif:
        width, height = source_gif.size
        pat_frames: list[Image.Image] = []
        frame_durations: list[int] = []
        for frame in ImageSequence.Iterator(source_gif):
            pat_frames.append(frame.convert("RGBA").copy())
            duration = frame.info.get("duration", 100)
            frame_durations.append(max(20, int(duration or 100)))

    if not pat_frames:
        raise ValueError("GIF Pat tidak memiliki frame.")

    with Image.open(BytesIO(avatar_data)) as avatar_source:
        avatar = avatar_source.convert("RGBA")
    avatar.thumbnail(
        (min(AVATAR_SIZE, width), min(AVATAR_SIZE, height)),
        Image.Resampling.LANCZOS,
    )
    avatar_mask = Image.new("L", avatar.size, 0)
    ImageDraw.Draw(avatar_mask).ellipse(
        (0, 0, avatar.width - 1, avatar.height - 1),
        fill=255,
    )
    avatar.putalpha(ImageChops.multiply(avatar.getchannel("A"), avatar_mask))

    total_gif_duration = sum(frame_durations)
    frame_count_per_cycle = total_gif_duration // gcd(
        total_gif_duration,
        FRAME_DURATION_MS,
    )
    total_output_frames = frame_count_per_cycle * PAT_CYCLES
    frame_boundaries = list(accumulate(frame_durations))
    hand_bottoms = [
        bounds[3] if (bounds := frame.getchannel("A").getbbox()) else 0
        for frame in pat_frames
    ]
    impact_frame = max(range(len(hand_bottoms)), key=hand_bottoms.__getitem__)
    impact_time = sum(frame_durations[:impact_frame]) + frame_durations[impact_frame] / 2
    impact_phase = impact_time / total_gif_duration
    avatar_position = (
        (width - avatar.width) // 2,
        (height - avatar.height) // 2,
    )
    output_frames: list[Image.Image] = []

    for frame_index in range(total_output_frames):
        timestamp = frame_index * FRAME_DURATION_MS % total_gif_duration
        pat_frame_index = bisect_right(frame_boundaries, timestamp)
        cycle_phase = timestamp / total_gif_duration
        squash = SQUASH_AMOUNT * max(
            0.0,
            math.sin(2 * math.pi * (cycle_phase - impact_phase + 0.25)),
        )
        squeezed_height = max(1, round(avatar.height * (1 - squash)))
        squeezed_avatar = avatar.resize(
            (avatar.width, squeezed_height),
            Image.Resampling.LANCZOS,
        )
        avatar_layer = Image.new("RGBA", avatar.size, (0, 0, 0, 0))
        avatar_layer.alpha_composite(
            squeezed_avatar,
            (0, (avatar.height - squeezed_height) // 2),
        )
        canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        canvas.alpha_composite(avatar_layer, avatar_position)
        canvas.alpha_composite(pat_frames[pat_frame_index])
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


class Pat(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(
        name="pat",
        description="Pat-pat pengguna lain dengan GIF.",
    )
    @app_commands.allowed_contexts(guilds=True, dms=True, private_channels=True)
    @app_commands.allowed_installs(guilds=True, users=True)
    @app_commands.describe(target="Pilih pengguna yang ingin di-pat.")
    async def pat(
        self,
        interaction: discord.Interaction,
        target: discord.User,
    ) -> None:
        await interaction.response.defer()

        if target.id == interaction.user.id:
            await interaction.followup.send("Pilih pengguna lain, bukan dirimu sendiri.")
            return

        if not PAT_GIF_PATH.is_file():
            await interaction.followup.send(
                "GIF sumber `media/pat.gif` tidak ditemukan."
            )
            return

        try:
            avatar_data = await target.display_avatar.read()
        except discord.HTTPException:
            await interaction.followup.send("Avatar pengguna tidak bisa diunduh.")
            return

        try:
            gif_data = await asyncio.to_thread(
                _generate_pat_gif,
                avatar_data,
                PAT_GIF_PATH,
            )
        except (OSError, ValueError) as exc:
            logger.exception("Gagal membuat GIF pat untuk user %s", target.id)
            await interaction.followup.send(f"Gagal membuat GIF pat: {exc}")
            return

        embed = discord.Embed(
            description=f"{interaction.user.mention} pat pat {target.mention}",
            colour=discord.Colour.blurple(),
        )
        embed.set_image(url="attachment://patpat.gif")
        await interaction.followup.send(
            embed=embed,
            file=discord.File(BytesIO(gif_data), filename="patpat.gif"),
            allowed_mentions=discord.AllowedMentions(
                users=[interaction.user, target],
                roles=False,
                everyone=False,
            ),
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Pat(bot))
