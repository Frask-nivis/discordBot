from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw

from cogs.glanze import Glanze, _detect_eye_layout, _generate_glanze_gif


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

            with patch("cogs.glanze._detect_eye_layout", return_value=None):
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
                self.assertEqual(frame.getpixel((29, 49))[:3], expected_eye_color)
                self.assertEqual(frame.getpixel((69, 49))[:3], expected_eye_color)
                self.assertEqual(result.info["duration"], (40, 80)[frame_index])

    def test_eye_overlay_area_is_about_7_to_8_percent_of_avatar(self) -> None:
        with TemporaryDirectory() as temporary_directory:
            glance_path = Path(temporary_directory) / "glance.gif"
            eye = Image.new("RGBA", (20, 35), (255, 0, 0, 255))
            eye.save(glance_path, format="GIF", duration=40, loop=0)
            avatar = Image.new("RGBA", (100, 100), (0, 255, 0, 255))
            avatar_buffer = BytesIO()
            avatar.save(avatar_buffer, format="PNG")

            with patch("cogs.glanze._detect_eye_layout", return_value=None):
                generated_gif = _generate_glanze_gif(
                    avatar_buffer.getvalue(),
                    glance_path,
                )

        with Image.open(BytesIO(generated_gif)) as result:
            frame = result.convert("RGBA")
            red_mask = frame.getchannel("R").point(
                lambda value: 255 if value > 200 else 0
            )
            left_eye = red_mask.crop((0, 0, 50, 100)).getbbox()
            right_eye = red_mask.crop((50, 0, 100, 100)).getbbox()
            for eye_bounds in (left_eye, right_eye):
                self.assertIsNotNone(eye_bounds)
                eye_width = eye_bounds[2] - eye_bounds[0]
                eye_height = eye_bounds[3] - eye_bounds[1]
                area_ratio = eye_width * eye_height / (100 * 100)
                self.assertTrue(0.07 <= area_ratio <= 0.08)

    def test_detected_eye_positions_drive_the_overlay(self) -> None:
        with TemporaryDirectory() as temporary_directory:
            glance_path = Path(temporary_directory) / "glance.gif"
            eye = Image.new("RGBA", (20, 20), (255, 0, 0, 255))
            eye.save(glance_path, format="GIF", duration=40, loop=0)
            avatar = Image.new("RGBA", (100, 100), (0, 255, 0, 255))
            avatar_buffer = BytesIO()
            avatar.save(avatar_buffer, format="PNG")

            with patch(
                "cogs.glanze._detect_eye_layout",
                return_value=((0.4, 0.4), (0.64, 0.42), 0.2),
            ):
                generated_gif = _generate_glanze_gif(
                    avatar_buffer.getvalue(),
                    glance_path,
                )

        with Image.open(BytesIO(generated_gif)) as result:
            frame = result.convert("RGBA")
            red_mask = frame.getchannel("R").point(
                lambda value: 255 if value > 200 else 0
            )
            self.assertEqual(red_mask.getbbox(), (26, 26, 77, 55))
            self.assertEqual(frame.getpixel((40, 40))[:3], (255, 0, 0))
            self.assertEqual(frame.getpixel((64, 42))[:3], (255, 0, 0))

    def test_symmetric_eye_detection_returns_normalized_positions(self) -> None:
        avatar = Image.new("RGB", (128, 128), (100, 100, 100))
        draw = ImageDraw.Draw(avatar)
        for center_x in (40, 88):
            draw.ellipse(
                (center_x - 8, 36, center_x + 8, 67),
                fill=(245, 245, 245),
            )
            draw.ellipse(
                (center_x - 4, 43, center_x + 4, 59),
                fill=(20, 20, 20),
            )

        layout = _detect_eye_layout(avatar)

        self.assertIsNotNone(layout)
        first, second, eye_height = layout
        self.assertLess(first[0], second[0])
        self.assertTrue(0.1 < first[0] < 0.5)
        self.assertTrue(0.5 < second[0] < 0.9)
        self.assertTrue(0.2 < first[1] < 0.65)
        self.assertTrue(0.05 < eye_height < 0.32)


if __name__ == "__main__":
    unittest.main()
