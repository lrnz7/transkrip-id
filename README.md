# Notula v4.1.0 — Transkripsi rekaman bahasa Indonesia

**Notula** adalah nama aplikasi web proyek `transkrip-id`. Antarmuka di
Vercel memakai tema monokrom gelap atau terang. API dan FFmpeg berjalan
di Render atau di komputer sendiri. Nama repositori dan perintah CLI tetap sama.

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

Perintah menerima satu berkas M4A, MP4, AAC, OGG, OPUS, MP3, WAV, FLAC, WEBM, AIFF,
atau MPEG. CLI, API, dan aplikasi web menerima rekaman audio `.mp4` dari
Memo Suara iPhone sebagai `audio/mp4`. Ekstensi menentukan jenis audio.
Mengganti nama berkas saja tidak mengubah formatnya.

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

## Fase 2 — API lokal dengan FastAPI

Gunakan Python 3.11+ dari folder utama dengan lingkungan virtual aktif.
Instalasi CLI tetap cukup dengan `requirements.txt`. Untuk API, jalankan

```sh
python -m pip install -r requirements-api.txt
python -m uvicorn api:app --host 127.0.0.1 --port 8000
```

Buka `http://127.0.0.1:8000/docs` atau cek `curl http://127.0.0.1:8000/health`.
Kunci Gemini tetap di server. Tanpa `API_AUTH_TOKEN`, siapa pun yang dapat
menjangkau server bisa mengirim audio, melihat hasil, dan menghapus tugas.
`CORS_ORIGINS` menerima daftar asal yang dipisahkan koma dan secara bawaan
bernilai `*`. Server memperingatkan jika akses terbuka. CORS tidak menggantikan
autentikasi.

**Uji dari ponsel di Wi-Fi yang sama.** Gunakan jaringan privat tepercaya.
Cari IPv4 komputer dengan `ipconfig` di Windows. Buat token dengan
`python -c "import secrets; print(secrets.token_urlsafe(32))"`. Tambahkan
pengaturan berikut ke `.env` di server, ganti token dan alamat IP contoh,
lalu jalankan ulang server dengan satu proses.

```dotenv
API_AUTH_TOKEN=ganti_dengan_token_acak
CORS_ORIGINS=http://192.168.1.10:8000
```

```sh
uvicorn api:app --host 0.0.0.0 --port 8000
```

Izinkan port TCP 8000 hanya pada jaringan privat jika perlu. Buka
`http://192.168.1.10:8000/docs` di ponsel dan masukkan token lewat **Authorize**.
Jangan buka port ke internet. HTTP lokal tidak mengenkripsi token atau audio.
Gunakan HTTPS di luar pengujian lokal. Tambahkan asal aplikasi web ke
`CORS_ORIGINS` bila berbeda dari asal server.

### Contoh permintaan

Untuk curl di Bash, isi variabel `API_AUTH_TOKEN` di terminal klien dengan token
API lokal. Salin `job_id` dari respons unggahan ke variabel `id`.

```bash
base=http://127.0.0.1:8000
auth="X-API-Key: $API_AUTH_TOKEN"
curl -H "$auth" -F "file=@rekaman.aac" -F diarize=true -F timestamps=true \
  -F background=true -F "terms=JakLingko,Unindra" -F languages=en-US "$base/jobs"
id=GANTI_DENGAN_JOB_ID
curl -H "$auth" "$base/jobs?limit=20"
curl -H "$auth" "$base/jobs/$id"
# Setelah status completed
curl -H "$auth" "$base/jobs/$id/result"
curl -H "$auth" "$base/jobs/$id/result?format=txt" -o hasil.txt
curl -H "$auth" "$base/jobs/$id/result?format=srt" -o hasil.srt
```

Contoh PowerShell 7 dengan `$env:API_AUTH_TOKEN` di terminal klien

```powershell
$base = "http://127.0.0.1:8000"
$headers = @{ "X-API-Key" = $env:API_AUTH_TOKEN }
$form = @{ file = Get-Item ".\rekaman.m4a"; timestamps = "true"; diarize = "true" }
$job = Invoke-RestMethod "$base/jobs" -Method Post -Headers $headers -Form $form
$url = "$base/jobs/$($job.job_id)"
Invoke-RestMethod $url -Headers $headers
# Setelah status completed
Invoke-WebRequest "$url/result?format=txt" -Headers $headers -OutFile hasil.txt
```

`POST /jobs` mengembalikan HTTP 202. Ketiga opsi boolean bernilai `false`
secara bawaan. `terms` dan `languages` bisa diulang atau dipisahkan koma.
`GET /jobs` menampilkan 20 tugas terbaru (maksimal 100). Periksa `status`
dan `progress` melalui `GET /jobs/{id}`. Hasil yang belum tersedia atau SRT
tanpa `timestamps=true` menghasilkan HTTP 409. Gunakan `POST /jobs/{id}/cancel`
untuk meminta pembatalan dan `DELETE /jobs/{id}` untuk menghapus tugas berstatus
`completed`, `failed`, atau `cancelled`.

Riwayat dan transkrip tersimpan tanpa enkripsi di `data/jobs.db`. API menghapus
audio sementara di `data/uploads/` setelah tugas selesai, gagal, atau dibatalkan.
Jalankan satu proses Uvicorn per folder data karena sinyal pembatalan berada
di memori. Dua utas dapat memproses tugas secara bersamaan. Setelah server
terhenti mendadak, tugas yang terputus ditandai gagal saat server kembali aktif.
Unggah ulang bila diperlukan. Pembatalan menunggu operasi aktif selesai dan
tidak menjamin tugas di server Gemini ikut berhenti.

## Fase 3 — Aplikasi web di ponsel

Jalankan API sesuai Fase 2. Di terminal kedua, dari folder utama jalankan

```sh
python -m http.server 8080 --bind 127.0.0.1 --directory web
```

Buka [aplikasi lokal](http://127.0.0.1:8080/). Untuk uji Wi-Fi privat, ganti
alamat kedua server saat menjalankannya dengan `0.0.0.0`. Misalnya, jika IP
komputer `192.168.1.10`, buka `http://192.168.1.10:8080/` di ponsel. Tambahkan
`http://192.168.1.10:8080` ke `CORS_ORIGINS` di server dan mulai ulang API.
Gunakan **hanya** folder `web/` sebagai akar situs agar `.env` dan database
tidak ikut terbuka.

1. Ketuk ikon pengaturan. Isi alamat API, misalnya `http://192.168.1.10:8000`,
   dan nilai `API_AUTH_TOKEN`. Tunggu status **OK**. Kunci Gemini tetap di server.
2. Pilih rekaman, atur opsi, lalu ketuk **Mulai Transkrip**. Tunggu unggahan
   diterima sebelum beralih aplikasi. Riwayat menampilkan 20 tugas terakhir.
3. Ketuk nama pembicara di **Dialog** untuk mengubah label lokal per bagian.
   **Salin** mengikuti tampilan. **Unduh** membuat TXT, SRT bila tersedia,
   atau JSON dari hasil asli tanpa perubahan nama dan sorotan pencarian.
4. Ketuk kaca pembesar untuk mencari di tab aktif. Di **Dialog**, nama
   pembicara juga bisa dicari. Gunakan ↑ dan ↓ untuk berpindah antarkecocokan.
   Ketuk kaca pembesar lagi untuk menutup pencarian atau **×** di pojok kanan
   atas untuk kembali ke unggahan atau **Riwayat**.

Tema awal **Gelap**. Pilih **Terang** di pengaturan jika diinginkan.
Pilihan tema tersimpan di perangkat ini.

Alamat, token API lokal, penanda tugas aktif, dan nama pembicara disimpan di
`localStorage`. Gunakan perangkat tepercaya dan hapus data situs setelah
memakai perangkat bersama. Token memberi akses ke semua tugas di server.

### Salinan lokal di Riwayat

Notula menyimpan hingga **15 hasil selesai terbaru** di IndexedDB pada
peramban ini. Salinan dibuat ketika hasil diterima. Saat **Riwayat** terbuka,
Notula juga mengambil hasil terbaru yang belum tersimpan, satu per satu.
Berkas audio tidak ikut disimpan. Biarkan aplikasi menerima hasil sebelum
server berhenti agar salinan tersedia.

**Riwayat** langsung menampilkan salinan untuk alamat API yang dipilih,
lalu menggabungkannya dengan daftar dari server. Label **Lokal** berarti
hasil hanya tersedia dari perangkat saat itu. Saat server tidur atau
riwayat Render hilang, hasil ini tetap bisa dibuka, dicari, disalin, dan
diunduh sebagai TXT, JSON, atau SRT jika tersedia.

Konfirmasi **Hapus** menyebutkan lokasi yang akan dihapus. Menghapus entri
**Lokal** hanya menghapus salinan di perangkat. Jika hasil masih ada di server,
hasil itu bisa muncul lagi saat tersambung. Menghapus entri server juga
menghapus salinan di peramban ini.

Salinan bergantung pada alamat situs, peramban, dan ruang penyimpanan.
Siapa pun yang memakai profil peramban yang sama dapat membacanya.
Menghapus data situs atau menutup sesi privat dapat menghilangkan salinan.
**Unduh hasil penting** untuk menyimpannya secara permanen.

### Pemasangan dan hosting

Publikasikan isi `web/` sebagai situs statis di Vercel,
tanpa proses build. Gunakan asal situs, termasuk skema dan port tanpa jalur,
pada `CORS_ORIGINS`. Situs HTTPS memerlukan API HTTPS yang dapat dijangkau
perangkat. Peramban bisa memblokir koneksi ke alamat HTTP di LAN.

Gunakan HTTPS atau localhost untuk mengaktifkan service worker. Di Safari iOS,
pilih **Bagikan → Tambahkan ke Layar Utama**. Di Chrome Android, pilih
**Instal aplikasi** atau **Tambahkan ke layar utama**. HTTP biasa di IP LAN
hanya cocok untuk uji jaringan privat. Saat luring, kerangka aplikasi dapat
dibuka kembali bersama hasil lokal. Unggahan, progres, dan sinkronisasi
riwayat tetap memerlukan API.
Naikkan versi cache di `web/sw.js` saat merilis perubahan aset.

Contoh layar 390 × 844 dengan data simulasi tersedia untuk
[unggah](docs/screenshots/upload-dark.png), [pengaturan](docs/screenshots/settings-dark.png),
[progres](docs/screenshots/progress.png), [dialog gelap](docs/screenshots/dialog-dark.png),
[dialog terang](docs/screenshots/dialog-light.png), [pencarian](docs/screenshots/dialog-search-dark.png),
[SRT](docs/screenshots/srt.png), [riwayat](docs/screenshots/history.png), dan
[hasil lokal](docs/screenshots/history-local.png).

## Deploy Gratis (PC Mati Tetap Jalan)

Vercel menyajikan Notula. Render menjalankan API dan FFmpeg.
Sesudah keduanya aktif, cukup gunakan peramban di ponsel. Cara menjalankan
CLI dan server lokal di Windows tetap sama.

1. **Vercel.** Impor repositori `lrnz7/transkrip-id`, pilih **Other**, tetapkan
   **Root Directory** ke `web`, lalu deploy sebagai situs statis tanpa perintah
   build. Gunakan URL HTTPS produksi yang diberikan Vercel. Jangan simpan
   token server atau kunci Gemini di berkas web.
2. **Render.** Pilih **New → Blueprint**, hubungkan repositori ini, lalu
   terapkan `render.yaml`. Untuk pengaturan manual, pilih **New → Web Service
   → Docker**, paket **Free**, direktori utama repositori, dan jalur pemeriksaan
   `/health`. Isi ketiga variabel berikut di Render sebelum deploy.

   | Variabel | Nilai |
   |---|---|
   | `GEMINI_API_KEY` | Kunci Gemini milik Anda. Simpan hanya di server. |
   | `API_AUTH_TOKEN` | Token acak pribadi, misalnya hasil `python -c "import secrets; print(secrets.token_urlsafe(32))"`. |
   | `CORS_ORIGINS` | Asal situs produksi Vercel, misalnya `https://nama-proyek.vercel.app`, tanpa jalur atau garis miring akhir. |

3. **Hubungkan aplikasi.** Buka URL HTTPS dari Render dengan tambahan `/health`.
   Pastikan responsnya `{"status":"ok"}`. Buka
   Notula di URL Vercel → **Pengaturan**.
   Masukkan URL HTTPS Render tanpa `/health` dan nilai `API_AUTH_TOKEN`
   sebagai kunci API. Ketuk **Simpan & cek koneksi**. Jangan masukkan kunci
   Gemini. Token tersimpan di peramban dan memberi akses ke seluruh riwayat.

**Batas paket gratis**

- Setelah 15 menit tanpa aktivitas, Render bisa tidur. Saat aplikasi dibuka,
  **Bangun...** menampilkan waktu tunggu, biasanya sekitar satu menit.
  Setelah 90 detik, **Luring** berarti pemeriksaan berhenti. Periksa pengaturan
  dan ketuk **Simpan & cek koneksi** untuk mencoba lagi.
- SQLite dan unggahan di `DATA_DIR=/tmp/transkrip-id` bersifat sementara.
  Riwayat bisa hilang saat layanan tidur, dimulai ulang, atau di-deploy ulang.
  Walau ada salinan lokal, selalu **Salin** atau **Unduh** hasil penting.
- RAM hanya 512 MB. Kontainer menjalankan satu proses Uvicorn dan memproses
  satu transkripsi sekaligus. Mulai dengan rekaman pendek. Batas unggahan
  aplikasi 2 GB tidak menjamin berkas sebesar itu bisa diproses di Render.
- Kuota dan biaya Gemini berlaku terpisah. Periksa akses model, tarif, dan
  kuota akun sebelum mengunggah rekaman.

## Uji luring

Setelah dependensi terpasang, jalankan `python -m unittest discover -v` dari folder ini.
Pengujian menggunakan SDK asli dengan respons HTTP simulasi dan memblokir
koneksi soket. Tidak perlu kunci API atau rekaman asli.

Jika Node.js tersedia, jalankan `node scripts/check-web.mjs` untuk memeriksa
sintaks JavaScript, HTML, manifes, dan ikon. Lihat [catatan perubahan](CHANGELOG.md).
