# transkrip-id · Fase 3.1

Pengguna perlu tahu rekaman mana yang diproses, kapan boleh menutup layar,
dan cara membaca atau menyimpan hasilnya. Gunakan bahasa Indonesia sehari-hari.
Setiap elemen harus membantu salah satu tugas itu.

## Sistem visual

- Mode gelap bawaan. Latar datar `#101416`, permukaan `#191F21`, teks utama
  `#F4F6F5`, teks pendukung `#B2BFBD`. Gunakan garis tipis dan ruang untuk
  memisahkan bagian. Hindari tumpukan kartu, gradasi khas AI, ikon kilau,
  gelombang dekoratif, statistik rekaan, dan slogan pemasaran.
- Satu aksen mint `#63E6B5` untuk aksi utama, pilihan aktif, dan tanda selesai.
  Gunakan teks gelap di atas mint. Amber `#FFC266` berarti sibuk atau mencoba
  ulang. Merah `#FF8585` menandai kegagalan atau pembatalan. Sertakan label
  pada setiap status. Kontras minimum teks 4,5:1 dan indikator fokus 3:1.
- Tema terang memakai latar `#F2F4F3`, permukaan putih, teks `#111816` dan
  `#4D5D5A`, serta aksen `#005648`. Letakkan pilihan tema di pengaturan saja.
- Batasi efek kaca pada bilah atas saat digulir, bilah aksi hasil, navigasi
  bawah, dan panel dialog. Gunakan satu garis tipis tanpa bayangan bertumpuk.
  Biarkan formulir, riwayat, dan transkrip tetap solid.
- Font sistem 16 px, tinggi baris sekitar 1,6, rata kiri. Gunakan angka
  berlebar tetap untuk waktu dan huruf monospace untuk SRT.

## Tata letak satu tangan

Rancang pada 390 × 844 px. Gunakan satu kolom dengan tepi 16–28 px. Di desktop,
batasi lebar kolom hingga 680 px dan letakkan di tengah. Pertahankan tombol
utama dekat ibu jari di atas navigasi **Transkrip** dan **Riwayat**. Sediakan
area sentuh 48 × 48 px (minimal 44 × 44 px di layar sempit), jarak antaraksi
8 px, dan ruang aman perangkat.

Tampilkan status koneksi di samping ikon pengaturan. **OK** berarti server
merespons dan daftar tugas bisa diakses. Bedakan **Luring** dan **Kunci salah**.
Gunakan panel bawah di ponsel dan dialog di desktop.

### 1. Transkrip baru

Dahulukan **Pilih file audio**, lalu nama, ukuran, dan opsi mengganti file.
Tampilkan tiga sakelar. Aktifkan mode latar belakang sejak awal. Lipat kamus
dan bahasa tambahan. Jelaskan tujuan pengiriman audio di dekat **Mulai Transkrip**.
Selama unggahan, cegah kirim ganda dan minta pengguna tetap di halaman.

### 2. Progres

Sesudah HTTP 202 dan ID tugas diterima, tampilkan **Aman ditinggal — cek lagi
nanti di Riwayat** dan ingatkan agar komputer server tetap menyala.

Susun langkah vertikal dengan garis, centang, dan penanda aktif. Ikuti validasi,
persiapan jika pemisahan pembicara aktif, unggahan ke Gemini, transkripsi, lalu
pembersihan. Tampilkan bagian dan waktu sesuai data. Hitung mundur dari
`retry_wait` dan waktu pembaruan. Jika koneksi putus, jeda dan tandai status
terakhir. Hindari persentase atau estimasi rekaan. Tunggu `completed` karena
pembersihan bisa terjadi di tiap bagian.

### 3. Hasil

Buka **Dialog** jika ada pembicara, selain itu **Teks**. Tampilkan **SRT**
hanya bila tersedia. Tampilkan waktu bicara hanya jika ada data kata. Ketuk
label pembicara untuk mengganti nama lokal dalam bagian yang sama. Pertahankan
baris kosong SRT. **Salin** mengikuti tampilan dan **Unduh** mengambil hasil asli.

Tempatkan kaca pembesar di kiri **×**. Buka pencarian di bawah pemilih tab
hanya saat diminta. Bedakan kecocokan aktif dengan warna dan garis bawah.
Pastikan kecocokan terlihat di antara kontrol pencarian dan bilah aksi.

### 4. Riwayat

Urutkan yang terbaru di atas. Tampilkan nama, waktu, status, dan ringkasan
kesalahan bila gagal. Ketuk tugas aktif untuk melanjutkan pemantauan atau tugas
selesai untuk membaca hasil. Bedakan **Batalkan** dan **Hapus**. Minta konfirmasi.

## Pemeriksaan sebelum rilis

Uji layar 320 px, teks 200%, nama panjang, dan papan ketik terbuka. Hindari
gulir horizontal. Pastikan baris terakhir terjangkau, fokus terlihat, dan
preferensi pengurangan gerak dihormati. Lihat [contoh layar](docs/screenshots/).
