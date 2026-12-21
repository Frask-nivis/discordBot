import asyncio
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import yt_dlp

from cogs.link_converter import (
    LinkConversionError,
    LinkConverter,
    _PageMetaParser,
    _download_instagram_media,
    _download_video,
    _extract_url,
    _find_downloaded_file,
    _group_media_for_upload,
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

    def test_instagram_image_post_falls_through_from_video_extractor(self):
        with tempfile.TemporaryDirectory() as folder, patch(
            "cogs.link_converter._validate_public_url"
        ), patch.dict(os.environ, {"FERRA_YTDLP_COOKIES": ""}), patch(
            "cogs.link_converter.yt_dlp.YoutubeDL"
        ) as youtube_dl:
            downloader = youtube_dl.return_value.__enter__.return_value
            downloader.extract_info.side_effect = yt_dlp.utils.DownloadError(
                "[Instagram] There is no video in this post"
            )

            result = _download_video("https://www.instagram.com/p/example/", folder)

            self.assertIsNone(result)

    def test_instagram_reel_extraction_failure_uses_media_fallback(self):
        with tempfile.TemporaryDirectory() as folder, patch(
            "cogs.link_converter._validate_public_url"
        ), patch.dict(os.environ, {"FERRA_YTDLP_COOKIES": ""}), patch(
            "cogs.link_converter.yt_dlp.YoutubeDL"
        ) as youtube_dl:
            downloader = youtube_dl.return_value.__enter__.return_value
            downloader.extract_info.side_effect = yt_dlp.utils.DownloadError(
                "Unable to download webpage: connection timed out"
            )

            result = _download_video(
                "https://www.instagram.com/reel/example/", folder
            )

            self.assertIsNone(result)

    def test_instagram_gallery_download_collects_carousel_and_uses_cookies(self):
        url = "https://www.instagram.com/p/example/?img_index=2"
        cookie_contents = (
            "# Netscape HTTP Cookie File\n"
            ".instagram.com\tTRUE\t/\tTRUE\t0\tsessionid\ttest-cookie\n"
        )

        def run_gallery_dl(command, **kwargs):
            output_folder = Path(command[command.index("--directory") + 1])
            first = output_folder / "first.jpg"
            second = output_folder / "second.jpg"
            first.write_bytes(b"first image")
            second.write_bytes(b"second image")
            os.utime(first, (1, 1))
            os.utime(second, (2, 2))
            cookie_path = Path(command[command.index("--cookies") + 1])
            self.assertEqual(cookie_path.read_text(encoding="utf-8"), cookie_contents)
            cache_path = Path(command[command.index("--cache-file") + 1])
            self.assertEqual(cache_path.parent, output_folder)
            self.assertEqual(command[-1], url)
            self.assertEqual(kwargs["timeout"], 240)
            return SimpleNamespace(returncode=0, stdout="", stderr="")

        with tempfile.TemporaryDirectory() as folder, patch(
            "cogs.link_converter._validate_public_url"
        ), patch.dict(os.environ, {"FERRA_YTDLP_COOKIES": cookie_contents}), patch(
            "cogs.link_converter.subprocess.run", side_effect=run_gallery_dl
        ) as run:
            result = _download_instagram_media(url, folder)

        self.assertEqual([path.name for path in result], ["first.jpg", "second.jpg"])
        self.assertIn("--filesize-max", run.call_args.args[0])

    def test_instagram_gallery_login_failure_explains_cookie_setup(self):
        with tempfile.TemporaryDirectory() as folder, patch(
            "cogs.link_converter._validate_public_url"
        ), patch.dict(os.environ, {"FERRA_YTDLP_COOKIES": ""}), patch(
            "cogs.link_converter.subprocess.run",
            return_value=SimpleNamespace(
                returncode=1, stdout="", stderr="HttpError: 401 Unauthorized"
            ),
        ):
            with self.assertRaisesRegex(LinkConversionError, "FERRA_YTDLP_COOKIES"):
                _download_instagram_media(
                    "https://www.instagram.com/p/example/", folder
                )

    def test_instagram_gallery_downloader_accepts_reel_urls(self):
        with tempfile.TemporaryDirectory() as folder, patch(
            "cogs.link_converter._validate_public_url"
        ), patch.dict(os.environ, {"FERRA_YTDLP_COOKIES": ""}), patch(
            "cogs.link_converter.subprocess.run",
            side_effect=lambda command, **kwargs: (
                Path(command[command.index("--directory") + 1], "reel.mp4").write_bytes(
                    b"video"
                )
                and SimpleNamespace(returncode=0, stdout="", stderr="")
            ),
        ):
            result = _download_instagram_media(
                "https://www.instagram.com/reel/example/", folder
            )

        self.assertEqual([path.name for path in result], ["reel.mp4"])

    def test_media_upload_batches_obey_total_size_and_attachment_limit(self):
        with tempfile.TemporaryDirectory() as folder, patch(
            "cogs.link_converter.CONVERT_MAX_UPLOAD_BYTES", 10
        ):
            paths = [Path(folder) / f"{index}.jpg" for index in range(3)]
            for path, size in zip(paths, (4, 5, 6)):
                path.write_bytes(b"x" * size)

            batches = _group_media_for_upload(paths)

            self.assertEqual(
                [[path.name for path in batch] for batch in batches],
                [["0.jpg", "1.jpg"], ["2.jpg"]],
            )

        with tempfile.TemporaryDirectory() as folder, patch(
            "cogs.link_converter.CONVERT_MAX_UPLOAD_BYTES", 100
        ):
            paths = [Path(folder) / f"{index}.jpg" for index in range(11)]
            for path in paths:
                path.write_bytes(b"x")

            batches = _group_media_for_upload(paths)

            self.assertEqual([len(batch) for batch in batches], [10, 1])

    def test_convert_sends_downloaded_instagram_carousel(self):
        sent = []

        async def send(**kwargs):
            sent.append(kwargs)

        def download_media(url, folder):
            paths = [Path(folder) / "first.jpg", Path(folder) / "second.jpg"]
            for path in paths:
                path.write_bytes(b"image")
            return paths

        class ConverterHarness:
            _convert_and_send = LinkConverter._convert_and_send

        with patch("cogs.link_converter._download_video", return_value=None), patch(
            "cogs.link_converter._download_instagram_media", side_effect=download_media
        ), patch(
            "cogs.link_converter.discord.File",
            side_effect=lambda path, filename: filename,
        ):
            asyncio.run(
                ConverterHarness()._convert_and_send(
                    "https://www.instagram.com/p/example/?img_index=2", send
                )
            )

        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0]["content"], "Media dari post Instagram:")
        self.assertEqual(sent[0]["files"], ["first.jpg", "second.jpg"])


if __name__ == "__main__":
    unittest.main()
