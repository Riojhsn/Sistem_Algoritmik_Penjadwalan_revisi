from __future__ import annotations

import csv
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from itertools import combinations
from pathlib import Path
from typing import Dict, List

from .model import MataKuliah, Pengawas, Ruangan, SlotWaktu, Ujian


# DataPenjadwalan adalah bentuk data yang sudah bersih dan siap dipakai oleh algoritma.
# Struktur dict dipakai agar pencarian berdasarkan ID cepat dan sederhana.
@dataclass(frozen=True)
class DataPenjadwalan:
    ruangan: Dict[str, Ruangan]
    pengawas: Dict[str, Pengawas]
    mata_kuliah: Dict[str, MataKuliah]
    slot_waktu: Dict[str, SlotWaktu]
    slot_waktu_diabaikan: Dict[str, SlotWaktu]
    ujian: Dict[str, Ujian]
    mata_kuliah_mahasiswa: Dict[str, frozenset[str]]
    jumlah_bentrok: Dict[str, Dict[str, int]]


def _baca_csv(jalur: Path) -> list[dict[str, str]]:
    # DictReader membuat setiap baris CSV bisa diakses memakai nama kolom.
    with jalur.open(newline="", encoding="utf-8") as berkas:
        return list(csv.DictReader(berkas))


def _ke_int(nilai: str, bawaan: int = 0) -> int:
    # Dataset bisa berisi nilai kosong/tidak valid, jadi konversi angka diberi nilai aman.
    try:
        return int(nilai)
    except (TypeError, ValueError):
        return bawaan


def _kunci_urut(nilai: str) -> tuple[int, str]:
    # ID numerik diurutkan sebagai angka, sedangkan ID nonnumerik tetap diurutkan sebagai teks.
    try:
        return (0, f"{int(nilai):08d}")
    except ValueError:
        return (1, nilai)


def _rentang_waktu_valid(waktu_mulai: str, waktu_selesai: str) -> bool:
    # Slot waktu valid jika format jam benar dan waktu selesai lebih besar dari waktu mulai.
    try:
        mulai = datetime.strptime(waktu_mulai, "%H:%M").time()
        selesai = datetime.strptime(waktu_selesai, "%H:%M").time()
    except ValueError:
        return False
    return selesai > mulai


def muat_data(
    direktori_data: str | Path,
    buang_slot_waktu_tidak_valid: bool = True,
) -> DataPenjadwalan:
    jalur_data = Path(direktori_data)

    # classrooms.csv diubah menjadi objek Ruangan dengan ID sebagai kunci utama.
    ruangan = {
        baris["classroom_id"]: Ruangan(
            id_ruangan=baris["classroom_id"],
            nama_gedung=baris.get("building_name", ""),
            nomor_ruangan=baris.get("room_number", ""),
            kapasitas=_ke_int(baris.get("capacity", "0")),
            jenis_ruangan=baris.get("room_type", ""),
        )
        for baris in _baca_csv(jalur_data / "classrooms.csv")
    }

    # instructors.csv diubah menjadi daftar pengawas yang nanti dipilih per slot waktu.
    pengawas = {
        baris["instructor_id"]: Pengawas(
            id_pengawas=baris["instructor_id"],
            nama_depan=baris.get("first_name", ""),
            nama_belakang=baris.get("last_name", ""),
            surel=baris.get("email", ""),
            jurusan=baris.get("department", ""),
        )
        for baris in _baca_csv(jalur_data / "instructors.csv")
    }

    # courses.csv menjadi katalog mata kuliah; belum semuanya pasti punya peserta ujian.
    mata_kuliah = {
        baris["course_id"]: MataKuliah(
            id_mata_kuliah=baris["course_id"],
            nama_mata_kuliah=baris.get("course_name", ""),
            jurusan=baris.get("department", ""),
            sks=_ke_int(baris.get("credits", "0")),
            deskripsi=baris.get("description", ""),
        )
        for baris in _baca_csv(jalur_data / "courses.csv")
    }

    # Slot waktu diproses terurut agar algoritma selalu mencoba slot lebih awal lebih dulu.
    baris_slot_waktu = sorted(
        _baca_csv(jalur_data / "timeslots.csv"),
        key=lambda baris: _kunci_urut(baris["timeslot_id"]),
    )
    slot_waktu: dict[str, SlotWaktu] = {}
    slot_waktu_diabaikan: dict[str, SlotWaktu] = {}
    indeks_valid = 0
    for baris in baris_slot_waktu:
        # urutan memakai indeks slot valid, sehingga slot yang dibuang tidak meninggalkan celah.
        slot = SlotWaktu(
            id_slot_waktu=baris["timeslot_id"],
            hari=baris.get("day", ""),
            waktu_mulai=baris.get("start_time", ""),
            waktu_selesai=baris.get("end_time", ""),
            urutan=indeks_valid,
        )
        if buang_slot_waktu_tidak_valid and not _rentang_waktu_valid(
            slot.waktu_mulai,
            slot.waktu_selesai,
        ):
            # Slot tidak valid tetap disimpan terpisah agar bisa dilaporkan ke pengguna.
            slot_waktu_diabaikan[slot.id_slot_waktu] = slot
            continue
        slot_waktu[slot.id_slot_waktu] = slot
        indeks_valid += 1

    # schedule.csv dibaca dua arah: mata kuliah -> mahasiswa dan mahasiswa -> mata kuliah.
    baris_jadwal = _baca_csv(jalur_data / "schedule.csv")
    mahasiswa_per_mata_kuliah: dict[str, set[str]] = defaultdict(set)
    mata_kuliah_per_mahasiswa: dict[str, set[str]] = defaultdict(set)
    for baris in baris_jadwal:
        id_mata_kuliah = baris["course_id"]
        id_mahasiswa = baris["student_id"]
        if id_mata_kuliah in mata_kuliah:
            mahasiswa_per_mata_kuliah[id_mata_kuliah].add(id_mahasiswa)
            mata_kuliah_per_mahasiswa[id_mahasiswa].add(id_mata_kuliah)

    # Hanya mata kuliah yang memiliki peserta yang dijadikan ujian.
    ujian = {
        id_mata_kuliah: Ujian(
            mata_kuliah=mata_kuliah[id_mata_kuliah],
            mahasiswa=frozenset(mahasiswa),
        )
        for id_mata_kuliah, mahasiswa in mahasiswa_per_mata_kuliah.items()
        if mahasiswa
    }

    # Matriks bentrok dihitung dari mahasiswa yang mengambil lebih dari satu mata kuliah.
    # Jika dua mata kuliah berbagi mahasiswa, keduanya tidak boleh berada di slot yang sama.
    jumlah_bentrok_sementara: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for daftar_id_mata_kuliah in mata_kuliah_per_mahasiswa.values():
        for kiri, kanan in combinations(sorted(daftar_id_mata_kuliah, key=_kunci_urut), 2):
            jumlah_bentrok_sementara[kiri][kanan] += 1
            jumlah_bentrok_sementara[kanan][kiri] += 1

    # Set mutable diubah menjadi frozenset/dict biasa agar hasil muat data tidak mudah berubah.
    mata_kuliah_mahasiswa = {
        id_mahasiswa: frozenset(daftar_id_mata_kuliah)
        for id_mahasiswa, daftar_id_mata_kuliah in mata_kuliah_per_mahasiswa.items()
    }
    jumlah_bentrok = {
        id_mata_kuliah: dict(daftar_bentrok)
        for id_mata_kuliah, daftar_bentrok in jumlah_bentrok_sementara.items()
    }

    # Kembalikan satu paket data lengkap untuk dipakai service, algoritma, dan exporter.
    return DataPenjadwalan(
        ruangan=ruangan,
        pengawas=pengawas,
        mata_kuliah=mata_kuliah,
        slot_waktu=slot_waktu,
        slot_waktu_diabaikan=slot_waktu_diabaikan,
        ujian=ujian,
        mata_kuliah_mahasiswa=mata_kuliah_mahasiswa,
        jumlah_bentrok=jumlah_bentrok,
    )


def urutkan_id_mata_kuliah(data: DataPenjadwalan) -> List[str]:
    # Mata kuliah paling sulit dijadwalkan diproses lebih dulu:
    # peserta banyak, bentrok banyak, lalu ID terkecil sebagai tie-breaker.
    return sorted(
        data.ujian,
        key=lambda id_mata_kuliah: (
            -data.ujian[id_mata_kuliah].jumlah_peserta,
            -len(data.jumlah_bentrok.get(id_mata_kuliah, {})),
            _kunci_urut(id_mata_kuliah),
        ),
    )
