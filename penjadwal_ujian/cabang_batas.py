from __future__ import annotations

import math
import time
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Iterable, Optional, Set

from .model import (
    HasilJadwal,
    Penempatan,
    Ruangan,
    SimpulPohonCabangBatas,
    SlotWaktu,
    Ujian,
)
from .pemuat_data import DataPenjadwalan, urutkan_id_mata_kuliah


def _menit_dari_jam(nilai: str) -> int | None:
    try:
        jam, menit = nilai.split(":", maxsplit=1)
        jam_int = int(jam)
        menit_int = int(menit)
    except (AttributeError, ValueError):
        return None

    if not 0 <= jam_int <= 23 or not 0 <= menit_int <= 59:
        return None
    return jam_int * 60 + menit_int


def _rentang_slot_waktu(slot: SlotWaktu) -> tuple[str, int, int] | None:
    mulai = _menit_dari_jam(slot.waktu_mulai)
    selesai = _menit_dari_jam(slot.waktu_selesai)
    if mulai is None or selesai is None or selesai <= mulai:
        return None
    return slot.hari, mulai, selesai


def _slot_waktu_bertumpang_tindih(
    data: DataPenjadwalan,
    id_slot_kiri: str,
    id_slot_kanan: str,
) -> bool:
    if id_slot_kiri == id_slot_kanan:
        return True

    rentang_kiri = _rentang_slot_waktu(data.slot_waktu[id_slot_kiri])
    rentang_kanan = _rentang_slot_waktu(data.slot_waktu[id_slot_kanan])
    if rentang_kiri is None or rentang_kanan is None:
        return False

    hari_kiri, mulai_kiri, selesai_kiri = rentang_kiri
    hari_kanan, mulai_kanan, selesai_kanan = rentang_kanan
    return (
        hari_kiri == hari_kanan
        and mulai_kiri < selesai_kanan
        and mulai_kanan < selesai_kiri
    )


def _label_slot_waktu(data: DataPenjadwalan, id_slot_waktu: str) -> str:
    slot = data.slot_waktu[id_slot_waktu]
    return f"{id_slot_waktu} ({slot.hari} {slot.waktu_mulai}-{slot.waktu_selesai})"


# Status pencarian menyimpan kondisi sementara selama proses rekursif.
# Semua field ini akan berubah saat penempatan diterapkan dan dikembalikan lagi saat backtrack.
@dataclass
class _StatusPencarian:
    # Penempatan yang sudah dipilih pada cabang pencarian saat ini.
    penempatan: dict[str, Penempatan] = field(default_factory=dict)
    # Tiga dict berikut melacak pemakaian slot agar bentrok bisa dicek cepat.
    slot_mata_kuliah: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    slot_ruangan: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    slot_pengawas: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    # Total kapasitas ruangan yang sudah terpakai pada setiap slot.
    slot_kapasitas_ruangan: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    # Daftar slot yang sudah dipakai setidaknya oleh satu ujian.
    slot_terpakai: list[str] = field(default_factory=list)
    # Dua nilai berikut menjadi bagian fungsi objektif setelah jumlah slot.
    kapasitas_sisa: int = 0
    pemakaian_ruangan: int = 0


@dataclass
class _CatatanSimpulPohon:
    id_simpul: int
    id_induk: int | None
    level: int
    id_mata_kuliah: str | None = None
    id_slot_waktu: str | None = None
    id_ruangan: tuple[str, ...] = ()
    id_pengawas: tuple[str, ...] = ()
    status: str = "dibuat"
    keterangan: str = ""
    jumlah_slot_terpakai: int = 0
    kapasitas_sisa: int = 0
    pemakaian_ruangan: int = 0
    batas_bawah_slot: int | None = None

    def bekukan(self) -> SimpulPohonCabangBatas:
        return SimpulPohonCabangBatas(
            id_simpul=self.id_simpul,
            id_induk=self.id_induk,
            level=self.level,
            id_mata_kuliah=self.id_mata_kuliah,
            id_slot_waktu=self.id_ruangan,
            id_ruangan=self.id_ruangan,
            id_pengawas=self.id_pengawas,
            status=self.status,
            keterangan=self.keterangan,
            jumlah_slot_terpakai=self.jumlah_slot_terpakai,
            kapasitas_sisa=self.kapasitas_sisa,
            pemakaian_ruangan=self.pemakaian_ruangan,
            batas_bawah_slot=self.batas_bawah_slot,
        )


class PenjadwalCabangBatas:
    """Penjadwal ujian dengan Cabang dan Batas untuk mata kuliah, slot waktu, ruangan, dan pengawas."""

    def __init__(
        self,
        data: DataPenjadwalan,
        maks_simpul: int = 250_000,
        batas_waktu_detik: float = 30.0,
        maks_simpul_pohon: int = 2_000,
    ) -> None:
        self.data = data
        self.maks_simpul = maks_simpul
        self.batas_waktu_detik = batas_waktu_detik
        self.maks_simpul_pohon = max(0, maks_simpul_pohon)
        # Ruangan besar dicoba lebih dulu agar ujian besar lebih cepat mendapat kapasitas cukup.
        self.ruangan_berdasarkan_kapasitas = sorted(
            data.ruangan.values(),
            key=lambda ruangan: (-ruangan.kapasitas, ruangan.id_ruangan),
        )
        # Pengawas diurutkan stabil agar hasil jadwal deterministik pada data yang sama.
        self.pengawas_berdasarkan_jurusan = sorted(
            data.pengawas.values(),
            key=lambda pengawas: (
                pengawas.jurusan,
                pengawas.nama_belakang,
                pengawas.nama_depan,
                pengawas.id_pengawas,
            ),
        )
        # Slot waktu disimpan sebagai daftar ID terurut supaya pencarian bisa berjalan kronologis.
        self.id_slot_waktu = [
            slot.id_slot_waktu
            for slot in sorted(data.slot_waktu.values(), key=lambda slot: slot.urutan)
        ]
        self.slot_waktu_bertumpang_tindih = {
            id_slot: {
                id_lain
                for id_lain in self.id_slot_waktu
                if _slot_waktu_bertumpang_tindih(data, id_slot, id_lain)
            }
            for id_slot in self.id_slot_waktu
        }
        # Mata kuliah yang lebih sulit ditempatkan diproses lebih dulu untuk mengurangi cabang.
        self.urutan_mata_kuliah = urutkan_id_mata_kuliah(data)
        # Kapasitas total per slot menjadi dasar batas bawah kebutuhan slot tambahan.
        self.total_kapasitas_ruangan = sum(ruangan.kapasitas for ruangan in data.ruangan.values())

        # Statistik dan batas waktu pencarian.
        self.simpul_dieksplorasi = 0
        self.waktu_mulai = 0.0
        # Solusi terbaik memakai urutan objektif: slot paling sedikit, sisa kursi paling kecil,
        # lalu pemakaian ruangan paling sedikit.
        self.penempatan_terbaik: Optional[dict[str, Penempatan]] = None
        self.slot_terpakai_terbaik = math.inf
        self.kapasitas_sisa_terbaik = math.inf
        self.pemakaian_ruangan_terbaik = math.inf
        self.berhenti_karena_batas = False
        self._pohon_pencarian: list[_CatatanSimpulPohon] = []
        self.pohon_pencarian_terpotong = False

    def selesaikan(self) -> HasilJadwal:
        # Validasi awal mencegah pencarian berjalan pada data yang jelas tidak mungkin.
        self._validasi_masukan()
        self.waktu_mulai = time.monotonic()
        # Mulai pencarian dari status kosong dengan seluruh mata kuliah belum ditempatkan.
        id_akar = self._tambah_simpul_pohon(
            id_induk=None,
            level=0,
            status="akar",
            keterangan="Pencarian dimulai dari jadwal kosong.",
        )
        self._cari(
            _StatusPencarian(),
            sisa_id_mata_kuliah=tuple(self.urutan_mata_kuliah),
            id_simpul_pohon=id_akar,
        )

        if self.penempatan_terbaik is None:
            # Jika tidak ada solusi, tetap kembalikan statistik pencarian untuk laporan.
            return HasilJadwal(
                penempatan=(),
                slot_waktu_terpakai=0,
                total_kapasitas_sisa=0,
                total_pemakaian_ruangan=0,
                simpul_dieksplorasi=self.simpul_dieksplorasi,
                optimal=False,
                pesan="Tidak ditemukan jadwal yang memenuhi batasan wajib dalam batas pencarian.",
                pohon_pencarian=self._hasil_pohon_pencarian(),
                pohon_pencarian_terpotong=self.pohon_pencarian_terpotong,
            )

        # Jadwal akhir diurutkan berdasarkan urutan slot, lalu ID mata kuliah agar output stabil.
        penempatan_terurut = tuple(
            self.penempatan_terbaik[id_mata_kuliah]
            for id_mata_kuliah in sorted(
                self.penempatan_terbaik,
                key=lambda id_mata_kuliah: (
                    self.data.slot_waktu[
                        self.penempatan_terbaik[id_mata_kuliah].id_slot_waktu
                    ].urutan,
                    id_mata_kuliah,
                ),
            )
        )
        # Jika tidak berhenti karena batas simpul/waktu, solusi terbaik yang ada dianggap optimal.
        optimal = not self.berhenti_karena_batas
        if optimal:
            pesan = "Solusi optimal ditemukan berdasarkan batas Cabang dan Batas."
        else:
            pesan = "Solusi layak ditemukan, tetapi pencarian berhenti karena batas simpul/waktu."

        return HasilJadwal(
            penempatan=penempatan_terurut,
            slot_waktu_terpakai=self.slot_terpakai_terbaik,
            total_kapasitas_sisa=self.kapasitas_sisa_terbaik,
            total_pemakaian_ruangan=self.pemakaian_ruangan_terbaik,
            simpul_dieksplorasi=self.simpul_dieksplorasi,
            optimal=optimal,
            pesan=pesan,
            pohon_pencarian=self._hasil_pohon_pencarian(),
            pohon_pencarian_terpotong=self.pohon_pencarian_terpotong,
        )

    def _validasi_masukan(self) -> None:
        # Setiap komponen wajib ada karena algoritma membutuhkan mata kuliah, ruangan,
        # pengawas, dan slot waktu secara bersamaan.
        if not self.data.ujian:
            raise ValueError("Tidak ada mata kuliah ujian pada schedule.csv.")
        if not self.data.ruangan:
            raise ValueError("classrooms.csv kosong.")
        if not self.data.pengawas:
            raise ValueError("instructors.csv kosong.")
        if not self.data.slot_waktu:
            raise ValueError("timeslots.csv kosong.")

        jumlah_peserta_terbesar = max(ujian.jumlah_peserta for ujian in self.data.ujian.values())
        if self.total_kapasitas_ruangan < jumlah_peserta_terbesar:
            # Satu ujian boleh memakai banyak ruangan, tetapi kapasitas gabungan tetap harus cukup.
            raise ValueError(
                "Total kapasitas semua ruangan lebih kecil dari peserta ujian terbesar. "
                "Model ini mengizinkan banyak ruangan per ujian, tetapi tetap butuh total kapasitas yang cukup."
            )

    def _cari(
        self,
        status: _StatusPencarian,
        sisa_id_mata_kuliah: tuple[str, ...],
        id_simpul_pohon: int | None,
    ) -> None:
        # Cabang dihentikan jika sudah melewati batas kerja yang ditentukan pengguna.
        if self._batas_tercapai():
            self.berhenti_karena_batas = True
            self._perbarui_simpul_pohon(
                id_simpul_pohon,
                status="batas",
                keterangan="Pencarian berhenti karena batas simpul atau waktu tercapai.",
                jumlah_slot_terpakai=len(status.slot_terpakai),
                kapasitas_sisa=status.kapasitas_sisa,
                pemakaian_ruangan=status.pemakaian_ruangan,
            )
            return

        self.simpul_dieksplorasi += 1
        if not sisa_id_mata_kuliah:
            # Semua mata kuliah sudah ditempatkan, maka status saat ini adalah solusi kandidat.
            solusi_baru = self._catat_terbaik(status)
            self._perbarui_simpul_pohon(
                id_simpul_pohon,
                status="solusi_terbaik" if solusi_baru else "solusi",
                keterangan=(
                    "Solusi kandidat menjadi solusi terbaik baru."
                    if solusi_baru
                    else "Solusi kandidat, tetapi tidak lebih baik dari solusi terbaik."
                ),
                jumlah_slot_terpakai=len(status.slot_terpakai),
                kapasitas_sisa=status.kapasitas_sisa,
                pemakaian_ruangan=status.pemakaian_ruangan,
                batas_bawah_slot=len(status.slot_terpakai),
            )
            return

        batas_bawah_slot = self._batas_bawah_slot_terpakai(status, sisa_id_mata_kuliah)
        # Pruning 1: jika kebutuhan slot minimal saja sudah lebih buruk dari solusi terbaik,
        # cabang ini tidak perlu diteruskan.
        if batas_bawah_slot > self.slot_terpakai_terbaik:
            self._perbarui_simpul_pohon(
                id_simpul_pohon,
                status="dipangkas",
                keterangan=(
                    f"PROSES BOUNDING: Cost Lower Bound Slot ({batas_bawah_slot}) "
                    f"sudah melebihi Cost Terbaik ({self.slot_terpakai_terbaik}). Cabang dipotong."
                ),
                jumlah_slot_terpakai=len(status.slot_terpakai),
                kapasitas_sisa=status.kapasitas_sisa,
                pemakaian_ruangan=status.pemakaian_ruangan,
                batas_bawah_slot=batas_bawah_slot,
            )
            return
        # Pruning 2: jika jumlah slot sudah sama dengan solusi terbaik tetapi sisa kursi
        # tidak lebih baik, cabang ini juga tidak menjanjikan.
        if (
            len(status.slot_terpakai) == self.slot_terpakai_terbaik
            and status.kapasitas_sisa >= self.kapasitas_sisa_terbaik
        ):
            self._perbarui_simpul_pohon(
                id_simpul_pohon,
                status="dipangkas",
                keterangan=(
                    f"PROSES BOUNDING: Cost Sisa Kursi ({status.kapasitas_sisa}) "
                    f"lebih buruk dari Cost Terbaik ({self.kapasitas_sisa_terbaik}) "
                    "pada jumlah slot yang sama. Cabang dipotong."
                ),
                jumlah_slot_terpakai=len(status.slot_terpakai),
                kapasitas_sisa=status.kapasitas_sisa,
                pemakaian_ruangan=status.pemakaian_ruangan,
                batas_bawah_slot=batas_bawah_slot,
            )
            return

        self._perbarui_simpul_pohon(
            id_simpul_pohon,
            status="dikembangkan",
            keterangan="Cabang memenuhi batas bawah dan dikembangkan.",
            jumlah_slot_terpakai=len(status.slot_terpakai),
            kapasitas_sisa=status.kapasitas_sisa,
            pemakaian_ruangan=status.pemakaian_ruangan,
            batas_bawah_slot=batas_bawah_slot,
        )

        id_mata_kuliah = sisa_id_mata_kuliah[0]
        sisa = sisa_id_mata_kuliah[1:]
        ujian = self.data.ujian[id_mata_kuliah]

        # Coba semua slot kandidat untuk mata kuliah pertama, lalu lanjutkan rekursif.
        for id_slot_waktu in self._kandidat_slot_waktu(status):
            penempatan, alasan = self._coba_penempatan(ujian, id_slot_waktu, status)
            if penempatan is None:
                self._tambah_simpul_pohon(
                    id_induk=id_simpul_pohon,
                    level=len(status.penempatan) + 1,
                    id_mata_kuliah=id_mata_kuliah,
                    id_slot_waktu=id_slot_waktu,
                    status="tidak_layak",
                    keterangan=alasan,
                    jumlah_slot_terpakai=len(status.slot_terpakai),
                    kapasitas_sisa=status.kapasitas_sisa,
                    pemakaian_ruangan=status.pemakaian_ruangan,
                )
                continue

            slot_baru = id_slot_waktu not in status.slot_terpakai
            id_anak = self._tambah_simpul_pohon(
                id_induk=id_simpul_pohon,
                level=len(status.penempatan) + 1,
                id_mata_kuliah=id_mata_kuliah,
                id_slot_waktu=id_slot_waktu,
                id_ruangan=penempatan.id_ruangan,
                id_pengawas=penempatan.id_pengawas,
                status="layak",
                keterangan=alasan,
                jumlah_slot_terpakai=len(status.slot_terpakai) + int(slot_baru),
                kapasitas_sisa=(
                    status.kapasitas_sisa + penempatan.total_kapasitas - ujian.jumlah_peserta
                ),
                pemakaian_ruangan=status.pemakaian_ruangan + len(penempatan.id_ruangan),
            )
            # Terapkan pilihan, cari lanjutan, lalu batalkan agar cabang berikutnya bersih.
            self._terapkan_penempatan(status, penempatan, slot_baru)
            self._cari(status, sisa, id_anak)
            self._batalkan_penempatan(status, penempatan, slot_baru)

    def _kandidat_slot_waktu(self, status: _StatusPencarian) -> Iterable[str]:
        # Slot yang sudah dipakai dicoba dulu untuk memadatkan jadwal dan menekan jumlah slot.
        terpakai = sorted(
            status.slot_terpakai,
            key=lambda id_slot: (
                self.total_kapasitas_ruangan - status.slot_kapasitas_ruangan[id_slot],
                self.data.slot_waktu[id_slot].urutan,
            ),
        )
        for id_slot in terpakai:
            yield id_slot

        # Slot baru hanya dibuka jika jumlah slotnya masih mungkin menyamai/memperbaiki terbaik.
        if len(status.slot_terpakai) + 1 <= self.slot_terpakai_terbaik:
            id_slot_terpakai = set(status.slot_terpakai)
            for id_slot in self.id_slot_waktu:
                if id_slot not in id_slot_terpakai:
                    yield id_slot

    def _coba_penempatan(
        self,
        ujian: Ujian,
        id_slot_waktu: str,
        status: _StatusPencarian,
    ) -> tuple[Penempatan | None, str]:
        slot_beririsan = self._slot_beririsan_terpakai(id_slot_waktu, status)
        ruangan_terpakai: set[str] = set()
        pengawas_terpakai: set[str] = set()
        for id_slot_lain in slot_beririsan:
            ruangan_terpakai.update(status.slot_ruangan[id_slot_lain])
            pengawas_terpakai.update(status.slot_pengawas[id_slot_lain])

        # Sesuai model awal, bentrok mahasiswa dicek pada slot ID yang sama.
        if self._ada_bentrok_mahasiswa(ujian.id_mata_kuliah, status.slot_mata_kuliah[id_slot_waktu]):
            return None, "Mahasiswa bentrok dengan mata kuliah lain pada slot yang sama."

        # Ambil ruangan yang belum dipakai pada semua slot yang waktunya beririsan.
        ruangan_tersedia = [
            ruangan
            for ruangan in self.ruangan_berdasarkan_kapasitas
            if ruangan.id_ruangan not in ruangan_terpakai
        ]
        # Pilih kombinasi ruangan dengan kapasitas cukup dan sisa kursi sekecil mungkin.
        id_ruangan, total_kapasitas = self._pilih_ruangan(
            ujian.jumlah_peserta,
            ruangan_tersedia,
        )
        if not id_ruangan:
            return None, "Kapasitas ruangan tersedia tidak cukup untuk peserta ujian."

        # Jumlah pengawas mengikuti jumlah ruangan agar setiap ruang ujian mendapat pengawas.
        id_pengawas = self._pilih_pengawas(
            dibutuhkan=len(id_ruangan),
            jurusan_mata_kuliah=ujian.mata_kuliah.jurusan,
            pengawas_terpakai=pengawas_terpakai,
        )
        if not id_pengawas:
            return None, "Pengawas tersedia kurang dari jumlah ruangan yang dibutuhkan."

        # Jika semua batasan wajib terpenuhi, buat objek penempatan kandidat.
        return Penempatan(
            id_mata_kuliah=ujian.id_mata_kuliah,
            id_slot_waktu=id_slot_waktu,
            id_ruangan=tuple(id_ruangan),
            id_pengawas=tuple(id_pengawas),
            total_kapasitas=total_kapasitas,
        ), "Penempatan layak: slot, ruangan, dan pengawas memenuhi batasan wajib."

    def _slot_beririsan_terpakai(
        self,
        id_slot_waktu: str,
        status: _StatusPencarian,
    ) -> list[str]:
        slot_beririsan = self.slot_waktu_bertumpang_tindih[id_slot_waktu]
        return [
            id_slot_lain
            for id_slot_lain in status.slot_terpakai
            if id_slot_lain in slot_beririsan
        ]

    def _ada_bentrok_mahasiswa(self, id_mata_kuliah: str, id_mata_kuliah_slot: Set[str]) -> bool:
        # Cukup cek daftar bentrok mata kuliah ini terhadap mata kuliah yang sudah ada di slot.
        daftar_bentrok = self.data.jumlah_bentrok.get(id_mata_kuliah, {})
        return any(id_lain in daftar_bentrok for id_lain in id_mata_kuliah_slot)

    def _pilih_ruangan(self, jumlah_peserta: int, daftar_ruangan: list[Ruangan]) -> tuple[list[str], int]:
        # Urut kapasitas kecil ke besar membantu DP menemukan kapasitas pas lebih natural.
        tersedia = sorted(daftar_ruangan, key=lambda ruangan: (ruangan.kapasitas, ruangan.id_ruangan))
        if sum(ruangan.kapasitas for ruangan in tersedia) < jumlah_peserta:
            # Jika seluruh ruangan tersedia pun tidak cukup, penempatan ini mustahil.
            return [], 0

        # DP subset-sum: pilih gabungan ruangan dengan kapasitas cukup terkecil,
        # lalu pilih jumlah ruangan paling sedikit agar kapasitas sisa rendah.
        kombinasi_per_kapasitas: dict[int, tuple[str, ...]] = {0: ()}
        kapasitas_per_ruangan = {ruangan.id_ruangan: ruangan.kapasitas for ruangan in tersedia}
        for ruangan in tersedia:
            # Salin item saat ini agar update kapasitas baru tidak langsung dipakai pada iterasi sama.
            item_saat_ini = list(kombinasi_per_kapasitas.items())
            for kapasitas, kombinasi in item_saat_ini:
                kapasitas_berikutnya = kapasitas + ruangan.kapasitas
                kombinasi_berikutnya = tuple(sorted((*kombinasi, ruangan.id_ruangan)))
                kombinasi_lama = kombinasi_per_kapasitas.get(kapasitas_berikutnya)
                if kombinasi_lama is None or (
                    len(kombinasi_berikutnya),
                    kombinasi_berikutnya,
                ) < (len(kombinasi_lama), kombinasi_lama):
                    # Untuk kapasitas yang sama, simpan kombinasi dengan jumlah ruang lebih sedikit.
                    kombinasi_per_kapasitas[kapasitas_berikutnya] = kombinasi_berikutnya

        # Kandidat layak adalah semua total kapasitas yang mampu menampung peserta.
        kapasitas_layak = [
            kapasitas
            for kapasitas in kombinasi_per_kapasitas
            if kapasitas >= jumlah_peserta
        ]
        if not kapasitas_layak:
            return [], 0

        # Kapasitas terbaik adalah kapasitas terkecil yang masih cukup.
        kapasitas_terbaik = min(kapasitas_layak)
        kombinasi_terbaik = min(
            (
                kombinasi
                for kapasitas, kombinasi in kombinasi_per_kapasitas.items()
                if kapasitas == kapasitas_terbaik
            ),
            key=lambda kombinasi: (len(kombinasi), kombinasi),
        )
        # Output ruangan dikembalikan dari kapasitas besar ke kecil agar laporan lebih mudah dibaca.
        id_ruangan_terurut = sorted(
            kombinasi_terbaik,
            key=lambda id_ruangan: (-kapasitas_per_ruangan[id_ruangan], id_ruangan),
        )
        return list(id_ruangan_terurut), kapasitas_terbaik

    def _pilih_pengawas(
        self,
        dibutuhkan: int,
        jurusan_mata_kuliah: str,
        pengawas_terpakai: Set[str],
    ) -> tuple[str, ...]:
        # Pengawas dari jurusan yang sama diprioritaskan karena biasanya lebih relevan dengan mata kuliah.
        utama = [
            pengawas
            for pengawas in self.pengawas_berdasarkan_jurusan
            if pengawas.jurusan == jurusan_mata_kuliah
            and pengawas.id_pengawas not in pengawas_terpakai
        ]
        # Jika pengawas sejurusan tidak cukup, pengawas jurusan lain menjadi cadangan.
        cadangan = [
            pengawas
            for pengawas in self.pengawas_berdasarkan_jurusan
            if pengawas.jurusan != jurusan_mata_kuliah
            and pengawas.id_pengawas not in pengawas_terpakai
        ]
        terpilih = (utama + cadangan)[:dibutuhkan]
        if len(terpilih) < dibutuhkan:
            # Slot ini tidak layak jika jumlah pengawas tersedia kurang dari jumlah ruangan.
            return ()
        return tuple(pengawas.id_pengawas for pengawas in terpilih)

    def _terapkan_penempatan(
        self,
        status: _StatusPencarian,
        penempatan: Penempatan,
        slot_baru: bool,
    ) -> None:
        # Saat sebuah slot pertama kali dipakai, catat agar metrik jumlah slot ikut berubah.
        if slot_baru:
            status.slot_terpakai.append(penempatan.id_slot_waktu)

        ujian = self.data.ujian[penempatan.id_mata_kuliah]
        # Mutasi berikut membuat status mencerminkan penempatan yang baru dipilih.
        status.penempatan[penempatan.id_mata_kuliah] = penempatan
        status.slot_mata_kuliah[penempatan.id_slot_waktu].add(penempatan.id_mata_kuliah)
        status.slot_ruangan[penempatan.id_slot_waktu].update(penempatan.id_ruangan)
        status.slot_pengawas[penempatan.id_slot_waktu].update(penempatan.id_pengawas)
        status.slot_kapasitas_ruangan[penempatan.id_slot_waktu] += penempatan.total_kapasitas
        # Metrik objektif ikut diperbarui agar pruning bisa memakai kondisi terbaru.
        status.kapasitas_sisa += penempatan.total_kapasitas - ujian.jumlah_peserta
        status.pemakaian_ruangan += len(penempatan.id_ruangan)

    def _batalkan_penempatan(
        self,
        status: _StatusPencarian,
        penempatan: Penempatan,
        slot_baru: bool,
    ) -> None:
        ujian = self.data.ujian[penempatan.id_mata_kuliah]
        # Backtracking mengembalikan semua mutasi dari _terapkan_penempatan.
        del status.penempatan[penempatan.id_mata_kuliah]
        status.slot_mata_kuliah[penempatan.id_slot_waktu].remove(penempatan.id_mata_kuliah)
        status.slot_ruangan[penempatan.id_slot_waktu].difference_update(penempatan.id_ruangan)
        status.slot_pengawas[penempatan.id_slot_waktu].difference_update(penempatan.id_pengawas)
        status.slot_kapasitas_ruangan[penempatan.id_slot_waktu] -= penempatan.total_kapasitas
        status.kapasitas_sisa -= penempatan.total_kapasitas - ujian.jumlah_peserta
        status.pemakaian_ruangan -= len(penempatan.id_ruangan)

        if slot_baru:
            # Jika slot ini baru dibuat untuk cabang tadi, hapus lagi saat cabang dibatalkan.
            status.slot_terpakai.remove(penempatan.id_slot_waktu)

    def _batas_bawah_slot_terpakai(
        self,
        status: _StatusPencarian,
        sisa_id_mata_kuliah: tuple[str, ...],
    ) -> int:
        # Hitung total peserta dari ujian yang belum ditempatkan.
        sisa_peserta = sum(
            self.data.ujian[id_mata_kuliah].jumlah_peserta
            for id_mata_kuliah in sisa_id_mata_kuliah
        )
        # Kapasitas kosong pada slot yang sudah dipakai bisa menampung sebagian sisa ujian.
        kapasitas_bebas_di_slot_terpakai = sum(
            self.total_kapasitas_ruangan - status.slot_kapasitas_ruangan[id_slot]
            for id_slot in status.slot_terpakai
        )
        # Sisa kapasitas yang belum tertampung menentukan jumlah slot tambahan minimal.
        kapasitas_belum_terpenuhi = max(0, sisa_peserta - kapasitas_bebas_di_slot_terpakai)
        slot_tambahan = math.ceil(kapasitas_belum_terpenuhi / self.total_kapasitas_ruangan)
        return len(status.slot_terpakai) + slot_tambahan

    def _catat_terbaik(self, status: _StatusPencarian) -> bool:
        # Kunci pembanding mencerminkan prioritas objektif algoritma.
        kunci = (len(status.slot_terpakai), status.kapasitas_sisa, status.pemakaian_ruangan)
        kunci_terbaik = (
            self.slot_terpakai_terbaik,
            self.kapasitas_sisa_terbaik,
            self.pemakaian_ruangan_terbaik,
        )
        if kunci < kunci_terbaik:
            self.slot_terpakai_terbaik = len(status.slot_terpakai)
            self.kapasitas_sisa_terbaik = status.kapasitas_sisa
            self.pemakaian_ruangan_terbaik = status.pemakaian_ruangan
            self.penempatan_terbaik = dict(status.penempatan)
            return True
        return False

    def _batas_tercapai(self) -> bool:
        # Dua jenis batas dipakai: jumlah simpul pencarian dan durasi proses.
        if self.simpul_dieksplorasi >= self.maks_simpul:
            return True
        return (time.monotonic() - self.waktu_mulai) >= self.batas_waktu_detik

    def _tambah_simpul_pohon(
        self,
        id_induk: int | None,
        level: int,
        id_mata_kuliah: str | None = None,
        id_slot_waktu: str | None = None,
        id_ruangan: tuple[str, ...] = (),
        id_pengawas: tuple[str, ...] = (),
        status: str = "dibuat",
        keterangan: str = "",
        jumlah_slot_terpakai: int = 0,
        kapasitas_sisa: int = 0,
        pemakaian_ruangan: int = 0,
        batas_bawah_slot: int | None = None,
    ) -> int | None:
        if len(self._pohon_pencarian) >= self.maks_simpul_pohon:
            self.pohon_pencarian_terpotong = True
            return None

        id_simpul = len(self._pohon_pencarian) + 1
        self._pohon_pencarian.append(
            _CatatanSimpulPohon(
                id_simpul=id_simpul,
                id_induk=id_induk,
                level=level,
                id_mata_kuliah=id_mata_kuliah,
                id_slot_waktu=id_slot_waktu,
                id_ruangan=id_ruangan,
                id_pengawas=id_pengawas,
                status=status,
                keterangan=keterangan,
                jumlah_slot_terpakai=jumlah_slot_terpakai,
                kapasitas_sisa=kapasitas_sisa,
                pemakaian_ruangan=pemakaian_ruangan,
                batas_bawah_slot=batas_bawah_slot,
            )
        )
        return id_simpul

    def _perbarui_simpul_pohon(self, id_simpul: int | None, **perubahan: object) -> None:
        if id_simpul is None:
            return
        simpul = self._pohon_pencarian[id_simpul - 1]
        for nama, nilai in perubahan.items():
            setattr(simpul, nama, nilai)

    def _hasil_pohon_pencarian(self) -> tuple[SimpulPohonCabangBatas, ...]:
        return tuple(simpul.bekukan() for simpul in self._pohon_pencarian)


def validasi_jadwal(data: DataPenjadwalan, daftar_penempatan: Iterable[Penempatan]) -> list[str]:
    # Fungsi validasi ini mengecek ulang batasan wajib setelah jadwal dibuat.
    galat: list[str] = []
    berdasarkan_mata_kuliah: dict[str, Penempatan] = {}
    penempatan_terjadwal: list[Penempatan] = []

    for penempatan in daftar_penempatan:
        # Setiap mata kuliah hanya boleh muncul satu kali dalam jadwal akhir.
        if penempatan.id_mata_kuliah in berdasarkan_mata_kuliah:
            galat.append(f"Mata kuliah {penempatan.id_mata_kuliah} dijadwalkan lebih dari sekali.")
        berdasarkan_mata_kuliah[penempatan.id_mata_kuliah] = penempatan

        ujian = data.ujian[penempatan.id_mata_kuliah]
        # Kapasitas gabungan ruangan harus cukup untuk seluruh peserta ujian.
        if penempatan.total_kapasitas < ujian.jumlah_peserta:
            galat.append(
                f"Kapasitas ruangan mata kuliah {penempatan.id_mata_kuliah} kurang: "
                f"{penempatan.total_kapasitas} < {ujian.jumlah_peserta}."
            )

        for penempatan_lain in penempatan_terjadwal:
            if not _slot_waktu_bertumpang_tindih(
                data,
                penempatan.id_slot_waktu,
                penempatan_lain.id_slot_waktu,
            ):
                continue

            label_slot = _label_slot_waktu(data, penempatan.id_slot_waktu)
            label_slot_lain = _label_slot_waktu(data, penempatan_lain.id_slot_waktu)

            # Ruangan yang sama tidak boleh dipakai dua ujian dengan waktu bertumpang tindih.
            ruangan_bentrok = set(penempatan_lain.id_ruangan).intersection(penempatan.id_ruangan)
            if ruangan_bentrok:
                galat.append(
                    f"Ruangan bentrok pada waktu bertumpang tindih {label_slot} dan "
                    f"{label_slot_lain}: {sorted(ruangan_bentrok)}."
                )

            # Pengawas yang sama tidak boleh menjaga dua ujian dengan waktu bertumpang tindih.
            pengawas_bentrok = set(penempatan_lain.id_pengawas).intersection(penempatan.id_pengawas)
            if pengawas_bentrok:
                galat.append(
                    f"Pengawas bentrok pada waktu bertumpang tindih {label_slot} dan "
                    f"{label_slot_lain}: {sorted(pengawas_bentrok)}."
                )

            if penempatan.id_slot_waktu == penempatan_lain.id_slot_waktu:
                jumlah_bentrok = data.jumlah_bentrok.get(
                    penempatan.id_mata_kuliah,
                    {},
                ).get(penempatan_lain.id_mata_kuliah, 0)
                if jumlah_bentrok:
                    galat.append(
                        f"Mahasiswa bentrok pada slot waktu {penempatan.id_slot_waktu}: "
                        f"mata kuliah {penempatan.id_mata_kuliah} dan "
                        f"{penempatan_lain.id_mata_kuliah} berbagi {jumlah_bentrok} mahasiswa."
                    )

        penempatan_terjadwal.append(penempatan)

    # Jadwal dianggap belum lengkap jika masih ada ujian yang tidak memiliki penempatan.
    belum_terjadwal = set(data.ujian) - set(berdasarkan_mata_kuliah)
    if belum_terjadwal:
        galat.append(f"Ada mata kuliah belum dijadwalkan: {sorted(belum_terjadwal)}.")

    return galat