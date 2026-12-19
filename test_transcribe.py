"""Exercise the pinned SDK offline, including request and response conversion."""

import io
import json
import os
import tempfile
import unittest
from contextlib import chdir, redirect_stderr, redirect_stdout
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
        # Isolate default saves and the optional repo dictionary from user files.
        self.enterContext(chdir(tmp.name))
        self.enterContext(patch.object(cli, "KAMUS", Path(tmp.name) / "kamus_slang.txt"))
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
        if isinstance(result, httpx2.Response):
            result.request = request
            return result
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
        for ext in "m4a aac ogg opus mp3 wav flac webm aiff mpeg".split():
            file.suffix = "." + ext.upper()
            self.assertEqual(cli.validate_audio(file), "audio/" + ext)
        file.stat.return_value.st_size += 1
        with self.assertRaisesRegex(cli.TranscriptionError, "2 GB"):
            cli.validate_audio(file)
        file.suffix = ".mp4"
        with self.assertRaisesRegex(cli.TranscriptionError, "Format"):
            cli.validate_audio(file)

    def test_auto_save_utf8_and_refuse_overwrite(self):
        self.responses = [interaction(), {}]
        self.assertEqual(self.invoke(), 0)
        target = Path("output/Rapat satu_verbatim.txt")
        self.assertEqual(target.read_text(encoding="utf-8"), TEXT)
        self.assert_deleted()
        self.requests.clear()
        self.assertEqual(self.invoke(), 1)
        self.assertFalse(self.requests)

    def test_kamus_merge_and_limit(self):
        cli.KAMUS.write_text("  # catatan\n\n JakLingko \nGEN Z\njaklingko\nDucoin\n",
                             encoding="utf-8")
        self.responses = [interaction(), {}]
        self.assertEqual(self.invoke("--term", "Gen Z", "--term", "Unindra"), 0)
        config = json.loads(self.requests[2].content)["generation_config"]["transcription_config"]
        self.assertEqual(config["custom_vocabulary"], ["Gen Z", "Unindra", "JakLingko", "Ducoin"])
        with redirect_stderr(self.stderr):
            terms = cli.vocabulary([str(i) for i in range(1000)])
        self.assertEqual(len(terms), 1000)
        self.assertIn("1000", self.stderr.getvalue())

    @staticmethod
    def annotated():
        result = interaction(text="Halo, Dé. Iya?")
        result["steps"][0]["content"] = [{
            "type": "text", "text": "Halo, Dé. Iya?",
            "annotations": [
                {"type": "word_info", "text": text, "speaker": speaker,
                 "start_offset": start, "end_offset": end}
                for text, speaker, start, end in [
                    ("Halo,", "spk_0", "0s", "0.30s"),
                    ("Dé.", "spk_0", "0.30s", "1.125s"),
                    ("Iya?", "spk_1", "1.5s", "2s"),
                ]
            ],
        }]
        return result

    @patch.object(cli, "audio_parts", side_effect=lambda path, directory: [path])
    def test_dialogue_and_timestamp_exports(self, parts):
        self.responses = [self.annotated(), {}]
        self.assertEqual(self.invoke("--diarize", "--timestamps"), 0, self.stderr.getvalue())
        config = json.loads(self.requests[2].content)["generation_config"]["transcription_config"]
        self.assertEqual(config, {"mode": "verbatim", "language_codes": ["id-ID"],
                                  "diarization_mode": "speaker", "timestamp_granularities": ["word"]})
        self.assertEqual(self.stdout.getvalue(), "[spk:0] Halo, Dé.\n[spk:1] Iya?\n")
        self.assertEqual(Path("output/Rapat satu.srt").read_text(encoding="utf-8"),
                         "1\n00:00:00,000 --> 00:00:01,125\n[spk:0] Halo, Dé.\n\n"
                         "2\n00:00:01,500 --> 00:00:02,000\n[spk:1] Iya?\n\n")
        words = json.loads(Path("output/Rapat satu.json").read_text(encoding="utf-8"))["words"]
        self.assertEqual(words[1]["end_ms"], 1125)
        self.assert_deleted()

    def test_split_offsets_and_cleanup(self):
        def split(path, directory):
            files = [directory / name for name in ("1.wav", "2.wav")]
            for file in files:
                file.write_bytes(b"dummy")
            return files

        self.responses = [self.annotated(), {}, self.annotated(), {}]
        with patch.object(cli, "audio_parts", split):
            self.assertEqual(self.invoke("--diarize", "--timestamps", "-o", "hasil.txt"), 0,
                             self.stderr.getvalue())
        self.assertIn(cli.CHUNK_NOTE, Path("hasil.txt").read_text(encoding="utf-8"))
        self.assertIn("00:14:00,000", Path("hasil.srt").read_text(encoding="utf-8"))
        data = json.loads(Path("hasil.json").read_text(encoding="utf-8"))
        self.assertEqual(data["words"][3]["start_ms"], 840000)
        self.assertEqual(sum(r.method == "DELETE" for r in self.requests), 2)

    def test_timestamps_require_word_data(self):
        self.responses = [interaction(), {}]
        self.assertEqual(self.invoke("--timestamps"), 1)
        self.assertFalse(list(Path("output").iterdir()))
        self.assert_deleted()

    @patch("shutil.which", side_effect=["ffprobe", "ffprobe", None])
    @patch("subprocess.run", side_effect=[Mock(stdout="900"), Mock(stdout="901")])
    def test_diarization_cutoff(self, run, which):
        self.assertEqual(cli.audio_parts(self.audio, Path.cwd()), [self.audio])
        with self.assertRaisesRegex(cli.TranscriptionError, "ffmpeg"):
            cli.audio_parts(self.audio, Path.cwd())

    def http_error(self, status):
        return httpx2.Response(status, json={"error": {"code": status, "message": "private"}})

    def test_retry_503_then_success(self):
        self.responses = [self.http_error(503), interaction(), {}]
        self.assertEqual(self.invoke(), 0, self.stderr.getvalue())
        self.assertIn("HTTP 503", self.stderr.getvalue())
        self.assertIn("5 detik (1/3)", self.stderr.getvalue())
        self.assertEqual(self.stdout.getvalue(), TEXT + "\n")
        self.assertEqual(len(self.requests), 5)
        self.assert_deleted()

    def test_permanent_http_errors(self):
        for status in (400, 401, 403, 404):
            with self.subTest(status=status):
                self.requests.clear()
                self.responses = [self.http_error(status), {}]
                self.assertEqual(self.invoke(), 1)
                self.assertIn(f"HTTP {status}", self.stderr.getvalue())
                self.assertNotIn("mencoba ulang", self.stderr.getvalue())
                self.assertNotIn("private", self.stderr.getvalue())
                self.assertEqual(len(self.requests), 4)
                self.assert_deleted()

    def test_non_tty_progress(self):
        self.responses = [interaction("queued"), interaction(), {}]
        self.assertEqual(self.invoke("--background"), 0)
        log = self.stderr.getvalue()
        self.assertNotIn("\r", log)
        self.assertNotIn("[2/5]", log)
        for step in (1, 3, 4, 5):
            self.assertRegex(log, rf"\[\d+s\] \[{step}/5\]")
        self.assertIn("chunk 1/1", log)
        self.assertIn("latar belakang", log)
        self.assertEqual(self.stdout.getvalue(), TEXT + "\n")

    def test_failed_interaction_details(self):
        for status in ("failed", "cancelled"):
            with self.subTest(status=status):
                result = interaction(status)
                result["errors"] = [{"code": "BAD_AUDIO",
                                     "message": "Audio rusak. offline key=secret123"}]
                self.responses = [interaction("queued"), result, {}]
                self.assertEqual(self.invoke("--background"), 1)
                log = self.stderr.getvalue()
                self.assertIn(status, log)
                self.assertIn("BAD_AUDIO - Audio rusak.", log)
                self.assertNotIn("offline", log)
                self.assertNotIn("secret123", log)
                self.assert_deleted()

    def test_retry_limit(self):
        self.responses = [self.http_error(n) for n in (429, 500, 502, 504)] + [{}]
        with patch("time.sleep") as sleep:
            self.assertEqual(self.invoke(), 1)
            self.assertEqual(sleep.call_count, 50)
        self.assertIn("30 detik (3/3)", self.stderr.getvalue())
        self.assertIn("HTTP 504", self.stderr.getvalue())
        self.assert_deleted()

    def test_connection_retry_during_poll(self):
        self.responses = [interaction("queued"), httpx2.ConnectError("sensitive"),
                          interaction(), {}]
        self.assertEqual(self.invoke("--background"), 0, self.stderr.getvalue())
        self.assertIn("Koneksi terputus", self.stderr.getvalue())
        self.assertNotIn("sensitive", self.stderr.getvalue())
        self.assertEqual([r.method for r in self.requests[2:]], ["POST", "GET", "GET", "DELETE"])
        self.assert_deleted()

    def test_tty_interrupt_stops_spinner(self):
        self.stderr.isatty = lambda: True
        self.responses = [interaction("queued"), KeyboardInterrupt(), {}]
        self.assertEqual(self.invoke("--background"), 130)
        self.assertFalse(any(t.name == "transcribe-spinner" for t in cli.threading.enumerate()))
        self.assert_deleted()
