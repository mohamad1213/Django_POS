# Audit & Peta Jalan Produk — Sistem Manajemen PPJ Pralon

> **Tanggal audit:** 23 Desember 2026  
> **Repository:** https://github.com/mohamad1213/Django_POS  
> **Branch yang ditinjau:** `main`  
> **Jenis peninjauan:** Audit kode statis terhadap struktur repository serta sejumlah file pengaturan Django, model, view, URL, requirements, dan README. Aplikasi tidak dijalankan. Isi database, template, perilaku browser, lingkungan deployment, dan seluruh endpoint belum diuji secara langsung. Perlakukan temuan sebagai prioritas yang perlu diverifikasi, bukan sebagai bukti bahwa semua masalah pasti dapat dieksploitasi pada aplikasi yang sedang digunakan.

## 1. Ringkasan eksekutif

Proyek ini sudah memiliki fondasi bisnis yang cukup baik untuk operasional penggilingan dan daur ulang PVC/pralon, yaitu penjualan dan pembelian, produk, pelanggan, stok, absensi dan penggajian karyawan, afkiran/penyortiran, transaksi kas, utang/piutang, laporan, pemrosesan nota dengan OCR, serta pintu masuk asisten ChimiAI.

Langkah berikutnya **bukan langsung menambahkan banyak fitur baru**. Prioritas pertama adalah memastikan pencatatan keuangan dapat dipercaya, membatasi akses data setiap pengguna, serta menstabilkan pengelolaan stok dan akuntansi. Fondasi inilah yang menentukan apakah dashboard dan analisis AI nantinya dapat dipercaya.

### Urutan prioritas yang disarankan

1. **P0 — Integritas data dan pemisahan data pengguna:** filter kepemilikan data, transaksi atomik, ketepatan pergerakan stok, dan presisi nilai uang.
2. **P1 — Kesiapan produksi dan keamanan:** pengaturan aplikasi, konfigurasi database, pengelolaan file statis/media, autentikasi, dan otorisasi.
3. **P1 — Pengujian dan pemantauan:** pengujian yang bermakna, pencatatan error, serta verifikasi backup dan pemulihan.
4. **P2 — Peningkatan alur bisnis:** buku pergerakan stok, saldo pemasok/pelanggan, serta laporan HPP dan laba yang akurat.
5. **P3 — Inovasi pembeda:** analitik operasional, input berbantuan OCR, asisten bisnis AI, notifikasi, dan alur kerja ramah perangkat seluler.

---

## 2. Temuan dari audit kode

### A. Kritis / prioritas tinggi

#### A1. Pembatasan data berdasarkan pemilik belum konsisten sehingga data bisnis berisiko tercampur atau diakses pengguna lain

**Bukti yang ditemukan**
- `afkiran_list` menggunakan `Afkiran.objects.all()`, bukan memfilter berdasarkan `owner=request.user`.
- `afkiran_create` mengambil data `Sale` berdasarkan ID tanpa memeriksa apakah penjualan tersebut milik pengguna yang sedang login.
- `afkiran_update`, `afkiran_detail`, dan `afkiran_settle` juga mengambil data afkiran berdasarkan ID tanpa pemeriksaan pemilik yang konsisten.
- View `profile_edit` yang ditinjau belum dilindungi oleh `login_required`.
- Sejumlah model bisnis memiliki kolom pemilik, tetapi data terkait seperti stok/stock-in belum secara konsisten memiliki atau memvalidasi hubungan kepemilikan.

**Mengapa ini penting**  
Pengguna hanya boleh melihat dan mengubah data penjualan, afkiran, pelanggan, produk, karyawan, dan keuangan miliknya sendiri. Menyembunyikan tautan di template bukanlah mekanisme otorisasi.

**Rencana perbaikan**
- Terapkan `login_required` pada setiap halaman dan tindakan yang bersifat privat.
- Batasi setiap pencarian objek berdasarkan pengguna yang sedang login, misalnya `get_object_or_404(Afkiran, pk=pk, owner=request.user)`.
- Batasi juga pencarian objek terkait: penjualan, produk, pelanggan, karyawan, atau kategori yang dikirim dari browser harus benar-benar milik pengguna tersebut.
- Tambahkan pengujian yang membuktikan bahwa Pengguna A tidak dapat melihat daftar, membuka, mengubah, menyelesaikan, menghapus, atau menghubungkan data milik Pengguna B.
- Audit seluruh URL/view, bukan hanya modul yang dijadikan sampel, sebelum menyatakan pemisahan data pengguna sudah aman.

#### A2. Perubahan stok belum aman untuk dibatalkan dan belum mencegah pemrosesan berulang

**Bukti yang ditemukan**
- `StockIn.save()` menambah stok setiap kali objek disimpan, bukan hanya ketika data stock-in baru dibuat.
- Implementasi yang ditinjau tidak mengembalikan stok ketika data stock-in diedit atau dihapus.
- Stok juga diperbarui dalam alur pembelian/penjualan, sehingga beberapa jalur perubahan stok perlu disatukan dengan aturan yang konsisten.
- Model stok dan stock-in belum terlihat memastikan bahwa produk tersebut milik pengguna yang sedang melakukan tindakan.

**Mengapa ini penting**  
Penyimpanan berulang, pengeditan, percobaan ulang, atau penghapusan dapat menyebabkan saldo stok berbeda dari riwayat pergerakan barang yang sebenarnya.

**Rencana perbaikan**
- Buat satu layanan pengelolaan pergerakan stok dan buku riwayat `StockMovement` dengan jenis MASUK, KELUAR, PENYESUAIAN, dan RETUR.
- Setiap pergerakan harus mencatat produk, jumlah, dokumen sumber, pelaku, waktu, dan alasan.
- Simpan dokumen sumber, detail barang, dan pergerakan stok dalam satu blok `transaction.atomic()`.
- Cegah pemrosesan ganda menggunakan kunci unik dokumen sumber/pergerakan atau idempotency key.
- Jangan mengubah stok sekali lagi ketika dokumen lama hanya diedit. Hitung selisih perubahan atau gunakan proses pembatalan dan pencatatan ulang yang terkontrol.
- Penghapusan harus menggunakan prosedur pembalikan yang terdokumentasi. Pertahankan jejak audit, jangan menghilangkan riwayat secara diam-diam.
- Tambahkan pengujian rekonsiliasi untuk proses buat, edit, hapus, pengiriman formulir ganda, dan pembaruan bersamaan.

#### A3. Nominal keuangan pada transaksi utama menggunakan tipe data pecahan mengambang (FloatField)

**Bukti yang ditemukan**
- Penjualan, pembelian, detail afkiran, dan sejumlah biaya operasional menggunakan `FloatField`.

**Mengapa ini penting**  
Tipe data floating-point dapat menghasilkan selisih pembulatan pada nominal uang dan laporan.

**Rencana perbaikan**
- Migrasikan nominal uang serta berat/jumlah yang membutuhkan presisi ke `DecimalField` dengan ketelitian yang ditentukan secara eksplisit.
- Gunakan Python `Decimal` sejak input tervalidasi, proses perhitungan, hingga penyimpanan. Hindari mengubah nominal uang menjadi `float`.
- Tetapkan satu kebijakan pembulatan, misalnya rupiah utuh atau dua angka desimal, lalu terapkan secara konsisten.
- Tambahkan pengujian regresi untuk total, diskon, uang muka, kembalian, utang/piutang, biaya operasional, dan laba.
- Siapkan migrasi data dan backup sebelum mengubah kolom yang sudah berisi data.

#### A4. Method `save()` pada model membuat perubahan keuangan yang berisiko tidak konsisten

**Bukti yang ditemukan**
- `Sale.save()` dan `Purchase.save()` membuat catatan transaksi kas serta utang/piutang hanya ketika data pertama kali dibuat.
- Error pada proses tersebut ditangkap dan hanya dicetak, sementara transaksi utama mungkin sudah tersimpan.
- Perubahan nominal pembayaran setelah transaksi dibuat belum terlihat memperbarui catatan buku keuangan awal melalui method tersebut.

**Mengapa ini penting**  
Dokumen transaksi dan buku keuangan dapat menunjukkan angka yang berbeda, terutama setelah pengeditan atau kegagalan proses sebagian.

**Rencana perbaikan**
- Pindahkan efek samping akuntansi dari method model `save()` ke layanan aplikasi yang jelas, misalnya `post_sale()`, `post_purchase()`, dan `record_payment()`.
- Gunakan `transaction.atomic()` untuk seluruh proses bisnis terkait.
- Utamakan buku besar yang terhubung dengan dokumen sumber dan memiliki catatan transaksi yang tidak diubah sembarangan. Koreksi dilakukan melalui catatan pembalik/penyesuaian.
- Dukung pembayaran bertahap dan riwayat pembayaran, jangan hanya mengandalkan satu kolom `amount_payed`.
- Tambahkan laporan rekonsiliasi antara total dokumen sumber, buku keuangan, dan saldo kas.
- Jangan mengabaikan exception secara diam-diam. Catat error dan gagalkan proses jika catatan akuntansi yang wajib dibuat tidak berhasil disimpan.

### B. Kesiapan produksi dan keamanan

#### B1. Konfigurasi database menggunakan URL tampaknya belum diterapkan

**Bukti yang ditemukan**
- `dj_database_url` diimpor dalam `zeta/settings.py`, tetapi `DATABASES` disusun dari `DB_ENGINE` dan `DB_NAME`; penggunaan `DATABASE_URL` belum terlihat.
- Nama database bawaan menggunakan teks literal `sqlite3`.

**Rencana perbaikan**
- Gunakan satu konfigurasi database berbasis environment variable secara eksplisit. Utamakan `dj_database_url.config()` ketika `DATABASE_URL` tersedia, dengan konfigurasi cadangan lokal yang disengaja.
- Hentikan aplikasi dengan pesan yang jelas jika konfigurasi database produksi belum tersedia.
- Dokumentasikan environment variable dalam `.env.example`; jangan pernah memasukkan secret asli ke repository.
- Uji migrasi serta backup/pemulihan menggunakan jenis database yang sama dengan lingkungan produksi.

#### B2. Pengaturan file statis/media dan middleware pengembangan perlu ditinjau untuk produksi

**Bukti yang ditemukan**
- WhiteNoise tercantum dalam requirements, tetapi middleware-nya belum diaktifkan pada pengaturan yang ditinjau.
- `django_browser_reload` terpasang dan dimasukkan ke middleware tanpa pembatasan khusus DEBUG yang terlihat.
- `zeta/urls.py` dan `zetaapp/urls.py` menambahkan layanan file statis/media ketika DEBUG aktif. Ini sesuai untuk pengembangan, bukan strategi pengelolaan media produksi.

**Rencana perbaikan**
- Konfigurasikan WhiteNoise atau mekanisme file statis dari penyedia hosting secara sengaja, lalu jalankan `collectstatic` saat deployment.
- Aktifkan middleware dan URL browser reload hanya pada lingkungan pengembangan.
- Layani file media yang diunggah melalui penyimpanan yang terkontrol; validasi jenis dan ukuran file.
- Jalankan pemeriksaan Django `check --deploy` dan selesaikan peringatan yang relevan dengan konfigurasi hosting sebenarnya.

#### B3. Perkuat pengaturan keamanan produksi

**Bukti yang ditemukan**
- `SECRET_KEY` dibaca dari environment variable, tetapi belum terlihat pemeriksaan eksplisit yang menghentikan aplikasi jika nilainya kosong.
- `ALLOWED_HOSTS` dipisahkan tanpa membersihkan spasi di setiap nilai.
- Pengaturan cookie aman, pengalihan HTTPS, HSTS, dan CSRF trusted origins belum terlihat pada konfigurasi yang ditinjau.

**Rencana perbaikan**
- Wajibkan SECRET_KEY produksi yang tidak kosong dan parsing allowed hosts dengan pembersihan spasi.
- Konfigurasikan HTTPS, cookie session/CSRF yang aman, HSTS, proxy SSL headers, dan CSRF trusted origins sesuai pengaturan reverse proxy/hosting sebenarnya.
- Pastikan DEBUG nonaktif di produksi dan pisahkan konfigurasi pengembangan serta produksi.
- Tinjau fitur reset kata sandi, masa berlaku sesi, pembatasan percobaan login, dan perilaku permission.

#### B4. Daftar dependency perlu dirapikan dan dibuat konsisten

**Bukti yang ditemukan**
- `requirements.txt` mencampur dependency pengembangan dan produksi, termasuk paket OCR/gambar/PDF yang cukup berat.
- `requirements-prod.txt` memiliki daftar produksi yang lebih kecil, tetapi kompatibilitas dan keberhasilan instalasinya belum diuji dalam audit ini.
- Entri `opencv` perlu diperiksa apakah sesuai dengan paket yang memang ingin dipasang (untuk server, jika dibutuhkan, umumnya dapat menggunakan `opencv-python-headless`).

**Rencana perbaikan**
- Pisahkan dependency dasar, pengembangan, dan produksi jika memang membuat deployment lebih jelas.
- Kunci versi yang sudah diuji dan buat file lock/constraints yang dapat direproduksi.
- Hapus paket yang tidak digunakan setelah memeriksa import dan kebutuhan deployment.
- Uji instalasi bersih pada versi Python dan lingkungan hosting yang menjadi target.

### C. Pemeliharaan dan kualitas kode

#### C1. Pengujian otomatis tampaknya belum lengkap

**Bukti yang ditemukan**
- Beberapa file `tests.py` pada aplikasi di repository hanya berisi placeholder atau masih sangat minim.
- File settings menonaktifkan migrasi ketika pengujian berjalan. Hal ini dapat membuat perilaku database pengujian berbeda dari proses deployment sebenarnya.

**Rencana perbaikan**
- Tambahkan pengujian untuk layanan yang penting bagi bisnis terlebih dahulu: penjualan, pembelian, stok, utang/piutang, penyelesaian afkiran, penggajian, dan hak akses kepemilikan data.
- Pertahankan sejumlah kecil pengujian integrasi yang menggunakan migrasi sungguhan.
- Tambahkan CI untuk menjalankan formatting/linting, pemeriksaan sistem Django, dan test pada setiap pull request.
- Jika memungkinkan, lakukan pengujian CI menggunakan jenis database yang sama dengan produksi.

#### C2. Petunjuk instalasi README sudah tidak sesuai atau belum lengkap

**Bukti yang ditemukan**
- README menyebut `cd template`, sedangkan direktori utama repository memiliki `manage.py`.
- README belum mendokumentasikan environment variable yang diperlukan, deployment produksi, konfigurasi OCR, atau arsitektur proyek saat ini.
- README menjelaskan fitur, tetapi belum menjelaskan alur kerja, hubungan data, atau keterbatasan yang diketahui.

**Rencana perbaikan**
- Tulis ulang petunjuk setup sesuai direktori utama dan sistem operasi yang didukung.
- Dokumentasikan konfigurasi environment, migrasi, file statis, perintah test, deployment, backup, dan pemecahan masalah.
- Tambahkan diagram arsitektur serta screenshot yang sesuai dengan tampilan aplikasi saat ini.

#### C3. Batas tanggung jawab antar-model data perlu diperjelas

**Bukti yang ditemukan**
- Nama produk dan kategori bersifat unik secara global pada model yang ditinjau, meskipun data memiliki pemilik. Hal ini berpotensi mencegah bisnis berbeda menggunakan nama produk yang sama.
- Relasi produk/kategori menggunakan penghapusan berantai pada beberapa bagian, padahal transaksi historis mungkin perlu tetap dapat dibaca.
- Ada beberapa konsep yang saling tumpang tindih untuk stok, transaksi manual, pembelian, dan perhitungan laba.

**Rencana perbaikan**
- Tentukan apakah aplikasi ditujukan untuk satu bisnis atau banyak bisnis (multi-tenant). Jika multi-tenant, gunakan batas keunikan per pemilik, misalnya kombinasi pemilik + nama/kode produk.
- Lindungi detail transaksi historis dari penghapusan produk yang tidak disengaja. Pertimbangkan status nonaktif/arsip atau `PROTECT` jika sesuai.
- Tetapkan sumber data utama untuk stok, kas, utang, piutang, dan laba.
- Dokumentasikan hubungan antar-model dan tambahkan constraint database untuk nilai yang valid serta jumlah yang positif.

---

## 3. Inovasi produk yang layak diprioritaskan

Bagian ini merupakan usulan pengembangan produk, bukan fitur yang dipastikan sudah tersedia saat ini.

| Prioritas | Inovasi | Manfaat bisnis | Versi awal yang disarankan |
|---|---|---|---|
| P1 | Buku pergerakan stok | Stok akurat dan mudah ditelusuri | Riwayat MASUK/KELUAR/PENYESUAIAN dengan dokumen sumber |
| P1 | Buku rekening pelanggan/pemasok | Saldo belum dibayar dan riwayat pembayaran lebih jelas | Mutasi per pihak, jatuh tempo, dan catatan pembayaran |
| P1 | Mesin perhitungan laba dan HPP | Mengetahui margin riil setelah penyusutan dan biaya operasional | Perhitungan biaya per batch/lot dengan alokasi biaya yang dapat diatur |
| P2 | Notifikasi stok minimum dan stok tidak wajar | Mengurangi keterlambatan pembelian dan selisih stok | Batas minimum dan notifikasi harian di dashboard |
| P2 | Pelacakan batch/produksi | Menelusuri material sejak PVC masuk hingga penyortiran/penggilingan/hasil keluar | ID batch, berat masuk, penyusutan, berat hasil, dan yield |
| P2 | Barcode/QR produk dan nota | Mempercepat transaksi dan mengurangi kesalahan input | Membuat dan memindai kode produk/QR nota |
| P2 | Input pembelian/penjualan berbantuan OCR | Mengurangi pengetikan manual | OCR mengambil data menjadi draft; pengguna memeriksa sebelum menyimpan |
| P2 | Alur penimbangan yang mengutamakan ponsel | Memudahkan penggunaan di dekat timbangan/gudang | Input angka besar, pemilihan barang cepat, dan draft offline |
| P3 | Asisten bisnis AI (ChimiAI) | Mengubah catatan transaksi menjadi wawasan yang berguna | Jawaban hanya-baca dengan rentang tanggal, total sumber, dan tautan |
| P3 | Alur nota/pengingat melalui WhatsApp | Mempercepat komunikasi dengan pelanggan | Pengiriman nota dan pengingat pembayaran yang disetujui pengguna |
| P3 | Hak akses berbasis peran dan persetujuan | Operasional lebih aman saat jumlah karyawan bertambah | Peran pemilik, admin, kasir, gudang, dan keuangan |
| P3 | Dukungan banyak cabang | Mendukung ekspansi lebih dari satu lokasi | Stok, pengguna, dan laporan berdasarkan cabang |

### Pembeda terkuat: perhitungan keuntungan daur ulang berdasarkan batch

Untuk usaha penggilingan PVC/pralon, POS umum saja belum cukup. Bangun alur yang dapat ditelusuri:

1. Catat material masuk berdasarkan pemasok, jenis material, berat kotor/bersih, harga beli, dan tanggal.
2. Berikan nomor batch/lot.
3. Catat hasil penyortiran dan material afkiran/penolakan.
4. Catat hasil penggilingan, penyusutan, tenaga kerja, bahan bakar, transportasi, dan biaya lainnya.
5. Catat barang keluar berdasarkan pembeli, berat, dan harga jual.
6. Hitung yield, HPP per kg, margin kotor, margin bersih, dan realisasi kas untuk setiap batch.

Fitur ini akan membuat produk jauh lebih khusus dan bernilai dibandingkan aplikasi point of sale biasa.

### Batasan keamanan untuk asisten AI

ChimiAI sebaiknya pada tahap awal berfungsi sebagai **analis hanya-baca**, bukan agen bebas yang dapat mengubah uang atau stok.

- Jawab hanya berdasarkan data yang diizinkan dan sudah dibatasi sesuai pemiliknya.
- Selalu tampilkan rentang tanggal, definisi, dan total sumber di balik suatu angka.
- Bedakan omzet, kas yang diterima, piutang yang belum dibayar, laba kotor, dan laba bersih.
- Beri tahu pengguna jika data tidak lengkap atau tidak konsisten.
- Wajibkan konfirmasi manusia secara eksplisit untuk setiap tindakan tulis di masa mendatang.
- Catat prompt/tindakan dan jangan pernah membuka data milik pengguna lain.

---

## 4. Peta jalan implementasi

### Fase 0 — Stabilkan dan lindungi data (Minggu 1)
- [ ] Buat backup database yang terverifikasi dan uji pemulihannya di lingkungan terpisah.
- [ ] Inventarisasi seluruh view/URL dan petakan model apa saja yang dibaca/diubah.
- [ ] Perbaiki pembatasan kepemilikan data pada afkiran, profil, penjualan, pembelian, produk, pelanggan, karyawan, dan objek terkait.
- [ ] Tambahkan pengujian untuk memastikan akses lintas pengguna ditolak.
- [ ] Nonaktifkan middleware/URL khusus pengembangan pada produksi.
- [ ] Verifikasi pengaturan produksi saat ini dan jalankan pemeriksaan deployment Django.

**Kriteria selesai:** tidak ada akses lintas pengguna pada alur penting yang diuji; pemulihan backup berhasil dibuktikan; konfigurasi produksi terdokumentasi.

### Fase 1 — Ketepatan keuangan dan inventaris (Minggu 2–3)
- [ ] Rancang buku pergerakan stok dan migrasikan saldo stok lama dengan aman.
- [ ] Pusatkan perubahan stok dalam satu service.
- [ ] Pindahkan pembuatan catatan keuangan penjualan/pembelian dari method model `save()`.
- [ ] Buat proses penjualan, pembelian, detail, pembayaran, catatan buku keuangan, dan pergerakan stok berjalan secara atomik.
- [ ] Tambahkan riwayat pembayaran dan rekonsiliasi utang/piutang.
- [ ] Rencanakan dan uji migrasi FloatField ke DecimalField.

**Kriteria selesai:** permintaan berulang tidak menggandakan pergerakan; transaksi yang diedit/dibatalkan tetap dapat direkonsiliasi; total perhitungan konsisten.

### Fase 2 — Pengujian, deployment, dan pemeliharaan (Minggu 4)
- [ ] Tambahkan unit test dan integration test untuk alur kerja penting.
- [ ] Tambahkan pemeriksaan CI untuk test, pemeriksaan Django, dan kualitas kode.
- [ ] Rapikan file dependency dan uji instalasi deployment dari kondisi bersih.
- [ ] Tingkatkan pencatatan log dan penanganan error yang aman bagi pengguna.
- [ ] Perbarui README dan dokumentasi environment.
- [ ] Verifikasi backup terjadwal dan prosedur pemulihan.

**Kriteria selesai:** instalasi baru berhasil mengikuti README; CI lulus; deployment produksi dan langkah pemulihan dapat diulang.

### Fase 3 — Intelijen bisnis dan peningkatan alur kerja (Minggu 5–6)
- [ ] Terapkan pelacakan batch/lot dari material masuk hingga barang keluar.
- [ ] Terapkan perhitungan yield, penyusutan, HPP, dan margin.
- [ ] Tambahkan laporan rekening pemasok/pelanggan dan pengingat pembayaran.
- [ ] Tambahkan notifikasi stok minimum dan dashboard operasional.
- [ ] Tingkatkan kenyamanan penggunaan melalui ponsel untuk aktivitas penimbangan dan gudang.

**Kriteria selesai:** pemilik dapat menelusuri suatu batch dan menjelaskan biaya riil, hasil produksi, margin, serta saldo yang belum dibayar.

### Fase 4 — Inovasi secara terkontrol (Setelah fondasi stabil)
- [ ] Tingkatkan OCR menjadi alur draft yang dapat diperiksa dan divalidasi pengguna.
- [ ] Kembangkan ChimiAI menjadi analisis bisnis hanya-baca dengan referensi ke catatan internal.
- [ ] Tambahkan alur barcode/QR.
- [ ] Tambahkan hak akses berbasis peran dan alur persetujuan.
- [ ] Pertimbangkan dukungan banyak cabang hanya ketika kebutuhan bisnis sudah ada.

**Kriteria selesai:** setiap fitur memiliki ukuran keberhasilan yang jelas, seperti waktu kerja yang dihemat, penurunan kesalahan, atau peningkatan kualitas keputusan.

---

## 5. Struktur teknis yang disarankan

Hindari penulisan ulang aplikasi secara besar-besaran. Lakukan refaktor bertahap dengan memisahkan layanan bisnis:

```text
apps/
  accounts/
  catalog/
  customers/
  inventory/
    models.py
    services.py       # pergerakan stok dan rekonsiliasi
  sales/
    models.py
    services.py       # membuat penjualan, pembayaran, pembatalan
  purchases/
    models.py
    services.py       # menerima pembelian, pembayaran, pembatalan
  finance/
    models.py
    services.py       # buku kas, utang, piutang, laporan
  production/
    models.py         # batch, penyortiran, penggilingan, yield
  workforce/
  analytics/
  assistant/
config/
  settings/
    base.py
    development.py
    production.py
```

Struktur ini adalah arah pengembangan, bukan kewajiban untuk langsung mengganti nama seluruh aplikasi yang ada. Pertahankan URL dan data yang sudah berjalan sambil memisahkan service dan pengujian secara bertahap.

---

## 6. Daftar pekerjaan sprint pertama

Mulai dari perubahan kecil yang mudah ditinjau:

1. Audit setiap view privat untuk memastikan penggunaan `login_required` dan queryset yang dibatasi berdasarkan pemilik.
2. Perbaiki otorisasi daftar/detail/update/settle/create pada afkiran.
3. Lindungi pengeditan profil dan pastikan pengguna hanya dapat mengubah profil miliknya sendiri.
4. Tambahkan pengujian akses lintas pengguna pada penjualan, pembelian, afkiran, produk, pelanggan, dan karyawan.
5. Hilangkan perubahan stok berulang dari `StockIn.save()`; buat stock service yang sudah diuji.
6. Tambahkan pengujian bahwa stok tidak berubah ketika data stock-in yang sama disimpan dua kali.
7. Buat parsing konfigurasi database produksi menjadi eksplisit dan batasi middleware khusus pengembangan.
8. Tambahkan logging untuk kegagalan pencatatan keuangan; hentikan kebiasaan mengabaikan exception akuntansi.
9. Buat perintah/laporan rekonsiliasi untuk stok dan buku kas.
10. Perbarui petunjuk setup dan deployment di README.

## 7. Metrik yang perlu dipantau

- Selisih stok: jumlah menurut sistem dibandingkan hasil hitung fisik.
- Catatan keuangan yang belum direkonsiliasi: dokumen sumber tanpa catatan buku keuangan yang sesuai.
- Tingkat koreksi transaksi.
- Rata-rata waktu pencatatan pembelian/penjualan.
- Tingkat draft OCR yang diterima dan jumlah koreksinya.
- Yield batch dan persentase penyusutan.
- Margin kotor dan bersih per material/batch.
- Total piutang yang belum tertagih dan rata-rata waktu penagihan.
- Keberhasilan serta durasi pemulihan backup.

## 8. Batasan audit dan peninjauan berikutnya

Audit ini didasarkan pada sejumlah file sumber yang dipilih dari branch utama. Aplikasi tidak dijalankan; migrasi tidak dieksekusi; data database produksi tidak diperiksa; template/JavaScript tidak diuji; seluruh endpoint tidak diperiksa; dan konfigurasi hosting aktif tidak divalidasi. Secara khusus, alur lengkap penjualan/pembelian, implementasi ChimiAI, layanan OCR, dan seluruh perhitungan laporan perlu ditinjau lebih lanjut sebelum keputusan deployment dibuat.

**Rekomendasi:** jangan mulai dari fitur AI atau desain ulang tampilan. Amankan terlebih dahulu batas akses data pengguna dan pastikan perhitungan stok/kas/laba dapat dipercaya. Perbaikan tersebut akan menjadi fondasi bagi seluruh fitur berikutnya.
