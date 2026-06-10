from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from penjadwal_ujian.pengekspor import tulis_jadwal_html


def _baris_laporan() -> list[dict[str, object]]:
    return [
        {
            "No Ujian": 1,
            "Ruang Ke": 1,
            "Hari": "Senin",
            "Jam Mulai": "09:00",
            "Jam Selesai": "10:00",
            "Kode Mata Kuliah": "IF101",
            "Mata Kuliah": "Algoritma",
            "Jurusan": "Informatika",
            "Total Peserta Ujian": 40,
            "Ruangan": "A-101",
            "Kapasitas Ruang": 50,
            "Pengawas": "Ana Wijaya",
            "Total Kapasitas Ujian": 50,
            "Sisa Kursi Ujian": 10,
            "Status Slot": "Valid",
        },
        {
            "No Ujian": 2,
            "Ruang Ke": 1,
            "Hari": "Selasa",
            "Jam Mulai": "11:00",
            "Jam Selesai": "10:30",
            "Kode Mata Kuliah": "RD201",
            "Mata Kuliah": "Riset Produk",
            "Jurusan": "R&D",
            "Total Peserta Ujian": 20,
            "Ruangan": "B-201",
            "Kapasitas Ruang": 30,
            "Pengawas": "Budi Santoso",
            "Total Kapasitas Ujian": 30,
            "Sisa Kursi Ujian": 10,
            "Status Slot": "Periksa jam selesai",
        },
    ]


class TesLaporanHtml(unittest.TestCase):
    def test_laporan_html_memiliki_filter_dan_data_baris(self) -> None:
        with TemporaryDirectory() as direktori:
            jalur = Path(direktori) / "laporan.html"
            tulis_jadwal_html(_baris_laporan(), jalur)
            html = jalur.read_text(encoding="utf-8")

        self.assertIn('id="pencarian"', html)
        self.assertIn('id="filter-hari"', html)
        self.assertIn('id="filter-jurusan"', html)
        self.assertIn('id="filter-status"', html)
        self.assertIn('id="jumlah-terlihat"', html)
        self.assertIn('id="pesan-kosong"', html)
        self.assertIn('function terapkanFilter()', html)
        self.assertIn('data-hari="Senin"', html)
        self.assertIn('data-jurusan="R&amp;D"', html)
        self.assertIn('<option value="R&amp;D">R&amp;D</option>', html)


if __name__ == "__main__":
    unittest.main()
