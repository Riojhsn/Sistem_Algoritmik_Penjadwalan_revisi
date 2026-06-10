# Penjadwalan Ujian Kampus dengan Cabang dan Batas

Proyek ini membuat jadwal ujian berdasarkan dataset Kaggle **University Exam Scheduling**:
<https://www.kaggle.com/datasets/smrezwanulazad/exam-schedule>

Model yang dipakai:

- Setiap mata kuliah dijadwalkan tepat satu kali.
- Satu ujian dapat memakai beberapa ruangan karena jumlah peserta per mata kuliah lebih besar dari kapasitas satu ruangan pada dataset.
- Setiap ruangan pada satu ujian membutuhkan satu pengawas.
- Mahasiswa tidak boleh memiliki dua ujian pada slot waktu yang sama.
- Ruangan tidak boleh dipakai oleh dua ujian pada rentang waktu yang bertumpang tindih.
- Pengawas tidak boleh mengawasi dua ujian pada rentang waktu yang bertumpang tindih.
- Slot waktu dengan `end_time <= start_time` diabaikan secara default karena beberapa baris pada dataset sintetis memiliki jam tidak valid.
- Tujuan utama algoritma Cabang dan Batas adalah meminimalkan jumlah slot waktu terpakai.
- Tujuan tambahan adalah meminimalkan kapasitas sisa dan jumlah pemakaian ruangan.

## Cara Menjalankan

Unduh dataset:

```bash
python3 skrip/unduh_dataset.py
```

Jika endpoint Kaggle meminta login, unduh manual dari halaman dataset lalu ekstrak semua CSV ke folder `data/mentah/`.

Jalankan aplikasi GUI:

```bash
python3 main.py
```

Di tampilan GUI, pilih direktori data, pilih lokasi file keluaran, lalu tekan **Jalankan Penjadwalan**. Ringkasan hasil akan muncul di panel hasil. Tombol **Buka Laporan** membuka tabel jadwal, sedangkan **Buka Pohon** membuka visualisasi pohon algoritma Cabang dan Batas.

Jika ingin menjalankan lewat terminal:

```bash
python3 main.py --tanpa-gui --direktori-data data/mentah --keluaran keluaran/jadwal_ujian.csv
```

Jumlah node pada visualisasi pohon default adalah 2.000 node dan bisa diatur agar laporan tetap ringan:

```bash
python3 main.py --tanpa-gui --maks-simpul-pohon 3000
```

Jika ingin memakai semua slot waktu mentah dari dataset walaupun ada jam tidak valid:

```bash
python3 main.py --tanpa-gui --izinkan-slot-waktu-tidak-valid
```

Hasil jadwal akan dibuat di:

```text
keluaran/jadwal_ujian.csv
keluaran/jadwal_ujian.html
keluaran/jadwal_ujian_pohon.html
```

CSV keluaran disusun dengan format satu baris per ruangan. Setiap baris berisi satu ruangan
dan satu pengawas, sehingga tidak ada kolom yang berisi daftar panjang. File laporan HTML
dengan nama yang sama juga dibuat otomatis di samping CSV untuk tampilan tabel yang lebih rapi,
lengkap dengan pencarian dan filter hari, jurusan, serta status slot.
File `*_pohon.html` berisi visualisasi pohon Cabang dan Batas: node kandidat, node layak,
node yang dipangkas, node tidak layak, bound slot, kapasitas sisa, ruangan, dan pengawas.

## Struktur Kode

```text
penjadwal_ujian/
  pemuat_data.py    # Membaca CSV dan membentuk data ujian
  cabang_batas.py   # Algoritma Cabang dan Batas serta validasi batasan wajib
  layanan.py        # Fungsi layanan untuk menjalankan penjadwalan
  antarmuka.py      # Tampilan GUI Tkinter
  pengekspor.py     # Ekspor hasil ke CSV dan laporan HTML
  model.py          # Dataclass untuk ruangan, pengawas, mata kuliah, slot waktu, ujian, dan penempatan
main.py             # Pintu masuk GUI dan mode terminal
skrip/unduh_dataset.py
```

## Catatan Dataset

Dataset berisi `classrooms.csv`, `courses.csv`, `instructors.csv`, `schedule.csv`, `students.csv`, dan `timeslots.csv`. File `schedule.csv` dipakai untuk membentuk daftar mahasiswa yang mengambil setiap mata kuliah dan untuk menghitung konflik antar mata kuliah.
