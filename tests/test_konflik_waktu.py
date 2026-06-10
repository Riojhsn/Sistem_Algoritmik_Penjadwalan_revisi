from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from penjadwal_ujian.cabang_batas import PenjadwalCabangBatas, validasi_jadwal
from penjadwal_ujian.model import MataKuliah, Pengawas, Penempatan, Ruangan, SlotWaktu, Ujian
from penjadwal_ujian.pemuat_data import DataPenjadwalan
from penjadwal_ujian.pengekspor import tulis_pohon_cabang_batas_html


def _buat_data_minimal() -> DataPenjadwalan:
    ruangan = {
        "R1": Ruangan("R1", "A", "101", 10, "Classroom"),
    }
    pengawas = {
        "P1": Pengawas("P1", "Ana", "Wijaya", "ana@example.test", "Informatika"),
    }
    mata_kuliah = {
        "C1": MataKuliah("C1", "Algoritma", "Informatika", 3, ""),
        "C2": MataKuliah("C2", "Basis Data", "Informatika", 3, ""),
    }
    slot_waktu = {
        "S1": SlotWaktu("S1", "Monday", "09:00", "10:00", 0),
        "S2": SlotWaktu("S2", "Monday", "09:30", "10:30", 1),
        "S3": SlotWaktu("S3", "Monday", "10:00", "11:00", 2),
    }
    ujian = {
        "C1": Ujian(mata_kuliah["C1"], frozenset(f"A{i}" for i in range(10))),
        "C2": Ujian(mata_kuliah["C2"], frozenset(f"B{i}" for i in range(10))),
    }
    return DataPenjadwalan(
        ruangan=ruangan,
        pengawas=pengawas,
        mata_kuliah=mata_kuliah,
        slot_waktu=slot_waktu,
        slot_waktu_diabaikan={},
        ujian=ujian,
        mata_kuliah_mahasiswa={},
        jumlah_bentrok={},
    )


class TesKonflikWaktu(unittest.TestCase):
    def test_validasi_menangkap_ruangan_di_slot_bertumpang_tindih(self) -> None:
        data = _buat_data_minimal()
        galat = validasi_jadwal(
            data,
            (
                Penempatan("C1", "S1", ("R1",), ("P1",), 10),
                Penempatan("C2", "S2", ("R1",), ("P1",), 10),
            ),
        )

        self.assertTrue(any("Ruangan bentrok" in pesan for pesan in galat))
        self.assertTrue(any("Pengawas bentrok" in pesan for pesan in galat))

    def test_penjadwal_memilih_slot_tidak_overlap_saat_ruangan_sama(self) -> None:
        data = _buat_data_minimal()
        hasil = PenjadwalCabangBatas(
            data,
            maks_simpul=1_000,
            batas_waktu_detik=5,
        ).selesaikan()

        self.assertEqual([], validasi_jadwal(data, hasil.penempatan))
        self.assertEqual({"S1", "S3"}, {item.id_slot_waktu for item in hasil.penempatan})
        self.assertTrue(hasil.pohon_pencarian)
        self.assertEqual(None, hasil.pohon_pencarian[0].id_induk)
        self.assertIn("solusi_terbaik", {simpul.status for simpul in hasil.pohon_pencarian})

    def test_visualisasi_pohon_bisa_dipotong_saat_node_mencapai_batas(self) -> None:
        data = _buat_data_minimal()
        hasil = PenjadwalCabangBatas(
            data,
            maks_simpul=1_000,
            batas_waktu_detik=5,
            maks_simpul_pohon=2,
        ).selesaikan()

        self.assertEqual(2, len(hasil.pohon_pencarian))
        self.assertTrue(hasil.pohon_pencarian_terpotong)

    def test_visualisasi_pohon_html_memuat_node_algoritma(self) -> None:
        data = _buat_data_minimal()
        hasil = PenjadwalCabangBatas(
            data,
            maks_simpul=1_000,
            batas_waktu_detik=5,
            maks_simpul_pohon=50,
        ).selesaikan()

        with TemporaryDirectory() as direktori:
            jalur = Path(direktori) / "pohon.html"
            tulis_pohon_cabang_batas_html(data, hasil, jalur)
            html = jalur.read_text(encoding="utf-8")

        self.assertIn("Visualisasi Pohon Branch", html)
        self.assertIn('id="graf-pohon"', html)
        self.assertIn('id="kanvas-pohon"', html)
        self.assertIn("Gunakan mouse untuk drag dan scroll untuk zoom", html)
        self.assertIn("Solusi Terbaik", html)
        self.assertIn("Algoritma", html)


if __name__ == "__main__":
    unittest.main()
