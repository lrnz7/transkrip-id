"""Offline API integration tests using temporary databases and a stub engine."""

import os
import sqlite3
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

try:
    from fastapi.testclient import TestClient
except ModuleNotFoundError as exc:
    if exc.name != "fastapi":
        raise
    raise unittest.SkipTest("Pasang requirements-api.txt untuk menguji API.") from None

import api
import core

TEXT = "Halo, Dé."
SRT = "1\n00:00:00,000 --> 00:00:01,000\nHalo, Dé.\n\n"
PROGRESS = {
    "stage": "retry", "step": 4, "total_steps": 5, "message": "Server sibuk",
    "chunk_index": 1, "chunk_total": 2, "elapsed_seconds": 8.5,
    "retry_attempt": 1, "retry_wait": 5,
}


def result():
    return {"text": TEXT, "segments": [], "words": [], "srt": SRT,
            "metadata": {"filename": "temporary.aac", "chunk_count": 1}}


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {
            "API_AUTH_TOKEN": "", "CORS_ORIGINS": "http://localhost:9000, https://client.test",
            "GEMINI_API_KEY": "fake-gemini", "GOOGLE_API_KEY": "fake-google",
        }))
        self.engine = self.enterContext(patch.object(core, "transcribe_audio",
                                                     side_effect=lambda *a, **k: result()))

    def client(self):
        return TestClient(api.create_app(self.root, workers=1))

    def submit(self, client, name="Kuliah Dé.AAC", **options):
        response = client.post("/jobs", files={"file": (name, b"audio")}, data=options)
        self.assertEqual(response.status_code, 202, response.text)
        self.assertEqual(response.json()["status"], "queued")
        return response.json()["job_id"]

    def poll(self, client, job_id, status):
        end = time.monotonic() + 5
        while time.monotonic() < end:
            response = client.get(f"/jobs/{job_id}")
            self.assertEqual(response.status_code, 200)
            job = response.json()
            if job["status"] == status:
                return job
            time.sleep(0.01)
        self.fail(f"Expected {status}, received {job}")

    def test_dev_defaults_and_missing_srt(self):
        del os.environ["CORS_ORIGINS"]
        del os.environ["API_AUTH_TOKEN"]
        self.engine.side_effect = None
        self.engine.return_value = dict(result(), srt=None)
        with self.assertLogs(level="WARNING") as logs, self.client() as c:
            job_id = self.submit(c)
            self.poll(c, job_id, "completed")
            self.assertEqual(c.get(f"/jobs/{job_id}/result?format=srt").status_code, 409)
            self.assertEqual(c.get("/jobs/unknown").status_code, 404)
        self.assertIn("API_AUTH_TOKEN", str(logs.output))
        self.assertIn("CORS_ORIGINS=*", str(logs.output))

    def test_health_auth_and_cors(self):
        os.environ["API_AUTH_TOKEN"] = "local-test"
        with self.client() as c:
            self.assertEqual(c.get("/health").json(), {"status": "ok"})
            for method, path in [("GET", ""), ("POST", ""), ("GET", "/abc"),
                                 ("GET", "/abc/result"), ("POST", "/abc/cancel"), ("DELETE", "/abc")]:
                self.assertEqual(c.request(method, "/jobs" + path).status_code, 401)
            self.assertEqual(c.get("/jobs", headers={"X-API-Key": "wrong"}).status_code, 401)
            c.headers["X-API-Key"] = "local-test"
            self.assertEqual(c.get("/jobs").json(), [])
            self.poll(c, self.submit(c), "completed")
            allowed = c.get("/jobs", headers={"Origin": "https://client.test"})
            self.assertEqual(allowed.headers["access-control-allow-origin"], "https://client.test")
            other = c.get("/jobs", headers={"Origin": "https://other.test"})
            self.assertNotIn("access-control-allow-origin", other.headers)

    def test_job_progress_downloads_restart_and_delete(self):
        ready, release = threading.Event(), threading.Event()

        def transcribe(path, *, on_progress, **kwargs):
            on_progress(PROGRESS)
            ready.set()
            release.wait(5)
            return result()

        self.engine.side_effect = transcribe
        with self.client() as c:
            job_id = self.submit(c, r"C:\fakepath\Kuliah Dé.AAC", diarize="true",
                                 timestamps="true", background="true",
                                 terms=["Gen Z", "Ducoin"], languages="en-US,ja-JP")
            url = f"/jobs/{job_id}"
            try:
                self.assertTrue(ready.wait(3))
                path = self.engine.call_args.args[0]
                self.assertEqual(path.parent, self.root / "uploads")
                self.assertEqual(path.read_bytes(), b"audio")
                options = self.engine.call_args.kwargs
                for key in ("diarize", "timestamps", "background"):
                    self.assertIs(options[key], True)
                self.assertEqual(options["terms"], ["Gen Z", "Ducoin"])
                self.assertEqual(options["languages"], ["en-US", "ja-JP"])
                live = self.poll(c, job_id, "processing")
                self.assertEqual(live["progress"], PROGRESS)
                self.assertEqual(live["filename"], "Kuliah Dé.AAC")
                self.assertEqual(c.get(url + "/result").status_code, 409)
                self.assertEqual(c.delete(url).status_code, 409)
                self.assertEqual(c.get("/health").status_code, 200)
            finally:
                release.set()
            self.poll(c, job_id, "completed")
            self.assertFalse(path.exists())
        with self.client() as c:
            payload = c.get(url + "/result")
            self.assertEqual(payload.status_code, 200)
            expected = result()
            expected["metadata"]["filename"] = "Kuliah Dé.AAC"
            self.assertEqual(payload.json(), expected)
            self.assertNotIn(str(self.root), payload.text)
            for fmt, value in [("txt", TEXT), ("srt", SRT)]:
                download = c.get(url + "/result?format=" + fmt)
                self.assertEqual(download.content, value.encode("utf-8"))
                self.assertIn("attachment", download.headers["content-disposition"])
                self.assertIn("utf-8", download.headers["content-type"])
            newer = self.submit(c, "recent.opus")
            self.poll(c, newer, "completed")
            recent = c.get("/jobs?limit=1").json()
            self.assertEqual([j["job_id"] for j in recent], [newer])
            self.assertIn("created_at", recent[0])
            self.assertNotIn("result", recent[0])
            self.assertEqual(c.post(url + "/cancel").status_code, 409)
            path.write_bytes(b"leftover")
            self.assertEqual(c.delete(url).status_code, 204)
            self.assertFalse(path.exists())
            self.assertEqual(c.get(url).status_code, 404)

    def test_cancel_queued_and_processing(self):
        started = threading.Event()

        def wait_for_cancel(path, *, cancel_event, **kwargs):
            started.set()
            if cancel_event.wait(5):
                raise core.TranscriptionCancelled()
            return result()

        self.engine.side_effect = wait_for_cancel
        with self.client() as c:
            active = self.submit(c)
            self.assertTrue(started.wait(3))
            queued = self.submit(c)
            for job_id in [queued, active]:
                url = f"/jobs/{job_id}"
                self.assertEqual(c.post(url + "/cancel").status_code, 202)
                self.poll(c, job_id, "cancelled")
                self.assertEqual(c.get(url + "/result").status_code, 409)
                self.assertEqual(c.delete(url).status_code, 204)
            self.assertTrue(self.engine.call_args.kwargs["cancel_event"].is_set())
            self.assertEqual(self.engine.call_count, 1)
            self.assertEqual(list((self.root / "uploads").iterdir()), [])

    def test_mp4_voice_memo_upload(self):
        def transcribe(path, **kwargs):
            return dict(result(), text=core.validate_audio(path))

        self.engine.side_effect = transcribe
        with self.client() as c:
            job_id = self.submit(c, "Memo Suara.MP4")
            job = self.poll(c, job_id, "completed")
            self.assertEqual(job["filename"], "Memo Suara.MP4")
            self.assertEqual(c.get(f"/jobs/{job_id}/result").json()["text"], "audio/mp4")
            self.assertFalse(self.engine.call_args.args[0].exists())

    def test_invalid_uploads(self):
        with self.client() as c, patch.object(core, "MAX_BYTES", 4):
            for name, body, status in [("a.exe", b"abc", 400), ("a.aac", b"", 400),
                                       ("a.m4a", b"12345", 413)]:
                response = c.post("/jobs", files={"file": (name, body)})
                self.assertEqual(response.status_code, status)
            self.assertEqual(c.get("/jobs").json(), [])
            self.assertEqual(list((self.root / "uploads").iterdir()), [])
            self.engine.assert_not_called()

    def test_failure_cleanup_and_redaction(self):
        def fail(path, *, on_progress, **kwargs):
            on_progress(dict(PROGRESS, message=f"fake-google {path}"))
            raise core.TranscriptionError(f"Audio rusak. fake-gemini {path}")

        self.engine.side_effect = fail
        with self.client() as c:
            job = self.poll(c, self.submit(c), "failed")
            self.assertIn("Audio rusak", job["error"])
            for secret in ("fake-google", "fake-gemini", str(self.root)):
                self.assertNotIn(secret, str(job))
            self.assertFalse(self.engine.call_args.args[0].exists())
            self.engine.side_effect = RuntimeError("sensitive")
            failed = self.poll(c, self.submit(c), "failed")
            self.assertNotIn("sensitive", failed["error"])
            self.assertEqual(list((self.root / "uploads").iterdir()), [])

    def test_restart_recovers_interrupted_job(self):
        with self.client() as c:
            job_id = self.submit(c)
            self.poll(c, job_id, "completed")
        path = self.engine.call_args.args[0]
        path.write_bytes(b"abandoned")
        with sqlite3.connect(self.root / "jobs.db") as db:
            db.execute("UPDATE jobs SET status='processing', result=NULL")
        db.close()
        with self.client() as c:
            self.poll(c, job_id, "failed")
            self.assertFalse(path.exists())
            self.assertEqual(self.engine.call_count, 1)
