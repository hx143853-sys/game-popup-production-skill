"""An entirely offline round trip. Every supplier transport is replaced by a fixture."""

import base64
import io
import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from PIL import Image
from psd_tools import PSDImage

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "game-popup-production" / "scripts")
)
import popup_api as api
from material_alpha import apply_transmission
from pack_slices import pack
from requests_for_popup import prepare
from routes import config

ORIGINAL_SEND = api.send


def encoded(image, fmt="PNG"):
    buf = io.BytesIO()
    image.save(buf, fmt)
    return base64.b64encode(buf.getvalue()).decode()


class ProductionCheck(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.src = Image.new("RGBA", (128, 128), (135, 109, 175, 255))
        self.src.putpixel((0, 0), (0, 0, 0, 0))
        self.source = self.root / "source.png"
        self.src.save(self.source)
        self.mask = Image.new("L", self.src.size, 0)
        self.mask.paste(255, (10, 10, 29, 39))
        self.maskpath = self.root / "mask.png"
        self.mask.save(self.maskpath)
        self.prompt = self.root / "prompt.txt"
        self.prompt.write_text("保留定稿中的角色身份。", encoding="utf8")
        self.env = mock.patch.dict(os.environ, {}, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)
        self.net = mock.patch.object(
            api, "send", side_effect=AssertionError("unexpected network")
        )
        self.http = self.net.start()
        self.addCleanup(self.net.stop)

    def args(self, **patch):
        import argparse

        fields = dict(
            ref=[str(self.source)],
            prompt_file=str(self.prompt),
            mask=None,
            size="2048x1152",
            ratio=None,
            image_size="2K",
            duration=5,
            draft=False,
            job=str(self.root / "job"),
        )
        return argparse.Namespace(**{**fields, **patch})

    def test_missing_credentials_before_spending(self):
        self.assertEqual(config("motion")["missing"], [])
        self.assertEqual(
            config("cutout")["missing"], ["VOLC_ACCESSKEY", "VOLC_SECRETKEY"]
        )
        with self.assertRaisesRegex(ValueError, "先配置"):
            api.run_job(self.args(), config("layers"))
        self.assertFalse((self.root / "job").exists())
        with (
            mock.patch.dict(os.environ, {"ARK_API_KEY": "unit-only-example"}),
            mock.patch.object(
                sys, "argv", ["cli", "check", "layers", "repair", "live"]
            ),
        ):
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(api.main(), 2)
            rows = json.loads(output.getvalue())
            self.assertEqual(
                [x["status"] for x in rows],
                ["configured_not_verified", "needs_configuration", "local"],
            )
            self.assertNotIn("unit-only-example", output.getvalue())
        self.http.assert_not_called()

    def test_provider_wire_shapes_and_image_roles(self):
        a = self.args()
        for s in ("sunburst", "flare"):
            b = prepare(config(s), a)
            self.assertTrue(b["async"])
            self.assertIn("images", b)
            self.assertEqual(b["n"], 1)
        self.assertEqual(prepare(config("lobby"), a)["background"], "opaque")
        raw = prepare(config("title"), a)
        self.assertEqual(
            (raw["background"], raw["output_format"]), ("transparent", "png")
        )
        b = prepare(config("repair"), self.args(mask=str(self.maskpath)))
        self.assertEqual(
            b["generationConfig"]["imageConfig"],
            {"aspectRatio": "1:1", "imageSize": "2K"},
        )
        parts = b["contents"][0]["parts"]
        self.assertEqual(len(parts), 3)
        self.assertEqual(
            Image.open(
                io.BytesIO(base64.b64decode(parts[-1]["inlineData"]["data"]))
            ).getpixel((11, 11)),
            255,
        )
        b = prepare(config("video"), self.args(ref=[str(self.source)] * 2, draft=True))
        self.assertEqual(
            [i["role"] for i in b["content"][1:]], ["first_frame", "last_frame"]
        )
        self.assertTrue(b["draft"])
        b = prepare(config("vision-api"), a)
        self.assertIn("image_url", b["messages"][0]["content"][1])

    def test_seed_alpha_and_no_second_post(self):
        with mock.patch.dict(os.environ, {"ARK_API_KEY": "unit-only-example"}):
            raw = json.dumps({"data": [{"b64_json": encoded(self.src)}]}).encode()
            self.http.side_effect = None
            self.http.return_value = (raw, "example-id")
            args = self.args()
            rec = api.run_job(args, config("layers"))
            self.assertEqual(rec["status"], "ready")
            with self.assertRaisesRegex(ValueError, "已存在"):
                api.run_job(args, config("layers"))
        job = Path(args.job)
        self.assertEqual(api.resume(job, 0)["file"], "result.png")
        self.assertEqual(self.http.call_count, 1)
        self.assertEqual((job / "response.bin").read_bytes(), raw)
        self.assertNotIn("unit-only-example", (job / "job.json").read_text("utf8"))
        (job / "result.png").write_bytes(b"truncated")
        api.resume(job, 0)
        with Image.open(job / "result.png") as repaired:
            self.assertEqual(repaired.getpixel((25, 25)), self.src.getpixel((25, 25)))
        self.assertEqual(self.http.call_count, 1)

    def test_real_loopback_transport_never_resubmits_creation(self):
        seen = []
        result64 = encoded(self.src)

        class Fixture(BaseHTTPRequestHandler):
            def answer(self, payload):
                data = json.dumps(payload).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                seen.append(
                    (
                        self.command,
                        self.path,
                        self.headers.get("Authorization"),
                        body["model"],
                    )
                )
                self.answer({"id": "mockid", "status": "pending"})

            def do_GET(self):
                seen.append(
                    (self.command, self.path, self.headers.get("Authorization"), None)
                )
                self.answer(
                    {
                        "id": "mockid",
                        "status": "completed",
                        "model": "gpt-image-2.5-flare",
                        "output": [{"type": "file", "b64_json": result64}],
                    }
                )

            def log_message(self, *args):
                pass

        with ThreadingHTTPServer(("127.0.0.1", 0), Fixture) as server:
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            try:
                with (
                    mock.patch.dict(
                        os.environ,
                        {
                            "POPUP_HUB_ORIGIN": f"http://127.0.0.1:{server.server_port}",
                            "AIHUBMIX_API_KEY": "local-fixture",
                        },
                    ),
                    mock.patch.object(api, "send", ORIGINAL_SEND),
                ):
                    args = self.args()
                    self.assertEqual(
                        api.run_job(args, config("flare"))["status"], "pending"
                    )
                    self.assertEqual(api.resume(Path(args.job), 0)["status"], "ready")
            finally:
                server.shutdown()
                t.join()
        self.assertEqual(
            seen,
            [
                (
                    "POST",
                    "/ai/v1/images/generations",
                    "Bearer local-fixture",
                    "gpt-image-2.5-flare",
                ),
                ("GET", "/ai/v1/images/mockid", "Bearer local-fixture", None),
            ],
        )

    def test_solid_layer_fails_while_preserving_the_original(self):
        self.http.side_effect = None
        self.http.return_value = (
            json.dumps(
                {"data": [{"b64_json": encoded(Image.new("RGB", self.src.size))}]}
            ).encode(),
            None,
        )
        with mock.patch.dict(os.environ, {"ARK_API_KEY": "unit-only-example"}):
            args = self.args()
            with self.assertRaisesRegex(ValueError, "透明"):
                api.run_job(args, config("layers"))
        self.assertTrue((Path(args.job) / "response.bin").is_file())
        self.assertFalse((Path(args.job) / "result.png").exists())

    def test_video_receipt_and_vision_text(self):
        with mock.patch.dict(os.environ, {"ARK_API_KEY": "unit-only-example"}):
            args = self.args()
            blob = bytes([0, 0, 0, 24]) + b"ftypisom" + bytes(20)
            self.http.side_effect = [
                (b'{"id":"clip1"}', None),
                (
                    b'{"id":"clip1","status":"succeeded","content":{"video_url":"https://cdn.example.invalid/result"}}',
                    None,
                ),
                (blob, None),
            ]
            self.assertEqual(api.run_job(args, config("video"))["status"], "pending")
            self.assertEqual(api.resume(Path(args.job), 0)["file"], "result.mp4")
            self.assertEqual(self.http.call_args_list[-1].args[2], {})
        with mock.patch.dict(
            os.environ,
            {
                "POPUP_VISION_URL": "https://fixture.example.invalid/chat/completions",
                "POPUP_VISION_KEY": "unit-only-example",
                "POPUP_VISION_MODEL": "configured-vision",
            },
        ):
            args = self.args(job=str(self.root / "vision"))
            self.http.side_effect = [
                (b'{"choices":[{"message":{"content":"two wings"}}]}', None)
            ]
            self.assertEqual(
                api.run_job(args, config("vision-api"))["file"], "analysis.txt"
            )

    def test_uncertain_post_cannot_be_replayed(self):
        self.http.side_effect = TimeoutError
        with mock.patch.dict(os.environ, {"ARK_API_KEY": "unit-only-example"}):
            args = self.args()
            with self.assertRaises(TimeoutError):
                api.run_job(args, config("layers"))
            with self.assertRaisesRegex(ValueError, "结果未知"):
                api.resume(Path(args.job), 0)
        self.assertEqual(self.http.call_count, 1)

    def test_repair_only_changes_mask_and_requires_alignment_on_wrong_size(self):
        replacement = Image.new("RGB", self.src.size, (35, 170, 98))
        args = self.args(mask=str(self.maskpath))

        def response(im):
            event = {
                "candidates": [
                    {
                        "finishReason": "STOP",
                        "content": {
                            "parts": [
                                {
                                    "inlineData": {
                                        "mimeType": "image/png",
                                        "data": encoded(im),
                                    }
                                }
                            ]
                        },
                    }
                ]
            }
            return (
                "data: " + json.dumps(event) + "\n\ndata: [DONE]\n\n"
            ).encode(), None

        with mock.patch.dict(os.environ, {"AIHUBMIX_API_KEY": "unit-only-example"}):
            self.http.side_effect = None
            self.http.return_value = response(replacement)
            a = api.run_job(args, config("repair"))
            self.assertEqual(a["file"], "edited.png")
            got = Image.open(Path(args.job) / a["file"])
            expected = Image.composite(replacement.convert("RGBA"), self.src, self.mask)
            self.assertEqual(got.tobytes(), expected.tobytes())
            self.http.return_value = response(replacement.resize((64, 64)))
            other = self.args(mask=str(self.maskpath), job=str(self.root / "other"))
            self.assertEqual(
                api.run_job(other, config("repair"))["status"], "needs_alignment"
            )

    def test_resume_queries_original_id_without_submit(self):
        task = "fixture-generated-id"
        begins = {"id": task, "status": "pending", "model": "gpt-image-2.5-sunburst"}
        ends = {
            **begins,
            "status": "completed",
            "output": [{"type": "file", "index": 0, "b64_json": encoded(self.src)}],
        }
        self.http.side_effect = [
            (json.dumps(begins).encode(), None),
            (json.dumps(ends).encode(), None),
        ]
        with mock.patch.dict(os.environ, {"AIHUBMIX_API_KEY": "unit-only-example"}):
            args = self.args()
            rec = api.run_job(args, config("sunburst"))
            self.assertEqual(rec["task_id"], task)
            self.assertEqual(api.resume(Path(args.job), 0)["status"], "ready")
        calls = self.http.call_args_list
        self.assertEqual([call.args[0] for call in calls], ["POST", "GET"])
        self.assertTrue(calls[1].args[1].endswith("/" + task))

    def test_subject_segmentation_reuses_original_rgb(self):
        extracted = Image.new("RGBA", self.src.size, (11, 22, 33, 0))
        extracted.putpixel((25, 25), (25, 30, 40, 155))
        fake = mock.Mock()
        fake.cv_process.return_value = {
            "code": 10000,
            "request_id": "unit-id",
            "data": {"binary_data_base64": [encoded(extracted)]},
        }
        with (
            mock.patch.dict(
                os.environ, {"VOLC_ACCESSKEY": "test", "VOLC_SECRETKEY": "test"}
            ),
            mock.patch.object(api, "cv_client", return_value=fake),
        ):
            args = self.args()
            rec = api.run_job(args, config("cutout"))
            got = Image.open(Path(args.job) / rec["file"])
            self.assertEqual(got.getpixel((25, 25)), (135, 109, 175, 155))
            self.assertEqual(
                fake.cv_process.call_args.args[0]["req_key"], "saliency_seg"
            )

    def test_slices_roundtrip_glass_pivots_and_psd(self):
        img = Image.new("RGBA", (18, 14))
        img.paste((23, 76, 165, 210), (4, 3, 12, 10))
        img.putpixel((2, 2), (5, 10, 18, 1))
        transmission = Image.new("L", img.size, 0)
        transmission.paste(127, (5, 3, 10, 10))
        protect = Image.new("L", img.size, 0)
        protect.putpixel((5, 4), 255)
        glass = apply_transmission(img, transmission, protect)
        glass.save(self.root / "glass.png")
        self.assertEqual(glass.getpixel((5, 4)), img.getpixel((5, 4)))
        self.assertIn(glass.getpixel((7, 4))[3], (105, 106))
        self.assertEqual(glass.getpixel((2, 2))[3], 1)
        key = Image.new("RGBA", (16, 12))
        key.paste((67, 20, 70, 180), (2, 2, 14, 10))
        key.save(self.root / "key.png")
        m = {
            "canvas": [60, 40],
            "layers": [
                {
                    "id": "glass",
                    "name": "晶面",
                    "file": "glass.png",
                    "at": [7, 8],
                    "pivot": [11, 12],
                },
                {
                    "id": "key",
                    "file": "key.png",
                    "at": [21, 19],
                    "nine_slice": [3, 2, 3, 2],
                    "hit": [19, 18, 19, 16],
                },
            ],
        }
        manifest = self.root / "input.json"
        manifest.write_text(json.dumps(m, ensure_ascii=False), encoding="utf8")
        out = self.root / "package"
        rows = pack(manifest, out, padding=2, psd=True)
        self.assertEqual(rows[0]["rect"], [7, 8, 14, 12])
        self.assertEqual(rows[0]["pivot_canvas"], [11, 12])
        self.assertEqual(rows[1]["rect"], [21, 19, 16, 12])
        expected = Image.new("RGBA", (60, 40))
        expected.alpha_composite(glass, (7, 8))
        expected.alpha_composite(key, (21, 19))
        preview = Image.open(out / "preview.png")
        self.assertEqual(expected.tobytes(), preview.tobytes())
        loaded = PSDImage.open(out / "popup.psd")
        self.assertEqual([l.name for l in loaded], ["晶面", "key"])
        with self.assertRaisesRegex(ValueError, "已存在"):
            pack(manifest, out)


if __name__ == "__main__":
    unittest.main()
