# transkrip-id V2.1 — Transkripsi rekaman bahasa Indonesia

Gunakan Python 3.11 atau lebih baru. Jalankan perintah berikut dari folder
utama repositori, tempat `transcribe.py` berada. SDK yang digunakan adalah
`google-genai==3.12.0`.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Di PowerShell, ganti perintah `source` dengan `.\.venv\Scripts\Activate.ps1`.

Atur `GEMINI_API_KEY` atau `GOOGLE_API_KEY` di lingkungan proses atau di berkas
`.env` di samping `transcribe.py`. Nilai lingkungan mengalahkan nilai dengan nama
yang sama di berkas. Jika keduanya tersedia, alat ini memilih `GEMINI_API_KEY`.
Jangan masukkan kunci, rekaman, atau transkrip pribadi ke Git.

## Contoh

```sh
python transcribe.py "Memo Suara.m4a"
python transcribe.py wawancara.aac --diarize --timestamps
python transcribe.py kuliah.opus --timestamps -o catatan.txt
python transcribe.py pesan.ogg --language en-US --term "Unitas" --term "nggak"
python transcribe.py rapat.opus --background -o rapat.txt
```

Perintah menerima satu berkas M4A, AAC, OGG, OPUS, MP3, WAV, FLAC, WEBM, AIFF,
atau MPEG. Ekstensi menentukan jenis audio. Mengganti nama berkas saja
tidak mengubah formatnya.

Mode `verbatim` memberi Gemini petunjuk bahasa Indonesia (`id-ID`). Tambahkan
`--language` untuk bahasa lain yang ikut dipakai dan `--term` untuk nama atau
istilah khas. Keduanya boleh diulang. Alat ini menampilkan teks dari model
tanpa membakukan slang atau menerjemahkan percakapan. Periksa kembali nama,
angka, dan bagian yang kurang jelas dengan mendengarkan rekaman asli.

## Hasil dan penamaan berkas

Tanpa `-o`, CLI membuat folder `output/` di direktori kerja, menyimpan teks
UTF-8, lalu menampilkan transkrip di terminal. Untuk `wawancara.aac` dengan
`--timestamps`, hasilnya sebagai berikut.

- `output/wawancara_verbatim.txt` berisi transkrip.
- `output/wawancara.srt` berisi subtitel bernomor dengan waktu mulai dan selesai.
- `output/wawancara.json` berisi daftar `words`. Setiap kata memiliki `text`,
  `speaker` (bisa `null`), `chunk` (mulai dari 1), serta `start_ms` dan `end_ms`
  dalam milidetik sejak awal rekaman.

Dengan `-o catatan.txt` atau `--output catatan.txt`, teks hanya disimpan ke
berkas tersebut. Jika `--timestamps` aktif, CLI juga membuat `catatan.srt` dan
`catatan.json` di folder yang sama. Folder pilihan harus sudah ada.
Jika salah satu tujuan sudah ada, CLI berhenti sebelum mengunggah audio.
Gunakan nama baru untuk menjalankan ulang. Peringatan dan kesalahan masuk ke stderr.

## Pembicara dan waktu kata

`--diarize` menggabungkan kata berurutan dari pembicara yang sama. Contoh hasilnya

```text
[spk:0] Lo naik JakLingko?
[spk:1] Iya, turun di depan kampus.
```

Batas pengenalan pembicara adalah 15 menit per permintaan. Untuk rekaman lebih
panjang, pasang FFmpeg beserta ffprobe di PATH (di Windows, jalankan
`winget install --id Gyan.FFmpeg -e` lalu buka ulang terminal). CLI memeriksa
durasi dengan ffprobe dan memakai ffmpeg untuk membuat potongan WAV sementara
maksimal 14 menit. CLI menggabungkan hasil sesuai urutan dan memberi catatan
karena ID pembicara bisa berubah antarbagian. Periksa kata di batas potongan.
Jika durasi terdeteksi melebihi batas tetapi ffmpeg tidak tersedia, CLI berhenti.
Jika ffprobe tidak ada atau durasi gagal dibaca, CLI memperingatkan pengguna
dan mengirim rekaman utuh. Pastikan sendiri durasinya maksimal 15 menit.

`--timestamps` meminta waktu per kata dan bisa dipakai sendiri tanpa FFmpeg.
Kedua opsi tetap memakai mode `verbatim`. CLI tidak menggunakan mode `smart`.
Jika anotasi yang diperlukan tidak tersedia, CLI melaporkan kesalahan.

## Kamus istilah

CLI otomatis membaca `kamus_slang.txt` di samping skrip bila tersedia.
Gunakan UTF-8 dan satu istilah per baris. Baris kosong dan baris yang diawali
`#` diabaikan. Opsi `--term` didahulukan, lalu isi kamus. Duplikat diabaikan
tanpa membedakan huruf besar dan kecil. Jika jumlahnya melebihi 1.000, CLI
memberi peringatan dan hanya mengirim 1.000 istilah unik pertama ke Gemini.
Jangan masukkan informasi rahasia ke dalam kamus.

## Progres dan percobaan ulang

CLI menampilkan tahap, waktu sejak mulai, dan nomor potongan di stderr.
Terminal interaktif menampilkan animasi. Jika stderr dialihkan ke berkas,
CLI menulis baris progres biasa. Teks transkrip di stdout tetap bersih.

Gangguan koneksi dan respons HTTP 429, 500, 502, 503, atau 504 memicu
maksimal tiga percobaan ulang per operasi setelah 5, 15, dan 30 detik.
Jika pemeriksaan status gagal, CLI memeriksa kembali tugas yang sama.
Jika tugas latar belakang berstatus `failed` karena gangguan sementara
(misalnya `UNAVAILABLE` atau permintaan tinggi), CLI membuat tugas baru dengan
unggahan yang sama. Kegagalan saat membuat tugas dan kegagalan sementara
pada tugas itu berbagi batas tiga percobaan ulang.
Jika koneksi terputus setelah server menerima permintaan pembuatan tugas,
percobaan ulang bisa menghasilkan tugas dan biaya tambahan. Untuk tugas
yang gagal atau dibatalkan, CLI menampilkan kode dan pesan jika tersedia.
Periksa isi log sebelum membagikannya.

## Privasi dan batas layanan

Rekaman diunggah ke Google untuk diproses oleh `gemini-transcribe-1` melalui
Interactions API `v1beta`. Pastikan Anda berhak mengirim rekaman tersebut.
Files API membatasi ukuran hingga 2 GB per berkas dan 20 GB per proyek.
Alat ini mencoba menghapus unggahan setelah selesai, termasuk saat terjadi
kesalahan atau interupsi. Jika penghapusan gagal, Files API menghapus
unggahan secara otomatis setelah 48 jam.

Secara bawaan, permintaan sinkron memakai `store=False`. Untuk rekaman panjang,
`--background` menjalankan tugas di server dan terminal tetap menunggu hasil.
Mode ini mengizinkan penyimpanan interaksi oleh Gemini. Penghapusan unggahan
tidak menghapus riwayat interaksi. Batas waktu pemantauan adalah 10 menit
untuk pemrosesan unggahan dan 2 jam untuk tugas latar belakang. Menghentikan
CLI tidak membatalkan tugas di server.

## Fase 1 — Memanggil mesin transkripsi dari Python

Impor `transcribe_audio` dari `core.py`. Atur `GEMINI_API_KEY` atau
`GOOGLE_API_KEY` di lingkungan proses, atau berikan `api_key` saat memanggil
fungsi. Hanya CLI yang memuat `.env` secara otomatis.

```python
from threading import Event
from core import transcribe_audio

batal = Event()
progres = []
hasil = transcribe_audio(
    "wawancara.aac", diarize=True, timestamps=True, background=True,
    terms=["Unindra"], on_progress=progres.append, cancel_event=batal,
)
teks = hasil["text"]
subtitel = hasil["srt"]
```

Fungsi sinkron ini mengembalikan kamus siap JSON berisi `text`, `segments`,
`words`, `srt`, dan `metadata` tanpa mencetak atau menyimpan hasil. Jika
durasi tidak diketahui, `metadata["duration_seconds"]` bernilai `None`.
Setiap peristiwa progres memuat `stage`, `message`, dan `elapsed_seconds`.
Saat mencoba ulang, `retry_wait` menunjukkan sisa detik. Panggil `batal.set()`
dari utas lain untuk menghentikan penantian atau membatalkan setelah operasi
aktif selesai. Mesin tetap mencoba menghapus unggahan dan memunculkan
`TranscriptionCancelled`, turunan `TranscriptionError`.

## Uji luring

Setelah dependensi terpasang, jalankan `python -m unittest discover -v` dari folder ini.
Pengujian menggunakan SDK asli dengan respons HTTP simulasi dan memblokir
koneksi soket. Tidak perlu kunci API atau rekaman asli.
