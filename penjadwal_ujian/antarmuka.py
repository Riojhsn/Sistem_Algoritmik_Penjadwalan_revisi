from __future__ import annotations

import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .layanan import RingkasanPenjadwalan, jalankan_penjadwalan


_BATAS_PREVIEW = 8
_NAMA_HARI = {
    "Monday": "Senin",
    "Tuesday": "Selasa",
    "Wednesday": "Rabu",
    "Thursday": "Kamis",
    "Friday": "Jumat",
    "Saturday": "Sabtu",
    "Sunday": "Minggu",
}


# Kelas utama GUI berbasis Tkinter untuk menjalankan penjadwalan tanpa terminal.
class AplikasiPenjadwalUjian(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        # Konfigurasi dasar jendela aplikasi.
        self.title("Penjadwalan Ujian Kampus")
        self.geometry("1080x700")
        self.minsize(960, 620)

        # StringVar/BooleanVar dipakai agar nilai input mudah dibaca dan diubah oleh widget Tkinter.
        self.direktori_data = tk.StringVar(value="data/mentah")
        self.jalur_keluaran = tk.StringVar(value="keluaran/jadwal_ujian.csv")
        self.maks_simpul = tk.StringVar(value="250000")
        self.batas_waktu = tk.StringVar(value="30")
        self.maks_simpul_pohon = tk.StringVar(value="2000")
        self.izinkan_slot_tidak_valid = tk.BooleanVar(value=False)
        self.status = tk.StringVar(value="Siap menjalankan penjadwalan.")
        # Ringkasan terakhir disimpan agar tombol "Buka Laporan" tahu file mana yang dibuka.
        self.hasil_terakhir: RingkasanPenjadwalan | None = None

        self._atur_tampilan()

    def _atur_tampilan(self) -> None:
        # Grid utama dibagi dua: panel kontrol di kiri dan panel hasil di kanan.
        self.columnconfigure(0, weight=0)
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)

        # Panel kontrol berisi input path, parameter pencarian, dan tombol aksi.
        panel_kontrol = ttk.Frame(self, padding=18)
        panel_kontrol.grid(row=0, column=0, sticky="ns")

        # Panel hasil berisi ringkasan teks yang bisa digulir.
        panel_hasil = ttk.Frame(self, padding=(0, 18, 18, 18))
        panel_hasil.grid(row=0, column=1, sticky="nsew")
        panel_hasil.rowconfigure(1, weight=1)
        panel_hasil.rowconfigure(3, weight=0)
        panel_hasil.columnconfigure(0, weight=1)

        ttk.Label(
            panel_kontrol,
            text="Penjadwalan Ujian",
            font=("TkDefaultFont", 16, "bold"),
        ).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 16))

        # Dua input jalur memakai helper yang sama agar layout tombol "Pilih" konsisten.
        self._buat_input_jalur(
            panel_kontrol,
            baris=1,
            label="Direktori data",
            variabel=self.direktori_data,
            perintah=self._pilih_direktori_data,
        )
        self._buat_input_jalur(
            panel_kontrol,
            baris=3,
            label="File keluaran",
            variabel=self.jalur_keluaran,
            perintah=self._pilih_file_keluaran,
        )

        # Parameter pencarian dipakai langsung oleh algoritma Cabang dan Batas.
        ttk.Label(panel_kontrol, text="Maks simpul").grid(row=5, column=0, sticky="w", pady=(16, 4))
        ttk.Spinbox(
            panel_kontrol,
            from_=1,
            to=10_000_000,
            increment=10_000,
            textvariable=self.maks_simpul,
            width=18,
        ).grid(row=6, column=0, columnspan=3, sticky="ew")

        ttk.Label(panel_kontrol, text="Batas waktu (detik)").grid(row=7, column=0, sticky="w", pady=(12, 4))
        ttk.Spinbox(
            panel_kontrol,
            from_=1,
            to=3600,
            increment=5,
            textvariable=self.batas_waktu,
            width=18,
        ).grid(row=8, column=0, columnspan=3, sticky="ew")

        ttk.Label(panel_kontrol, text="Maks node pohon").grid(row=9, column=0, sticky="w", pady=(12, 4))
        ttk.Spinbox(
            panel_kontrol,
            from_=1,
            to=10_000,
            increment=100,
            textvariable=self.maks_simpul_pohon,
            width=18,
        ).grid(row=10, column=0, columnspan=3, sticky="ew")

        ttk.Checkbutton(
            panel_kontrol,
            text="Izinkan slot waktu tidak valid",
            variable=self.izinkan_slot_tidak_valid,
        ).grid(row=11, column=0, columnspan=3, sticky="w", pady=(14, 18))

        # Tombol utama memvalidasi input dan menjalankan proses di background thread.
        self.tombol_jalankan = ttk.Button(
            panel_kontrol,
            text="Jalankan Penjadwalan",
            command=self._jalankan_dari_gui,
        )
        self.tombol_jalankan.grid(row=12, column=0, columnspan=3, sticky="ew")

        self.tombol_buka = ttk.Button(
            panel_kontrol,
            text="Buka Laporan",
            command=self._buka_hasil,
            state=tk.DISABLED,
        )
        self.tombol_buka.grid(row=13, column=0, columnspan=3, sticky="ew", pady=(8, 0))

        self.tombol_buka_pohon = ttk.Button(
            panel_kontrol,
            text="Buka Pohon",
            command=self._buka_pohon,
            state=tk.DISABLED,
        )
        self.tombol_buka_pohon.grid(row=14, column=0, columnspan=3, sticky="ew", pady=(8, 0))

        # Progressbar indeterminate dipakai karena durasi pencarian bergantung pada dataset.
        self.progres = ttk.Progressbar(panel_kontrol, mode="indeterminate")
        self.progres.grid(row=15, column=0, columnspan=3, sticky="ew", pady=(18, 8))
        ttk.Label(panel_kontrol, textvariable=self.status, wraplength=280).grid(
            row=16,
            column=0,
            columnspan=3,
            sticky="ew",
        )

        ttk.Label(
            panel_hasil,
            text="Hasil",
            font=("TkDefaultFont", 14, "bold"),
        ).grid(row=0, column=0, sticky="w", pady=(0, 10))

        bingkai_teks = ttk.Frame(panel_hasil)
        bingkai_teks.grid(row=1, column=0, sticky="nsew")
        bingkai_teks.rowconfigure(0, weight=1)
        bingkai_teks.columnconfigure(0, weight=1)

        self.teks_hasil = tk.Text(
            bingkai_teks,
            wrap="word",
            height=18,
            relief="solid",
            borderwidth=1,
            padx=12,
            pady=12,
        )
        self.teks_hasil.grid(row=0, column=0, sticky="nsew")
        # Scrollbar membuat ringkasan panjang tetap bisa dibaca di panel yang sama.
        gulir = ttk.Scrollbar(bingkai_teks, orient="vertical", command=self.teks_hasil.yview)
        gulir.grid(row=0, column=1, sticky="ns")
        self.teks_hasil.configure(yscrollcommand=gulir.set, state=tk.DISABLED)

        ttk.Label(
            panel_hasil,
            text="Preview Jadwal",
            font=("TkDefaultFont", 12, "bold"),
        ).grid(row=2, column=0, sticky="w", pady=(14, 6))

        bingkai_preview = ttk.Frame(panel_hasil)
        bingkai_preview.grid(row=3, column=0, sticky="ew")
        bingkai_preview.columnconfigure(0, weight=1)

        kolom_preview = ("waktu", "mata_kuliah", "peserta", "ruangan", "petugas", "sisa")
        self.tabel_preview = ttk.Treeview(
            bingkai_preview,
            columns=kolom_preview,
            show="headings",
            height=7,
        )
        self.tabel_preview.grid(row=0, column=0, sticky="ew")
        self.tabel_preview.heading("waktu", text="Waktu")
        self.tabel_preview.heading("mata_kuliah", text="Mata Kuliah")
        self.tabel_preview.heading("peserta", text="Peserta")
        self.tabel_preview.heading("ruangan", text="Ruangan")
        self.tabel_preview.heading("petugas", text="Petugas")
        self.tabel_preview.heading("sisa", text="Sisa Kursi")
        self.tabel_preview.column("waktu", width=145, minwidth=120, stretch=False)
        self.tabel_preview.column("mata_kuliah", width=240, minwidth=180, stretch=True)
        self.tabel_preview.column("peserta", width=72, minwidth=64, stretch=False, anchor=tk.E)
        self.tabel_preview.column("ruangan", width=160, minwidth=120, stretch=True)
        self.tabel_preview.column("petugas", width=190, minwidth=150, stretch=True)
        self.tabel_preview.column("sisa", width=80, minwidth=72, stretch=False, anchor=tk.E)

        gulir_preview = ttk.Scrollbar(
            bingkai_preview,
            orient="vertical",
            command=self.tabel_preview.yview,
        )
        gulir_preview.grid(row=0, column=1, sticky="ns")
        self.tabel_preview.configure(yscrollcommand=gulir_preview.set)
        self._atur_preview_kosong()
        self._tulis_hasil(
            "Pilih data dan tekan Jalankan Penjadwalan.\n\n"
            "Hasil ringkasan, detail petugas, dan lokasi laporan akan tampil di sini."
        )

    def _buat_input_jalur(
        self,
        induk: ttk.Frame,
        baris: int,
        label: str,
        variabel: tk.StringVar,
        perintah,
    ) -> None:
        # Helper kecil ini mengurangi pengulangan untuk input direktori dan file keluaran.
        ttk.Label(induk, text=label).grid(row=baris, column=0, sticky="w", pady=(0, 4))
        ttk.Entry(induk, textvariable=variabel, width=32).grid(
            row=baris + 1,
            column=0,
            columnspan=2,
            sticky="ew",
        )
        ttk.Button(induk, text="Pilih", command=perintah).grid(
            row=baris + 1,
            column=2,
            sticky="ew",
            padx=(8, 0),
        )

    def _pilih_direktori_data(self) -> None:
        # Dialog direktori memudahkan pengguna memilih folder berisi CSV dataset.
        pilihan = filedialog.askdirectory(
            title="Pilih direktori data",
            initialdir=self.direktori_data.get() or ".",
        )
        if pilihan:
            self.direktori_data.set(pilihan)

    def _pilih_file_keluaran(self) -> None:
        # Dialog simpan memastikan nama file keluaran berakhiran .csv secara bawaan.
        pilihan = filedialog.asksaveasfilename(
            title="Pilih file keluaran",
            initialfile=Path(self.jalur_keluaran.get()).name,
            defaultextension=".csv",
            filetypes=[("Berkas CSV", "*.csv"), ("Semua berkas", "*.*")],
        )
        if pilihan:
            self.jalur_keluaran.set(pilihan)

    def _jalankan_dari_gui(self) -> None:
        # Nilai dari spinbox masih berbentuk string, jadi perlu divalidasi sebelum dipakai.
        try:
            maks_simpul = int(self.maks_simpul.get())
            batas_waktu = float(self.batas_waktu.get())
            maks_simpul_pohon = int(self.maks_simpul_pohon.get())
            if maks_simpul <= 0 or batas_waktu <= 0 or maks_simpul_pohon <= 0:
                raise ValueError
        except ValueError:
            messagebox.showerror(
                "Masukan tidak valid",
                "Maks simpul, batas waktu, dan maks node pohon harus berupa angka positif.",
            )
            return

        # UI dikunci sementara agar pengguna tidak menjalankan proses ganda.
        self._atur_sibuk(True)
        self._tulis_hasil("Penjadwalan sedang berjalan...")
        self._atur_preview_kosong("Preview akan muncul setelah jadwal selesai.")
        # Pencarian dilakukan di thread terpisah supaya jendela tidak freeze.
        thread = threading.Thread(
            target=self._pekerjaan_penjadwalan,
            args=(maks_simpul, batas_waktu, maks_simpul_pohon),
            daemon=True,
        )
        thread.start()

    def _pekerjaan_penjadwalan(
        self,
        maks_simpul: int,
        batas_waktu: float,
        maks_simpul_pohon: int,
    ) -> None:
        # Fungsi ini berjalan di background thread; update GUI dikirim kembali lewat self.after().
        try:
            ringkasan = jalankan_penjadwalan(
                direktori_data=self.direktori_data.get(),
                jalur_keluaran=self.jalur_keluaran.get(),
                maks_simpul=maks_simpul,
                batas_waktu_detik=batas_waktu,
                maks_simpul_pohon=maks_simpul_pohon,
                izinkan_slot_waktu_tidak_valid=self.izinkan_slot_tidak_valid.get(),
            )
        except Exception as exc:
            self.after(0, lambda: self._tampilkan_galat(exc))
            return

        # Tkinter harus di-update dari thread utama, sehingga hasil dikirim memakai callback after().
        self.after(0, lambda: self._tampilkan_ringkasan(ringkasan))

    def _tampilkan_ringkasan(self, ringkasan: RingkasanPenjadwalan) -> None:
        # Simpan hasil terakhir, tampilkan ringkasan, lalu aktifkan tombol laporan jika ada jadwal.
        self.hasil_terakhir = ringkasan
        self._tulis_hasil("\n".join(ringkasan.sebagai_baris()))
        self._isi_preview(ringkasan)
        self.status.set("Penjadwalan selesai.")
        self.tombol_buka.configure(state=tk.NORMAL if ringkasan.hasil.penempatan else tk.DISABLED)
        self.tombol_buka_pohon.configure(state=tk.NORMAL if ringkasan.jalur_pohon else tk.DISABLED)
        self._atur_sibuk(False)

    def _tampilkan_galat(self, exc: Exception) -> None:
        # Galat ditampilkan di panel hasil dan juga sebagai dialog agar terlihat jelas.
        self.status.set("Penjadwalan gagal.")
        self._tulis_hasil(f"Terjadi galat:\n{exc}")
        self._atur_preview_kosong("Tidak ada preview karena proses gagal.")
        self._atur_sibuk(False)
        messagebox.showerror("Penjadwalan gagal", str(exc))

    def _atur_sibuk(self, sibuk: bool) -> None:
        # State sibuk mengatur tombol dan progressbar selama algoritma berjalan.
        self.tombol_jalankan.configure(state=tk.DISABLED if sibuk else tk.NORMAL)
        if sibuk:
            self.tombol_buka.configure(state=tk.DISABLED)
            self.tombol_buka_pohon.configure(state=tk.DISABLED)
            self.progres.start(12)
            self.status.set("Menjalankan algoritma...")
        else:
            self.progres.stop()

    def _tulis_hasil(self, isi: str) -> None:
        # Text widget dibuat read-only, jadi state dibuka sebentar saat isi diperbarui.
        self.teks_hasil.configure(state=tk.NORMAL)
        self.teks_hasil.delete("1.0", tk.END)
        self.teks_hasil.insert(tk.END, isi)
        self.teks_hasil.configure(state=tk.DISABLED)

    def _hapus_preview(self) -> None:
        for item in self.tabel_preview.get_children():
            self.tabel_preview.delete(item)

    def _atur_preview_kosong(self, pesan: str = "Belum ada hasil untuk ditampilkan.") -> None:
        self._hapus_preview()
        self.tabel_preview.insert("", tk.END, values=("", pesan, "", "", "", ""))

    def _isi_preview(self, ringkasan: RingkasanPenjadwalan) -> None:
        self._hapus_preview()
        baris_preview = self._buat_baris_preview(ringkasan)
        if not baris_preview:
            self._atur_preview_kosong("Belum ada jadwal yang bisa ditampilkan.")
            return

        for baris in baris_preview[:_BATAS_PREVIEW]:
            self.tabel_preview.insert("", tk.END, values=baris)
        sisa = len(baris_preview) - _BATAS_PREVIEW
        if sisa > 0:
            self.tabel_preview.insert(
                "",
                tk.END,
                values=("", f"... {sisa} jadwal lainnya ada di laporan.", "", "", "", ""),
            )

    def _buat_baris_preview(self, ringkasan: RingkasanPenjadwalan) -> list[tuple[str, str, str, str, str, str]]:
        def kunci_penempatan(id_mata_kuliah: str, id_slot_waktu: str) -> tuple[int, str]:
            slot = ringkasan.data.slot_waktu.get(id_slot_waktu)
            ujian = ringkasan.data.ujian[id_mata_kuliah]
            return (slot.urutan if slot else 999_999, ujian.mata_kuliah.nama_mata_kuliah)

        baris_preview = []
        for penempatan in sorted(
            ringkasan.hasil.penempatan,
            key=lambda item: kunci_penempatan(item.id_mata_kuliah, item.id_slot_waktu),
        ):
            ujian = ringkasan.data.ujian[penempatan.id_mata_kuliah]
            slot = ringkasan.data.slot_waktu.get(penempatan.id_slot_waktu)
            if slot is None:
                waktu = penempatan.id_slot_waktu
            else:
                hari = _NAMA_HARI.get(slot.hari, slot.hari)
                waktu = f"{hari} {slot.waktu_mulai}-{slot.waktu_selesai}"

            nama_ruangan = []
            for id_ruangan in penempatan.id_ruangan:
                ruangan = ringkasan.data.ruangan.get(id_ruangan)
                nama_ruangan.append(ruangan.nama_tampilan if ruangan else id_ruangan)

            nama_petugas = []
            for id_pengawas in penempatan.id_pengawas:
                pengawas = ringkasan.data.pengawas.get(id_pengawas)
                nama_petugas.append(pengawas.nama_lengkap if pengawas else id_pengawas)

            mata_kuliah = (
                f"{ujian.mata_kuliah.id_mata_kuliah} - "
                f"{ujian.mata_kuliah.nama_mata_kuliah}"
            )
            baris_preview.append(
                (
                    waktu,
                    mata_kuliah,
                    str(ujian.jumlah_peserta),
                    ", ".join(nama_ruangan),
                    f"{len(nama_petugas)}: {', '.join(nama_petugas)}",
                    str(penempatan.total_kapasitas - ujian.jumlah_peserta),
                )
            )
        return baris_preview

    def _buka_hasil(self) -> None:
        # Tidak ada yang dibuka jika pengguna belum pernah menjalankan penjadwalan.
        if self.hasil_terakhir is None:
            return
        jalur = self.hasil_terakhir.jalur_laporan or self.hasil_terakhir.jalur_keluaran
        self._buka_berkas(jalur)

    def _buka_pohon(self) -> None:
        if self.hasil_terakhir is None or self.hasil_terakhir.jalur_pohon is None:
            return
        self._buka_berkas(self.hasil_terakhir.jalur_pohon)

    def _buka_berkas(self, jalur: Path) -> None:
        if not jalur.exists():
            messagebox.showwarning("File tidak ditemukan", f"File belum ditemukan: {jalur}")
            return
        # Perintah pembuka file berbeda antara macOS, Windows, dan Linux.
        if sys.platform == "darwin":
            subprocess.Popen(["open", str(jalur)])
        elif sys.platform.startswith("win"):
            subprocess.Popen(["cmd", "/c", "start", "", str(jalur)])
        else:
            subprocess.Popen(["xdg-open", str(jalur)])


def jalankan_antarmuka() -> int:
    # Fungsi pembungkus ini dipanggil dari main.py ketika mode GUI dipilih.
    aplikasi = AplikasiPenjadwalUjian()
    aplikasi.mainloop()
    return 0
