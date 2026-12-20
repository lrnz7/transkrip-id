"""Synchronous transcription engine. No CLI, terminal output, or result files."""

import json
import math
import os
import re
import shutil
import socket
import subprocess
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from itertools import groupby
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from google import genai
from google.genai import types

MODEL = "gemini-transcribe-1"
RETRY_DELAYS = (5, 15, 30)
MIME_TYPES = {
    ".m4a": "audio/m4a",
    ".mp4": "audio/mp4",
    ".aac": "audio/aac",
    ".ogg": "audio/ogg",
    ".opus": "audio/opus",
    ".mp3": "audio/mp3",
    ".wav": "audio/wav",
    ".flac": "audio/flac",
    ".webm": "audio/webm",
    ".aiff": "audio/aiff",
    ".mpeg": "audio/mpeg",
}
MAX_BYTES = 2_000_000_000
KAMUS = Path(__file__).with_name("kamus_slang.txt")
CHUNK_SECONDS = 14 * 60
CHUNK_NOTE = "Catatan: ID pembicara dapat berubah antarbagian."


class TranscriptionError(Exception):
    """An error safe to display without exposing request details."""


class TranscriptionCancelled(TranscriptionError):
    """The caller requested cancellation."""


STAGES = {
    "validate": (1, "Validasi file & kamus..."),
    "prepare": (2, "Mengecek durasi / memotong audio..."),
    "upload": (3, "Mengunggah audio & menunggu pemrosesan Gemini..."),
    "transcribe": (4, "Mentranskrip audio..."),
    "poll": (4, "Menunggu transkripsi latar belakang..."),
    "cleanup": (5, "Membersihkan file remote..."),
    "complete": (5, "Transkripsi selesai."),
}


class _Run:
    """Per-call progress and cancellation state, independent of other jobs."""

    def __init__(self, on_progress, cancel_event):
        self.started = perf_counter()
        self.callback = on_progress
        self.cancel_event = cancel_event
        self.chunk_index = None
        self.chunk_total = None
        self.stage = "validate"

    def check(self):
        if self.cancel_event is not None and self.cancel_event.is_set():
            raise TranscriptionCancelled("Transkripsi dihentikan.")

    def emit(self, stage, message=None, **extra):
        if stage in STAGES:
            self.stage = stage
        step, label = STAGES[self.stage]
        if self.callback is not None:
            event = {
                "stage": stage, "step": step, "total_steps": 5,
                "message": message or label,
                "chunk_index": self.chunk_index, "chunk_total": self.chunk_total,
                "elapsed_seconds": perf_counter() - self.started,
                **extra,
            }
            try:
                self.callback(event)
            except Exception:
                # A broken observer must never prevent deletion of a remote file.
                if self.stage != "cleanup":
                    raise TranscriptionError("Gagal melaporkan progres.") from None
        if self.stage != "cleanup":
            self.check()

    def wait(self, seconds):
        if self.cancel_event is None or self.stage == "cleanup":
            time.sleep(seconds)
        elif self.cancel_event.wait(seconds):
            self.check()

    def countdown(self, reason, attempt):
        delay = RETRY_DELAYS[attempt - 1]
        for remaining in range(delay, 0, -1):
            self.emit("retry", reason, retry_attempt=attempt, retry_wait=remaining,
                      retry_delay=delay, retry_limit=len(RETRY_DELAYS), operation=self.stage)
            self.wait(1)

    def poll(self, deadline, phase):
        self.wait(min(3, max(0, deadline - time.monotonic())))
        if time.monotonic() >= deadline:
            raise TranscriptionError(f"Batas waktu {phase} terlampaui.")


def vocabulary(terms, kamus_path, warn):
    try:
        lines = kamus_path.read_text(encoding="utf-8-sig").splitlines()
    except FileNotFoundError:
        lines = []
    except UnicodeDecodeError:
        raise TranscriptionError("Simpan kamus_slang.txt dengan encoding UTF-8.") from None

    unique = {}
    for entry in [*terms, *lines]:
        term = entry.strip()
        if term and not term.startswith("#"):
            unique.setdefault(term.casefold(), term)
            if len(unique) > 1000:
                warn("Peringatan: hanya 1000 istilah pertama yang digunakan.")
                break
    return list(unique.values())[:1000]


def probe_duration(path, directory):
    """Return seconds when ffprobe can determine them, otherwise None."""
    if not shutil.which("ffprobe"):
        return None
    try:
        # Raw AAC has no container duration. Bitrate estimates can miss the cutoff.
        if path.suffix.lower() == ".aac":
            with (directory / "durations").open("w+b") as packets:
                subprocess.run(
                    ["ffprobe", "-v", "error", "-select_streams", "a:0",
                     "-show_entries", "packet=duration_time", "-of", "csv=p=0",
                     str(path.resolve())],
                    stdout=packets, stderr=subprocess.PIPE, check=True, timeout=300,
                )
                packets.seek(0)
                duration = math.fsum(float(line) for line in packets if line.strip())
        else:
            probe = subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration",
                 "-of", "default=nw=1:nk=1", str(path.resolve())],
                capture_output=True, check=True, text=True, timeout=60,
            )
            duration = float(probe.stdout)
        if not math.isfinite(duration) or duration <= 0:
            raise ValueError
    except (ValueError, subprocess.SubprocessError, OSError):
        return None
    return duration


def audio_parts(path, directory, duration):
    if duration is None or duration <= 900:
        return [path]
    if not shutil.which("ffmpeg"):
        raise TranscriptionError("Pasang ffmpeg untuk diarization di atas 15 menit.")

    # One-second PCM packets keep every segment boundary on an exact second.
    try:
        subprocess.run([
            "ffmpeg", "-nostdin", "-v", "error", "-i", str(path.resolve()),
            "-map", "0:a:0", "-af", "aresample=16000,asetnsamples=n=16000:p=0,asetpts=N/SR/TB",
            "-ac", "1", "-c:a", "pcm_s16le", "-f", "segment",
            "-segment_time", str(CHUNK_SECONDS), "-reset_timestamps", "1",
            "part-%06d.wav",
        ], cwd=directory, check=True, capture_output=True)
    except (subprocess.SubprocessError, OSError):
        raise TranscriptionError("ffmpeg gagal membagi audio.") from None
    parts = sorted(directory.glob("part-*.wav"))
    if not parts:
        raise TranscriptionError("ffmpeg tidak menghasilkan potongan audio.")
    return parts


@dataclass
class Word:
    text: str
    speaker: str | None
    chunk: int
    start_ms: int | None = None
    end_ms: int | None = None


def milliseconds(value):
    try:
        seconds = float(value.removesuffix("s"))
        if seconds < 0:
            raise ValueError
        return round(seconds * 1000)
    except (AttributeError, ValueError, OverflowError):
        raise TranscriptionError("Waktu kata dari Gemini tidak valid.") from None


def extract_words(response, chunk, timestamps):
    words = []
    offset = (chunk - 1) * CHUNK_SECONDS * 1000
    for step in response.steps or []:
        if step.type != "model_output":
            continue
        for part in step.content or []:
            if part.type != "text":
                continue
            for info in part.annotations or []:
                if info.type != "word_info":
                    continue
                text = (info.text or "").strip()
                if not text and info.start_index is not None and info.end_index is not None:
                    data = part.text.encode("utf-8")
                    text = data[info.start_index:info.end_index].decode("utf-8").strip()
                if not text:
                    continue
                speaker = (info.speaker or "").removeprefix("spk_").removeprefix("spk:")
                word = Word(text, speaker or None, chunk)
                if timestamps:
                    word.start_ms = offset + milliseconds(info.start_offset)
                    word.end_ms = offset + milliseconds(info.end_offset)
                    if word.end_ms < word.start_ms:
                        raise TranscriptionError("Urutan waktu kata tidak valid.")
                words.append(word)
    if not words:
        raise TranscriptionError("Gemini tidak mengembalikan anotasi kata.")
    return words


def phrase(words, diarize):
    text = re.sub(r" +([.,!?;:])", r"\1", " ".join(w.text for w in words))
    return f"[spk:{words[0].speaker or '?'}] {text}" if diarize else text


def dialogue(words):
    if not any(w.speaker for w in words):
        raise TranscriptionError("Gemini tidak mengembalikan ID pembicara.")
    return [{"speaker": speaker, "text": phrase(list(turn), False), "chunk": words[0].chunk}
            for speaker, turn in groupby(words, key=lambda w: w.speaker)]


def srt_time(ms):
    hours, rest = divmod(ms, 3600000)
    minutes, rest = divmod(rest, 60000)
    seconds, millis = divmod(rest, 1000)
    return f"{hours:02}:{minutes:02}:{seconds:02},{millis:03}"


def subtitles(words, diarize):
    cues = []
    group = []

    def emit():
        start = group[0].start_ms
        end = max(start + 1, max(w.end_ms for w in group))
        cues.append(f"{len(cues)+1}\n{srt_time(start)} --> {srt_time(end)}\n"
                    f"{phrase(group, diarize)}\n\n")

    for word in words:
        if group and (word.chunk != group[0].chunk or word.speaker != group[0].speaker
                      or word.start_ms - group[-1].end_ms > 1000
                      or word.end_ms - group[0].start_ms > 6000 or len(group) >= 10):
            emit()
            group = []
        group.append(word)
    if group:
        emit()
    return "".join(cues)


def validate_audio(path: Path) -> str:
    if not path.is_file():
        raise TranscriptionError("Berkas audio tidak ditemukan atau bukan berkas biasa.")
    mime = MIME_TYPES.get(path.suffix.lower())
    if not mime:
        raise TranscriptionError(f"Format tidak didukung. Gunakan {', '.join(MIME_TYPES)}.")
    size = path.stat().st_size
    if not size:
        raise TranscriptionError("Berkas audio kosong.")
    if size > MAX_BYTES:
        raise TranscriptionError("Ukuran audio melebihi batas 2 GB.")
    return mime


def http_status(exc):
    for attr in ("status_code", "code"):
        value = getattr(exc, attr, None)
        if isinstance(value, int) and 100 <= value <= 599:
            return value
    return None


def transient_connection(exc):
    # The pinned SDK can use either httpx transport. Avoid importing either.
    return isinstance(exc, (ConnectionError, TimeoutError, socket.gaierror)) or any(
        (base.__module__.startswith("google.genai.") and base.__name__ == "APIConnectionError")
        or (base.__module__.split(".")[0] in {"httpx", "httpx2", "httpcore"}
            and base.__name__ in {"TimeoutException", "NetworkError", "RemoteProtocolError"})
        for base in type(exc).__mro__
    )


def _retry_budget():
    return iter(range(1, len(RETRY_DELAYS) + 1))


def _request(run, stage, operation, *, budget=None, **kwargs):
    if budget is None:
        budget = _retry_budget()
    while True:
        run.emit(stage)
        try:
            return operation(**kwargs)
        except Exception as exc:
            code = http_status(exc)
            if code in (429, 500, 502, 503, 504):
                reason = f"Server sibuk (HTTP {code})"
            elif code is None and transient_connection(exc):
                reason = "Koneksi terputus"
            else:
                raise
            attempt = next(budget, None)
            if attempt is None:
                raise
        run.countdown(reason, attempt)


def _safe_field(value, api_key):
    if not isinstance(value, (str, int)):
        return ""
    text = str(value)
    for key in (api_key, os.getenv("GEMINI_API_KEY"), os.getenv("GOOGLE_API_KEY")):
        if key and key.strip():
            text = text.replace(key.strip(), "[disamarkan]")
    text = " ".join(text.split())
    # Discard the rest of a diagnostic at a credential/header boundary.
    text = re.sub(r"(?i)\b(?:headers?|authorization|cookie|bearer|[\w-]*api[_-]?key|"
                  r"[\w-]*token|key|x-[\w-]+(?=\s*:))\b.*", "[disamarkan]", text)
    text = re.sub(r"(?i)\w+://\S+|AIza[\w-]+", "[disamarkan]", text)
    return "".join(c for c in text if c.isprintable())[:300]


def _errors(response):
    errors = getattr(response, "errors", None) or [getattr(response, "error", None)]
    for error in errors:
        if isinstance(error, dict):
            yield error.get("code"), error.get("message")
        else:
            yield getattr(error, "code", None), getattr(error, "message", None)


def _transient_job(response):
    if response.status != "failed":
        return False
    diagnostic = " ".join(f"{code} {msg}" for code, msg in _errors(response)).upper()
    diagnostic = re.sub(r"[_\s-]+", " ", diagnostic)
    if re.search(r"\b(BAD AUDIO|BAD REQUEST|INVALID|UNAUTHENTICATED|UNAUTHORIZED|AUTH|AUTHENTICATION|"
                 r"FORBIDDEN|PERMISSION|NOT FOUND|UNSUPPORTED|400|401|403|404)\b", diagnostic):
        return False
    return bool(re.search(r"\b(UNAVAILABLE|INTERNAL|RESOURCE EXHAUSTED|DEADLINE EXCEEDED|"
                          r"HIGH DEMAND|429|500|502|503|504)\b", diagnostic))


def _interaction_failure(response, api_key):
    message = f"Transkripsi tidak selesai (status: {_safe_field(response.status, api_key)})."
    for code, msg in list(_errors(response))[:3]:
        fields = (_safe_field(value, api_key) for value in (code, msg))
        detail = " - ".join(filter(None, fields))
        if detail:
            message += " " + detail
    return TranscriptionError(message)


def _interaction(client, audio_file, config, background, run, api_key):
    # Job failures and transport failures during submission share a single budget.
    # A failed GET, in contrast, only retries that GET on the existing job.
    budget = _retry_budget()
    deadline = None
    while True:
        response = _request(
            run, "transcribe", client.interactions.create, budget=budget,
            model=MODEL,
            input=[{"type": "audio", "uri": audio_file.uri, "mime_type": audio_file.mime_type}],
            generation_config={"transcription_config": config},
            **({"background": True} if background else {"store": False}),
        )
        if not background:
            break
        if deadline is None:
            deadline = time.monotonic() + 7200
        while response.status in ("queued", "in_progress"):
            run.emit("poll")
            run.poll(deadline, "transkripsi")
            response = _request(run, "poll", client.interactions.get, id=response.id)
        if not _transient_job(response):
            break
        attempt = next(budget, None)
        if attempt is None:
            break
        run.countdown("Tugas Gemini gagal sementara", attempt)
        if time.monotonic() >= deadline:
            raise TranscriptionError("Batas waktu transkripsi terlampaui.")

    if response.status != "completed":
        raise _interaction_failure(response, api_key)
    if not response.output_text or not response.output_text.strip():
        raise TranscriptionError("Transkrip kosong. Pastikan suara terdengar jelas.")
    return response


def _transcribe_chunk(client, path, mime, config, background, run, api_key):
    audio_file = _request(
        run, "upload", client.files.upload, file=str(path),
        config=types.UploadFileConfig(mime_type=mime, display_name=path.name),
    )
    name = audio_file.name
    try:
        run.check()
        deadline = time.monotonic() + 600
        while getattr(getattr(audio_file, "state", None), "name", None) == "PROCESSING":
            run.poll(deadline, "pemrosesan audio")
            audio_file = _request(run, "upload", client.files.get, name=name)
        if getattr(getattr(audio_file, "state", None), "name", None) == "FAILED":
            raise TranscriptionError("Gemini gagal memproses audio. Periksa isi berkas.")
        if not audio_file.uri or not audio_file.mime_type:
            raise TranscriptionError("Informasi audio dari Gemini tidak lengkap.")
        return _interaction(client, audio_file, config, background, run, api_key)
    finally:
        try:
            _request(run, "cleanup", client.files.delete, name=name)
        except Exception:
            run.emit("warning", "Peringatan: gagal menghapus berkas dari Gemini.")


def words_json(words):
    """Serialize the V2 word sidecar without including job metadata."""
    return json.dumps({"words": words}, ensure_ascii=False, indent=2) + "\n"


def _process_parts(client, parts, mime, config, background, run, key):
    texts, segments, words = [], [], []
    diarize = "diarization_mode" in config
    timestamps = "timestamp_granularities" in config
    for index, part in enumerate(parts, 1):
        run.chunk_index = index
        response = _transcribe_chunk(client, part, mime, config, background, run, key)
        run.check()
        text = response.output_text
        if diarize or timestamps:
            annotated = extract_words(response, index, timestamps)
            if diarize:
                turns = dialogue(annotated)
                segments.extend(turns)
                text = "\n".join(f"[spk:{t['speaker'] or '?'}] {t['text']}" for t in turns)
            if timestamps:
                words.extend(annotated)
        if len(parts) > 1:
            text = f"[Bagian {index}]\n{text}"
        texts.append(text)

    if len(parts) > 1:
        texts.insert(0, CHUNK_NOTE)
    return {
        "text": "\n\n".join(texts),
        "segments": segments,
        "words": [asdict(word) for word in words],
        "srt": subtitles(words, diarize) if timestamps else None,
    }


def transcribe_audio(
    audio_path: str | Path, *, diarize: bool = False, timestamps: bool = False,
    background: bool = False, kamus_path: str | Path | None = None,
    languages: Iterable[str] = (), terms: Iterable[str] = (), api_key: str | None = None,
    on_progress: Callable[[dict], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> dict:
    """Return a JSON-compatible transcript without writing output files.

    Uses the supplied key or the GEMINI_API_KEY / GOOGLE_API_KEY environment.
    Callbacks run synchronously. Cancellation interrupts waits and takes effect
    between blocking operations, with remote cleanup before returning control.
    """
    run = _Run(on_progress, cancel_event)
    run.check()
    run.emit("validate")
    path = Path(audio_path)
    key = ((api_key or "").strip() or os.getenv("GEMINI_API_KEY", "").strip()
           or os.getenv("GOOGLE_API_KEY", "").strip())
    try:
        mime = validate_audio(path)
        if not key:
            raise TranscriptionError("Atur GEMINI_API_KEY atau GOOGLE_API_KEY terlebih dahulu.")
        dictionary = KAMUS if kamus_path is None else Path(kamus_path)
        vocab = vocabulary(terms, dictionary, lambda msg: run.emit("warning", msg))
        config = {"mode": "verbatim", "language_codes": ["id-ID", *languages]}
        if vocab:
            config["custom_vocabulary"] = vocab
        if diarize:
            config["diarization_mode"] = "speaker"
            run.emit("prepare")
        if timestamps:
            config["timestamp_granularities"] = ["word"]

        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            duration = probe_duration(path, directory)
            run.check()
            if diarize and duration is None:
                run.emit("warning", "Peringatan: durasi tidak diketahui, pastikan maksimal 15 menit.")
            parts = audio_parts(path, directory, duration) if diarize else [path]
            run.chunk_total = len(parts)
            run.check()
            # Disable nested SDK retries so the engine owns the full backoff budget.
            options = {"api_version": "v1beta", "retry_options": {"attempts": 1}}
            with genai.Client(api_key=key, http_options=options) as client:
                part_mime = mime if parts[0] == path else "audio/wav"
                result = _process_parts(client, parts, part_mime, config, background, run, key)
    except TranscriptionError:
        raise
    except OSError as exc:
        if transient_connection(exc):
            raise TranscriptionError("Koneksi ke Gemini gagal.") from None
        raise TranscriptionError("Gagal mengakses berkas audio, kamus, atau folder sementara.") from None
    except Exception as exc:
        # Suppress the original exception chain: SDK errors may contain request secrets.
        code = http_status(exc)
        detail = f"HTTP {code}" if code else "koneksi atau pemrosesan"
        raise TranscriptionError(
            f"Permintaan Gemini gagal ({detail}). Periksa koneksi, kunci API, dan kuota."
        ) from None

    result["metadata"] = {
        "filename": _safe_field(path.name, key),
        "duration_seconds": duration,
        "chunk_count": len(parts),
        "model": MODEL,
        "options": {
            "mode": "verbatim", "diarize": diarize, "timestamps": timestamps,
            "background": background, "vocabulary_count": len(vocab),
            "language_codes": [_safe_field(lang, key) for lang in config["language_codes"]],
        },
        "elapsed_seconds": perf_counter() - run.started,
    }
    run.emit("complete")
    return result
