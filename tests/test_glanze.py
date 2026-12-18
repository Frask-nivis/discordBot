from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

from cogs.glanze import Glanze, _generate_glanze_gif


class GenerateGlanzeGifTests(unittest.TestCase):
    def test_command_supports_user_installs_and_private_contexts(self) -> None:
        command = next(
            command
            for command in Glanze.__cog_app_commands__
            if command.name == "glanze"
        )

        self.assertTrue(command.allowed_installs.guild)
        self.assertTrue(command.allowed_installs.user)
        self.assertTrue(command.allowed_contexts.guild)
        self.assertTrue(command.allowed_contexts.dm_channel)
        self.assertTrue(command.allowed_contexts.private_channel)

    def test_round_avatar_and_synchronized_eyes_fit_the_avatar(self) -> None:
        with TemporaryDirectory() as temporary_directory:
            glance_path = Path(temporary_directory) / "glance.gif"
            first_eye_frame = Image.new("RGBA", (20, 20), (255, 0, 0, 255))
            second_eye_frame = Image.new("RGBA", (20, 20), (0, 0, 255, 255))
            first_eye_frame.save(
                glance_path,
                format="GIF",
                save_all=True,
                append_images=[second_eye_frame],
                duration=[40, 80],
                loop=0,
            )
            avatar = Image.new("RGBA", (100, 100), (0, 255, 0, 255))
            avatar_buffer = BytesIO()
            avatar.save(avatar_buffer, format="PNG")

            generated_gif = _generate_glanze_gif(
                avatar_buffer.getvalue(),
                glance_path,
            )

        with Image.open(BytesIO(generated_gif)) as result:
            self.assertEqual(result.size, (100, 100))
            self.assertEqual(result.n_frames, 2)
            self.assertEqual(result.info["loop"], 0)
            for frame_index, expected_eye_color in enumerate(
                ((255, 0, 0), (0, 0, 255))
            ):
                result.seek(frame_index)
                frame = result.convert("RGBA")
                self.assertEqual(frame.getpixel((50, 70))[:3], (0, 255, 0))
                self.assertEqual(frame.getpixel((0, 0))[3], 0)
                self.assertEqual(frame.getpixel((36, 46))[:3], expected_eye_color)
                self.assertEqual(frame.getpixel((63, 46))[:3], expected_eye_color)
                self.assertEqual(result.info["duration"], (40, 80)[frame_index])


if __name__ == "__main__":
    unittest.main()
