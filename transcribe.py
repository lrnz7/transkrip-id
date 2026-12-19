"""Transkripsi rekaman berbahasa Indonesia melalui Gemini."""

import argparse
import os
import sys
import time
from pathlib import Path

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
               background: bool = False) -> str:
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
        return response.output_text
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
                         help="Simpan ke berkas teks baru (UTF-8)")
    options.add_argument("--background", action="store_true",
                         help="Tunggu proses latar belakang untuk rekaman panjang")
    options.add_argument("--language", action="append", default=[], metavar="KODE",
                         help="Tambahkan bahasa selain id-ID, misalnya en-US (boleh diulang)")
    options.add_argument("--term", action="append", metavar="ISTILAH",
                         help="Bantu pengenalan nama atau slang (boleh diulang)")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    try:
        mime = validate_audio(args.audio)
        if args.output and args.output.exists():
            raise TranscriptionError("Berkas tujuan sudah ada. Pilih nama lain.")
        if args.output and not args.output.parent.is_dir():
            raise TranscriptionError("Folder tujuan tidak ditemukan.")
        load_dotenv(Path(__file__).with_name(".env"))
        api_key = (os.getenv("GEMINI_API_KEY", "").strip()
                   or os.getenv("GOOGLE_API_KEY", "").strip())
        if not api_key:
            raise TranscriptionError("Atur GEMINI_API_KEY atau GOOGLE_API_KEY terlebih dahulu.")

        config = {"mode": "verbatim", "language_codes": ["id-ID", *args.language]}
        if args.term:
            config["custom_vocabulary"] = args.term

        try:
            with genai.Client(api_key=api_key, http_options={"api_version": "v1beta"}) as client:
                text = transcribe(client, args.audio, mime, config, args.background)
        except TranscriptionError:
            raise
        except Exception as exc:
            # Transport errors can include URLs, credentials or recording metadata.
            code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
            detail = f"HTTP {code}" if isinstance(code, int) else type(exc).__name__
            raise TranscriptionError(
                f"Permintaan Gemini gagal ({detail}). Periksa koneksi, kunci API, dan kuota."
            ) from exc

        if args.output:
            with args.output.open("x", encoding="utf-8") as output:
                output.write(text)
        else:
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