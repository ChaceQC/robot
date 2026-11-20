from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
import tempfile
import threading
import unittest
from unittest.mock import MagicMock, patch

import requests

from plugins.media.bilibili.client import (
    BilibiliClient,
    BilibiliCookieError,
    BilibiliStream,
    BilibiliVideo,
    FALLBACK_QUALITY,
    MAX_VIDEO_BYTES,
    PROBE_TIMEOUT,
    TARGET_QUALITY,
    ck_str_to_dict,
)
from plugins.media.bilibili.wbi import enc_wbi
from plugins.media.bilibili.video import (
    _normalize_bilibili_asset_url,
    _resolve_video_url,
    handle,
)
from plugins.media.shared.video_utils import (
    NAPCAT_VIDEO_UPLOAD_LIMIT_BYTES,
    SHORT_URL_TIMEOUT,
    get_bilibili_page,
    get_bilibili_url,
    get_bv,
    get_long_url,
    is_bilibili_url,
    should_send_video_as_file,
)
from robot_core.foundation.types import Type


class FakeResponse:
    def __init__(self, payload: dict) -> None:
        self.payload = payload

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict:
        return self.payload


class ProbeResponse:
    def __init__(self, total_size: int) -> None:
        self.headers = {"Content-Range": f"bytes 0-0/{total_size}"}

    def __enter__(self) -> ProbeResponse:
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        return None

    def raise_for_status(self) -> None:
        return None


def info_payload() -> dict:
    return {
        "code": 0,
        "message": "OK",
        "data": {
            "bvid": "BV1rh4y1u7pd",
            "cid": 1171390840,
            "videos": 2,
            "title": "测试视频",
            "pages": [
                {"cid": 1171390840, "page": 1, "part": "第一部分"},
                {"cid": 1171390841, "page": 2, "part": "第二部分"},
            ],
        },
    }


def nav_payload(*, logged_in: bool = True) -> dict:
    return {
        "code": 0 if logged_in else -101,
        "message": "OK" if logged_in else "账号未登录",
        "data": {
            "isLogin": logged_in,
            "wbi_img": {
                "img_url": f"https://i0.hdslb.com/bfs/wbi/{'a' * 32}.png",
                "sub_url": f"https://i0.hdslb.com/bfs/wbi/{'b' * 32}.png",
            },
        },
    }


def play_payload(*, quality: int = TARGET_QUALITY, size: int = 1024) -> dict:
    descriptions = ["1080P 高清", "720P 高清", "480P 清晰", "360P 流畅"]
    return {
        "code": 0,
        "message": "OK",
        "data": {
            "quality": quality,
            "format": "mp4",
            "accept_quality": [80, 64, 32, 16],
            "accept_description": descriptions,
            "durl": [
                {
                    "url": "https://example.com/video.mp4",
                    "backup_url": ["https://backup.example.com/video.mp4"],
                    "size": size,
                }
            ],
        },
    }


def empty_dash_payload() -> dict:
    return {
        "code": 0,
        "message": "OK",
        "data": {
            "quality": 64,
            "accept_quality": [64, 32, 16],
            "accept_description": ["720P 高清", "480P 清晰", "360P 流畅"],
            "dash": None,
        },
    }


def dash_payload() -> dict:
    return {
        "code": 0,
        "message": "OK",
        "data": {
            "quality": 80,
            "accept_quality": [80, 64, 32, 16],
            "accept_description": ["1080P 高清", "720P 高清", "480P 清晰", "360P 流畅"],
            "dash": {
                "video": [
                    {
                        "id": 80,
                        "baseUrl": "https://example.com/video.m4s",
                        "backupUrl": [],
                        "bandwidth": 1000000,
                        "codecs": "avc1.640032",
                    }
                ],
                "audio": [
                    {
                        "id": 30280,
                        "baseUrl": "https://example.com/audio.m4s",
                        "backupUrl": [],
                        "bandwidth": 192000,
                        "codecs": "mp4a.40.2",
                    }
                ],
            },
        },
    }


class BilibiliCookieTests(unittest.TestCase):
    def test_cookie_parser_preserves_encoded_values(self) -> None:
        cookies = ck_str_to_dict("SESSDATA=abc%2Cdef; bili_jct=csrf; DedeUserID=123")
        self.assertEqual(cookies["SESSDATA"], "abc%2Cdef")
        self.assertEqual(cookies["bili_jct"], "csrf")


class BilibiliUrlTests(unittest.TestCase):
    def test_extracts_bvid_and_page_from_message(self) -> None:
        text = "看看 https://www.bilibili.com/video/BV1rh4y1u7pd/?p=2&vd_source=test 谢谢"
        url = get_bilibili_url(text)
        self.assertEqual(get_bv(url), "BV1rh4y1u7pd")
        self.assertEqual(get_bilibili_page(url), 2)
        self.assertEqual(is_bilibili_url(text), 2)

    def test_recognizes_short_url(self) -> None:
        self.assertEqual(is_bilibili_url("https://b23.tv/Abc_123"), 1)

    def test_short_url_uses_supplied_session(self) -> None:
        response = SimpleNamespace(
            status_code=302,
            headers={
                "Location": "https://www.bilibili.com/video/BV1rh4y1u7pd/",
            },
            url="https://b23.tv/Abc_123",
            close=lambda: None,
        )
        session = MagicMock()
        session.get.return_value = response

        resolved = get_long_url("https://b23.tv/Abc_123", session=session)

        self.assertEqual(
            resolved,
            "https://www.bilibili.com/video/BV1rh4y1u7pd/",
        )
        session.get.assert_called_once()
        self.assertEqual(
            session.get.call_args.kwargs["timeout"],
            SHORT_URL_TIMEOUT,
        )
        self.assertFalse(session.get.call_args.kwargs["allow_redirects"])
        self.assertTrue(session.get.call_args.kwargs["stream"])

    def test_short_url_resolver_passes_session(self) -> None:
        session = requests.Session()
        try:
            with patch(
                "plugins.media.bilibili.video.get_long_url",
                return_value="https://www.bilibili.com/video/BV1rh4y1u7pd/",
            ) as get_long:
                resolved = _resolve_video_url(
                    "https://b23.tv/Abc_123",
                    session=session,
                )

            self.assertEqual(
                resolved,
                "https://www.bilibili.com/video/BV1rh4y1u7pd/",
            )
            get_long.assert_called_once_with(
                "https://b23.tv/Abc_123",
                session=session,
            )
        finally:
            session.close()

    def test_normalizes_bilibili_http_asset_to_https(self) -> None:
        self.assertEqual(
            _normalize_bilibili_asset_url("http://i0.hdslb.com/bfs/archive/test.jpg"),
            "https://i0.hdslb.com/bfs/archive/test.jpg",
        )

    def test_only_files_over_100mb_use_file_message(self) -> None:
        with patch(
            "plugins.media.shared.video_utils.Path.stat",
            return_value=SimpleNamespace(
                st_size=NAPCAT_VIDEO_UPLOAD_LIMIT_BYTES,
            ),
        ):
            self.assertFalse(should_send_video_as_file("video.mp4"))
        with patch(
            "plugins.media.shared.video_utils.Path.stat",
            return_value=SimpleNamespace(
                st_size=NAPCAT_VIDEO_UPLOAD_LIMIT_BYTES + 1,
            ),
        ):
            self.assertTrue(should_send_video_as_file("video.mp4"))


class WbiTests(unittest.TestCase):
    def test_signing_does_not_mutate_input(self) -> None:
        params = {"bvid": "BV1rh4y1u7pd", "cid": 1171390840, "qn": 80}
        with patch("plugins.media.bilibili.wbi.time.time", return_value=1700000000):
            signed = enc_wbi(params, "a" * 32, "b" * 32)
        self.assertNotIn("wts", params)
        self.assertEqual(signed["wts"], 1700000000)
        self.assertEqual(len(str(signed["w_rid"])), 32)


class BilibiliHandlerTests(unittest.TestCase):
    def test_small_local_video_is_sent_as_video_and_deleted(self) -> None:
        stream = BilibiliStream(
            urls=("https://example.com/video.mp4",),
            audio_urls=(),
            size_bytes=1024,
            quality=TARGET_QUALITY,
            requested_quality=TARGET_QUALITY,
            quality_description="1080P 高清",
            format_name="mp4",
            transport="progressive",
        )
        video = BilibiliVideo(
            info={
                "title": "测试视频",
                "desc": "测试简介",
                "pubdate": 1_700_000_000,
                "videos": 1,
                "owner": {"name": "测试作者"},
                "stat": {},
            },
            page={"page": 1, "part": "测试视频"},
            stream=stream,
        )
        message = SimpleNamespace(
            is_group=True,
            group_id="1013277263",
            message_len=1,
            messages=[
                {
                    "type": Type.Msg.text,
                    "data": {
                        "text": "https://www.bilibili.com/video/BV1rh4y1u7pd/",
                    },
                }
            ],
            self_id="123456",
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            video_path = Path(temp_dir) / "video.mp4"
            video_path.write_bytes(b"video")
            fake_client = MagicMock()
            fake_client.__enter__.return_value = fake_client
            fake_client.get_video.return_value = video
            fake_client.download_video.return_value = video_path

            with (
                patch("plugins.media.bilibili.video.get_storage") as get_storage,
                patch(
                    "plugins.media.bilibili.video.BilibiliClient",
                    return_value=fake_client,
                ) as client_class,
                patch(
                    "plugins.media.bilibili.video.reply.set_message"
                ) as set_message,
                patch("plugins.media.bilibili.video.reply.send_group_msg"),
            ):
                get_storage.return_value.feature_items.return_value = [message.group_id]
                client_class.canonical_url.return_value = (
                    "https://www.bilibili.com/video/BV1rh4y1u7pd/"
                )
                handle(message)

            self.assertFalse(video_path.exists())
            messages = set_message.call_args.args[0]
            self.assertIn(
                (Type.Msg.video, str(video_path.resolve())),
                messages,
            )


class BilibiliClientTests(unittest.TestCase):
    def setUp(self) -> None:
        self.session = requests.Session()
        self.client = BilibiliClient(
            cookies={"SESSDATA": "valid-cookie"},
            session=self.session,
        )

    def tearDown(self) -> None:
        self.session.close()

    def test_gets_wbi_keys_and_requests_1080p(self) -> None:
        with patch.object(
            self.session,
            "get",
            side_effect=[
                FakeResponse(info_payload()),
                FakeResponse(nav_payload()),
                FakeResponse(play_payload(quality=80)),
                FakeResponse(empty_dash_payload()),
            ],
        ) as request:
            video = self.client.get_video("BV1rh4y1u7pd", page_number=2)

        self.assertEqual(video.page["cid"], 1171390841)
        self.assertEqual(video.stream.quality, 80)
        play_call = request.call_args_list[2]
        self.assertEqual(play_call.kwargs["params"]["qn"], str(TARGET_QUALITY))
        self.assertEqual(play_call.kwargs["params"]["cid"], "1171390841")
        self.assertIn("w_rid", play_call.kwargs["params"])
        self.assertIn("wts", play_call.kwargs["params"])

    def test_probes_candidates_in_parallel_with_short_timeout(self) -> None:
        barrier = threading.Barrier(2)
        calls: list[dict] = []

        def get_probe(url: str, **kwargs):
            calls.append({"url": url, **kwargs})
            barrier.wait(timeout=2)
            return ProbeResponse(10_000)

        with patch.object(self.session, "get", side_effect=get_probe):
            urls, size = self.client._probe_urls(
                (
                    "https://example.com/video-1.m4s",
                    "https://example.com/video-2.m4s",
                ),
                bvid="BV1rh4y1u7pd",
            )

        self.assertEqual(size, 10_000)
        self.assertEqual(len(calls), 2)
        self.assertTrue(all(call["timeout"] == PROBE_TIMEOUT for call in calls))
        self.assertTrue(all(call["headers"]["Range"] == "bytes=0-0" for call in calls))
        self.assertIn(urls[0], {call["url"] for call in calls})

    def test_rejects_expired_cookie(self) -> None:
        with patch.object(
            self.session,
            "get",
            side_effect=[
                FakeResponse(info_payload()),
                FakeResponse(nav_payload(logged_in=False)),
            ],
        ):
            with self.assertRaises(BilibiliCookieError):
                self.client.get_video("BV1rh4y1u7pd")

    def test_automatically_accepts_highest_available_quality(self) -> None:
        with patch.object(
            self.session,
            "get",
            side_effect=[
                FakeResponse(info_payload()),
                FakeResponse(nav_payload()),
                FakeResponse(play_payload(quality=64)),
                FakeResponse(empty_dash_payload()),
            ],
        ):
            video = self.client.get_video("BV1rh4y1u7pd")

        self.assertEqual(video.stream.quality, 64)
        self.assertEqual(video.stream.requested_quality, TARGET_QUALITY)
        self.assertIsNone(video.fallback_reason)

    def test_prefers_dash_1080p_over_progressive_720p(self) -> None:
        def probe_urls(urls: tuple[str, ...], *, bvid: str, track: str):
            if urls[0].endswith("video.m4s"):
                return ("https://example.com/video.m4s",), 10_000
            return ("https://example.com/audio.m4s",), 1_000

        with (
            patch.object(
                self.session,
                "get",
                side_effect=[
                    FakeResponse(info_payload()),
                    FakeResponse(nav_payload()),
                    FakeResponse(play_payload(quality=64)),
                    FakeResponse(dash_payload()),
                ],
            ),
            patch.object(
                self.client,
                "_probe_urls",
                side_effect=probe_urls,
            ),
        ):
            video = self.client.get_video("BV1rh4y1u7pd")

        self.assertEqual(video.stream.quality, 80)
        self.assertEqual(video.stream.transport, "dash")
        self.assertEqual(video.stream.size_bytes, 11_000)

    def test_downgrades_through_available_qualities(self) -> None:
        def stream(
            quality: int,
            size: int,
            requested_quality: int,
            available_qualities: tuple[int, ...] = (),
        ) -> BilibiliStream:
            return BilibiliStream(
                urls=("https://example.com/video.m4s",),
                audio_urls=("https://example.com/audio.m4s",),
                size_bytes=size,
                quality=quality,
                requested_quality=requested_quality,
                quality_description=f"qn={quality}",
                format_name="dash",
                transport="dash",
                available_qualities=available_qualities,
            )

        with (
            patch.object(
                self.client,
                "_request_data",
                return_value=info_payload()["data"],
            ),
            patch.object(
                self.client,
                "_get_wbi_keys",
                return_value=("a" * 32, "b" * 32),
            ),
            patch.object(
                self.client,
                "_get_stream",
                side_effect=[
                    stream(
                        120,
                        MAX_VIDEO_BYTES + 1,
                        TARGET_QUALITY,
                        (120, 116, 80, 64, 32, 16),
                    ),
                    stream(116, MAX_VIDEO_BYTES + 1, 116),
                    stream(80, 10_000, 80),
                ],
            ) as get_stream,
        ):
            video = self.client.get_video("BV1rh4y1u7pd")

        self.assertEqual(video.stream.quality, 80)
        self.assertEqual(video.stream.requested_quality, 80)
        self.assertEqual(video.stream.size_bytes, 10_000)
        self.assertEqual(
            [call.kwargs["quality"] for call in get_stream.call_args_list],
            [TARGET_QUALITY, 116, 80],
        )
        self.assertEqual(video.fallback_reason, "size")

    def test_large_1080p_automatically_downgrades_to_480p(self) -> None:
        with patch.object(
            self.session,
            "get",
            side_effect=[
                FakeResponse(info_payload()),
                FakeResponse(nav_payload()),
                FakeResponse(play_payload(size=MAX_VIDEO_BYTES + 1)),
                FakeResponse(play_payload(quality=FALLBACK_QUALITY, size=1024)),
            ],
        ) as request:
            video = self.client.get_video("BV1rh4y1u7pd")

        self.assertEqual(video.stream.quality, FALLBACK_QUALITY)
        self.assertEqual(video.fallback_reason, "size")
        fallback_call = request.call_args_list[3]
        self.assertEqual(fallback_call.kwargs["params"]["qn"], str(FALLBACK_QUALITY))

    def test_large_480p_is_left_for_too_large_handling(self) -> None:
        with patch.object(
            self.session,
            "get",
            side_effect=[
                FakeResponse(info_payload()),
                FakeResponse(nav_payload()),
                FakeResponse(play_payload(size=MAX_VIDEO_BYTES + 1)),
                FakeResponse(
                    play_payload(
                        quality=FALLBACK_QUALITY,
                        size=MAX_VIDEO_BYTES + 1,
                    )
                ),
            ],
        ):
            video = self.client.get_video("BV1rh4y1u7pd")

        self.assertEqual(video.stream.quality, FALLBACK_QUALITY)
        self.assertGreater(video.stream.size_bytes or 0, MAX_VIDEO_BYTES)


if __name__ == "__main__":
    unittest.main()
