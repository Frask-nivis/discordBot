import asyncio
import logging
from io import BytesIO
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import commands
from PIL import Image, ImageChops, ImageDraw, ImageSequence


logger = logging.getLogger("discord_bot.glanze")
GLANCE_GIF_PATH = Path(__file__).resolve().parent.parent / "media" / "glance.gif"
AVATAR_SIZE = 100
EYE_HEIGHT = 28
EYE_GAP = 5
EYE_TOP = 32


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

    eye_height = min(EYE_HEIGHT, AVATAR_SIZE)
    eye_width = max(1, round(eye_frames[0].width * eye_height / eye_frames[0].height))
    eye_frames = [
        frame.resize((eye_width, eye_height), Image.Resampling.LANCZOS)
        for frame in eye_frames
    ]
    avatar_position = (
        (AVATAR_SIZE - avatar.width) // 2,
        (AVATAR_SIZE - avatar.height) // 2,
    )
    eyes_left = (AVATAR_SIZE - (eye_width * 2 + EYE_GAP)) // 2
    eye_positions = (
        (eyes_left, EYE_TOP),
        (eyes_left + eye_width + EYE_GAP, EYE_TOP),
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
        except (OSError, ValueError) as exc:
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
