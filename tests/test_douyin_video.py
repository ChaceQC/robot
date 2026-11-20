from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

import requests

from plugins.media.douyin.client import (
    ITEM_INFO_API,
    MAX_VIDEO_BYTES,
    SHARE_PAGE_MAX_ATTEMPTS,
    DouyinClient,
    DouyinError,
    DouyinImagePost,
    DouyinStream,
    DouyinVideo,
)
from plugins.media.douyin.video import handle
from plugins.media.shared.video_utils import get_dy_url, is_dy_url
from robot_core.foundation.types import Type


class FakeDownloadResponse:
    def __init__(self, content: bytes, *, url: str = "https://cdn.example/video.mp4"):
        self.content = content
        self.url = url
        self.headers = {"Content-Length": str(len(content))}

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        return None

    def raise_for_status(self) -> None:
        return None

    def iter_content(self, chunk_size: int):
        yield self.content


def make_stream(
    label: str,
    rank: int,
    url: str,
    *,
    size_bytes: int | None = None,
) -> DouyinStream:
    return DouyinStream(
        urls=(url,),
        size_bytes=size_bytes,
        bitrate=rank * 1000,
        width=rank,
        height=rank * 2,
        quality_rank=rank,
        quality_label=label,
    )


def make_video(stream: DouyinStream) -> DouyinVideo:
    return DouyinVideo(
        aweme_id="7660113572436914341",
        original_url="https://v.douyin.com/IDV7LkgXslE/",
        resolved_url="https://www.douyin.com/video/7660113572436914341",
        share_url=(
            "https://www.iesdouyin.com/share/video/7660113572436914341/"
        ),
        item={
            "desc": "测试抖音视频",
            "create_time": 1_700_000_000,
            "author": {"nickname": "测试作者"},
            "statistics": {
                "digg_count": 1,
                "comment_count": 2,
                "collect_count": 3,
                "share_count": 4,
            },
            "video": {"duration": 61_000},
        },
        stream=stream,
        cover_url="https://example.com/cover.jpg",
    )


def make_response(url: str, content: str) -> requests.Response:
    response = requests.Response()
    response.status_code = 200
    response.url = url
    response.encoding = "utf-8"
    response._content = content.encode("utf-8")
    response._content_consumed = True
    return response


def make_share_html(page: dict, *, elements: str = "") -> str:
    data = {"loaderData": {"video_(id)/page": page}}
    return elements + "<script>window._ROUTER_DATA = " + json.dumps(data) + ";</script>"


class DouyinUrlTests(unittest.TestCase):
    def test_extracts_short_url_from_share_text(self) -> None:
        text = "复制此链接 https://v.douyin.com/IDV7LkgXslE/ 打开抖音"
        self.assertTrue(is_dy_url(text))
        self.assertEqual(
            get_dy_url(text),
            "https://v.douyin.com/IDV7LkgXslE/",
        )

    def test_recognizes_direct_and_share_urls(self) -> None:
        direct = "https://www.douyin.com/video/7660113572436914341?foo=bar"
        share = (
            "https://www.iesdouyin.com/share/video/7660113572436914341/"
        )
        self.assertEqual(get_dy_url(f"看看：{direct}。"), direct)
        self.assertEqual(get_dy_url(share), share)

    def test_recognizes_image_post_urls_and_reported_share_text(self) -> None:
        for url in (
            "https://www.douyin.com/note/7672685284513345777",
            "https://www.iesdouyin.com/share/note/7672685284513345777/",
        ):
            with self.subTest(url=url):
                self.assertTrue(is_dy_url(url))
                self.assertEqual(get_dy_url(f"看看：{url}。"), url)
        text = (
            "3.30 foD:/ r@r.eo :9pm 11/06 复制打开抖音极速版，"
            "看看【一只小丛雨的图文作品】越来越像人的大肥鱼。"
            "# 二次元角色 # 二次元 #... https://v.douyin.com/0aL3OiKaWzk/"
        )
        self.assertEqual(get_dy_url(text), "https://v.douyin.com/0aL3OiKaWzk/")


class DouyinClientTests(unittest.TestCase):
    def setUp(self) -> None:
        self.session = requests.Session()
        self.client = DouyinClient(session=self.session)

    def tearDown(self) -> None:
        self.session.close()

    def test_resolves_note_redirect_and_preserves_note_url_from_history(self) -> None:
        short_url = "https://v.douyin.com/0aL3OiKaWzk/"
        note_url = "https://www.iesdouyin.com/share/note/7672685284513345777/"
        for final_url in (note_url, "https://www.douyin.com/"):
            with self.subTest(final_url=final_url):
                response = requests.Response()
                response.status_code = 200
                response.url = final_url
                response._content = b""
                response._content_consumed = True
                redirect = requests.Response()
                redirect.status_code = 302
                redirect.url = short_url
                redirect.headers["Location"] = note_url
                response.history = [redirect]
                with patch.object(self.session, "get", return_value=response):
                    self.assertEqual(
                        self.client._resolve_aweme_id(short_url),
                        (note_url, "7672685284513345777"),
                    )
                if final_url == note_url:
                    self.assertIs(self.client._landing_response, response)
                else:
                    self.assertIsNone(self.client._landing_response)

    def test_reuses_short_link_landing_page_without_fetching_it_again(self) -> None:
        aweme_id = "7690971029241772451"
        short_url = "https://v.douyin.com/oWPj8l_IhWM/"
        share_url = f"https://www.iesdouyin.com/share/video/{aweme_id}/"
        item = {"aweme_id": aweme_id, "images": [{"url_list": ["https://example.com/1.jpg"]}]}
        response = make_response(share_url, make_share_html({
            "videoInfoRes": {"status_code": 0, "item_list": [item]},
        }))
        with patch.object(self.session, "get", return_value=response) as get:
            post = self.client.get_video(short_url)
        self.assertEqual(post.aweme_id, aweme_id)
        self.assertEqual(post.image_urls, ("https://example.com/1.jpg",))
        self.assertEqual(get.call_count, 1)
        self.assertIsNone(self.client._landing_response)
        self.client._resolve_aweme_id(share_url)
        self.assertIsNone(self.client._landing_response)

    def test_incomplete_share_page_is_refetched_before_reporting_failure(self) -> None:
        aweme_id = "7690971029241772451"
        share_url = f"https://www.iesdouyin.com/share/video/{aweme_id}/"
        item = {"aweme_id": aweme_id, "video": {}}
        complete = make_share_html({
            "videoInfoRes": {"status_code": 0, "item_list": [item]},
        })
        for incomplete in (
            "<html>temporary page</html>",
            make_share_html({"itemId": aweme_id}),
            make_share_html({"itemId": aweme_id, "webId": "1234567890123456789"}),
        ):
            with (
                self.subTest(page=incomplete),
                patch.object(self.session, "get", side_effect=[
                    make_response(share_url, incomplete),
                    make_response(share_url, complete),
                ]) as get,
                patch("plugins.media.douyin.client.time.sleep"),
                patch("plugins.media.douyin.client.log.warning"),
            ):
                result = self.client._get_share_item(share_url, aweme_id)
                self.assertEqual(result, item)
                self.assertEqual([call.args[0] for call in get.call_args_list], [share_url, share_url])

    def test_invalid_dom_webid_falls_back_to_valid_router_webid(self) -> None:
        web_id = "1234567890123456789"
        token = "fixture-token"
        for invalid_id in ("0", "not-a-numeric-web-id", "１２３４５６７８９０１２３４５６７８９"):
            with self.subTest(webid=invalid_id):
                html = make_share_html({"webId": web_id}, elements=(
                    f'<div id="douyin_reflow_webId" webid="{invalid_id}"></div>'
                    f'<div id="douyin_reflow_token" xsstoken="{token}"></div>'
                ))
                params = self.client._reflow_item_params(
                    html, router_data=self.client._parse_router_data(html),
                    resolved_url="", aweme_id="7690971029241772451",
                )
                self.assertEqual(params["web_id"], web_id)
                self.assertEqual(params["reflow_id"], self.client._encrypt_reflow_token(web_id, token))

    def test_reflow_failure_refreshes_page_and_uses_new_parameter_pair(self) -> None:
        aweme_id = "7690971029241772451"
        share_url = f"https://www.iesdouyin.com/share/video/{aweme_id}/"
        landed_url = share_url + "?from_aid=1128&share_token=fixture-share"
        first_id, second_id = "1234567890123456789", "9876543210987654321"
        first_html = make_share_html({"webId": first_id}, elements=(
            '<div id="douyin_reflow_token" xsstoken="first-token"></div>'
        ))
        second_html = make_share_html({"webId": second_id}, elements=(
            '<div id="douyin_reflow_token" xsstoken="second-token"></div>'
        ))
        item = {"aweme_id": aweme_id, "video": {}}
        with (
            patch.object(self.session, "get", side_effect=[
                make_response(landed_url, first_html),
                make_response(ITEM_INFO_API, ""),
                make_response(share_url, second_html),
                make_response(ITEM_INFO_API, json.dumps({"status_code": 0, "item_list": [item]})),
            ]) as get,
            patch("plugins.media.douyin.client.time.sleep"),
            patch("plugins.media.douyin.client.log.warning"),
        ):
            resolved_url, _ = self.client._resolve_aweme_id("https://v.douyin.com/oWPj8l_IhWM/")
            result = self.client._get_share_item(share_url, aweme_id, resolved_url=resolved_url)
        self.assertEqual(result, item)
        self.assertEqual([c.args[0] for c in get.call_args_list[1:]], [ITEM_INFO_API, share_url, ITEM_INFO_API])
        for call, web_id, token, referer in (
            (get.call_args_list[1], first_id, "first-token", landed_url),
            (get.call_args_list[3], second_id, "second-token", share_url),
        ):
            self.assertEqual(call.kwargs["params"]["web_id"], web_id)
            self.assertEqual(call.kwargs["params"]["reflow_id"], self.client._encrypt_reflow_token(web_id, token))
            self.assertEqual(call.kwargs["params"]["share_token"], "fixture-share")
            self.assertEqual(call.kwargs["headers"]["Referer"], referer)

    def test_persistent_incomplete_page_has_bounded_retries_and_redacted_logs(self) -> None:
        aweme_id = "7690971029241772451"
        share_url = f"https://www.iesdouyin.com/share/video/{aweme_id}/"
        secret = "DO_NOT_LOG_FIXTURE_TOKEN"
        html = make_share_html({"itemId": aweme_id}, elements=(
            f'<div id="douyin_reflow_token" xsstoken="{secret}"></div>'
        ))
        with (
            patch.object(self.session, "get", side_effect=[
                make_response(share_url + "?share_token=" + secret, html)
                for _ in range(SHARE_PAGE_MAX_ATTEMPTS)
            ]) as get,
            patch("plugins.media.douyin.client.time.sleep") as sleep,
            patch("plugins.media.douyin.client.log.warning") as warning,
            self.assertRaisesRegex(DouyinError, "多次尝试后仍失败") as failure,
        ):
            self.client._get_share_item(share_url, aweme_id)
        self.assertEqual(get.call_count, SHARE_PAGE_MAX_ATTEMPTS)
        self.assertEqual(sleep.call_count, SHARE_PAGE_MAX_ATTEMPTS - 1)
        self.assertEqual(warning.call_count, SHARE_PAGE_MAX_ATTEMPTS)
        self.assertIn("缺少有效 web_id", str(failure.exception.__cause__))
        for call in warning.call_args_list:
            message = call.args[0] % call.args[1:]
            self.assertNotIn(secret, message)
            self.assertIn("dom_webid_length=0", message)

    def test_explicit_unavailable_work_is_not_retried(self) -> None:
        aweme_id = "7690971029241772451"
        share_url = f"https://www.iesdouyin.com/share/video/{aweme_id}/"
        unavailable = {"status_code": 102, "status_msg": "作品不可访问"}
        for responses in (
            [make_response(share_url, make_share_html({"videoInfoRes": unavailable}))],
            [
                make_response(share_url, make_share_html({"webId": "1234567890123456789"}, elements=(
                    '<div id="douyin_reflow_token" xsstoken="fixture-token"></div>'
                ))),
                make_response(ITEM_INFO_API, json.dumps(unavailable)),
            ],
        ):
            with (
                self.subTest(requests=len(responses)),
                patch.object(self.session, "get", side_effect=responses) as get,
                patch("plugins.media.douyin.client.time.sleep") as sleep,
                self.assertRaisesRegex(DouyinError, "作品不可访问"),
            ):
                self.client._get_share_item(share_url, aweme_id)
            self.assertEqual(get.call_count, len(responses))
            sleep.assert_not_called()

    def test_image_post_keeps_image_order_and_skips_video_probing(self) -> None:
        note_url = "https://www.iesdouyin.com/share/note/7672685284513345777/"
        item = {
            "aweme_id": "7672685284513345777",
            "images": [
                {"url_list": ["https://example.com/1.jpg?sign=a%2Fb", "https://backup.example/1.jpg"]},
                {"url_list": [], "download_url_list": ["//example.com/2.jpg"]},
            ],
            "video": {"play_addr": {"uri": "image-placeholder"}},
        }
        with (
            patch.object(self.client, "_get_share_item", return_value=item) as get_item,
            patch.object(self.client, "_select_stream") as select_stream,
            patch.object(self.session, "get") as get,
        ):
            post = self.client.get_video(note_url)
        self.assertIsInstance(post, DouyinImagePost)
        self.assertEqual(post.share_url, note_url)
        self.assertEqual(
            post.image_urls,
            ("https://example.com/1.jpg?sign=a%2Fb", "https://example.com/2.jpg"),
        )
        get_item.assert_called_once_with(
            note_url, "7672685284513345777", resolved_url=note_url,
        )
        select_stream.assert_not_called()
        get.assert_not_called()

    def test_image_post_with_missing_image_url_does_not_silently_drop_it(self) -> None:
        with self.assertRaisesRegex(DouyinError, "第 2 张图片缺少可用地址"):
            self.client._select_images({
                "images": [{"url_list": ["https://example.com/1.jpg"]}, {}],
            })

    def test_parses_router_data(self) -> None:
        html = """
        <html><body><script>
        window._ROUTER_DATA = {
          "loaderData": {
            "video_(id)/page": {
              "videoInfoRes": {
                "status_code": 0,
                "item_list": [{"aweme_id": "1234567890123"}]
              }
            }
          }
        };
        </script></body></html>
        """
        data = self.client._parse_router_data(html)
        video_info = self.client._find_video_info(data)
        self.assertEqual(video_info["item_list"][0]["aweme_id"], "1234567890123")

    def test_converts_watermarked_url_to_https_no_watermark(self) -> None:
        result = self.client._no_watermark_url(
            "http://example.com/aweme/v1/playwm/?watermark=1&foo=bar"
        )
        self.assertEqual(
            result,
            "https://example.com/aweme/v1/play/?watermark=0&foo=bar",
        )

    def test_direct_highest_quality_variant_is_first(self) -> None:
        variants = self.client._stream_variants(
            {
                "play_addr": {
                    "uri": "v0200test",
                    "url_list": ["https://example.com/playwm/video.mp4"],
                }
            }
        )
        self.assertIn("ratio=4k", variants[0].urls[0])
        self.assertEqual(variants[0].quality_label, "4K")
        self.assertGreater(
            variants[0].quality_rank,
            variants[1].quality_rank,
        )

    def test_oversized_high_quality_falls_back_to_next_fitting_variant(self) -> None:
        variants = [
            make_stream("最高画质档", 2160, "https://example.com/4k.mp4"),
            make_stream("1080P 高清", 1080, "https://example.com/1080.mp4"),
            make_stream("720P 高清", 720, "https://example.com/720.mp4"),
        ]
        with (
            patch.object(self.client, "_stream_variants", return_value=variants),
            patch.object(
                self.client,
                "_probe_urls",
                side_effect=[
                    (variants[0].urls, MAX_VIDEO_BYTES + 2),
                    (variants[1].urls, MAX_VIDEO_BYTES + 1),
                    (variants[2].urls, MAX_VIDEO_BYTES),
                ],
            ),
        ):
            selected = self.client._select_stream(
                {"video": {}},
                share_url="https://www.iesdouyin.com/share/video/123/",
                max_bytes=MAX_VIDEO_BYTES,
            )

        self.assertEqual(selected.quality_label, "720P 高清")
        self.assertEqual(selected.size_bytes, MAX_VIDEO_BYTES)

    def test_all_oversized_variants_return_smallest_for_too_large_error(self) -> None:
        variants = [
            make_stream("最高画质档", 2160, "https://example.com/4k.mp4"),
            make_stream("720P 高清", 720, "https://example.com/720.mp4"),
        ]
        with (
            patch.object(self.client, "_stream_variants", return_value=variants),
            patch.object(
                self.client,
                "_probe_urls",
                side_effect=[
                    (variants[0].urls, MAX_VIDEO_BYTES + 20),
                    (variants[1].urls, MAX_VIDEO_BYTES + 10),
                ],
            ),
        ):
            selected = self.client._select_stream(
                {"video": {}},
                share_url="https://www.iesdouyin.com/share/video/123/",
                max_bytes=MAX_VIDEO_BYTES,
            )

        self.assertEqual(selected.quality_label, "720P 高清")
        self.assertGreater(selected.size_bytes or 0, MAX_VIDEO_BYTES)

    def test_download_uses_absolute_cache_path(self) -> None:
        content = b"test-video-content"
        stream = make_stream(
            "1080P 高清",
            1080,
            "https://example.com/video.mp4",
            size_bytes=len(content),
        )
        video = make_video(stream)
        with tempfile.TemporaryDirectory() as temp_dir:
            cache_dir = Path(temp_dir) / "douyin_video_cache"
            with (
                patch(
                    "plugins.media.douyin.client.DOUYIN_CACHE_DIR",
                    cache_dir,
                ),
                patch.object(
                    self.session,
                    "get",
                    return_value=FakeDownloadResponse(content),
                ),
            ):
                path = self.client.download_video(video)

            self.assertTrue(path.is_absolute())
            self.assertEqual(path.parent, cache_dir.resolve())
            self.assertEqual(path.read_bytes(), content)
            path.unlink()


class DouyinHandlerTests(unittest.TestCase):
    def test_image_post_is_sent_in_order_without_downloading_video(self) -> None:
        post = DouyinImagePost(
            aweme_id="7672685284513345777",
            original_url="https://v.douyin.com/0aL3OiKaWzk/",
            resolved_url="https://www.iesdouyin.com/share/note/7672685284513345777/",
            share_url="https://www.iesdouyin.com/share/note/7672685284513345777/",
            item={"desc": "图文作品", "author": {"nickname": "测试作者"}},
            image_urls=("https://example.com/1.jpg", "https://example.com/2.jpg"),
        )
        message = SimpleNamespace(
            is_group=True,
            group_id="1013277263",
            message_len=1,
            messages=[{"type": Type.Msg.text, "data": {"text": post.original_url}}],
            self_id="123456",
        )
        fake_client = unittest.mock.MagicMock()
        fake_client.__enter__.return_value = fake_client
        fake_client.get_video.return_value = post
        with (
            patch("plugins.media.douyin.video.get_storage") as get_storage,
            patch("plugins.media.douyin.video.DouyinClient", return_value=fake_client),
            patch("plugins.media.douyin.video.reply.set_message") as set_message,
            patch("plugins.media.douyin.video.reply.send_group_msg") as send_group_msg,
        ):
            get_storage.return_value.feature_items.return_value = [message.group_id]
            handle(message)
        fake_client.download_video.assert_not_called()
        messages = set_message.call_args.args[0]
        self.assertEqual(
            [value for kind, value in messages if kind == Type.Msg.image],
            list(post.image_urls),
        )
        self.assertFalse(any(kind == Type.Msg.video for kind, _ in messages))
        self.assertIn("图片数量：2", messages[1][1])
        send_group_msg.assert_called_once_with(
            group_id=message.group_id,
            messages=[(Type.Msg.node, set_message.call_args.args[1])],
        )

    def test_small_local_video_is_sent_as_video_and_deleted(self) -> None:
        stream = make_stream(
            "1080P 高清",
            1080,
            "https://example.com/video.mp4",
            size_bytes=1024,
        )
        video = make_video(stream)
        message = SimpleNamespace(
            is_group=True,
            group_id="1013277263",
            message_len=1,
            messages=[
                {
                    "type": Type.Msg.text,
                    "data": {
                        "text": "https://v.douyin.com/IDV7LkgXslE/",
                    },
                }
            ],
            self_id="123456",
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            video_path = Path(temp_dir) / "video.mp4"
            video_path.write_bytes(b"video")
            fake_client = unittest.mock.MagicMock()
            fake_client.__enter__.return_value = fake_client
            fake_client.get_video.return_value = video
            fake_client.download_video.return_value = video_path

            with (
                patch("plugins.media.douyin.video.get_storage") as get_storage,
                patch(
                    "plugins.media.douyin.video.DouyinClient",
                    return_value=fake_client,
                ),
                patch("plugins.media.douyin.video.reply.set_message") as set_message,
                patch("plugins.media.douyin.video.reply.send_group_msg"),
            ):
                get_storage.return_value.feature_items.return_value = [message.group_id]
                handle(message)

            self.assertFalse(video_path.exists())
            messages = set_message.call_args.args[0]
            self.assertIn(
                (Type.Msg.video, str(video_path.resolve())),
                messages,
            )


if __name__ == "__main__":
    unittest.main()
