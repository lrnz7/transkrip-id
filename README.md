# transkrip-id# Transkripsi rekaman bahasa Indonesia

Gunakan Python 3.11 atau lebih baru. Jalankan perintah berikut dari folder
`tools/transcribe`. Alat ini berjalan terpisah dari Laravel.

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
python transcribe.py pesan.ogg --language en-US --term "Unitas" --term "nggak"
python transcribe.py rapat.opus --background -o rapat.txt
```

Perintah menerima satu berkas M4A, OGG, OPUS, MP3, WAV, FLAC, WEBM, AIFF,
atau MPEG. Ekstensi menentukan jenis audio. Mengganti nama berkas saja
tidak mengubah formatnya.

Mode `verbatim` memberi Gemini petunjuk bahasa Indonesia (`id-ID`). Tambahkan
`--language` untuk bahasa lain yang ikut dipakai dan `--term` untuk nama atau
istilah khas. Keduanya boleh diulang. Alat ini menampilkan teks dari model
tanpa membakukan slang atau menerjemahkan percakapan. Periksa kembali nama,
angka, dan bagian yang kurang jelas dengan mendengarkan rekaman asli.

Tanpa `-o`, transkrip muncul di terminal. Opsi `-o` membuat berkas UTF-8 baru
dan menolak penimpaan. Pesan kesalahan dan peringatan masuk ke stderr.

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

## Uji luring

Setelah dependensi terpasang, jalankan `python -m unittest -v` dari folder ini.
Pengujian menggunakan SDK asli dengan respons HTTP simulasi dan memblokir
koneksi soket. Tidak perlu kunci API atau rekaman asli.