from __future__ import annotations

import time
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from .cabang_batas import PenjadwalCabangBatas, validasi_jadwal
from .model import HasilJadwal
from .pemuat_data import DataPenjadwalan, muat_data
from .pengekspor import tulis_jadwal_csv, _tulis_pohon_cabang_batas_html_daftar


_NAMA_HARI = {
    "Monday": "Senin",
    "Tuesday": "Selasa",
    "Wednesday": "Rabu",
    "Thursday": "Kamis",
    "Friday": "Jumat",
    "Saturday": "Sabtu",
    "Sunday": "Minggu",
}


@dataclass(frozen=True)
class RingkasanSlot:
    nama_slot: str
    jumlah_ujian: int
    jumlah_ruangan: int
    jumlah_pengawas: int


# Dataclass ini menjadi objek hasil yang dikembalikan ke CLI dan GUI.
# Isinya bukan hanya jadwal, tetapi juga data sumber, validasi, dan lokasi file keluaran.
@dataclass(frozen=True)
class RingkasanPenjadwalan:
    data: DataPenjadwalan
    hasil: HasilJadwal
    galat: tuple[str, ...]
    jalur_keluaran: Path
    durasi_detik: float = 0.0
    jalur_laporan: Path | None = None
    jalur_pohon: Path | None = None

    @property
    def jumlah_pengawas_bertugas(self) -> int:
        return len(
            {
                id_pengawas
                for penempatan in self.hasil.penempatan
                for id_pengawas in penempatan.id_pengawas
            }
        )

    @property
    def total_penugasan_pengawas(self) -> int:
        return sum(penempatan.jumlah_pengawas for penempatan in self.hasil.penempatan)

    def ringkasan_slot_bertugas(self) -> tuple[RingkasanSlot, ...]:
        ujian_per_slot: dict[str, int] = defaultdict(int)
        ruangan_per_slot: dict[str, set[str]] = defaultdict(set)
        pengawas_per_slot: dict[str, set[str]] = defaultdict(set)

        for penempatan in self.hasil.penempatan:
            ujian_per_slot[penempatan.id_slot_waktu] += 1
            ruangan_per_slot[penempatan.id_slot_waktu].update(penempatan.id_ruangan)
            pengawas_per_slot[penempatan.id_slot_waktu].update(penempatan.id_pengawas)

        def urutan_slot(id_slot_waktu: str) -> tuple[int, str]:
            slot = self.data.slot_waktu.get(id_slot_waktu)
            return (slot.urutan if slot else 999_999, id_slot_waktu)

        rincian = []
        for id_slot_waktu in sorted(ujian_per_slot, key=urutan_slot):
            slot = self.data.slot_waktu.get(id_slot_waktu)
            if slot is None:
                nama_slot = id_slot_waktu
            else:
                hari = _NAMA_HARI.get(slot.hari, slot.hari)
                nama_slot = f"{hari} {slot.waktu_mulai}-{slot.waktu_selesai}"
            rincian.append(
                RingkasanSlot(
                    nama_slot=nama_slot,
                    jumlah_ujian=ujian_per_slot[id_slot_waktu],
                    jumlah_ruangan=len(ruangan_per_slot[id_slot_waktu]),
                    jumlah_pengawas=len(pengawas_per_slot[id_slot_waktu]),
                )
            )
        return tuple(rincian)

    def _format_durasi(self) -> str:
        if self.durasi_detik < 1:
            return f"{self.durasi_detik * 1000:.0f} ms"
        if self.durasi_detik < 60:
            return f"{self.durasi_detik:.2f} detik"
        menit, detik = divmod(self.durasi_detik, 60)
        return f"{int(menit)} menit {detik:.1f} detik"

    def sebagai_baris(self) -> list[str]:
        # Susun ringkasan dalam format baris teks agar bisa dipakai ulang oleh terminal dan GUI.
        rincian_slot = self.ringkasan_slot_bertugas()
        slot_tersibuk = max(
            rincian_slot,
            key=lambda item: (item.jumlah_pengawas, item.jumlah_ruangan, item.jumlah_ujian),
            default=None,
        )
        baris = [
            "=== Ringkasan Penjadwalan Ujian ===",
            f"Waktu mendapatkan hasil : {self._format_durasi()}",
            f"Mata kuliah terjadwal : {len(self.hasil.penempatan)} / {len(self.data.ujian)}",
            f"Mahasiswa             : {len(self.data.mata_kuliah_mahasiswa)}",
            f"Ruangan               : {len(self.data.ruangan)}",
            f"Pengawas tersedia     : {len(self.data.pengawas)}",
            f"Pengawas bertugas     : {self.jumlah_pengawas_bertugas} orang unik",
            f"Total tugas pengawas  : {self.total_penugasan_pengawas}",
            f"Slot waktu tersedia   : {len(self.data.slot_waktu)}",
            f"Slot waktu diabaikan  : {len(self.data.slot_waktu_diabaikan)}",
            f"Slot waktu terpakai   : {self.hasil.slot_waktu_terpakai}",
            f"Total kapasitas sisa  : {self.hasil.total_kapasitas_sisa}",
            f"Total pemakaian ruang : {self.hasil.total_pemakaian_ruangan}",
            f"Simpul dieksplorasi   : {self.hasil.simpul_dieksplorasi}",
            f"Status                : {self.hasil.pesan}",
            f"Galat batasan wajib   : {len(self.galat)}",
        ]
        if slot_tersibuk is not None:
            baris.extend(
                [
                    "",
                    "=== Detail Petugas per Slot Waktu ===",
                    "Petugas yang dimaksud adalah pengawas ujian.",
                    (
                        "Slot tersibuk         : "
                        f"{slot_tersibuk.nama_slot} "
                        f"({slot_tersibuk.jumlah_pengawas} pengawas, "
                        f"{slot_tersibuk.jumlah_ruangan} ruangan, "
                        f"{slot_tersibuk.jumlah_ujian} ujian)"
                    ),
                ]
            )
            for rincian in rincian_slot[:10]:
                baris.append(
                    f"- {rincian.nama_slot}: {rincian.jumlah_pengawas} pengawas, "
                    f"{rincian.jumlah_ruangan} ruangan, {rincian.jumlah_ujian} ujian"
                )
            if len(rincian_slot) > 10:
                baris.append(f"- ... {len(rincian_slot) - 10} slot lainnya ada di laporan.")
        # Hanya tampilkan 10 galat pertama supaya ringkasan tetap singkat saat datanya besar.
        if self.galat:
            baris.append("")
            baris.append("=== Galat Validasi ===")
            baris.extend(f"- {item}" for item in self.galat[:10])
        if self.hasil.penempatan:
            # Lokasi CSV hanya relevan jika ada penempatan yang berhasil ditulis.
            baris.append("")
            baris.append(f"CSV keluaran          : {self.jalur_keluaran}")
        if self.jalur_laporan is not None:
            # Laporan HTML dibuat berdampingan dengan file CSV.
            baris.append(f"Laporan HTML          : {self.jalur_laporan}")
        if self.jalur_pohon is not None:
            # Visualisasi pohon dibuat berdampingan dengan file CSV.
            baris.append(f"Pohon B&B HTML        : {self.jalur_pohon}")
        return baris


def jalankan_penjadwalan(
    direktori_data: str | Path,
    jalur_keluaran: str | Path,
    maks_simpul: int = 250_000,
    batas_waktu_detik: float = 30.0,
    maks_simpul_pohon: int = 2_000,
    izinkan_slot_waktu_tidak_valid: bool = False,
) -> RingkasanPenjadwalan:
    # Normalisasi path di awal agar fungsi pemuat dan pengekspor menerima tipe yang seragam.
    direktori = Path(direktori_data)
    keluaran = Path(jalur_keluaran)
    if not direktori.exists():
        # Pesan galat sekaligus memberi petunjuk cara mengambil dataset awal.
        raise FileNotFoundError(
            f"Data tidak ditemukan di {direktori}. Jalankan: python3 skrip/unduh_dataset.py"
        )

    waktu_mulai = time.perf_counter()
    # Muat seluruh CSV menjadi struktur data domain yang siap dipakai algoritma.
    data = muat_data(
        direktori,
        buang_slot_waktu_tidak_valid=not izinkan_slot_waktu_tidak_valid,
    )
    # Jalankan algoritma Cabang dan Batas dengan batas pencarian dari pengguna.
    penjadwal = PenjadwalCabangBatas(
        data=data,
        maks_simpul=maks_simpul,
        batas_waktu_detik=batas_waktu_detik,
        maks_simpul_pohon=maks_simpul_pohon,
    )
    hasil = penjadwal.selesaikan()
    # Validasi dilakukan setelah pencarian sebagai lapisan pengecekan tambahan.
    galat = tuple(validasi_jadwal(data, hasil.penempatan))
    jalur_laporan = None
    jalur_pohon = None

    if hasil.penempatan:
        # CSV dan HTML hanya ditulis ketika solusi setidaknya layak ditemukan.
        jalur_laporan = tulis_jadwal_csv(data, hasil.penempatan, keluaran)
    if hasil.pohon_pencarian:
        jalur_pohon = keluaran.with_name(f"{keluaran.stem}_pohon.html")
        _tulis_pohon_cabang_batas_html_daftar(data, hasil, jalur_pohon)

    # Semua informasi yang dibutuhkan tampilan dikembalikan dalam satu objek.
    return RingkasanPenjadwalan(
        data=data,
        hasil=hasil,
        galat=galat,
        jalur_keluaran=keluaran,
        durasi_detik=time.perf_counter() - waktu_mulai,
        jalur_laporan=jalur_laporan,
        jalur_pohon=jalur_pohon,
    )