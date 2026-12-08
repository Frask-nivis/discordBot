import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yt_dlp

from cogs.link_converter import (
    LinkConversionError,
    _PageMetaParser,
    _download_video,
    _extract_url,
    _find_downloaded_file,
)


class LinkConverterHelpersTests(unittest.TestCase):
    def test_extract_url_strips_trailing_punctuation(self):
        self.assertEqual(
            _extract_url("lihat ini: https://example.com/video?t=1)."),
            "https://example.com/video?t=1",
        )

    def test_extract_url_rejects_non_http_text(self):
        self.assertIsNone(_extract_url("discord.gg/example"))

    def test_page_meta_parser_reads_open_graph_description(self):
        parser = _PageMetaParser()
        parser.feed(
            '<html><head><meta property="og:title" content="Judul">'
            '<meta property="og:description" content="Ringkasan singkat"></head></html>'
        )
        self.assertEqual(parser.og_title, "Judul")
        self.assertEqual(parser.og_description, "Ringkasan singkat")

    def test_tiktok_extraction_error_suggests_updating_ytdlp(self):
        with tempfile.TemporaryDirectory() as folder, patch(
            "cogs.link_converter._validate_public_url"
        ), patch.dict(os.environ, {"FERRA_YTDLP_COOKIES": ""}), patch(
            "cogs.link_converter.yt_dlp.YoutubeDL"
        ) as youtube_dl:
            downloader = youtube_dl.return_value.__enter__.return_value
            downloader.extract_info.side_effect = yt_dlp.utils.DownloadError(
                "Unable to extract webpage video data"
            )

            with self.assertRaisesRegex(LinkConversionError, "Perbarui yt-dlp"):
                _download_video("https://www.tiktok.com/@user/video/1", folder)

    def test_instagram_login_error_explains_cookie_configuration(self):
        with tempfile.TemporaryDirectory() as folder, patch(
            "cogs.link_converter._validate_public_url"
        ), patch.dict(os.environ, {"FERRA_YTDLP_COOKIES": ""}), patch(
            "cogs.link_converter.yt_dlp.YoutubeDL"
        ) as youtube_dl:
            downloader = youtube_dl.return_value.__enter__.return_value
            downloader.extract_info.side_effect = yt_dlp.utils.DownloadError(
                "[Instagram] Requested content is not available, rate-limit reached or login required"
            )

            with self.assertRaisesRegex(LinkConversionError, "FERRA_YTDLP_COOKIES"):
                _download_video("https://www.instagram.com/p/example/", folder)

    def test_configured_cookie_file_is_passed_to_ytdlp(self):
        with tempfile.TemporaryDirectory() as folder:
            cookie_file = Path(folder) / "cookies.txt"
            cookie_file.write_text("# Netscape HTTP Cookie File", encoding="utf-8")
            with patch("cogs.link_converter._validate_public_url"), patch(
                "cogs.link_converter.shutil.which", return_value=None
            ), patch.dict(os.environ, {"FERRA_YTDLP_COOKIES": str(cookie_file)}), patch(
                "cogs.link_converter.yt_dlp.YoutubeDL"
            ) as youtube_dl:
                downloader = youtube_dl.return_value.__enter__.return_value
                downloader.extract_info.side_effect = yt_dlp.utils.DownloadError("test")

                with self.assertRaises(LinkConversionError):
                    _download_video("https://www.instagram.com/p/example/", folder)

                options = youtube_dl.call_args.args[0]
                self.assertEqual(options["cookiefile"], str(cookie_file))

    def test_inline_cookie_contents_are_saved_and_not_selected_as_video(self):
        cookie_contents = (
            "# Netscape HTTP Cookie File\n"
            ".instagram.com\tTRUE\t/\tTRUE\t0\tsessionid\tsecret\n"
        )
        with tempfile.TemporaryDirectory() as folder, patch(
            "cogs.link_converter._validate_public_url"
        ), patch("cogs.link_converter.shutil.which", return_value=None), patch.dict(
            os.environ, {"FERRA_YTDLP_COOKIES": cookie_contents}
        ), patch("cogs.link_converter.yt_dlp.YoutubeDL") as youtube_dl:
            downloader = youtube_dl.return_value.__enter__.return_value
            downloader.extract_info.side_effect = yt_dlp.utils.DownloadError("test")

            with self.assertRaises(LinkConversionError):
                _download_video("https://www.instagram.com/p/example/", folder)

            options = youtube_dl.call_args.args[0]
            cookie_path = Path(options["cookiefile"])
            self.assertEqual(cookie_path.read_text(encoding="utf-8"), cookie_contents)
            self.assertIsNone(_find_downloaded_file(Path(folder)))

    def test_without_ffmpeg_uses_a_single_file_format(self):
        with tempfile.TemporaryDirectory() as folder, patch(
            "cogs.link_converter._validate_public_url"
        ), patch("cogs.link_converter.shutil.which", return_value=None), patch.dict(
            os.environ, {"FERRA_YTDLP_COOKIES": ""}
        ), patch("cogs.link_converter.yt_dlp.YoutubeDL") as youtube_dl:
            downloader = youtube_dl.return_value.__enter__.return_value
            downloader.extract_info.side_effect = yt_dlp.utils.DownloadError("test")

            with self.assertRaises(LinkConversionError):
                _download_video("https://www.tiktok.com/@user/video/1", folder)

            options = youtube_dl.call_args.args[0]
            self.assertEqual(options["format"], "b[height<=720]/b")
            self.assertNotIn("merge_output_format", options)

    def test_video_formats_are_used_when_top_level_codec_is_missing(self):
        with tempfile.TemporaryDirectory() as folder, patch(
            "cogs.link_converter._validate_public_url"
        ), patch("cogs.link_converter.shutil.which", return_value=None), patch.dict(
            os.environ, {"FERRA_YTDLP_COOKIES": ""}
        ), patch("cogs.link_converter.yt_dlp.YoutubeDL") as youtube_dl:
            downloader = youtube_dl.return_value.__enter__.return_value
            downloader.extract_info.return_value = {
                "title": "Instagram Reel",
                "formats": [{"vcodec": "h264", "acodec": "aac", "height": 720}],
            }
            downloader.download.side_effect = lambda urls: Path(folder, "reel.mp4").write_bytes(
                b"video"
            )

            result = _download_video("https://www.instagram.com/reel/example/", folder)

            self.assertIsNotNone(result)
            self.assertEqual(result.path.name, "reel.mp4")


if __name__ == "__main__":
    unittest.main()
