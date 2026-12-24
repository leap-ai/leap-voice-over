"""Offline fixtures only. These tests never use a workspace or make a recording."""

from contextlib import redirect_stdout, redirect_stderr
from io import BytesIO, StringIO
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

import voice


CATALOG = {
    "id": voice.MODEL,
    "pricing": {"unit": "character", "usd": "0.00005"},
    "input_schema": {"properties": {
        "text": {"maxLength": 4000},
        "voice": {"oneOf": [{"const": "Jasper"}, {"const": "Iris"}]},
    }},
}
PRICE = {"model": voice.MODEL, "cost_usd": "0.00025"}
RUN = {"model": voice.MODEL, "id": "gen_" + "a" * 24}
AUDIO = {"type": "audio", "content_type": "audio/mpeg",
         "url": "https://api.tryleap.ai/files/example"}
DONE = {**RUN, "status": "succeeded", "output": [AUDIO]}


class VoiceTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.script = Path(tmp.name) / "script.txt"
        self.script.write_text("Hello\n", encoding="utf-8")
        self.out = Path(tmp.name) / "out.mp3"
        self.log = StringIO()
        self.enterContext(redirect_stdout(self.log))
        self.enterContext(redirect_stderr(self.log))
        self.enterContext(mock.patch.dict(os.environ, LEAP_API_KEY="fixture"))
        self.api = self.enterContext(mock.patch("voice.request"))
        self.download = self.enterContext(mock.patch("voice.urllib.request.urlopen"))
        self.confirm = self.enterContext(mock.patch("builtins.input", return_value="GENERATE"))

    def run_cli(self, *args):
        voice.main([str(self.script), "--out", str(self.out), *args])

    def test_estimate_only_reads_public_model(self):
        self.api.return_value = CATALOG, None
        self.run_cli()
        self.api.assert_called_once_with("public/models/" + voice.MODEL)
        self.assertIn("$0.00025", self.log.getvalue())
        self.assertNotIn("Hello", self.log.getvalue())

    def test_reject_bad_input_or_changed_pricing(self):
        for text in (" ", "x" * 4001):
            with self.assertRaises(voice.VoiceError):
                voice.estimate(text, CATALOG)
        with self.assertRaises(voice.VoiceError):
            voice.estimate("Hello", {**CATALOG, "pricing": {"unit": "second"}})
        self.api.return_value = CATALOG, None
        with self.assertRaises(voice.VoiceError):
            self.run_cli("--generate", "--voice", "unknown")
        self.assertEqual(self.api.call_count, 1)

    def test_quote_only(self):
        self.api.side_effect = [(CATALOG, None), (PRICE, None)]
        self.run_cli("--quote", "--voice", "Iris")
        self.assertEqual(self.api.call_args.args[1]["input"], {"text": "Hello", "voice": "Iris"})
        self.confirm.assert_not_called()

    def test_declining_stops_at_quote(self):
        self.confirm.return_value = "no"
        self.api.side_effect = [(CATALOG, None), (PRICE, None)]
        self.run_cli("--generate")
        self.assertEqual(self.api.call_count, 2)

    def test_price_change_stops_submission(self):
        self.api.side_effect = [(CATALOG, None), (PRICE, None), ({**PRICE, "cost_usd": "1"}, None)]
        with self.assertRaisesRegex(voice.VoiceError, "Price changed"):
            self.run_cli("--generate")

    def test_submit_once_then_poll_and_save_without_forwarding_key(self):
        self.api.side_effect = [(CATALOG, None), (PRICE, None), (PRICE, None),
                                (RUN, None), ({**RUN, "status": "running"}, "5"), (DONE, None)]
        self.download.return_value = BytesIO(b"offline fixture")
        with mock.patch("voice.time.sleep") as sleep:
            self.run_cli("--generate")
        sleep.assert_called_once_with(5)
        calls = self.api.call_args_list
        self.assertEqual(calls[3].args, ("generations", calls[1].args[1]))
        self.assertTrue(calls[3].kwargs["token"])
        self.download.assert_called_once_with(AUDIO["url"], timeout=60)
        self.assertEqual(self.out.read_bytes(), b"offline fixture")
        self.assertNotIn(AUDIO["url"], self.log.getvalue())

    def test_timeout_does_not_submit_twice(self):
        self.api.side_effect = [(CATALOG, None), (PRICE, None), (PRICE, None), TimeoutError()]
        with self.assertRaises(TimeoutError):
            self.run_cli("--generate")
        self.assertIn("may exist", self.log.getvalue())
        self.assertEqual(self.api.call_count, 4)

    def test_resume_never_posts(self):
        self.api.return_value = DONE, None
        self.download.return_value = BytesIO(b"offline fixture")
        voice.main(["--resume", RUN["id"], "--out", str(self.out)])
        self.api.assert_called_once_with("generations/" + RUN["id"], key="fixture")
        with self.assertRaisesRegex(voice.VoiceError, "already exists"):
            self.run_cli("--generate")
        self.assertEqual(self.api.call_count, 1)

    def test_failed_and_foreign_results_do_not_download(self):
        for result in ({**RUN, "status": "failed"}, {**RUN, "status": "canceled"},
                       {**DONE, "model": "other"},
                       {**DONE, "output": [{**AUDIO, "url": "https://example.org/"}]}):
            self.api.return_value = result, None
            with self.assertRaises(voice.VoiceError):
                voice.finish(RUN["id"], "fixture", self.out)
        self.download.assert_not_called()


class TransportTests(TestCase):
    def test_workspace_headers_are_scoped_to_the_api(self):
        reply = BytesIO(b'{"status":"queued"}')
        reply.headers = {"Retry-After": "4"}
        with mock.patch("voice.urllib.request.build_opener") as build:
            build.return_value.open.return_value = reply
            body, delay = voice.request("generations", {"model": voice.MODEL},
                                        key="fixture", token="same-request")
            build.assert_called_once_with(voice.NoRedirect)
            req = build.return_value.open.call_args.args[0]
            self.assertEqual(req.full_url, "https://api.tryleap.ai/v1/generations")
            self.assertEqual(req.get_header("Authorization"), "Bearer fixture")
            self.assertEqual(req.get_header("Idempotency-key"), "same-request")
            self.assertEqual((body["status"], delay), ("queued", "4"))
            self.assertIsNone(voice.NoRedirect().redirect_request(
                req, None, 307, "", {}, "https://example.org"
            ))
