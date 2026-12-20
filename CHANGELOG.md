# Catatan perubahan

Mengikuti [Keep a Changelog](https://keepachangelog.com/id-ID/1.1.0/).
Nomor versi mengelompokkan perubahan berdasarkan riwayat proyek. Saat disusun,
repositori belum memiliki tag rilis. Tanggal mengikuti tanggal penulis di Git.

## [Belum dirilis]

## [v4.1.0] - 2026-12-20

### Ditambahkan

- Riwayat menggabungkan data server dan hingga 15 hasil selesai terbaru
  di IndexedDB. Hasil **Lokal** dapat dibuka, dicari, disalin, diunduh,
  dan dihapus dengan konfirmasi saat server tidak tersedia.
- Baris hak cipta Lorenzo Calvin dan versi aplikasi di bagian pengaturan.

### Diubah

- Aplikasi web berganti nama menjadi **Notula**. Ikon gelombang suara dan
  tema monokrom gelap serta terang terinspirasi Memo Suara iOS.
- Bilah atas, aksi, dan navigasi menyesuaikan area aman iOS. Cache aplikasi
  diperbarui ke `v4.1.0`. Panduan publikasi kini menggunakan Vercel dan Render.

### Dihapus

- Alur GitHub Pages di `.github/workflows/pages.yml` karena antarmuka
  sudah diterbitkan langsung melalui Vercel.

## [v4.0.0] - 2026-12-20

### Ditambahkan

- Dockerfile Python 3.12 dengan FFmpeg dan FFprobe, pengguna non-root, serta
  Blueprint Render Free. Kontainer memakai satu proses Uvicorn, satu pekerja
  transkripsi, dan direktori data sementara yang bisa diatur lewat `DATA_DIR`.
- GitHub Actions menerbitkan isi `web/` ke GitHub Pages saat ada push ke
  `main`. README menjelaskan konfigurasi kedua layanan dan batas paket gratis.
- Indikator **Bangun...** dan penghitung waktu selama menunggu server.
  Aplikasi mencoba ulang pemeriksaan koneksi hingga 90 detik.

### Diubah

- Jalur aset dan ikon PWA relatif terhadap folder aplikasi. Cache service
  worker diperbarui ke `v4.0.0`. Situs publik menunggu alamat API dari
  pengaturan dan tidak mengirim pemeriksaan berkala saat menganggur.

## [v3.1.0] - 2026-12-20

### Ditambahkan

- CLI, API, dan aplikasi web menerima audio `.mp4` (`audio/mp4`), termasuk
  rekaman Memo Suara iPhone.
- Pencarian di tab aktif **Dialog**, **Teks**, atau **SRT** menyorot kecocokan,
  termasuk nama pembicara lokal di **Dialog**. Tombol panah berpindah antarhasil.
- Pengaturan menyimpan pilihan tema **Gelap** (bawaan) atau **Terang** di perangkat.

### Diubah

- Tombol **×** menggantikan **+** di layar hasil. Menutup hasil mengembalikan
  pengguna ke layar unggah atau **Riwayat**, sesuai asalnya.
- Efek Liquid Glass bergaya iOS 27 terbatas pada bilah atas saat digulir,
  bilah aksi hasil, navigasi bawah, dan panel dialog. Area baca tetap solid.

## [v3.0.0] - 2026-12-19

### Ditambahkan

- **Fase 3.** Aplikasi web di `web/` untuk mengunggah audio, mengatur koneksi,
  melanjutkan pemantauan tugas, membatalkan proses, dan membuka riwayat.
  Tersedia tampilan dialog, teks, dan SRT, penamaan pembicara lokal,
  serta unduhan TXT, SRT, dan JSON. Service worker menyimpan kerangka aplikasi.
  Rilis ini juga menambahkan `CHANGELOG.md`, pemeriksaan aset, dan tangkapan layar.
  Lihat commit [`c7725f3`](https://github.com/lrnz7/transkrip-id/commit/c7725f39919e6744bd1a09db91399d3ecf3b3b8b).
- **Panduan desain** ([`6cb5208`](https://github.com/lrnz7/transkrip-id/commit/6cb520826d75726be2f0982d268c6a9405227c9a)).
  Versi awal `DESIGN.md` menetapkan palet gelap, navigasi satu tangan, serta
  aturan tampilan progres, hasil, dan riwayat.
- **Fase 2** ([`1e84646`](https://github.com/lrnz7/transkrip-id/commit/1e8464624fd1c53c208143a59e9da6ff2d94e37f)).
  API FastAPI lokal, antrean pekerja, riwayat SQLite, progres, pembatalan,
  unduhan, autentikasi opsional, dan dependensi API terpisah.

### Diubah

- **Fase 1** ([`79e0aa0`](https://github.com/lrnz7/transkrip-id/commit/79e0aa08cc8346f40dd9b5f103fa05471d9f8edc)).
  Mesin transkripsi dipisahkan dari CLI ke `core.py`. Fungsi `transcribe_audio`
  mengembalikan hasil terstruktur, melaporkan progres, menerima pembatalan,
  dan mencoba ulang tugas latar belakang yang gagal sementara.
- **Fase 3.** Panduan desain disesuaikan dengan navigasi, status koneksi,
  dan pengaturan nama pembicara yang digunakan aplikasi.

## [v2.1.0] - 2026-12-19

### Ditambahkan

- [`3334aba`](https://github.com/lrnz7/transkrip-id/commit/3334aba647bd6b47053ed3583497aae35ad6c311)
  menambahkan animasi dan waktu berjalan di stderr, hitung mundur saat
  mencoba ulang permintaan, serta rincian kegagalan yang menyamarkan kredensial.

## [v2.0.0] - 2026-12-19

### Ditambahkan

- [`7c80a44`](https://github.com/lrnz7/transkrip-id/commit/7c80a4485f5ef9b1a8ed4932cc5e61ffcda64819)
  menambahkan penyimpanan otomatis, pemisahan pembicara, pemotongan rekaman
  panjang, waktu per kata, ekspor SRT dan JSON, serta `kamus_slang.txt`.

## [v1.0.0] - 2026-12-19

### Ditambahkan

- [`2bbbb89`](https://github.com/lrnz7/transkrip-id/commit/2bbbb89a6ccc913045fee78980126805a6923c46)
  membuat README awal.
- [`f0e3d3b`](https://github.com/lrnz7/transkrip-id/commit/f0e3d3b934ff32dfc59bece8084fd567c01c5899)
  mengimpor CLI Python pertama untuk transkripsi verbatim bahasa Indonesia
  dengan Gemini beserta dependensi, dokumentasi, dan pengujian luring.
- [`4a26231`](https://github.com/lrnz7/transkrip-id/commit/4a262315bafbc72b73a27d1c0ffcbb9f1ce758b7)
  menambahkan dukungan `.aac` dengan tipe media `audio/aac`.

[Belum dirilis]: https://github.com/lrnz7/transkrip-id/commits/main/
[v4.1.0]: https://github.com/lrnz7/transkrip-id/compare/cda4827...main
[v4.0.0]: https://github.com/lrnz7/transkrip-id/compare/4148a5b...cda4827
[v3.1.0]: https://github.com/lrnz7/transkrip-id/compare/c7725f3...4148a5b
[v3.0.0]: https://github.com/lrnz7/transkrip-id/compare/3334aba...c7725f3
[v2.1.0]: https://github.com/lrnz7/transkrip-id/compare/7c80a44...3334aba
[v2.0.0]: https://github.com/lrnz7/transkrip-id/compare/4a26231...7c80a44
[v1.0.0]: https://github.com/lrnz7/transkrip-id/tree/4a26231
