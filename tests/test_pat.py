from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

from cogs.pat import Pat, _generate_pat_gif


class GeneratePatGifTests(unittest.TestCase):
    def test_command_supports_user_installs_and_private_contexts(self) -> None:
        command = next(
            command
            for command in Pat.__cog_app_commands__
            if command.name == "pat"
        )

        self.assertTrue(command.allowed_installs.guild)
        self.assertTrue(command.allowed_installs.user)
        self.assertTrue(command.allowed_contexts.guild)
        self.assertTrue(command.allowed_contexts.dm_channel)
        self.assertTrue(command.allowed_contexts.private_channel)

    def test_uses_avatar_and_repeats_pat_animation(self) -> None:
        with TemporaryDirectory() as temporary_directory:
            pat_gif_path = Path(temporary_directory) / "Pat.gif"
            first_frame = Image.new("RGBA", (20, 20), (0, 0, 0, 0))
            first_frame.putpixel((0, 0), (0, 255, 0, 255))
            second_frame = Image.new("RGBA", (20, 20), (0, 0, 0, 0))
            second_frame.putpixel((0, 19), (0, 0, 255, 255))
            first_frame.save(
                pat_gif_path,
                format="GIF",
                save_all=True,
                append_images=[second_frame],
                duration=100,
                loop=0,
                transparency=0,
            )
            avatar = Image.new("RGBA", (20, 20), (255, 0, 0, 255))
            avatar_buffer = BytesIO()
            avatar.save(avatar_buffer, format="PNG")

            generated_gif = _generate_pat_gif(
                avatar_buffer.getvalue(),
                pat_gif_path,
            )

        with Image.open(BytesIO(generated_gif)) as result:
            self.assertEqual(result.size, (20, 20))
            result.seek(0)
            initial_frame = result.convert("RGBA")
            self.assertEqual(initial_frame.getpixel((10, 10)), (255, 0, 0, 255))
            initial_red_pixels = sum(
                red > 200 and green < 50 and blue < 50
                for red, green, blue, _ in initial_frame.getdata()
            )

            elapsed_ms = 0
            impact_frame = None
            total_duration_ms = 0
            for frame_index in range(result.n_frames):
                result.seek(frame_index)
                frame_duration_ms = result.info.get("duration", 0)
                if elapsed_ms <= 150 < elapsed_ms + frame_duration_ms:
                    impact_frame = result.convert("RGBA")
                elapsed_ms += frame_duration_ms
                total_duration_ms += frame_duration_ms

            self.assertEqual(total_duration_ms, 2400)
            self.assertIsNotNone(impact_frame)
            impact_red_pixels = sum(
                red > 200 and green < 50 and blue < 50
                for red, green, blue, _ in impact_frame.getdata()
            )
            self.assertLess(impact_red_pixels, initial_red_pixels)


if __name__ == "__main__":
    unittest.main()
