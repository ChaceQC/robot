from __future__ import annotations

import base64
import io
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PIL import Image

from plugins._shared.ai_media import generation, image_generator
from plugins.ai_talk.settings.runtime import save_settings
from plugins.gpt_image.features import gpt_image
from robot_core.commands.models import CmdType
from robot_core.commands.router import CommandRouter
from tests import test_ai_talk_foundation as fixtures


class GifCommandTests(unittest.TestCase):
    record_completion = fixtures.AiTalkFoundationTests.record_completion

    def setUp(self):
        fixtures.AiTalkFoundationTests.setUp(self)
        save_settings(self.storage, {"image_generation_enabled": True})
        self.workers = []
        self.calls_to_upstream = []
        self.png = fixtures.image_bytes("blue")
        frames = [Image.new("RGB", (3, 2), color) for color in ("red", "green", "blue")]
        buffer = io.BytesIO()
        frames[0].save(buffer, format="GIF", save_all=True, append_images=frames[1:], duration=200, loop=0)
        self.gif = buffer.getvalue()
        self.config_patch = patch.object(generation.image_config, "get_settings", return_value=(
            "https://images.invalid/v1", "unit-test-only", "gpt-image-2.5", 30,
        ))
        self.config_patch.start()
        self.upstream_patch = patch.object(generation, "generate_images", side_effect=self.generated)
        self.upstream = self.upstream_patch.start()
        self.gpt = gpt_image.ImageCommandController(self.context, image_store=self.images)

    def tearDown(self):
        for worker in self.workers:
            worker.join(5)
        self.upstream_patch.stop()
        self.config_patch.stop()
        fixtures.AiTalkFoundationTests.tearDown(self)

    def generated(self, **kwargs):
        self.calls_to_upstream.append({
            "prompt": kwargs["prompt"], "model": kwargs["model"], "size": kwargs["size"],
            "output_format": kwargs["output_format"],
            "inputs": [Path(path).read_bytes() for path in kwargs["input_images"]],
        })
        content = self.gif if kwargs["output_format"] == "gif" else self.png
        return [base64.b64encode(content).decode("ascii")]

    def run_gpt(self, msg):
        worker = self.gpt.handle(msg)
        if worker is not None:
            self.workers.append(worker)
            worker.join(10)
            self.assertFalse(worker.is_alive())
        return worker

    def sent_image(self):
        parts = self.reply.sent[-1][2]
        image_url = next(part[1] for part in parts if isinstance(part, tuple) and part[0] == "image")
        return base64.b64decode(image_url.split(",", 1)[1])

    def test_one_router_entry_and_full_command_prefixes(self):
        permissions = SimpleNamespace(can_execute=lambda msg: True, has_permission=lambda permission, user: True)
        router = CommandRouter(permissions)
        self.context.CmdType = CmdType
        self.context.command = router.add
        with patch.object(gpt_image, "ImageCommandController", return_value=self.gpt):
            gpt_image.register(self.context)
        self.assertEqual(len(router.entries), 1)
        for command in ("#gpt", "#gptgif"):
            msg = fixtures.message(command, mid=command)
            matches = router.match(msg)
            self.assertEqual(len(matches), 1)
            self.assertIsNone(matches[0].handler(msg))
            self.assertIn(f"用法：{command} 提示词", repr(self.reply.sent[-1]))
            self.assertIn("静态图片", repr(self.reply.sent[-1]))
        sent = len(self.reply.sent)
        for command in ("#gptfoo 内容", "#gptgiff 动画", "#gptgif动画"):
            msg = fixtures.message(command, mid=command)
            matches = router.match(msg)
            self.assertEqual(len(matches), 1)
            self.assertIsNone(matches[0].handler(msg))
        self.assertEqual(len(self.reply.sent), sent)
        self.upstream.assert_not_called()

    def test_gpt_downloads_url_result_with_max_quality_and_auto_size(self):
        url = "https://images.invalid/result.png"
        self.upstream.side_effect = image_generator.generate_images
        with (
            patch.object(image_generator, "OpenAI") as openai,
            patch.object(image_generator, "download_image", return_value=self.png) as download,
        ):
            api = openai.return_value.__enter__.return_value.images
            api.generate.return_value = SimpleNamespace(data=[SimpleNamespace(url=url)])
            self.run_gpt(fixtures.message("#gpt 画太阳", mid="png"))
        self.assertEqual(api.generate.call_args.kwargs, {
            "prompt": "画太阳", "model": "gpt-image-2.5", "size": "auto",
            "quality": "max", "output_format": "png", "n": 1,
        })
        self.assertEqual(download.call_args.args[0], url)
        self.assertEqual(self.sent_image(), self.png)
        self.assertEqual(self.storage.get_counter("gpt_image", "101"), 1)
        self.assertIn("图片已生成。", repr(self.reply.sent))

    def test_router_edits_attached_images_in_message_order(self):
        permissions = SimpleNamespace(can_execute=lambda msg: True, has_permission=lambda permission, user: True)
        router = CommandRouter(permissions)
        self.context.CmdType = CmdType
        self.context.command = router.add
        with patch.object(gpt_image, "ImageCommandController", return_value=self.gpt):
            gpt_image.register(self.context)

        images = [fixtures.image_bytes("red"), fixtures.image_bytes("green")]
        first, second = (fixtures.image_segment(content) for content in images)
        cases = (
            ("before", "png", [first, second, fixtures.text("#gpt 美化 保留细节")]),
            ("after", "png", [fixtures.text("#gpt 美化 保留细节"), first, second]),
            ("between", "gif", [fixtures.text("#gptgif 美化"), first, fixtures.text(" 保留细节"), second]),
        )
        for name, output_format, parts in cases:
            with self.subTest(position=name):
                msg = fixtures.message(mid=name, parts=parts)
                matches = router.match(msg)
                self.assertEqual(len(matches), 1)
                with patch.object(self.images, "capture", wraps=self.images.capture) as capture:
                    worker = matches[0].handler(msg)
                    self.assertIsNotNone(worker)
                    self.workers.append(worker)
                    worker.join(10)
                    self.assertFalse(worker.is_alive())
                self.assertEqual(self.calls_to_upstream[-1], {
                    "prompt": "美化 保留细节", "model": "gpt-image-2.5", "size": "auto",
                    "output_format": output_format, "inputs": images,
                })
                self.assertEqual(
                    [(call.args[2]["message_id"], call.args[2]["generated_index"]) for call in capture.call_args_list],
                    [(name, 0), (name, 1)],
                )

    def test_published_reply_and_attached_images_are_merged(self):
        self.run_gpt(fixtures.message("#gpt 一只小鸟", mid="published-png"))
        row = self.storage._conn.execute("SELECT operation_id FROM ai_image_operations").fetchone()
        operation = self.storage.repositories.image_operation.get(row[0], "101")
        reply_id = operation["delivery"]["message_ids"][0]
        image = fixtures.image_bytes("red")
        msg = fixtures.message(user="102", mid="combined-published", parts=[
            fixtures.quoted(reply_id), fixtures.image_segment(image), fixtures.text("#gpt 美化"),
        ])
        self.reply.get_msg.side_effect = AssertionError("published image must not be fetched")
        with patch.object(self.images, "import_published", wraps=self.images.import_published) as imported:
            with patch.object(self.images, "capture", wraps=self.images.capture) as capture:
                self.run_gpt(msg)
        imported.assert_called_once()
        self.assertEqual(self.calls_to_upstream[-1]["inputs"], [self.png, image])
        self.assertEqual(self.calls_to_upstream[-1]["prompt"], "美化")
        self.assertEqual(
            (imported.call_args.args[2]["message_id"], imported.call_args.args[2]["generated_index"]),
            (reply_id, 0),
        )
        self.assertEqual(
            (capture.call_args.args[2]["message_id"], capture.call_args.args[2]["generated_index"]),
            ("combined-published", 0),
        )
        self.reply.get_msg.assert_not_called()
        self.assertEqual(self.upstream.call_count, 2)

    def test_reply_and_attached_images_keep_order_and_source(self):
        quoted_images = [fixtures.image_bytes("red"), fixtures.image_bytes("green")]
        attached_images = [fixtures.image_bytes("yellow"), fixtures.image_bytes("purple")]
        self.reply.get_msg.return_value = {
            "message_type": "group", "group_id": 10,
            "message": [fixtures.image_segment(value) for value in quoted_images],
        }
        for command, output_format in (("#gpt", "png"), ("#gptgif", "gif")):
            with self.subTest(command=command):
                msg = fixtures.message(mid=f"combined-{output_format}", parts=[
                    fixtures.image_segment(attached_images[0]),
                    fixtures.quoted("original"),
                    fixtures.text(f"{command} 美化"), fixtures.image_segment(attached_images[1]),
                ])
                with patch.object(self.images, "capture", wraps=self.images.capture) as capture:
                    self.run_gpt(msg)
                self.assertEqual(self.calls_to_upstream[-1]["inputs"], quoted_images + attached_images)
                self.assertEqual(self.calls_to_upstream[-1]["output_format"], output_format)
                self.assertEqual(
                    [(call.args[2]["message_id"], call.args[2]["generated_index"]) for call in capture.call_args_list],
                    [("original", 0), ("original", 1), (f"combined-{output_format}", 0), (f"combined-{output_format}", 1)],
                )
        self.assertEqual([call.args for call in self.reply.get_msg.call_args_list], [("original",), ("original",)])

    def test_text_only_and_unreadable_reply_with_attachments(self):
        msg = fixtures.message(mid="text-only", parts=[
            fixtures.quoted("text", [fixtures.text("没有图片")]),
            fixtures.image_segment(self.png), fixtures.text("#gptgif 美化"),
        ])
        self.run_gpt(msg)
        self.assertEqual(self.calls_to_upstream[-1]["inputs"], [self.png])

        msg = fixtures.message(mid="no-images", parts=[
            fixtures.quoted("text", [fixtures.text("没有图片")]), fixtures.text("#gpt 美化"),
        ])
        self.assertIsNone(self.run_gpt(msg))
        self.assertIn("你回复的原消息里没有图片", repr(self.reply.sent[-1]))

        self.reply.get_msg.assert_not_called()
        self.reply.get_msg.side_effect = RuntimeError("NapCat is unavailable")
        msg = fixtures.message(mid="read-error", parts=[
            fixtures.quoted("unreadable"), fixtures.image_segment(self.png), fixtures.text("#gpt 美化"),
        ])
        self.assertIsNone(self.run_gpt(msg))
        self.assertIn("读取被回复消息失败", repr(self.reply.sent[-1]))
        self.reply.get_msg.assert_called_once_with("unreadable")

        self.reply.get_msg.side_effect = None
        self.reply.get_msg.return_value = {
            "message_type": "group", "group_id": "20", "message": [fixtures.image_segment(self.png)],
        }
        msg = fixtures.message(mid="other-group", parts=[fixtures.quoted("foreign"), fixtures.text("#gpt 美化")])
        self.assertIsNone(self.run_gpt(msg))
        self.assertIn("没有读取到被回复的原消息", repr(self.reply.sent[-1]))
        self.assertEqual(self.upstream.call_count, 1)

    def test_combined_image_limit_is_checked_before_generation(self):
        quoted = fixtures.quoted("source", [fixtures.image_segment(self.png) for _ in range(8)])
        msg = fixtures.message(mid="too-many", parts=[
            quoted, fixtures.text("#gpt 美化"), *[fixtures.image_segment(self.png) for _ in range(9)],
        ])
        self.assertIsNone(self.run_gpt(msg))
        self.assertIn("最多编辑 16 张图片", repr(self.reply.sent[-1]))
        self.upstream.assert_not_called()
        msg = fixtures.message(mid="at-limit", parts=[
            quoted, fixtures.text("#gpt 美化"), *[fixtures.image_segment(self.png) for _ in range(8)],
        ])
        self.run_gpt(msg)
        self.assertEqual(self.calls_to_upstream[-1]["inputs"], [self.png] * 16)

    def test_gif_is_saved_and_resent_without_another_generation(self):
        frames = [Image.new("RGB", (3, 2), (index * 4, 0, 0)) for index in range(60)]
        buffer = io.BytesIO()
        frames[0].save(
            buffer, format="GIF", save_all=True, append_images=frames[1:],
            duration=[30, 30, 40] * 20, loop=0,
        )
        self.gif = buffer.getvalue()
        msg = fixtures.message("#gptgif 一只飞翔的小鸟", mid="gif")
        self.run_gpt(msg)
        self.assertIsNone(self.run_gpt(msg))
        self.assertEqual(self.calls_to_upstream, [{
            "prompt": "一只飞翔的小鸟", "model": "gpt-image-2.5", "size": "auto",
            "output_format": "gif", "inputs": [],
        }])
        self.assertEqual(self.sent_image(), self.gif)
        with Image.open(io.BytesIO(self.sent_image())) as image:
            self.assertEqual(image.format, "GIF")
            self.assertEqual(image.n_frames, 60)
            durations = []
            for index in range(image.n_frames):
                image.seek(index)
                durations.append(image.info["duration"])
            self.assertEqual(sum(durations), 2000)
        row = self.storage._conn.execute("SELECT operation_id FROM ai_image_operations").fetchone()
        operation = self.storage.repositories.image_operation.get(row[0], "101")
        record = self.images.repository.get(operation["image_ids"][0], "101")
        self.assertEqual(record["media_type"], "image/gif")
        self.assertEqual((self.root / "gpt_image_gifs" / f"{record['checksum']}.gif").read_bytes(), self.gif)
        self.assertEqual(operation["status"], "completed")
        self.assertEqual(self.storage.get_counter("gpt_image", "101"), 1)
        self.assertIn("图片已生成。", repr(self.reply.sent))

        for command in ("#gpt 重发", "#gptgif 重发"):
            resend = fixtures.message(mid=command, parts=[
                fixtures.quoted("unreadable"), fixtures.text(command),
                *[fixtures.image_segment(b"invalid") for _ in range(17)],
            ])
            self.run_gpt(resend)
            self.assertIsNone(self.run_gpt(resend))
            self.assertEqual(self.sent_image(), self.gif)
        self.assertEqual(self.upstream.call_count, 1)
        self.assertEqual(self.storage.get_counter("gpt_image", "101"), 1)

    def test_gif_postprocess_input_error_reports_safe_reason_without_retry(self):
        msg = fixtures.message("#gptgif 一只小鸟", mid="gif-postprocess-error")
        error = generation.ImageInputError("GIF 解码超时，请缩小图片后重试。")
        with patch("plugins._shared.ai_media.gif_images.capture_gif", side_effect=error) as capture:
            with patch.object(generation.logger.logger, "warning") as warning:
                self.run_gpt(msg)
                self.assertIsNone(self.run_gpt(msg))
        self.assertIn("上游已返回结果，但本地图片处理、保存或计次失败", repr(self.reply.sent))
        self.assertIn("GIF 解码超时", repr(self.reply.sent))
        self.assertNotIn("上游生成结果未知", repr(self.reply.sent))
        self.assertEqual(self.upstream.call_count, 1)
        capture.assert_called_once()
        self.assertEqual(self.storage.get_counter("gpt_image", "101", 0), 0)
        row = self.storage._conn.execute("SELECT operation_id FROM ai_image_operations").fetchone()
        operation = self.storage.repositories.image_operation.get(row[0], "101")
        self.assertEqual(operation["status"], "unknown")
        warning.assert_any_call(
            "图片生成未完成 stage=%s error_type=%s status_code=%s", "postprocess", "ImageInputError", None,
        )

    def test_gif_postprocess_internal_error_does_not_expose_details(self):
        secret = "private-response-or-credential"
        error = RuntimeError(secret)
        error.status_code = 503
        with patch("plugins._shared.ai_media.gif_images.capture_gif", side_effect=error):
            with patch.object(generation.logger.logger, "warning") as warning:
                self.run_gpt(fixtures.message("#gptgif 私密提示词", mid="gif-internal-error"))
        self.assertIn("上游已返回结果，但本地图片处理、保存或计次失败", repr(self.reply.sent))
        self.assertNotIn(secret, repr(self.reply.sent) + repr(warning.call_args_list))
        self.assertNotIn("私密提示词", repr(warning.call_args_list))
        warning.assert_any_call(
            "图片生成未完成 stage=%s error_type=%s status_code=%s", "postprocess", "RuntimeError", 503,
        )
        self.assertEqual(self.upstream.call_count, 1)
        self.assertEqual(self.storage.get_counter("gpt_image", "101", 0), 0)

    def test_gif_request_sends_upstream_png_and_resends_without_retry(self):
        self.gif = self.png
        msg = fixtures.message("#gptgif 一只小鸟", mid="gif-upstream-png")
        self.run_gpt(msg)
        sent_count = len(self.reply.sent)
        self.assertIsNone(self.run_gpt(msg))
        self.assertEqual(len(self.reply.sent), sent_count)
        self.assertEqual(self.calls_to_upstream, [{
            "prompt": "一只小鸟", "model": "gpt-image-2.5", "size": "auto",
            "output_format": "gif", "inputs": [],
        }])
        self.assertEqual(self.sent_image(), self.png)
        image_url = next(part[1] for part in self.reply.sent[-1][2] if isinstance(part, tuple) and part[0] == "image")
        self.assertTrue(image_url.startswith("data:image/png;base64,"))
        notice = repr(self.reply.sent)
        self.assertIn("图片已生成。", notice)
        self.assertNotIn("GIF 动图已生成。", notice)
        self.assertNotIn("上游已返回结果，但本地图片处理、保存或计次失败", notice)
        self.assertNotIn("上游返回的内容不是 GIF", notice)
        self.assertNotIn("图片损坏或无法解码", notice)
        self.assertNotIn("上游生成结果未知", notice)
        row = self.storage._conn.execute("SELECT operation_id FROM ai_image_operations").fetchone()
        operation = self.storage.repositories.image_operation.get(row[0], "101")
        record = self.images.repository.get(operation["image_ids"][0], "101")
        self.assertEqual(record["media_type"], "image/png")
        self.assertEqual((self.images.root / record["cache_path"]).read_bytes(), self.png)
        self.assertEqual((operation["status"], operation["charged"], operation["send_status"]), ("completed", 1, "sent"))
        self.assertEqual(operation["error_code"], "")
        self.assertEqual(self.storage.get_counter("gpt_image", "101"), 1)

        for command in ("#gpt 重发", "#gptgif 重发"):
            resend = fixtures.message(mid=command, parts=[fixtures.quoted("ordinary"), fixtures.text(command)])
            self.run_gpt(resend)
            self.assertIsNone(self.run_gpt(resend))
            self.assertEqual(self.sent_image(), self.png)
        self.reply.get_msg.assert_not_called()
        self.assertEqual(self.upstream.call_count, 1)
        self.assertEqual(self.storage.get_counter("gpt_image", "101"), 1)

    def test_gif_edits_one_or_multiple_static_reference_images(self):
        source_images = [fixtures.image_bytes("red"), fixtures.image_bytes("green")]
        for count in (1, 2):
            with self.subTest(count=count):
                msg = fixtures.message(mid=f"edit-{count}", parts=[
                    fixtures.quoted(f"source-{count}", [fixtures.image_segment(value) for value in source_images[:count]]),
                    fixtures.text("#gptgif 重新生成 让图片动起来"),
                ])
                self.run_gpt(msg)
                self.assertEqual(self.calls_to_upstream[-1], {
                    "prompt": "让图片动起来", "model": "gpt-image-2.5", "size": "auto",
                    "output_format": "gif", "inputs": source_images[:count],
                })
                self.assertEqual(self.sent_image(), self.gif)
        self.assertEqual(self.storage.get_counter("gpt_image", "101"), 2)
        self.assertIn("正在编辑 GIF 动图", repr(self.reply.sent))

    def test_gif_cannot_be_used_as_edit_input(self):
        self.run_gpt(fixtures.message("#gptgif 一只飞翔的小鸟", mid="published-gif"))
        row = self.storage._conn.execute("SELECT operation_id FROM ai_image_operations").fetchone()
        operation = self.storage.repositories.image_operation.get(row[0], "101")
        reply_id = operation["delivery"]["message_ids"][0]
        self.reply.get_msg.side_effect = AssertionError("published GIF must not be fetched")
        self.reply.request.side_effect = AssertionError("GIF must not be fetched from NapCat")

        for command, user in (("#gpt", "101"), ("#gptgif", "102")):
            with self.subTest(command=command, source="published"):
                msg = fixtures.message(user=user, mid=f"published-{command}", parts=[
                    fixtures.quoted(reply_id), fixtures.image_segment(self.png), fixtures.text(f"{command} 改成水彩风格"),
                ])
                self.assertIsNone(self.run_gpt(msg))
                self.assertIn("GIF 不支持作为编辑输入", repr(self.reply.sent[-1]))
            with self.subTest(command=command, source="external"):
                msg = fixtures.message(user=user, mid=f"external-{command}", parts=[
                    fixtures.quoted(f"external-{command}", [fixtures.image_segment(self.gif)]),
                    fixtures.text(f"{command} 改成水彩风格"),
                ])
                self.run_gpt(msg)
                self.assertIn("GIF 不支持作为编辑输入", repr(self.reply.sent[-1]))
            with self.subTest(command=command, source="attached"):
                msg = fixtures.message(user=user, mid=f"attached-{command}", parts=[
                    fixtures.image_segment(self.gif), fixtures.text(f"{command} 改成水彩风格"),
                ])
                self.run_gpt(msg)
                self.assertIn("GIF 不支持作为编辑输入", repr(self.reply.sent[-1]))
        self.reply.get_msg.assert_not_called()
        self.reply.request.assert_not_called()
        self.assertEqual(self.upstream.call_count, 1)
        self.assertEqual(self.storage.get_counter("gpt_image", "101"), 1)
        self.assertEqual(self.storage.get_counter("gpt_image", "102", 0), 0)

    def test_gif_provider_sdk_and_multipart_request_options(self):
        encoded = base64.b64encode(self.gif).decode("ascii")
        paths = [self.root / "first.png", self.root / "second.png"]
        for path in paths:
            path.write_bytes(self.png)
        client = Mock()
        client.images.generate.return_value = SimpleNamespace(data=[{"b64_json": encoded}])
        client.images.edit.return_value = SimpleNamespace(data=[{"b64_json": encoded}])
        factory = Mock()
        factory.return_value.__enter__ = Mock(return_value=client)
        factory.return_value.__exit__ = Mock(return_value=False)
        common = {
            "prompt": "动画", "base_url": "https://images.invalid/v1", "api_key": "unit-test-only",
            "model": "gpt-image-2.5", "size": "auto", "output_format": "gif", "timeout_seconds": 7,
        }
        with patch.object(image_generator, "OpenAI", factory):
            for inputs in ([], paths[:1]):
                self.assertEqual(image_generator.generate_images(input_images=inputs, **common), [encoded])
        for request in (client.images.generate.call_args.kwargs, client.images.edit.call_args.kwargs):
            self.assertEqual(request["model"], "gpt-image-2.5")
            self.assertEqual((request["size"], request["output_format"]), ("auto", "gif"))
            self.assertEqual(request["quality"], "high")
            self.assertEqual(request["extra_body"], {"frame_count": 16, "frame_duration_ms": 120})
        self.assertEqual(factory.call_args.kwargs["max_retries"], 0)

        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        response.json.return_value = {"data": [{"b64_json": encoded}]}
        uploads = []

        def post(url, **kwargs):
            self.assertEqual(url, "https://images.invalid/v1/images/edits")
            self.assertEqual({key: kwargs["data"][key] for key in (
                "model", "size", "quality", "output_format", "frame_count", "frame_duration_ms",
            )}, {
                "model": "gpt-image-2.5", "size": "auto", "quality": "high", "output_format": "gif",
                "frame_count": "16", "frame_duration_ms": "120",
            })
            uploads.extend((key, item[1].read()) for key, item in kwargs["files"])
            return response

        with patch.object(image_generator.requests, "post", side_effect=post):
            self.assertEqual(image_generator.generate_images(input_images=paths, **common), [encoded])
        self.assertEqual(uploads, [("image", self.png), ("image", self.png)])


if __name__ == "__main__":
    unittest.main()
