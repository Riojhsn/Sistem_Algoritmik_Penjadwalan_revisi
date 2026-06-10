from __future__ import annotations

import argparse
import sys
from pathlib import Path
from tkinter import TclError

from penjadwal_ujian.antarmuka import jalankan_antarmuka
from penjadwal_ujian.layanan import jalankan_penjadwalan


# Kelas ini hanya mengubah teks bantuan argparse agar terasa konsisten
# dengan bahasa aplikasi, yaitu bahasa Indonesia.
class PenguraiBahasaIndonesia(argparse.ArgumentParser):
    def format_usage(self) -> str:
        # argparse bawaan memakai label "usage:"; di sini diganti menjadi "penggunaan:".
        return super().format_usage().replace("usage:", "penggunaan:")

    def format_help(self) -> str:
        # Bantuan lengkap juga disesuaikan supaya opsi terminal mudah dibaca pengguna lokal.
        return (
            super()
            .format_help()
            .replace("usage:", "penggunaan:")
            .replace("optional arguments:", "pilihan:")
            .replace("options:", "pilihan:")
        )


def baca_argumen() -> argparse.Namespace:
    # Semua argumen terminal dikumpulkan dalam satu fungsi agar fungsi utama tetap ringkas.
    pengurai = PenguraiBahasaIndonesia(
        add_help=False,
        description="Penentuan jadwal ujian kampus menggunakan algoritma Cabang dan Batas.",
    )
    # Opsi bantuan dibuat manual karena labelnya ingin menggunakan istilah Indonesia.
    pengurai.add_argument(
        "-h",
        "--bantuan",
        action="help",
        help="Tampilkan bantuan ini lalu keluar.",
    )
    pengurai.add_argument(
        "--help",
        action="help",
        help=argparse.SUPPRESS,
    )
    pengurai.add_argument(
        "--tanpa-gui",
        dest="tanpa_gui",
        action="store_true",
        help="Jalankan lewat terminal tanpa membuka tampilan GUI.",
    )
    # Lokasi data dan file keluaran diberi nilai bawaan agar program langsung bisa dicoba.
    pengurai.add_argument(
        "--direktori-data",
        dest="direktori_data",
        default="data/mentah",
        help="Folder berisi CSV dataset Kaggle.",
    )
    pengurai.add_argument(
        "--keluaran",
        dest="keluaran",
        default="keluaran/jadwal_ujian.csv",
        help="Lokasi file hasil jadwal CSV.",
    )
    pengurai.add_argument(
        "--maks-simpul",
        dest="maks_simpul",
        type=int,
        default=250_000,
        help="Batas simpul pencarian Cabang dan Batas.",
    )
    # Batas simpul dan waktu menjaga pencarian tidak berjalan terlalu lama pada dataset besar.
    pengurai.add_argument(
        "--batas-waktu",
        dest="batas_waktu",
        type=float,
        default=30.0,
        help="Batas waktu pencarian dalam detik.",
    )
    pengurai.add_argument(
        "--maks-simpul-pohon",
        dest="maks_simpul_pohon",
        type=int,
        default=2_000,
        help="Batas node yang ditampilkan pada visualisasi pohon Cabang dan Batas.",
    )
    pengurai.add_argument(
        "--izinkan-slot-waktu-tidak-valid",
        dest="izinkan_slot_waktu_tidak_valid",
        action="store_true",
        help="Pakai juga slot waktu yang waktu_selesai-nya tidak lebih besar dari waktu_mulai.",
    )
    return pengurai.parse_args()


def utama() -> int:
    argumen = baca_argumen()
    # Jika program dijalankan tanpa argumen, pengguna diarahkan ke GUI.
    # Jika ada argumen, program dianggap sedang dipakai lewat terminal.
    membuka_gui = not argumen.tanpa_gui and len(sys.argv) == 1
    if membuka_gui:
        try:
            return jalankan_antarmuka()
        except TclError as exc:
            # Pada server/headless environment, Tkinter bisa gagal membuka jendela.
            # Ketika itu terjadi, program tetap melanjutkan lewat mode terminal.
            print(f"GUI tidak dapat dibuka: {exc}")
            print("Melanjutkan lewat mode terminal.")

    try:
        # Jalankan alur utama: muat data, cari jadwal, validasi, lalu tulis keluaran.
        ringkasan = jalankan_penjadwalan(
            direktori_data=Path(argumen.direktori_data),
            jalur_keluaran=Path(argumen.keluaran),
            maks_simpul=argumen.maks_simpul,
            batas_waktu_detik=argumen.batas_waktu,
            maks_simpul_pohon=argumen.maks_simpul_pohon,
            izinkan_slot_waktu_tidak_valid=argumen.izinkan_slot_waktu_tidak_valid,
        )
    except Exception as exc:
        # Semua galat ditampilkan singkat agar cocok untuk penggunaan terminal.
        print(exc)
        return 1

    # Ringkasan dicetak baris per baris agar output CLI mudah dibaca dan mudah disalin.
    for baris in ringkasan.sebagai_baris():
        print(baris)
    # Kode keluar 2 menandai jadwal dibuat tetapi masih ada pelanggaran validasi.
    return 2 if ringkasan.galat else 0


if __name__ == "__main__":
    # raise SystemExit memastikan nilai balik utama() menjadi exit code proses.
    raise SystemExit(utama())
