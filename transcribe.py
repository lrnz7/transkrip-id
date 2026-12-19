"""Transkripsi rekaman berbahasa Indonesia melalui Gemini."""

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from itertools import groupby
from pathlib import Path
from tempfile import TemporaryDirectory

from dotenv import load_dotenv
from google import genai
from google.genai import types

MIME_TYPES = {
    ".m4a": "audio/m4a",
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


class TranscriptionError(Exception):
    """An error safe to display without exposing request details."""


KAMUS = Path(__file__).with_name("kamus_slang.txt")
CHUNK_SECONDS = 14 * 60
CHUNK_NOTE = "Catatan: ID pembicara dapat berubah antarbagian."


def vocabulary(terms):
    try:
        lines = KAMUS.read_text(encoding="utf-8-sig").splitlines()
    except FileNotFoundError:
        lines = []
    except UnicodeDecodeError as exc:
        raise TranscriptionError("Simpan kamus_slang.txt dengan encoding UTF-8.") from exc

    unique = {}
    for entry in [*terms, *lines]:
        term = entry.strip()
        if term and not term.startswith("#"):
            unique.setdefault(term.casefold(), term)
            if len(unique) > 1000:
                print("Peringatan: hanya 1000 istilah pertama yang digunakan.", file=sys.stderr)
                break
    return list(unique.values())[:1000]


def audio_parts(path, directory):
    if not shutil.which("ffprobe"):
        print("Peringatan: tanpa ffprobe, pastikan durasi maksimal 15 menit.", file=sys.stderr)
        return [path]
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
        print("Peringatan: durasi tidak diketahui, pastikan maksimal 15 menit.", file=sys.stderr)
        return [path]
    if duration <= 900:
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
    except (subprocess.SubprocessError, OSError) as exc:
        raise TranscriptionError("ffmpeg gagal membagi audio.") from exc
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
    except (AttributeError, ValueError, OverflowError) as exc:
        raise TranscriptionError("Waktu kata dari Gemini tidak valid.") from exc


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
    return "\n".join(phrase(list(turn), True)
                     for _, turn in groupby(words, key=lambda w: w.speaker))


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
        raise TranscriptionError(f"Berkas audio tidak ditemukan atau bukan berkas biasa: {path}")
    mime = MIME_TYPES.get(path.suffix.lower())
    if not mime:
        raise TranscriptionError(f"Format tidak didukung. Gunakan {', '.join(MIME_TYPES)}.")
    size = path.stat().st_size
    if not size:
        raise TranscriptionError("Berkas audio kosong.")
    if size > MAX_BYTES:
        raise TranscriptionError("Ukuran audio melebihi batas 2 GB.")
    return mime


def wait_for_poll(deadline: float, phase: str) -> None:
    time.sleep(min(3, max(0, deadline - time.monotonic())))
    if time.monotonic() >= deadline:
        raise TranscriptionError(f"Batas waktu {phase} terlampaui.")


def transcribe(client, path: Path, mime_type: str, transcription_config: dict,
               background: bool = False):
    audio_file = client.files.upload(
        file=str(path),
        config=types.UploadFileConfig(mime_type=mime_type, display_name=path.name),
    )
    name = audio_file.name
    try:
        deadline = time.monotonic() + 600
        while getattr(getattr(audio_file, "state", None), "name", None) == "PROCESSING":
            wait_for_poll(deadline, "pemrosesan audio")
            audio_file = client.files.get(name=name)
        if getattr(getattr(audio_file, "state", None), "name", None) == "FAILED":
            raise TranscriptionError("Gemini gagal memproses audio. Periksa isi berkas.")
        if not audio_file.uri or not audio_file.mime_type:
            raise TranscriptionError("Informasi audio dari Gemini tidak lengkap.")

        options = {"background": True} if background else {"store": False}
        response = client.interactions.create(
            model="gemini-transcribe-1",
            input=[{
                "type": "audio",
                "uri": audio_file.uri,
                "mime_type": audio_file.mime_type,
            }],
            generation_config={"transcription_config": transcription_config},
            **options,
        )
        if background:
            deadline = time.monotonic() + 7200
            while response.status in ("queued", "in_progress"):
                wait_for_poll(deadline, "transkripsi")
                response = client.interactions.get(id=response.id)
        if response.status != "completed":
            raise TranscriptionError(f"Transkripsi tidak selesai (status: {response.status}).")
        if not response.output_text or not response.output_text.strip():
            raise TranscriptionError("Transkrip kosong. Pastikan suara terdengar jelas.")
        return response
    finally:
        # Keep the original name even when a later files.get fails.
        try:
            client.files.delete(name=name)
        except Exception:
            print(f"Peringatan: gagal menghapus {name} dari Gemini.", file=sys.stderr)


class IndonesianParser(argparse.ArgumentParser):
    def format_help(self):
        return super().format_help().replace("usage:", "Penggunaan:", 1)

    def error(self, message):
        self.exit(2, f"Argumen tidak sesuai. Jalankan {self.prog} --help untuk melihat contoh penggunaan.\n")


def parse_args(argv):
    parser = IndonesianParser(
        description=__doc__, add_help=False,
        usage="%(prog)s [opsi] AUDIO", allow_abbrev=False,
        epilog="Contoh: %(prog)s rekaman.m4a --language en-US -o rapat.txt",
    )
    inputs = parser.add_argument_group("Masukan")
    inputs.add_argument("audio", type=Path, metavar="AUDIO", help="Berkas rekaman")
    options = parser.add_argument_group("Opsi")
    options.add_argument("-h", "--help", action="help", help="Tampilkan bantuan")
    options.add_argument("-o", "--output", type=Path, metavar="BERKAS",
                         help="Tujuan UTF-8 (bawaan: output/<stem>_verbatim.txt)")
    options.add_argument("--diarize", action="store_true",
                         help="Kelompokkan dialog per pembicara (ffmpeg untuk >15 menit)")
    options.add_argument("--timestamps", action="store_true",
                         help="Simpan juga subtitel SRT dan waktu kata JSON")
    options.add_argument("--background", action="store_true",
                         help="Tunggu proses latar belakang untuk rekaman panjang")
    options.add_argument("--language", action="append", default=[], metavar="KODE",
                         help="Tambahkan bahasa selain id-ID, misalnya en-US (boleh diulang)")
    options.add_argument("--term", action="append", metavar="ISTILAH",
                         help="Prioritaskan istilah untuk transkripsi ini (boleh diulang)")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    try:
        mime = validate_audio(args.audio)
        base = Path("output") / args.audio.stem
        output = args.output or base.with_name(base.name + "_verbatim.txt")
        if args.output:
            base = output.with_suffix("")
        else:
            output.parent.mkdir(exist_ok=True)
        targets = [output]
        if args.timestamps:
            targets.extend([Path(f"{base}.srt"), Path(f"{base}.json")])
        if len(set(targets)) != len(targets) or any(p.exists() for p in targets):
            raise TranscriptionError("Berkas tujuan sudah ada atau bentrok. Pilih nama lain.")
        if not output.parent.is_dir():
            raise TranscriptionError("Folder tujuan tidak ditemukan.")
        load_dotenv(Path(__file__).with_name(".env"))
        api_key = (os.getenv("GEMINI_API_KEY", "").strip()
                   or os.getenv("GOOGLE_API_KEY", "").strip())
        if not api_key:
            raise TranscriptionError("Atur GEMINI_API_KEY atau GOOGLE_API_KEY terlebih dahulu.")

        config = {"mode": "verbatim", "language_codes": ["id-ID", *args.language]}
        terms = vocabulary(args.term or [])
        if terms:
            config["custom_vocabulary"] = terms
        if args.diarize:
            config["diarization_mode"] = "speaker"
        if args.timestamps:
            config["timestamp_granularities"] = ["word"]

        texts, words = [], []
        try:
            with TemporaryDirectory() as tmp, genai.Client(
                api_key=api_key, http_options={"api_version": "v1beta"}
            ) as client:
                parts = audio_parts(args.audio, Path(tmp)) if args.diarize else [args.audio]
                for index, path in enumerate(parts, 1):
                    response = transcribe(client, path, mime if path == args.audio else "audio/wav",
                                          config, args.background)
                    text = response.output_text
                    if args.diarize or args.timestamps:
                        annotated = extract_words(response, index, args.timestamps)
                        if args.diarize:
                            text = dialogue(annotated)
                        words.extend(annotated)
                    if len(parts) > 1:
                        text = f"[Bagian {index}]\n{text}"
                    texts.append(text)
        except TranscriptionError:
            raise
        except Exception as exc:
            # Transport errors can include URLs, credentials or recording metadata.
            code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
            detail = f"HTTP {code}" if isinstance(code, int) else type(exc).__name__
            raise TranscriptionError(
                f"Permintaan Gemini gagal ({detail}). Periksa koneksi, kunci API, dan kuota."
            ) from exc

        text = "\n\n".join(texts)
        if len(parts) > 1:
            text = CHUNK_NOTE + "\n\n" + text
        contents = [text]
        if args.timestamps:
            contents.extend([subtitles(words, args.diarize),
                             json.dumps({"words": [asdict(w) for w in words]},
                                        ensure_ascii=False, indent=2) + "\n"])
        for path, content in zip(targets, contents):
            with path.open("x", encoding="utf-8") as stream:
                stream.write(content)
        if not args.output:
            print(text, end="" if text.endswith("\n") else "\n")
        return 0
    except TranscriptionError as exc:
        print(f"Kesalahan: {exc}", file=sys.stderr)
        return 1
    except UnicodeEncodeError:
        print("Terminal tidak mendukung teks ini. Gunakan -o untuk menyimpan UTF-8.", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Gagal mengakses berkas: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Transkripsi dihentikan.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
