from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image, ImageDraw

from cogs.boop import Boop, FINGER_TIP, _generate_boop_gif


class GenerateBoopGifTests(unittest.TestCase):
    def test_command_supports_user_installs_and_private_contexts(self) -> None:
        command = next(
            command
            for command in Boop.__cog_app_commands__
            if command.name == "boop"
        )

        self.assertTrue(command.allowed_installs.guild)
        self.assertTrue(command.allowed_installs.user)
        self.assertTrue(command.allowed_contexts.guild)
        self.assertTrue(command.allowed_contexts.dm_channel)
        self.assertTrue(command.allowed_contexts.private_channel)

    def test_centers_avatar_on_fingertip_and_exports_a_looping_gif(self) -> None:
        with TemporaryDirectory() as temporary_directory:
            finger_path = Path(temporary_directory) / "finger.gif"
            blush_path = Path(temporary_directory) / "blush.png"
            finger = Image.new("RGBA", (498, 373), (0, 0, 0, 0))
            ImageDraw.Draw(finger).ellipse(
                (
                    FINGER_TIP[0] - 3,
                    FINGER_TIP[1] - 3,
                    FINGER_TIP[0] + 3,
                    FINGER_TIP[1] + 3,
                ),
                fill=(0, 0, 255, 255),
            )
            finger.save(finger_path, format="GIF", transparency=0, duration=50)
            avatar = Image.new("RGBA", (100, 100), (255, 0, 0, 255))
            avatar_buffer = BytesIO()
            avatar.save(avatar_buffer, format="PNG")
            Image.new("RGBA", (10, 10), (0, 0, 0, 0)).save(blush_path)

            generated_gif = _generate_boop_gif(
                avatar_buffer.getvalue(),
                finger_path,
                blush_path,
            )

        with Image.open(BytesIO(generated_gif)) as result:
            self.assertEqual(result.size, (124, 373))
            self.assertEqual(result.info["loop"], 0)
            result.seek(0)
            frame = result.convert("RGBA")
            self.assertEqual(
                frame.getpixel((result.width // 2 - 20, FINGER_TIP[1]))[:3],
                (255, 0, 0),
            )
            self.assertEqual(
                frame.getpixel((result.width // 2, FINGER_TIP[1]))[:3],
                (0, 0, 255),
            )
            avatar_left = round(result.width // 2 - 50)
            avatar_top = round(FINGER_TIP[1] - 50)
            self.assertEqual(
                frame.getpixel((avatar_left, avatar_top))[3],
                0,
            )


if __name__ == "__main__":
    unittest.main()
