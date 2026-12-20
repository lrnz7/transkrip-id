# Notula · v4.1.0

Pengguna perlu tahu rekaman mana yang diproses, kapan boleh menutup layar,
dan cara membaca atau menyimpan hasilnya. Gunakan bahasa Indonesia sehari-hari.
Setiap elemen harus membantu salah satu tugas itu.

## Sistem visual

- **Notula** memakai gelombang suara putih di atas persegi `#0A0A0A`.
  Ikuti kesederhanaan Memo Suara iOS. Hindari gradasi, efek cahaya, ikon
  kilau, statistik rekaan, tumpukan kartu, dan slogan.
- Tema gelap bawaan memakai latar `#0A0A0A`, permukaan `#161618` dan
  `#1C1C1E`, teks `#F5F5F7` dan `#98989D`. Tombol utama putih bertulisan hitam.
- Tema terang memakai latar `#F2F2F7`, permukaan putih, teks hitam dan
  `#636366`. Tombol utama hitam bertulisan putih. Pilihan tema dan baris
  hak cipta hanya muncul di bagian pengaturan.
- Pertahankan **OK** dan **Selesai** dalam warna netral. Gunakan kuning
  `#FFD60A` (terang `#804600`) untuk menunggu atau mencoba lagi. Merah
  `#FF453A` (terang `#D70015`) untuk kesalahan, pembatalan, dan aksi hapus.
  Sertakan teks status. Targetkan kontras 7:1 untuk isi transkrip, minimal
  4,5:1 untuk teks pendukung dan 3:1 untuk kontrol serta indikator fokus.
- Gunakan radius 10–12 px untuk tombol, kolom isian, dan panel. Sisakan
  bentuk kapsul untuk pemilih tab dan label pembicara. Gunakan tombol
  lingkaran untuk pencarian dan penutup hasil.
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
Gunakan panel bawah di ponsel dan dialog di desktop. Beri ruang untuk
sensor di atas layar dan indikator utama iOS di bawah bilah navigasi.

### 1. Transkrip baru

Dahulukan **Pilih file audio**, lalu nama, ukuran, dan opsi mengganti file.
Tampilkan tiga sakelar. Aktifkan mode latar belakang sejak awal. Lipat kamus
dan bahasa tambahan. Jelaskan tujuan pengiriman audio di dekat **Mulai Transkrip**.
Selama unggahan, cegah kirim ganda dan ingatkan pengguna untuk tetap di halaman.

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
saat ikon diketuk. Bedakan kecocokan aktif dengan warna dan garis bawah.
Pastikan kecocokan terlihat di antara kontrol pencarian dan bilah aksi.

### 4. Riwayat

Urutkan yang terbaru di atas. Tampilkan nama, waktu, status, dan ringkasan
kesalahan bila gagal. Ketuk tugas aktif untuk melanjutkan pemantauan atau tugas
selesai untuk membaca hasil. Bedakan **Batalkan** dan **Hapus**.

Tampilkan salinan lokal lebih dulu. Gabungkan hasil server dengan ID yang sama
dalam satu baris. Pakai teks redup **Lokal** bila hanya tersedia di perangkat.
Sebutkan lokasi salinan yang akan dihapus di dalam dialog konfirmasi.

## Pemeriksaan sebelum rilis

Uji layar 320 px, teks 200%, nama panjang, dan papan ketik terbuka. Hindari
gulir horizontal. Pastikan baris terakhir terjangkau, fokus terlihat, dan
preferensi pengurangan gerak dihormati. Lihat [contoh layar](docs/screenshots/).
