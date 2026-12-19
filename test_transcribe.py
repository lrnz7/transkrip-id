"""Exercise the pinned SDK offline, including request and response conversion."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

import httpx2

import transcribe as cli

TEXT = "Dengan hormat,\ngue nggak bisa join meeting-nya, Dé."
FILE = {
    "name": "files/abc",
    "mimeType": "audio/m4a",
    "uri": "https://example.invalid/files/abc",
    "state": "ACTIVE",
}


def interaction(status="completed", text=TEXT):
    return {
        "id": "job",
        "status": status,
        "steps": [{"type": "model_output", "content": [
            {"type": "text", "text": text[:10]},
            {"type": "text", "text": text[10:]},
        ]}],
    }


class TranscribeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.audio = Path(tmp.name) / "Rapat satu.M4A"
        self.audio.write_bytes(b"dummy")
        self.stdout = io.StringIO()
        self.stderr = io.StringIO()
        self.requests = []
        self.responses = []
        self.upload = FILE

        self.enterContext(patch.dict(os.environ, {"GEMINI_API_KEY": "offline"}, clear=True))
        self.enterContext(patch.object(cli, "load_dotenv"))
        self.enterContext(patch("socket.socket.connect", side_effect=AssertionError("offline")))
        self.enterContext(patch.object(httpx2.Client, "send", self.respond))
        self.enterContext(patch("time.sleep"))

    def respond(self, request, **kwargs):
        self.requests.append(request)
        if request.url.path == "/upload/v1beta/files":
            return httpx2.Response(200, request=request, json={}, headers={
                "x-goog-upload-url": "https://example.invalid/upload"
            })
        if request.url.path == "/upload":
            return httpx2.Response(200, request=request, json={"file": self.upload},
                                   headers={"x-goog-upload-status": "final"})
        result = self.responses.pop(0)
        if isinstance(result, BaseException):
            raise result
        return httpx2.Response(200, request=request, json=result)

    def invoke(self, *args):
        with redirect_stdout(self.stdout), redirect_stderr(self.stderr):
            return cli.main([str(self.audio), *args])

    def assert_deleted(self):
        self.assertEqual(self.requests[-1].method, "DELETE")
        self.assertEqual(self.requests[-1].url.path, "/v1beta/files/abc")
        self.assertFalse(self.responses)

    def test_sync_verbatim(self):
        self.responses = [interaction(), {}]
        self.assertEqual(self.invoke("--language", "en-US", "--term", "Unitas"), 0,
                         self.stderr.getvalue())
        self.assertEqual(self.stdout.getvalue(), TEXT + "\n")
        metadata = json.loads(self.requests[0].content)["file"]
        self.assertEqual(metadata["display_name"], self.audio.name)
        self.assertEqual(metadata["mime_type"], "audio/m4a")
        self.assertEqual(self.requests[2].url.path, "/v1beta/interactions")
        body = json.loads(self.requests[2].content)
        self.assertEqual(body["model"], "gemini-transcribe-1")
        self.assertEqual(body["input"][0]["content"], [
            {"type": "audio", "uri": FILE["uri"], "mime_type": "audio/m4a"}
        ])
        self.assertEqual(body["generation_config"]["transcription_config"], {
            "language_codes": ["id-ID", "en-US"], "mode": "verbatim",
            "custom_vocabulary": ["Unitas"],
        })
        self.assertIs(body["store"], False)
        self.assertNotIn("background", body)
        self.assert_deleted()

    def test_background_polls_and_writes_utf8(self):
        self.upload = dict(FILE, state="PROCESSING")
        self.responses = [FILE, interaction("queued"), interaction("in_progress"),
                          interaction(), {}]
        output = self.audio.with_suffix(".txt")
        with patch.dict(os.environ, {"GEMINI_API_KEY": "", "GOOGLE_API_KEY": "offline"}):
            self.assertEqual(self.invoke("--background", "-o", str(output)), 0,
                             self.stderr.getvalue())
        self.assertEqual(output.read_text(encoding="utf-8"), TEXT)
        self.assertEqual(self.stdout.getvalue(), "")
        self.assertEqual(self.requests[2].method, "GET")
        self.assertEqual(self.requests[2].url.path, "/v1beta/files/abc")
        body = json.loads(self.requests[3].content)
        self.assertIs(body["background"], True)
        self.assertNotIn("store", body)
        for request in self.requests[4:6]:
            self.assertEqual(request.method, "GET")
            self.assertEqual(request.url.path, "/v1beta/interactions/job")
        self.assert_deleted()

    def test_failed_processing_and_cleanup(self):
        self.upload = dict(FILE, state="PROCESSING")
        self.responses = [dict(FILE, state="FAILED"), RuntimeError("sensitive")]
        self.assertEqual(self.invoke(), 1)
        self.assertIn("gagal memproses", self.stderr.getvalue())
        self.assertIn("Peringatan", self.stderr.getvalue())
        self.assertNotIn("sensitive", self.stderr.getvalue())
        self.assert_deleted()

    def test_failed_cleanup_preserves_transcript(self):
        self.responses = [interaction(), RuntimeError()]
        self.assertEqual(self.invoke(), 0)
        self.assertEqual(self.stdout.getvalue(), TEXT + "\n")
        self.assertIn("Peringatan", self.stderr.getvalue())
        self.assert_deleted()

    def test_network_error_redacted(self):
        self.responses = [RuntimeError("sensitive"), {}]
        self.assertEqual(self.invoke(), 1)
        self.assertNotIn("sensitive", self.stderr.getvalue())
        self.assert_deleted()

    def test_interrupt_during_poll(self):
        self.upload = dict(FILE, state="PROCESSING")
        self.responses = [KeyboardInterrupt(), {}]
        self.assertEqual(self.invoke(), 130)
        self.assert_deleted()

    def test_timeout(self):
        self.responses = [interaction("in_progress"), {}]
        with patch.object(cli, "time") as clock:
            clock.monotonic.side_effect = [0, 0, 7199, 7200]
            self.assertEqual(self.invoke("--background"), 1)
        self.assertIn("Batas waktu", self.stderr.getvalue())
        self.assert_deleted()

    def test_no_partial_or_blank_output(self):
        for result in [interaction("failed"), interaction("cancelled"),
                       interaction("incomplete"), interaction(text=" ")]:
            with self.subTest(result=result):
                self.responses = [result, {}]
                self.assertEqual(self.invoke("--background"), 1)
                self.assertEqual(self.stdout.getvalue(), "")
                self.assert_deleted()

    def test_local_checks_before_upload(self):
        self.assertEqual(self.invoke("-o", str(self.audio)), 1)
        self.assertEqual(self.audio.read_bytes(), b"dummy")
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(self.invoke(), 1)
            self.assertIn("GEMINI_API_KEY", self.stderr.getvalue())
        self.audio.write_bytes(b"")
        self.assertEqual(self.invoke(), 1)
        self.audio.unlink()
        self.assertEqual(self.invoke(), 1)
        self.assertFalse(self.requests)

    def test_extensions_and_size(self):
        file = Mock()
        file.stat.return_value.st_size = 2_000_000_000
        for ext in "m4a ogg opus mp3 wav flac webm aiff mpeg".split():
            file.suffix = "." + ext.upper()
            self.assertEqual(cli.validate_audio(file), "audio/" + ext)
        file.stat.return_value.st_size += 1
        with self.assertRaisesRegex(cli.TranscriptionError, "2 GB"):
            cli.validate_audio(file)
        file.suffix = ".mp4"
        with self.assertRaisesRegex(cli.TranscriptionError, "Format"):
            cli.validate_audio(file)