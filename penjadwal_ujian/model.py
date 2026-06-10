from __future__ import annotations

from dataclasses import dataclass
from typing import FrozenSet, Tuple


# Seluruh model dibuat immutable (frozen=True) agar data input jadwal tidak
# berubah tanpa sengaja selama algoritma melakukan pencarian rekursif.


# Representasi satu ruangan kelas beserta kapasitasnya.
@dataclass(frozen=True)
class Ruangan:
    id_ruangan: str
    nama_gedung: str
    nomor_ruangan: str
    kapasitas: int
    jenis_ruangan: str

    @property
    def nama_tampilan(self) -> str:
        # Format singkat ini dipakai saat menulis laporan agar gedung dan nomor ruang mudah dibaca.
        return f"{self.nama_gedung}-{self.nomor_ruangan}"


# Representasi dosen/pengawas yang dapat ditugaskan pada ujian.
@dataclass(frozen=True)
class Pengawas:
    id_pengawas: str
    nama_depan: str
    nama_belakang: str
    surel: str
    jurusan: str

    @property
    def nama_lengkap(self) -> str:
        # strip() menjaga nama tetap rapi walaupun salah satu bagian nama kosong.
        return f"{self.nama_depan} {self.nama_belakang}".strip()


# Data dasar mata kuliah yang berasal dari courses.csv.
@dataclass(frozen=True)
class MataKuliah:
    id_mata_kuliah: str
    nama_mata_kuliah: str
    jurusan: str
    sks: int
    deskripsi: str


# Slot waktu ujian; urutan digunakan algoritma untuk menjaga jadwal tetap kronologis.
@dataclass(frozen=True)
class SlotWaktu:
    id_slot_waktu: str
    hari: str
    waktu_mulai: str
    waktu_selesai: str
    urutan: int

    @property
    def nama_tampilan(self) -> str:
        # Bentuk ini cocok untuk ditampilkan di GUI, log, atau laporan.
        return f"{self.hari} {self.waktu_mulai}-{self.waktu_selesai}"


# Satu ujian dibentuk dari satu mata kuliah dan kumpulan mahasiswa pesertanya.
@dataclass(frozen=True)
class Ujian:
    mata_kuliah: MataKuliah
    mahasiswa: FrozenSet[str]

    @property
    def id_mata_kuliah(self) -> str:
        # Properti pintasan agar pemanggil tidak perlu selalu membuka objek mata_kuliah.
        return self.mata_kuliah.id_mata_kuliah

    @property
    def jumlah_peserta(self) -> int:
        # Jumlah peserta menjadi dasar pemilihan kapasitas ruangan.
        return len(self.mahasiswa)


# Hasil penugasan untuk satu mata kuliah pada satu slot waktu.
@dataclass(frozen=True)
class Penempatan:
    id_mata_kuliah: str
    id_slot_waktu: str
    id_ruangan: Tuple[str, ...]
    id_pengawas: Tuple[str, ...]
    total_kapasitas: int

    @property
    def jumlah_ruangan(self) -> int:
        # Satu ujian bisa memakai lebih dari satu ruangan jika jumlah peserta besar.
        return len(self.id_ruangan)

    @property
    def jumlah_pengawas(self) -> int:
        # Jumlah pengawas mengikuti jumlah ruangan yang dipakai pada penempatan.
        return len(self.id_pengawas)


# Ringkasan hasil akhir dari algoritma Cabang dan Batas.
@dataclass(frozen=True)
class SimpulPohonCabangBatas:
    id_simpul: int
    id_induk: int | None
    level: int
    id_mata_kuliah: str | None
    id_slot_waktu: str | None
    id_ruangan: Tuple[str, ...]
    id_pengawas: Tuple[str, ...]
    status: str
    keterangan: str
    jumlah_slot_terpakai: int
    kapasitas_sisa: int
    pemakaian_ruangan: int
    batas_bawah_slot: int | None


@dataclass(frozen=True)
class HasilJadwal:
    penempatan: Tuple[Penempatan, ...]
    slot_waktu_terpakai: int
    total_kapasitas_sisa: int
    total_pemakaian_ruangan: int
    simpul_dieksplorasi: int
    optimal: bool
    pesan: str
    pohon_pencarian: Tuple[SimpulPohonCabangBatas, ...] = ()
    pohon_pencarian_terpotong: bool = False
