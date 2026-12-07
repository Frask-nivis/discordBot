from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

from cogs.pat import _generate_pat_gif


class GeneratePatGifTests(unittest.TestCase):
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
            self.assertEqual(result.n_frames, 48)
            self.assertEqual(result.size, (20, 20))
            result.seek(0)
            initial_frame = result.convert("RGBA")
            self.assertEqual(initial_frame.getpixel((10, 10)), (255, 0, 0, 255))
            initial_red_pixels = sum(
                red > 200 and green < 50 and blue < 50
                for red, green, blue, _ in initial_frame.getdata()
            )
            result.seek(3)
            impact_frame = result.convert("RGBA")
            impact_red_pixels = sum(
                red > 200 and green < 50 and blue < 50
                for red, green, blue, _ in impact_frame.getdata()
            )
            self.assertLess(impact_red_pixels, initial_red_pixels)


if __name__ == "__main__":
    unittest.main()
