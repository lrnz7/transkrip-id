# transkrip-id · Fase 3

Utamakan tiga hal di layar ponsel — nama rekaman, status yang bisa dipercaya,
dan teks yang nyaman dibaca. Gunakan bahasa Indonesia sehari-hari. Setiap
elemen harus membantu pengguna memilih audio, memantau tugas, atau membaca hasil.

## Tampilan dasar

- Mode gelap bawaan untuk membaca transkrip panjang. Latar datar `#101416`,
  teks utama `#F4F6F5`, teks pendukung `#B2BFBD`.
- Satu aksen hijau mint `#63E6B5` untuk tombol utama dan langkah selesai.
  Pakai teks `#101416` di atas mint. Kuning amber `#FFC266` khusus proses sibuk
  atau percobaan ulang. Merah `#FF8585` khusus kesalahan. Selalu sertakan label
  status. Target kontras teks minimal 4,5:1 dan indikator fokus 3:1.
- Gunakan font sistem 16 px dengan tinggi baris 1,6. Ratakan teks ke kiri.
  Pakai angka berlebar tetap untuk waktu dan huruf monospace untuk kode SRT.
- Pisahkan bagian dengan ruang dan garis tipis. Hindari tumpukan kartu,
  gradasi khas AI, efek cahaya, ikon kilau, gelombang audio dekoratif,
  statistik rekaan, dan lencana promosi.

## Satu tangan, empat layar

Satu kolom dengan tepi 16 px dan lebar baca maksimal 68 karakter. Navigasi
bawah berisi **Unggah** dan **Riwayat**. Letakkan satu aksi utama dekat ibu jari
di atas navigasi. Sisakan ruang untuk bilah bawah dan area aman perangkat.
Target sentuh minimal 48 × 48 px dengan jarak 8 px.

### 1. Unggah

Mulai dengan **Pilih audio**. Setelah dipilih, tampilkan nama, ukuran, dan
**Ganti**. Sediakan sakelar **Pisahkan pembicara**, **Waktu per kata (SRT)**,
dan **Proses latar belakang Gemini**. Jelaskan bahwa audio dikirim ke Google.
Tampilkan kesalahan di dekat berkas. Aktifkan **Mulai transkripsi** setelah valid.

### 2. Progres

Susun langkah vertikal dengan titik aktif, centang selesai, dan garis tipis.
Ikuti urutan **Validasi → Persiapan → Unggah ke Gemini → Transkripsi → Pembersihan**
per bagian. Tampilkan persiapan hanya bila dijalankan. Cantumkan **Bagian 2 dari 3** dan waktu berjalan bila tersedia.
Saat `retry`, tampilkan **Coba lagi dalam 5 detik · 1/3** dari `retry_wait`
dan `retry_attempt` serta `retry_limit`. Jika koneksi putus, hentikan hitung mundur dan tampilkan
**Status terakhir**. Jangan mengarang persentase atau perkiraan selesai.

Selama unggahan, minta pengguna tetap di layar. Setelah HTTP 202 dan `job_id`
diterima, tampilkan **Aman ditinggal. Buka Riwayat untuk mengecek hasil.
Biarkan komputer server menyala.** Tunggu status `completed` sebelum menandai
selesai karena pembersihan berkas bisa terjadi di setiap bagian.

### 3. Hasil

Buka tab **Transkrip**. Pisahkan giliran bicara dengan label tebal dan ruang
antarparagraf. Tampilkan tab **SRT** bila tersedia. Pertahankan nomor, waktu,
dan baris kosong saat menyalin atau mengunduh. Sediakan **Salin** dan
**Unduh TXT** atau **Unduh SRT** sesuai tab aktif.

### 4. Riwayat

Tampilkan tugas terbaru di atas. Setiap baris memuat nama, waktu, dan status.
Ketuk untuk membuka progres, hasil, atau alasan gagal. Bedakan **Batalkan**
untuk tugas aktif dan **Hapus** untuk tugas akhir. Minta konfirmasi sebelum
menghapus. Saat kosong, tampilkan **Belum ada rekaman** dan **Pilih audio**.

## Pemeriksaan sebelum rilis

Uji pada lebar 320 px, pembesaran teks 200%, dan saat papan ketik terbuka.
Pastikan nama panjang membungkus, halaman bebas gulir horizontal, fokus terlihat,
dan baris terakhir tetap terjangkau. Hormati preferensi pengurangan gerak.
