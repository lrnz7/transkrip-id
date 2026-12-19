"""Transkripsi rekaman berbahasa Indonesia melalui Gemini."""

import argparse
import shutil
import sys
import threading
from itertools import cycle
from pathlib import Path
from time import perf_counter

from dotenv import load_dotenv

from core import TranscriptionError, transcribe_audio, words_json


class Progress:
    """Keep one spinner active, with line-oriented output for redirected stderr."""

    def __init__(self):
        self.stream = sys.stderr
        self.tty = self.stream.isatty()
        self.started = perf_counter()
        self.label = None
        self.stop = threading.Event()
        self.thread = None

    def line(self, label):
        now = perf_counter()
        line = f"[{now - self.started:.0f}s] {label}"
        if self.tty:
            # Keep the spinner on a single physical line even in narrow shells.
            return line[:max(1, shutil.get_terminal_size().columns - 3)]
        return line

    def animate(self, label):
        for frame in cycle("|/-\\"):
            if self.stop.wait(0.15):
                return
            print(f"\r{self.line(label)} {frame}", end="", file=self.stream, flush=True)

    def finish(self):
        self.label = None
        if self.thread:
            self.stop.set()
            self.thread.join()
            self.thread = None
            print(file=self.stream, flush=True)

    def step(self, label):
        # Polls refresh redirected logs but keep the live spinner running.
        if self.label == label and (self.thread or perf_counter() - self.last_line < 2):
            return
        self.finish()
        self.label = label
        self.last_line = perf_counter()
        print(self.line(label), end="" if self.tty else "\n", file=self.stream, flush=True)
        if self.tty:
            self.stop.clear()
            self.thread = threading.Thread(target=self.animate, args=(label,),
                                           name="transcribe-spinner", daemon=True)
            self.thread.start()

    def __call__(self, event):
        stage = event["stage"]
        message = event["message"]
        if stage == "warning":
            self.finish()
            print(message, file=self.stream, flush=True)
        elif stage == "retry":
            self.finish()
            remaining = event["retry_wait"]
            if self.tty or remaining == event["retry_delay"]:
                msg = (f"{message}, mencoba ulang dalam {remaining} detik "
                       f"({event['retry_attempt']}/{event['retry_limit']})...")
                print(self.line(msg), end="\r" if self.tty and remaining > 1 else "\n",
                      file=self.stream, flush=True)
        elif stage != "complete":
            if event["chunk_index"] is not None:
                message += f" (chunk {event['chunk_index']}/{event['chunk_total']})"
            self.step(f"[{event['step']}/{event['total_steps']}] {message}")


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
    progress = Progress()
    try:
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
        result = transcribe_audio(
            args.audio, diarize=args.diarize, timestamps=args.timestamps,
            background=args.background, languages=args.language, terms=args.term or (),
            on_progress=progress,
        )
        progress.step("[5/5] Menyimpan hasil...")
        text = result["text"]
        contents = [text]
        if args.timestamps:
            contents.extend([result["srt"], words_json(result["words"])])
        for path, content in zip(targets, contents):
            with path.open("x", encoding="utf-8") as stream:
                stream.write(content)
        progress.finish()
        if not args.output:
            print(text, end="" if text.endswith("\n") else "\n")
        return 0
    except TranscriptionError as exc:
        error = f"Kesalahan: {exc}"
    except UnicodeEncodeError:
        error = "Terminal tidak mendukung teks ini. Gunakan -o untuk menyimpan UTF-8."
    except OSError as exc:
        error = f"Gagal mengakses berkas: {exc}"
    except KeyboardInterrupt:
        progress.finish()
        print("Transkripsi dihentikan.", file=sys.stderr)
        return 130
    finally:
        progress.finish()
    print(error, file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
