"""Single-process worker pool and durable local job history."""

import json
import logging
import os
import re
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import core

ACTIVE = {"queued", "processing"}
FIELDS = "job_id, filename, status, created_at, updated_at, progress, error"
PROGRESS_FIELDS = (
    "stage", "step", "total_steps", "message", "chunk_index", "chunk_total",
    "elapsed_seconds", "retry_attempt", "retry_wait", "retry_delay", "retry_limit", "operation",
)


def now():
    return datetime.now(timezone.utc).isoformat()


class JobConflict(Exception):
    """The requested change is incompatible with the current job status."""


class JobNotFound(Exception):
    """Unknown or deleted job."""


class Jobs:
    def __init__(self, directory: Path, workers=2):
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.uploads = directory / "uploads"
        self.uploads.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.database = directory / "jobs.db"
        keys = ("GEMINI_API_KEY", "GOOGLE_API_KEY", "API_AUTH_TOKEN")
        self.secrets = [secret for name in keys if (secret := os.getenv(name, "").strip())]
        self.lock = threading.Lock()
        self.active = {}
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("""CREATE TABLE IF NOT EXISTS jobs (
                job_id TEXT PRIMARY KEY, filename TEXT NOT NULL, status TEXT NOT NULL,
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                progress TEXT, error TEXT, result TEXT
            )""")
            db.execute("CREATE INDEX IF NOT EXISTS recent ON jobs(created_at DESC)")
            db.execute("""UPDATE jobs SET status='failed', updated_at=?, error=?
                          WHERE status IN ('queued', 'processing')""",
                       (now(), "Server berhenti sebelum transkripsi selesai. Unggah ulang audio."))
        # Only generated names, including uploads interrupted before INSERT.
        for path in self.uploads.iterdir():
            if re.fullmatch(r"[a-f0-9]{32}\.[a-z0-9]+", path.name):
                path.unlink(missing_ok=True)
        self.pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="transkripsi")

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.database, timeout=15)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def close(self):
        with self.lock:
            for event in self.active.values():
                event.set()
        self.pool.shutdown(wait=True)

    def path(self, job_id, filename):
        return self.uploads / (job_id + Path(filename).suffix.lower())

    def redact(self, text):
        for prefix in (str(self.uploads), self.uploads.as_posix(), "data/uploads", "data\\uploads"):
            if prefix in text:
                text = re.sub(re.escape(prefix) + r"(?:[/\\][^\s]+)?", "[disamarkan]", text)
        for secret in self.secrets:
            text = text.replace(secret, "[disamarkan]")
        return text

    def _clean_result(self, value):
        if isinstance(value, str):
            return self.redact(value)
        if isinstance(value, list):
            return [self._clean_result(item) for item in value]
        if isinstance(value, dict):
            return {k: self._clean_result(v) for k, v in value.items()}
        return value

    def _progress(self, job_id, event):
        progress = {k: event[k] for k in PROGRESS_FIELDS if k in event}
        with self.connect() as db:
            db.execute("UPDATE jobs SET progress=?, updated_at=? WHERE job_id=?",
                       (json.dumps(self._clean_result(progress)), now(), job_id))

    def submit(self, job_id, filename, options):
        event = threading.Event()
        timestamp = now()
        with self.lock:
            with self.connect() as db:
                db.execute("""INSERT INTO jobs(job_id, filename, status, created_at, updated_at)
                              VALUES (?, ?, 'queued', ?, ?)""",
                           (job_id, filename, timestamp, timestamp))
            self.active[job_id] = event
            try:
                self.pool.submit(self._worker, job_id, filename, options, event)
            except RuntimeError:
                self._finish(job_id, filename, "failed", error="Pekerja tidak tersedia.")
                raise

    def _worker(self, job_id, filename, options, event):
        result = error = None
        try:
            with self.lock:
                if job_id not in self.active:  # Cancelled and possibly deleted while queued.
                    return
                with self.connect() as db:
                    db.execute("UPDATE jobs SET status='processing', updated_at=? WHERE job_id=?",
                               (now(), job_id))
            payload = core.transcribe_audio(
                self.path(job_id, filename), **options, cancel_event=event,
                on_progress=lambda progress: self._progress(job_id, progress),
            )
            payload["metadata"]["filename"] = filename
            result = json.dumps(self._clean_result(payload), ensure_ascii=False, allow_nan=False)
            status = "completed"
        except core.TranscriptionCancelled:
            status = "cancelled"
        except core.TranscriptionError as exc:
            status = "failed"
            error = self.redact(str(exc))
            error = re.sub(r"(?i)https?://\S+|\b(?:authorization|headers?|bearer|cookie)\b.*",
                           "[disamarkan]", error)[:500]
        except Exception:
            status = "failed"
            error = "Transkripsi gagal karena kesalahan internal."
        with self.lock:
            # Serialize the final commit with cancellation, even if the SDK returned late.
            if event.is_set():
                status, result, error = "cancelled", None, None
            self._finish(job_id, filename, status, result, error)

    def _finish(self, job_id, filename, status, result=None, error=None):
        try:
            self.path(job_id, filename).unlink(missing_ok=True)
        except OSError:
            logging.warning("Gagal menghapus unggahan untuk tugas %s.", job_id)
        with self.connect() as db:
            db.execute("""UPDATE jobs SET status=?, result=?, error=?, updated_at=?
                          WHERE job_id=?""", (status, result, error, now(), job_id))
        del self.active[job_id]

    @staticmethod
    def _summary(row):
        job = dict(row)
        job["progress"] = json.loads(job["progress"]) if job["progress"] else None
        return job

    def recent(self, limit):
        with self.connect() as db:
            rows = db.execute(f"SELECT {FIELDS} FROM jobs ORDER BY created_at DESC, rowid DESC LIMIT ?",
                              (limit,))
            return [self._summary(row) for row in rows]

    def get(self, job_id, *, result=False):
        fields = "status, result" if result else FIELDS
        with self.connect() as db:
            row = db.execute(f"SELECT {fields} FROM jobs WHERE job_id=?", (job_id,)).fetchone()
        if row is None:
            raise JobNotFound
        if result:
            if row["status"] != "completed":
                raise JobConflict("Hasil belum tersedia.")
            return json.loads(row["result"])
        return self._summary(row)

    def cancel(self, job_id):
        with self.lock:
            job = self.get(job_id)
            if job["status"] not in ACTIVE:
                raise JobConflict("Tugas sudah selesai.")
            self.active[job_id].set()
            if job["status"] == "queued":
                self._finish(job_id, job["filename"], "cancelled")
                return "cancelled"
            return "cancelling"

    def delete(self, job_id):
        with self.lock:
            job = self.get(job_id)
            if job["status"] in ACTIVE:
                raise JobConflict("Batalkan tugas dan tunggu sampai berhenti.")
            self.path(job_id, job["filename"]).unlink(missing_ok=True)
            with self.connect() as db:
                db.execute("DELETE FROM jobs WHERE job_id=?", (job_id,))
