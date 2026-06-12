from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from html import escape
from pathlib import Path
from typing import Iterable

from .model import HasilJadwal, Penempatan, SimpulPohonCabangBatas, SlotWaktu
from .pemuat_data import DataPenjadwalan


# Pemetaan nama hari Inggris dari dataset menjadi nama hari Indonesia di laporan.
_NAMA_HARI = {
    "Monday": "Senin",
    "Tuesday": "Selasa",
    "Wednesday": "Rabu",
    "Thursday": "Kamis",
    "Friday": "Jumat",
    "Saturday": "Sabtu",
    "Sunday": "Minggu",
}

# Urutan hari dipakai untuk mengurutkan jadwal dari Senin sampai Minggu.
_URUTAN_HARI = {
    "Monday": 1,
    "Tuesday": 2,
    "Wednesday": 3,
    "Thursday": 4,
    "Friday": 5,
    "Saturday": 6,
    "Sunday": 7,
}

# Kolom CSV dan tabel HTML disatukan agar urutan laporan konsisten di dua format.
_NAMA_KOLOM = [
    "No Ujian",
    "Ruang Ke",
    "Hari",
    "Jam Mulai",
    "Jam Selesai",
    "Kode Mata Kuliah",
    "Mata Kuliah",
    "Jurusan",
    "Total Peserta Ujian",
    "Ruangan",
    "Kapasitas Ruang",
    "Pengawas",
    "Total Kapasitas Ujian",
    "Sisa Kursi Ujian",
    "Status Slot",
]


def _menit_dari_jam(nilai: str) -> int:
    # Konversi "HH:MM" menjadi total menit supaya waktu mudah dibandingkan.
    try:
        jam, menit = nilai.split(":", maxsplit=1)
        return int(jam) * 60 + int(menit)
    except (AttributeError, ValueError):
        # Nilai besar membuat jam tidak valid otomatis berada di bagian akhir pengurutan.
        return 99_999


def _hari_tampilan(hari: str) -> str:
    # Jika nama hari tidak ada di peta, tampilkan nilai asli agar data tidak hilang.
    return _NAMA_HARI.get(hari, hari)


def _slot_perlu_diperiksa(slot: SlotWaktu) -> bool:
    # Slot perlu diperiksa ketika jam selesai tidak lebih besar dari jam mulai.
    return _menit_dari_jam(slot.waktu_selesai) <= _menit_dari_jam(slot.waktu_mulai)


def _status_slot(slot: SlotWaktu) -> str:
    # Status ini membantu pengguna melihat slot waktu bermasalah di laporan.
    return "Periksa jam selesai" if _slot_perlu_diperiksa(slot) else "Valid"


def _kunci_jadwal(data: DataPenjadwalan, penempatan: Penempatan) -> tuple[int, int, int, str]:
    # Kunci pengurutan memastikan laporan disusun berdasarkan hari, jam, lalu nama mata kuliah.
    slot = data.slot_waktu[penempatan.id_slot_waktu]
    ujian = data.ujian[penempatan.id_mata_kuliah]
    return (
        _URUTAN_HARI.get(slot.hari, 99),
        _menit_dari_jam(slot.waktu_mulai),
        _menit_dari_jam(slot.waktu_selesai),
        ujian.mata_kuliah.nama_mata_kuliah,
    )


def _buat_baris_jadwal(
    data: DataPenjadwalan,
    daftar_penempatan: Iterable[Penempatan],
) -> list[dict[str, object]]:
    baris_jadwal: list[dict[str, object]] = []
    # Penempatan diurutkan sebelum diubah ke baris agar CSV dan HTML memiliki urutan yang sama.
    penempatan_terurut = sorted(
        daftar_penempatan,
        key=lambda penempatan: _kunci_jadwal(data, penempatan),
    )
    for nomor_ujian, penempatan in enumerate(penempatan_terurut, start=1):
        ujian = data.ujian[penempatan.id_mata_kuliah]
        mata_kuliah = ujian.mata_kuliah
        slot = data.slot_waktu[penempatan.id_slot_waktu]
        # Satu ujian bisa memiliki beberapa ruangan/pengawas, jadi setiap pasangan dibuat satu baris.
        jumlah_baris_ruangan = max(len(penempatan.id_ruangan), len(penempatan.id_pengawas))

        for indeks_ruang in range(jumlah_baris_ruangan):
            # Jika jumlah ruangan dan pengawas tidak seimbang, kolom yang kosong tetap ditulis aman.
            id_ruangan = (
                penempatan.id_ruangan[indeks_ruang]
                if indeks_ruang < len(penempatan.id_ruangan)
                else ""
            )
            id_pengawas = (
                penempatan.id_pengawas[indeks_ruang]
                if indeks_ruang < len(penempatan.id_pengawas)
                else ""
            )
            ruangan = data.ruangan.get(id_ruangan)
            pengawas = data.pengawas.get(id_pengawas)
            # Dict memakai nama kolom laporan agar langsung cocok dengan DictWriter dan HTML.
            baris_jadwal.append(
                {
                    "No Ujian": nomor_ujian,
                    "Ruang Ke": indeks_ruang + 1,
                    "Hari": _hari_tampilan(slot.hari),
                    "Jam Mulai": slot.waktu_mulai,
                    "Jam Selesai": slot.waktu_selesai,
                    "Kode Mata Kuliah": mata_kuliah.id_mata_kuliah,
                    "Mata Kuliah": mata_kuliah.nama_mata_kuliah,
                    "Jurusan": mata_kuliah.jurusan,
                    "Total Peserta Ujian": ujian.jumlah_peserta,
                    "Ruangan": ruangan.nama_tampilan if ruangan else "Belum ditentukan",
                    "Kapasitas Ruang": ruangan.kapasitas if ruangan else "",
                    "Pengawas": pengawas.nama_lengkap if pengawas else "Belum ditentukan",
                    "Total Kapasitas Ujian": penempatan.total_kapasitas,
                    "Sisa Kursi Ujian": penempatan.total_kapasitas - ujian.jumlah_peserta,
                    "Status Slot": _status_slot(slot),
                }
            )

    return baris_jadwal


def tulis_jadwal_csv(
    data: DataPenjadwalan,
    daftar_penempatan: Iterable[Penempatan],
    jalur_keluaran: str | Path,
) -> Path:
    # Pastikan folder tujuan ada sebelum file CSV dibuat.
    jalur = Path(jalur_keluaran)
    jalur.parent.mkdir(parents=True, exist_ok=True)
    baris_jadwal = _buat_baris_jadwal(data, daftar_penempatan)

    # DictWriter menjaga urutan kolom mengikuti _NAMA_KOLOM.
    with jalur.open("w", newline="", encoding="utf-8") as berkas:
        penulis = csv.DictWriter(berkas, fieldnames=_NAMA_KOLOM)
        penulis.writeheader()
        penulis.writerows(baris_jadwal)

    # Selain CSV, laporan HTML dibuat dengan nama file yang sama tetapi ekstensi .html.
    jalur_laporan = jalur.with_suffix(".html")
    tulis_jadwal_html(baris_jadwal, jalur_laporan)
    return jalur_laporan


def _format_angka(nilai: int) -> str:
    return f"{nilai:,}".replace(",", ".")


def _buat_opsi_filter(opsi: Iterable[str], label_awal: str) -> str:
    pilihan = [f'<option value="">{escape(label_awal)}</option>']
    pilihan.extend(
        f'<option value="{escape(nilai, quote=True)}">{escape(nilai)}</option>'
        for nilai in opsi
        if nilai
    )
    return "".join(pilihan)


def _urutkan_hari_filter(hari_terpakai: set[str]) -> list[str]:
    urutan_hari = [
        _hari_tampilan(hari)
        for hari, _urutan in sorted(_URUTAN_HARI.items(), key=lambda item: item[1])
    ]
    hari_urut = [hari for hari in urutan_hari if hari in hari_terpakai]
    hari_urut.extend(sorted(hari_terpakai - set(hari_urut)))
    return hari_urut


_LABEL_STATUS_POHON = {
    "akar": "Akar",
    "dibuat": "Dibuat",
    "layak": "Layak",
    "dikembangkan": "Dikembangkan",
    "dipangkas": "Dipangkas",
    "tidak_layak": "Tidak Layak",
    "solusi": "Solusi",
    "solusi_terbaik": "Solusi Terbaik",
    "batas": "Batas",
}


def _label_status_pohon(status: str) -> str:
    return _LABEL_STATUS_POHON.get(status, status.replace("_", " ").title())


def _kelas_status_pohon(status: str) -> str:
    return status.replace("_", "-") or "dibuat"


def _label_mata_kuliah_pohon(
    data: DataPenjadwalan,
    simpul: SimpulPohonCabangBatas,
) -> str:
    if simpul.id_mata_kuliah is None:
        return "Akar pencarian"

    ujian = data.ujian.get(simpul.id_mata_kuliah)
    if ujian is None:
        return simpul.id_mata_kuliah
    return (
        f"{ujian.mata_kuliah.id_mata_kuliah} - "
        f"{ujian.mata_kuliah.nama_mata_kuliah} "
        f"({ujian.jumlah_peserta} peserta)"
    )


def _label_slot_pohon(data: DataPenjadwalan, id_slot_waktu: str | None) -> str:
    if id_slot_waktu is None:
        return "Belum memilih slot"
    slot = data.slot_waktu.get(id_slot_waktu)
    if slot is None:
        return id_slot_waktu
    return f"{id_slot_waktu} - {_hari_tampilan(slot.hari)} {slot.waktu_mulai}-{slot.waktu_selesai}"


def _label_ruangan_pohon(data: DataPenjadwalan, id_ruangan: tuple[str, ...]) -> str:
    if not id_ruangan:
        return "-"
    nama_ruangan = []
    for item in id_ruangan:
        ruangan = data.ruangan.get(item)
        nama_ruangan.append(ruangan.nama_tampilan if ruangan else item)
    return ", ".join(nama_ruangan)


def _label_pengawas_pohon(data: DataPenjadwalan, id_pengawas: tuple[str, ...]) -> str:
    if not id_pengawas:
        return "-"
    nama_pengawas = []
    for item in id_pengawas:
        pengawas = data.pengawas.get(item)
        nama_pengawas.append(pengawas.nama_lengkap if pengawas else item)
    return ", ".join(nama_pengawas)


def _teks_cari_simpul_pohon(
    data: DataPenjadwalan,
    simpul: SimpulPohonCabangBatas,
) -> str:
    return " ".join(
        (
            str(simpul.id_simpul),
            _label_status_pohon(simpul.status),
            _label_mata_kuliah_pohon(data, simpul),
            _label_slot_pohon(data, simpul.id_slot_waktu),
            _label_ruangan_pohon(data, simpul.id_ruangan),
            _label_pengawas_pohon(data, simpul.id_pengawas),
            simpul.keterangan,
        )
    ).casefold()


def _tulis_pohon_cabang_batas_html_daftar(
    data: DataPenjadwalan,
    hasil: HasilJadwal,
    jalur_keluaran: str | Path,
) -> None:
    # Visualisasi dibatasi oleh hasil.pohon_pencarian agar HTML tetap ringan saat pohon besar.
    jalur = Path(jalur_keluaran)
    jalur.parent.mkdir(parents=True, exist_ok=True)

    simpul_pohon = hasil.pohon_pencarian
    anak_berdasarkan_induk: dict[int | None, list[SimpulPohonCabangBatas]] = defaultdict(list)
    for simpul in simpul_pohon:
        anak_berdasarkan_induk[simpul.id_induk].append(simpul)

    for daftar_anak in anak_berdasarkan_induk.values():
        daftar_anak.sort(key=lambda simpul: simpul.id_simpul)

    jumlah_status = Counter(simpul.status for simpul in simpul_pohon)
    status_ringkas = "".join(
        (
            "<div class=\"metrik\">"
            f"<div class=\"label\">{escape(_label_status_pohon(status))}</div>"
            f"<div class=\"nilai\">{_format_angka(jumlah)}</div>"
            "</div>"
        )
        for status, jumlah in sorted(jumlah_status.items(), key=lambda item: _label_status_pohon(item[0]))
    )
    kedalaman_maks = max((simpul.level for simpul in simpul_pohon), default=0)
    catatan_potong = (
        "<p class=\"catatan\">Visualisasi dipotong karena melewati batas node pohon. "
        "Naikkan parameter maks simpul pohon jika ingin melihat cabang lebih banyak.</p>"
        if hasil.pohon_pencarian_terpotong
        else ""
    )

    def buat_detail(simpul: SimpulPohonCabangBatas) -> str:
        batas = "-" if simpul.batas_bawah_slot is None else str(simpul.batas_bawah_slot)
        baris = [
            ("Mata kuliah", _label_mata_kuliah_pohon(data, simpul)),
            ("Slot waktu", _label_slot_pohon(data, simpul.id_slot_waktu)),
            ("Ruangan", _label_ruangan_pohon(data, simpul.id_ruangan)),
            ("Pengawas", _label_pengawas_pohon(data, simpul.id_pengawas)),
            ("Level", str(simpul.level)),
            ("Slot terpakai", str(simpul.jumlah_slot_terpakai)),
            ("Batas bawah slot", batas),
            ("Kapasitas sisa", str(simpul.kapasitas_sisa)),
            ("Pemakaian ruangan", str(simpul.pemakaian_ruangan)),
            ("Alasan", simpul.keterangan or "-"),
        ]
        return "".join(
            (
                "<div class=\"detail-item\">"
                f"<span>{escape(label)}</span>"
                f"<strong>{escape(nilai)}</strong>"
                "</div>"
            )
            for label, nilai in baris
        )

    def buat_cabang(id_induk: int | None) -> str:
        anak = anak_berdasarkan_induk.get(id_induk, [])
        if not anak:
            return ""

        item_html = []
        for simpul in anak:
            label_status = _label_status_pohon(simpul.status)
            kelas_status = _kelas_status_pohon(simpul.status)
            batas = "-" if simpul.batas_bawah_slot is None else str(simpul.batas_bawah_slot)
            teks_cari = _teks_cari_simpul_pohon(data, simpul)
            
            # Format ringkasan disesuaikan untuk menampilkan eksplisit kata Cost dan Bound.
            ringkasan = (
                f"Cost: (Slot: {simpul.jumlah_slot_terpakai}, "
                f"Sisa: {simpul.kapasitas_sisa}, Ruang: {simpul.pemakaian_ruangan}) | "
                f"Bound: {batas}"
            )
            
            terbuka = " open" if simpul.level <= 2 else ""
            item_html.append(
                f"""
                <li data-search="{escape(teks_cari, quote=True)}">
                  <details{terbuka}>
                    <summary>
                      <span class="nomor">#{simpul.id_simpul}</span>
                      <span class="badge status-{kelas_status}">{escape(label_status)}</span>
                      <span class="nama">{escape(_label_mata_kuliah_pohon(data, simpul))}</span>
                      <span class="mini">{escape(ringkasan)}</span>
                    </summary>
                    <div class="rincian">{buat_detail(simpul)}</div>
                    {buat_cabang(simpul.id_simpul)}
                  </details>
                </li>
                """
            )
        return f"<ul>{''.join(item_html)}</ul>"

    isi_pohon = buat_cabang(None)
    if not isi_pohon:
        isi_pohon = "<div class=\"kosong\">Belum ada data pohon pencarian.</div>"

    legenda = "".join(
        (
            f"<span class=\"badge status-{_kelas_status_pohon(status)}\">"
            f"{escape(label)}</span>"
        )
        for status, label in _LABEL_STATUS_POHON.items()
    )

    html = f"""<!doctype html>
<html lang="id">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Pohon Cabang dan Batas</title>
  <style>
    :root {{
      --bg: #f4f6f8;
      --panel: #ffffff;
      --text: #17212b;
      --muted: #637083;
      --line: #d9e1e8;
      --line-strong: #bec9d4;
      --head: #163b46;
      --accent: #24765f;
      --accent-soft: #e8f5f0;
      --red: #9f2f2f;
      --red-soft: #fde8e8;
      --gold: #8a5a00;
      --gold-soft: #fff6d8;
      --blue: #255f9f;
      --blue-soft: #e7f0fb;
      --violet: #6752a3;
      --violet-soft: #eeeafd;
      --shadow: 0 18px 45px rgba(23, 33, 43, .08);
    }}
    * {{
      box-sizing: border-box;
    }}
    body {{
      margin: 0;
      min-height: 100vh;
      color: var(--text);
      background: var(--bg);
      font-family: Arial, Helvetica, sans-serif;
      line-height: 1.45;
    }}
    .halaman {{
      width: min(1480px, calc(100% - 32px));
      margin: 0 auto;
      padding: 30px 0 36px;
    }}
    h1 {{
      margin: 0;
      font-size: 30px;
      letter-spacing: 0;
    }}
    .subjudul,
    .catatan {{
      margin: 6px 0 0;
      color: var(--muted);
      font-size: 14px;
    }}
    .ringkasan {{
      display: grid;
      grid-template-columns: repeat(4, minmax(150px, 1fr));
      gap: 12px;
      margin: 18px 0 16px;
    }}
    .metrik {{
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 14px 16px;
      box-shadow: 0 8px 26px rgba(23, 33, 43, .04);
    }}
    .label {{
      color: var(--muted);
      font-size: 12px;
      font-weight: 700;
    }}
    .nilai {{
      margin-top: 4px;
      font-size: 24px;
      font-weight: 700;
    }}
    .panel {{
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 8px;
      box-shadow: var(--shadow);
      overflow: hidden;
    }}
    .toolbar {{
      display: grid;
      grid-template-columns: minmax(260px, 1fr) auto auto;
      gap: 10px;
      align-items: center;
      padding: 16px;
      border-bottom: 1px solid var(--line);
    }}
    input,
    button {{
      height: 42px;
      border: 1px solid var(--line-strong);
      border-radius: 8px;
      font: inherit;
    }}
    input {{
      min-width: 0;
      padding: 0 12px;
      color: var(--text);
      background: #fff;
      outline: none;
    }}
    input:focus,
    button:focus-visible {{
      border-color: var(--accent);
      box-shadow: 0 0 0 3px rgba(36, 118, 95, .15);
    }}
    button {{
      padding: 0 14px;
      color: var(--head);
      background: #f8fafc;
      cursor: pointer;
      font-weight: 700;
    }}
    button:hover {{
      border-color: var(--accent);
      background: var(--accent-soft);
    }}
    .legenda {{
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      padding: 0 16px 16px;
      border-bottom: 1px solid var(--line);
    }}
    .pohon {{
      overflow: auto;
      max-height: calc(100vh - 330px);
      padding: 10px 16px 18px;
    }}
    ul {{
      list-style: none;
      margin: 0;
      padding-left: 28px;
      position: relative;
    }}
    .pohon > ul {{
      padding-left: 0;
    }}
    li {{
      margin: 10px 0;
      position: relative;
    }}
    li::before {{
      content: "";
      position: absolute;
      left: -17px;
      top: 20px;
      width: 14px;
      border-top: 1px solid var(--line-strong);
    }}
    .pohon > ul > li::before {{
      display: none;
    }}
    summary {{
      display: grid;
      grid-template-columns: auto auto minmax(220px, 1fr) auto;
      gap: 10px;
      align-items: center;
      padding: 10px 12px;
      border: 1px solid var(--line);
      border-radius: 8px;
      background: #fff;
      cursor: pointer;
    }}
    summary::-webkit-details-marker {{
      display: none;
    }}
    summary:hover {{
      border-color: var(--line-strong);
      background: #fbfcfb;
    }}
    .nomor {{
      color: var(--muted);
      font-size: 12px;
      font-weight: 700;
      font-variant-numeric: tabular-nums;
    }}
    .nama {{
      min-width: 0;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
      font-weight: 700;
    }}
    .mini {{
      color: var(--muted);
      font-size: 12px;
      white-space: nowrap;
      font-variant-numeric: tabular-nums;
    }}
    .badge {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
      min-width: 88px;
      padding: 4px 8px;
      border-radius: 999px;
      font-size: 12px;
      font-weight: 700;
      white-space: nowrap;
    }}
    .status-akar,
    .status-dibuat {{
      color: var(--head);
      background: #eef3f5;
    }}
    .status-layak,
    .status-dikembangkan {{
      color: #176148;
      background: var(--accent-soft);
    }}
    .status-dipangkas {{
      color: var(--gold);
      background: var(--gold-soft);
    }}
    .status-tidak-layak {{
      color: var(--red);
      background: var(--red-soft);
    }}
    .status-solusi {{
      color: var(--blue);
      background: var(--blue-soft);
    }}
    .status-solusi-terbaik {{
      color: var(--violet);
      background: var(--violet-soft);
    }}
    .status-batas {{
      color: #6a3b00;
      background: #f8ead6;
    }}
    .rincian {{
      display: grid;
      grid-template-columns: repeat(5, minmax(140px, 1fr));
      gap: 8px;
      margin: 8px 0 0 18px;
      padding: 10px;
      border-left: 3px solid var(--line);
      background: #fbfcfb;
    }}
    .detail-item span {{
      display: block;
      color: var(--muted);
      font-size: 11px;
      font-weight: 700;
    }}
    .detail-item strong {{
      display: block;
      margin-top: 2px;
      font-size: 12px;
      font-weight: 600;
      overflow-wrap: anywhere;
    }}
    li[hidden] {{
      display: none;
    }}
    .kosong {{
      padding: 26px 16px;
      color: var(--muted);
      text-align: center;
      font-size: 14px;
    }}
    @media (max-width: 900px) {{
      .halaman {{
        width: min(100% - 20px, 1480px);
        padding: 20px 0;
      }}
      .ringkasan {{
        grid-template-columns: repeat(2, minmax(140px, 1fr));
      }}
      .toolbar {{
        grid-template-columns: 1fr;
      }}
      .pohon {{
        max-height: none;
      }}
      summary {{
        grid-template-columns: auto auto 1fr;
      }}
      .mini {{
        grid-column: 1 / -1;
      }}
      .rincian {{
        grid-template-columns: repeat(2, minmax(120px, 1fr));
      }}
    }}
    @media (max-width: 560px) {{
      .ringkasan,
      .rincian {{
        grid-template-columns: 1fr;
      }}
      summary {{
        grid-template-columns: 1fr;
      }}
      .badge {{
        justify-content: flex-start;
      }}
      .nama {{
        white-space: normal;
      }}
    }}
  </style>
</head>
<body>
  <main class="halaman">
    <header>
      <h1>Pohon Cabang dan Batas</h1>
      <p class="subjudul">Setiap node menunjukkan pilihan slot, ruangan, pengawas, bound, dan keputusan pruning.</p>
      {catatan_potong}
    </header>
    <section class="ringkasan">
      <div class="metrik"><div class="label">Node Visual</div><div class="nilai">{_format_angka(len(simpul_pohon))}</div></div>
      <div class="metrik"><div class="label">Simpul Dieksplorasi</div><div class="nilai">{_format_angka(hasil.simpul_dieksplorasi)}</div></div>
      <div class="metrik"><div class="label">Kedalaman Maks</div><div class="nilai">{_format_angka(kedalaman_maks)}</div></div>
      <div class="metrik"><div class="label">Slot Terbaik</div><div class="nilai">{_format_angka(hasil.slot_waktu_terpakai)}</div></div>
      {status_ringkas}
    </section>
    <section class="panel">
      <div class="toolbar">
        <input id="pencarian" type="search" placeholder="Cari kata kunci: bounding, status, mata kuliah, node" autocomplete="off">
        <button type="button" id="buka-semua">Buka Semua</button>
        <button type="button" id="tutup-semua">Tutup Semua</button>
      </div>
      <div class="legenda">{legenda}</div>
      <div class="pohon" id="pohon">{isi_pohon}</div>
    </section>
  </main>
  <script>
    const pencarian = document.querySelector("#pencarian");
    const akarPohon = document.querySelector("#pohon");
    const tombolBuka = document.querySelector("#buka-semua");
    const tombolTutup = document.querySelector("#tutup-semua");

    function aturSemuaDetail(terbuka) {{
      for (const detail of akarPohon.querySelectorAll("details")) {{
        detail.open = terbuka;
      }}
    }}

    function cocokCabang(item, kataKunci) {{
      const cocokDiri = kataKunci === "" || item.dataset.search.includes(kataKunci);
      let cocokAnak = false;
      for (const anak of item.querySelectorAll(":scope > details > ul > li")) {{
        cocokAnak = cocokCabang(anak, kataKunci) || cocokAnak;
      }}
      const cocok = cocokDiri || cocokAnak;
      item.hidden = !cocok;
      const detail = item.querySelector(":scope > details");
      if (kataKunci !== "" && cocok) {{
        detail.open = true;
      }}
      return cocok;
    }}

    function terapkanPencarian() {{
      const kataKunci = pencarian.value.trim().toLowerCase();
      for (const item of akarPohon.querySelectorAll(":scope > ul > li")) {{
        cocokCabang(item, kataKunci);
      }}
    }}

    pencarian.addEventListener("input", terapkanPencarian);
    tombolBuka.addEventListener("click", () => aturSemuaDetail(true));
    tombolTutup.addEventListener("click", () => aturSemuaDetail(false));
  </script>
</body>
</html>
"""
    jalur.write_text(html, encoding="utf-8")


def tulis_pohon_cabang_batas_html(
    data: DataPenjadwalan,
    hasil: HasilJadwal,
    jalur_keluaran: str | Path,
) -> None:
    # Visualisasi graf penuh: semua node dirender di SVG, lalu pengguna bisa pan dan zoom.
    jalur = Path(jalur_keluaran)
    jalur.parent.mkdir(parents=True, exist_ok=True)

    simpul_pohon = hasil.pohon_pencarian
    id_simpul_valid = {simpul.id_simpul for simpul in simpul_pohon}
    anak_berdasarkan_induk: dict[int | None, list[SimpulPohonCabangBatas]] = defaultdict(list)
    for simpul in simpul_pohon:
        id_induk = simpul.id_induk if simpul.id_induk in id_simpul_valid else None
        anak_berdasarkan_induk[id_induk].append(simpul)

    for daftar_anak in anak_berdasarkan_induk.values():
        daftar_anak.sort(key=lambda simpul: simpul.id_simpul)

    jarak_node = 62
    jarak_level = 52
    margin_x = 90
    margin_y = 48
    simpul_per_level: dict[int, list[SimpulPohonCabangBatas]] = defaultdict(list)
    for simpul in simpul_pohon:
        simpul_per_level[simpul.level].append(simpul)
    for daftar_simpul in simpul_per_level.values():
        daftar_simpul.sort(key=lambda simpul: simpul.id_simpul)

    jumlah_level_terpadat = max((len(daftar_simpul) for daftar_simpul in simpul_per_level.values()), default=1)
    lebar_graf = max(1200, margin_x * 2 + max(0, jumlah_level_terpadat - 1) * jarak_node)
    tinggi_graf = max(
        520,
        margin_y * 2 + (max(simpul_per_level, default=0) * jarak_level),
    )
    posisi: dict[int, tuple[float, float]] = {}
    for level, daftar_simpul in simpul_per_level.items():
        if len(daftar_simpul) == 1:
            posisi[daftar_simpul[0].id_simpul] = (lebar_graf / 2, margin_y + level * jarak_level)
            continue
        jarak_level_horizontal = (lebar_graf - margin_x * 2) / (len(daftar_simpul) - 1)
        for indeks, simpul in enumerate(daftar_simpul):
            posisi[simpul.id_simpul] = (
                margin_x + indeks * jarak_level_horizontal,
                margin_y + level * jarak_level,
            )
    ukuran_graf_json = json.dumps({"w": lebar_graf, "h": tinggi_graf})

    def slot_pendek(id_slot_waktu: str | None) -> str:
        if id_slot_waktu is None:
            return "-"
        digit = "".join(karakter for karakter in id_slot_waktu if karakter.isdigit())
        if digit:
            return digit.lstrip("0") or "0"
        return id_slot_waktu

    def label_simpul(simpul: SimpulPohonCabangBatas) -> str:
        if simpul.id_induk is None:
            return "Akar Pohon"
        if simpul.status == "tidak_layak":
            return f"Coba Slot: {slot_pendek(simpul.id_slot_waktu)}"
        if simpul.status == "dipangkas":
            return f"Pruning: {simpul.id_simpul}"
        if simpul.status == "solusi_terbaik":
            return f"Solusi Terbaik: {simpul.jumlah_slot_terpakai}"
        if simpul.status == "solusi":
            return f"Solusi: {simpul.jumlah_slot_terpakai}"
        if simpul.status == "batas":
            return f"Batas: {simpul.id_simpul}"
        return f"Eksplorasi: {simpul.id_simpul}"

    def tooltip_simpul(simpul: SimpulPohonCabangBatas) -> str:
        batas = "-" if simpul.batas_bawah_slot is None else str(simpul.batas_bawah_slot)
        return "\n".join(
            (
                label_simpul(simpul),
                f"Status: {_label_status_pohon(simpul.status)}",
                f"Mata kuliah: {_label_mata_kuliah_pohon(data, simpul)}",
                f"Slot: {_label_slot_pohon(data, simpul.id_slot_waktu)}",
                f"Ruangan: {_label_ruangan_pohon(data, simpul.id_ruangan)}",
                f"Pengawas: {_label_pengawas_pohon(data, simpul.id_pengawas)}",
                f"Bound slot: {batas}",
                f"Sisa kursi: {simpul.kapasitas_sisa}",
                f"Pemakaian ruang: {simpul.pemakaian_ruangan}",
                f"Alasan: {simpul.keterangan or '-'}",
            )
        )

    garis_svg = []
    for simpul in simpul_pohon:
        if simpul.id_induk is None or simpul.id_induk not in posisi:
            continue
        x1, y1 = posisi[simpul.id_induk]
        x2, y2 = posisi[simpul.id_simpul]
        garis_svg.append(
            (
                f'<line x1="{x1:.1f}" y1="{y1:.1f}" '
                f'x2="{x2:.1f}" y2="{y2:.1f}" />'
            )
        )

    node_svg = []
    for simpul in simpul_pohon:
        x, y = posisi[simpul.id_simpul]
        kelas_status = "akar" if simpul.id_induk is None else _kelas_status_pohon(simpul.status)
        node_svg.append(
            (
                f'<g class="node status-{kelas_status}" transform="translate({x:.1f} {y:.1f})">'
                f"<title>{escape(tooltip_simpul(simpul))}</title>"
                '<circle r="4.2"></circle>'
                f'<text x="8" y="4">{escape(label_simpul(simpul))}</text>'
                "</g>"
            )
        )

    if not node_svg:
        node_svg.append('<text x="80" y="80" class="kosong-svg">Belum ada data pohon pencarian.</text>')

    jumlah_status = Counter(simpul.status for simpul in simpul_pohon)
    ringkasan_status = ", ".join(
        f"{_label_status_pohon(status)}: {_format_angka(jumlah)}"
        for status, jumlah in sorted(jumlah_status.items(), key=lambda item: _label_status_pohon(item[0]))
    )
    catatan_potong = (
        " Visualisasi dipotong karena melewati batas node pohon."
        if hasil.pohon_pencarian_terpotong
        else ""
    )

    html = f"""<!doctype html>
<html lang="id">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Visualisasi Pohon Branch &amp; Bound</title>
  <style>
    * {{
      box-sizing: border-box;
    }}
    body {{
      margin: 0;
      min-height: 100vh;
      color: #17212b;
      background: #f7f8fa;
      font-family: Arial, Helvetica, sans-serif;
    }}
    .halaman {{
      width: min(100% - 36px, 1800px);
      margin: 0 auto;
      padding: 22px 0 28px;
    }}
    h1 {{
      margin: 0;
      font-size: 28px;
      line-height: 1.2;
      letter-spacing: 0;
    }}
    .petunjuk {{
      margin: 12px 0 14px;
      color: #263342;
      font-size: 16px;
    }}
    .info {{
      margin: -4px 0 14px;
      color: #667386;
      font-size: 12px;
    }}
    .kanvas-pohon {{
      position: relative;
      height: min(78vh, 760px);
      min-height: 520px;
      border: 1px solid #d9e1e8;
      background: #fff;
      overflow: hidden;
      cursor: grab;
      user-select: none;
    }}
    .kanvas-pohon.dragging {{
      cursor: grabbing;
    }}
    svg {{
      display: block;
      width: 100%;
      height: 100%;
      background: #fff;
    }}
    .links line {{
      stroke: #cdd6e0;
      stroke-width: 1;
      vector-effect: non-scaling-stroke;
    }}
    .node circle {{
      stroke: #ffffff;
      stroke-width: 1.4;
      vector-effect: non-scaling-stroke;
    }}
    .node text {{
      fill: #485566;
      font-size: 11px;
      paint-order: stroke;
      stroke: #ffffff;
      stroke-width: 3px;
      stroke-linejoin: round;
      pointer-events: none;
      white-space: pre;
    }}
    .status-akar circle,
    .status-solusi circle,
    .status-solusi-terbaik circle {{
      fill: #45a66a;
    }}
    .status-layak circle,
    .status-dikembangkan circle {{
      fill: #5db1d6;
    }}
    .status-tidak-layak circle {{
      fill: #c73f6b;
    }}
    .status-dipangkas circle {{
      fill: #e2c23d;
    }}
    .status-batas circle {{
      fill: #9b6a35;
    }}
    .kosong-svg {{
      fill: #667386;
      font-size: 18px;
    }}
    .kontrol {{
      position: absolute;
      top: 12px;
      right: 12px;
      display: flex;
      gap: 8px;
    }}
    button {{
      height: 34px;
      border: 1px solid #c9d3dd;
      border-radius: 6px;
      padding: 0 10px;
      color: #17212b;
      background: rgba(255, 255, 255, .94);
      font: inherit;
      font-size: 12px;
      font-weight: 700;
      cursor: pointer;
    }}
    button:hover {{
      background: #e8f5f0;
      border-color: #24765f;
    }}
    @media (max-width: 760px) {{
      .halaman {{
        width: min(100% - 20px, 1800px);
        padding-top: 16px;
      }}
      h1 {{
        font-size: 22px;
      }}
      .petunjuk {{
        font-size: 14px;
      }}
      .kanvas-pohon {{
        min-height: 440px;
        height: 72vh;
      }}
    }}
  </style>
</head>
<body>
  <main class="halaman">
    <h1>Visualisasi Pohon Branch &amp; Bound</h1>
    <p class="petunjuk">Gunakan mouse untuk drag dan scroll untuk zoom. Pohon otomatis terbuka penuh.</p>
    <p class="info">Pohon Cabang dan Batas: {_format_angka(len(simpul_pohon))} node visual, {_format_angka(hasil.simpul_dieksplorasi)} simpul dieksplorasi. {escape(ringkasan_status)}.{catatan_potong}</p>
    <section class="kanvas-pohon" id="kanvas-pohon">
      <svg id="graf-pohon" viewBox="0 0 {lebar_graf:.1f} {tinggi_graf:.1f}" role="img" aria-label="Visualisasi pohon Branch and Bound">
        <g class="links">{''.join(garis_svg)}</g>
        <g class="nodes">{''.join(node_svg)}</g>
      </svg>
      <div class="kontrol">
        <button type="button" id="zoom-masuk">Zoom +</button>
        <button type="button" id="zoom-keluar">Zoom -</button>
        <button type="button" id="reset-view">Reset</button>
      </div>
    </section>
  </main>
  <script>
    const ukuranGraf = {ukuran_graf_json};
    const svg = document.querySelector("#graf-pohon");
    const kanvas = document.querySelector("#kanvas-pohon");
    const tombolReset = document.querySelector("#reset-view");
    const tombolMasuk = document.querySelector("#zoom-masuk");
    const tombolKeluar = document.querySelector("#zoom-keluar");
    const viewAwal = {{ x: 0, y: 0, w: ukuranGraf.w, h: ukuranGraf.h }};
    let view = {{ ...viewAwal }};
    let sedangDrag = false;
    let dragAwal = null;

    function terapkanView() {{
      svg.setAttribute("viewBox", `${{view.x}} ${{view.y}} ${{view.w}} ${{view.h}}`);
    }}

    function titikSvg(event) {{
      const titik = svg.createSVGPoint();
      titik.x = event.clientX;
      titik.y = event.clientY;
      return titik.matrixTransform(svg.getScreenCTM().inverse());
    }}

    function zoomPada(titik, faktor) {{
      const lebarBaru = view.w * faktor;
      const tinggiBaru = view.h * faktor;
      view.x = titik.x - (titik.x - view.x) * faktor;
      view.y = titik.y - (titik.y - view.y) * faktor;
      view.w = lebarBaru;
      view.h = tinggiBaru;
      terapkanView();
    }}

    svg.addEventListener("wheel", (event) => {{
      event.preventDefault();
      const faktor = event.deltaY < 0 ? 0.86 : 1.16;
      zoomPada(titikSvg(event), faktor);
    }}, {{ passive: false }});

    svg.addEventListener("pointerdown", (event) => {{
      sedangDrag = true;
      dragAwal = {{
        x: event.clientX,
        y: event.clientY,
        view: {{ ...view }},
      }};
      kanvas.classList.add("dragging");
      svg.setPointerCapture(event.pointerId);
    }});

    svg.addEventListener("pointermove", (event) => {{
      if (!sedangDrag || dragAwal === null) {{
        return;
      }}
      const dx = event.clientX - dragAwal.x;
      const dy = event.clientY - dragAwal.y;
      view.x = dragAwal.view.x - dx * dragAwal.view.w / svg.clientWidth;
      view.y = dragAwal.view.y - dy * dragAwal.view.h / svg.clientHeight;
      terapkanView();
    }});

    function selesaiDrag(event) {{
      sedangDrag = false;
      dragAwal = null;
      kanvas.classList.remove("dragging");
      if (event.pointerId !== undefined && svg.hasPointerCapture(event.pointerId)) {{
        svg.releasePointerCapture(event.pointerId);
      }}
    }}

    svg.addEventListener("pointerup", selesaiDrag);
    svg.addEventListener("pointercancel", selesaiDrag);
    tombolReset.addEventListener("click", () => {{
      view = {{ ...viewAwal }};
      terapkanView();
    }});
    tombolMasuk.addEventListener("click", () => {{
      zoomPada({{ x: view.x + view.w / 2, y: view.y + view.h / 2 }}, 0.82);
    }});
    tombolKeluar.addEventListener("click", () => {{
      zoomPada({{ x: view.x + view.w / 2, y: view.y + view.h / 2 }}, 1.22);
    }});

    terapkanView();
  </script>
</body>
</html>
"""
    jalur.write_text(html, encoding="utf-8")


def tulis_jadwal_html(baris_jadwal: list[dict[str, object]], jalur_keluaran: str | Path) -> None:
    # HTML dibuat mandiri agar bisa langsung dibuka di browser tanpa server.
    jalur = Path(jalur_keluaran)
    jalur.parent.mkdir(parents=True, exist_ok=True)

    # Metrik ringkasan diambil dari baris jadwal yang sudah siap ditampilkan.
    jumlah_ujian = len({baris["No Ujian"] for baris in baris_jadwal})
    jumlah_ruangan = len(baris_jadwal)
    total_peserta = sum(
        int(baris["Total Peserta Ujian"])
        for index, baris in enumerate(baris_jadwal)
        if index == 0 or baris["No Ujian"] != baris_jadwal[index - 1]["No Ujian"]
    )
    total_kapasitas = sum(int(baris["Kapasitas Ruang"] or 0) for baris in baris_jadwal)

    # Semua teks yang masuk ke HTML di-escape agar aman dari karakter khusus.
    status_terpakai = {str(baris["Status Slot"]) for baris in baris_jadwal}
    status_urut = [
        status
        for status in ("Valid", "Periksa jam selesai")
        if status in status_terpakai
    ]
    status_urut.extend(sorted(status_terpakai - set(status_urut)))
    opsi_hari = _buat_opsi_filter(
        _urutkan_hari_filter({str(baris["Hari"]) for baris in baris_jadwal}),
        "Semua hari",
    )
    opsi_jurusan = _buat_opsi_filter(
        sorted({str(baris["Jurusan"]) for baris in baris_jadwal}),
        "Semua jurusan",
    )
    opsi_status = _buat_opsi_filter(status_urut, "Semua status")
    kepala_tabel = "".join(f"<th>{escape(kolom)}</th>" for kolom in _NAMA_KOLOM)
    isi_tabel = []
    for index, baris in enumerate(baris_jadwal):
        # Baris pertama untuk setiap ujian diberi garis pembatas agar kelompok ruangan terlihat.
        awal_ujian = index == 0 or baris["No Ujian"] != baris_jadwal[index - 1]["No Ujian"]
        kelas_baris = " class=\"awal-ujian\"" if awal_ujian else ""
        teks_pencarian = " ".join(str(baris[kolom]).casefold() for kolom in _NAMA_KOLOM)
        data_filter = (
            f' data-hari="{escape(str(baris["Hari"]), quote=True)}"'
            f' data-jurusan="{escape(str(baris["Jurusan"]), quote=True)}"'
            f' data-status="{escape(str(baris["Status Slot"]), quote=True)}"'
            f' data-search="{escape(teks_pencarian, quote=True)}"'
        )
        sel = []
        for kolom in _NAMA_KOLOM:
            nilai = str(baris[kolom])
            # Kolom numerik diberi class khusus untuk rata kanan dan angka tabular.
            kelas_sel = "angka" if kolom in {
                "No Ujian",
                "Ruang Ke",
                "Total Peserta Ujian",
                "Kapasitas Ruang",
                "Total Kapasitas Ujian",
                "Sisa Kursi Ujian",
            } else ""
            if kolom == "Status Slot":
                # Status slot diberi badge warna agar masalah waktu cepat terlihat.
                kelas_status = "status-periksa" if nilai != "Valid" else "status-valid"
                nilai_html = f"<span class=\"status {kelas_status}\">{escape(nilai)}</span>"
            else:
                nilai_html = escape(nilai)
            atribut_kelas = f" class=\"{kelas_sel}\"" if kelas_sel else ""
            sel.append(f"<td{atribut_kelas}>{nilai_html}</td>")
        isi_tabel.append(f"<tr{kelas_baris}{data_filter}>{''.join(sel)}</tr>")

    # Template HTML berisi CSS inline supaya laporan tetap portabel dalam satu file.
    html = f"""<!doctype html>
<html lang="id">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Jadwal Ujian</title>
  <style>
    :root {{
      --bg: #f4f6f8;
      --panel: #ffffff;
      --panel-soft: #f8fafc;
      --text: #17212b;
      --muted: #637083;
      --line: #d9e1e8;
      --line-strong: #bec9d4;
      --head: #163b46;
      --head-text: #f8fbfd;
      --accent: #24765f;
      --accent-soft: #e8f5f0;
      --warn: #8a5a00;
      --warn-bg: #fff6d8;
      --shadow: 0 18px 45px rgba(23, 33, 43, .08);
    }}
    * {{
      box-sizing: border-box;
    }}
    body {{
      margin: 0;
      min-height: 100vh;
      color: var(--text);
      background: var(--bg);
      font-family: Arial, Helvetica, sans-serif;
      line-height: 1.45;
    }}
    .halaman {{
      width: min(1520px, calc(100% - 32px));
      margin: 0 auto;
      padding: 30px 0 36px;
    }}
    .judul {{
      display: flex;
      justify-content: space-between;
      gap: 20px;
      align-items: end;
      margin-bottom: 20px;
    }}
    h1 {{
      margin: 0;
      font-size: 30px;
      font-weight: 700;
      letter-spacing: 0;
    }}
    .subjudul {{
      margin: 6px 0 0;
      color: var(--muted);
      font-size: 14px;
    }}
    .ringkasan {{
      display: grid;
      grid-template-columns: repeat(4, minmax(150px, 1fr));
      gap: 12px;
      margin: 18px 0 16px;
    }}
    .metrik {{
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 14px 16px;
      box-shadow: 0 8px 26px rgba(23, 33, 43, .04);
    }}
    .label {{
      color: var(--muted);
      font-size: 12px;
      font-weight: 700;
      letter-spacing: 0;
    }}
    .nilai {{
      margin-top: 4px;
      font-size: 24px;
      font-weight: 700;
    }}
    .daftar {{
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 8px;
      box-shadow: var(--shadow);
      overflow: hidden;
    }}
    .toolbar {{
      padding: 16px;
      border-bottom: 1px solid var(--line);
      background: var(--panel);
    }}
    .toolbar-head {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      margin-bottom: 14px;
    }}
    h2 {{
      margin: 0;
      font-size: 18px;
      font-weight: 700;
      letter-spacing: 0;
    }}
    .hasil-filter {{
      color: var(--muted);
      font-size: 13px;
      font-variant-numeric: tabular-nums;
      white-space: nowrap;
    }}
    .kontrol-filter {{
      display: grid;
      grid-template-columns: minmax(260px, 2fr) repeat(3, minmax(160px, 1fr)) auto;
      gap: 10px;
      align-items: end;
    }}
    .field {{
      min-width: 0;
    }}
    .field span {{
      display: block;
      margin-bottom: 6px;
      color: var(--muted);
      font-size: 12px;
      font-weight: 700;
      letter-spacing: 0;
    }}
    input,
    select,
    button {{
      font: inherit;
    }}
    input,
    select {{
      width: 100%;
      height: 42px;
      border: 1px solid var(--line-strong);
      border-radius: 8px;
      padding: 0 12px;
      color: var(--text);
      background: #fff;
      outline: none;
    }}
    input:focus,
    select:focus,
    button:focus-visible {{
      border-color: var(--accent);
      box-shadow: 0 0 0 3px rgba(36, 118, 95, .15);
    }}
    button {{
      height: 42px;
      border: 1px solid var(--line-strong);
      border-radius: 8px;
      padding: 0 16px;
      color: var(--head);
      background: var(--panel-soft);
      cursor: pointer;
      font-weight: 700;
      white-space: nowrap;
    }}
    button:hover {{
      background: var(--accent-soft);
      border-color: var(--accent);
    }}
    .tabel {{
      overflow: auto;
      max-height: calc(100vh - 310px);
      min-height: 240px;
    }}
    table {{
      width: 100%;
      min-width: 1420px;
      border-collapse: separate;
      border-spacing: 0;
    }}
    th {{
      position: sticky;
      top: 0;
      z-index: 1;
      padding: 12px 10px;
      background: var(--head);
      color: var(--head-text);
      font-size: 12px;
      font-weight: 700;
      text-align: left;
      white-space: nowrap;
    }}
    td {{
      padding: 10px;
      border-top: 1px solid var(--line);
      vertical-align: top;
      font-size: 13px;
      background: #fff;
    }}
    tr:nth-child(even) td {{
      background: #fbfcfb;
    }}
    tr.awal-ujian td {{
      border-top: 3px solid var(--accent);
    }}
    tr[hidden] {{
      display: none;
    }}
    .angka {{
      text-align: right;
      white-space: nowrap;
      font-variant-numeric: tabular-nums;
    }}
    .status {{
      display: inline-block;
      min-width: 58px;
      padding: 3px 8px;
      border-radius: 999px;
      font-size: 12px;
      font-weight: 700;
      text-align: center;
      white-space: nowrap;
    }}
    .status-valid {{
      color: #176148;
      background: var(--accent-soft);
    }}
    .status-periksa {{
      color: var(--warn);
      background: var(--warn-bg);
    }}
    .kosong {{
      padding: 26px 16px;
      color: var(--muted);
      text-align: center;
      border-top: 1px solid var(--line);
      background: var(--panel-soft);
      font-size: 14px;
    }}
    @media (max-width: 900px) {{
      .halaman {{
        width: min(100% - 20px, 1500px);
        padding: 20px 0;
      }}
      .judul {{
        display: block;
      }}
      .ringkasan {{
        grid-template-columns: repeat(2, minmax(140px, 1fr));
      }}
      .toolbar-head {{
        display: block;
      }}
      .hasil-filter {{
        margin-top: 6px;
      }}
      .kontrol-filter {{
        grid-template-columns: repeat(2, minmax(0, 1fr));
      }}
      button {{
        width: 100%;
      }}
      .tabel {{
        max-height: none;
      }}
    }}
    @media (max-width: 560px) {{
      .ringkasan,
      .kontrol-filter {{
        grid-template-columns: 1fr;
      }}
    }}
  </style>
</head>
<body>
  <main class="halaman">
    <section class="judul">
      <div>
        <h1>Jadwal Ujian</h1>
        <p class="subjudul">Satu baris berisi satu ruangan dan satu pengawas.</p>
      </div>
    </section>
    <section class="ringkasan">
      <div class="metrik"><div class="label">Ujian</div><div class="nilai">{_format_angka(jumlah_ujian)}</div></div>
      <div class="metrik"><div class="label">Baris Ruangan</div><div class="nilai">{_format_angka(jumlah_ruangan)}</div></div>
      <div class="metrik"><div class="label">Peserta</div><div class="nilai">{_format_angka(total_peserta)}</div></div>
      <div class="metrik"><div class="label">Kapasitas</div><div class="nilai">{_format_angka(total_kapasitas)}</div></div>
    </section>
    <section class="daftar">
      <div class="toolbar" aria-label="Filter laporan">
        <div class="toolbar-head">
          <h2>Daftar Jadwal</h2>
          <div class="hasil-filter"><span id="jumlah-terlihat">{_format_angka(jumlah_ruangan)}</span> dari {_format_angka(jumlah_ruangan)} baris</div>
        </div>
        <div class="kontrol-filter">
          <label class="field">
            <span>Cari</span>
            <input id="pencarian" type="search" placeholder="Kode, mata kuliah, ruangan, pengawas" autocomplete="off">
          </label>
          <label class="field">
            <span>Hari</span>
            <select id="filter-hari">{opsi_hari}</select>
          </label>
          <label class="field">
            <span>Jurusan</span>
            <select id="filter-jurusan">{opsi_jurusan}</select>
          </label>
          <label class="field">
            <span>Status</span>
            <select id="filter-status">{opsi_status}</select>
          </label>
          <button type="button" id="reset-filter">Reset</button>
        </div>
      </div>
      <div class="tabel">
        <table>
          <thead><tr>{kepala_tabel}</tr></thead>
          <tbody id="isi-jadwal">{''.join(isi_tabel)}</tbody>
        </table>
      </div>
      <div class="kosong" id="pesan-kosong" hidden>Tidak ada jadwal yang sesuai filter.</div>
    </section>
  </main>
  <script>
    const kontrol = {{
      pencarian: document.querySelector("#pencarian"),
      hari: document.querySelector("#filter-hari"),
      jurusan: document.querySelector("#filter-jurusan"),
      status: document.querySelector("#filter-status"),
      reset: document.querySelector("#reset-filter"),
      jumlahTerlihat: document.querySelector("#jumlah-terlihat"),
      pesanKosong: document.querySelector("#pesan-kosong"),
    }};
    const barisTabel = Array.from(document.querySelectorAll("#isi-jadwal tr"));

    function cocokFilter(nilaiBaris, nilaiFilter) {{
      return nilaiFilter === "" || nilaiBaris === nilaiFilter;
    }}

    function terapkanFilter() {{
      const kataKunci = kontrol.pencarian.value.trim().toLowerCase();
      const hari = kontrol.hari.value;
      const jurusan = kontrol.jurusan.value;
      const status = kontrol.status.value;
      let terlihat = 0;

      for (const baris of barisTabel) {{
        const cocok =
          cocokFilter(baris.dataset.hari, hari) &&
          cocokFilter(baris.dataset.jurusan, jurusan) &&
          cocokFilter(baris.dataset.status, status) &&
          (kataKunci === "" || baris.dataset.search.includes(kataKunci));

        baris.hidden = !cocok;
        if (cocok) {{
          terlihat += 1;
        }}
      }}

      kontrol.jumlahTerlihat.textContent = terlihat.toLocaleString("id-ID");
      kontrol.pesanKosong.hidden = terlihat !== 0;
    }}

    [kontrol.pencarian, kontrol.hari, kontrol.jurusan, kontrol.status].forEach((elemen) => {{
      elemen.addEventListener("input", terapkanFilter);
      elemen.addEventListener("change", terapkanFilter);
    }});

    kontrol.reset.addEventListener("click", () => {{
      kontrol.pencarian.value = "";
      kontrol.hari.value = "";
      kontrol.jurusan.value = "";
      kontrol.status.value = "";
      terapkanFilter();
      kontrol.pencarian.focus();
    }});

    terapkanFilter();
  </script>
</body>
</html>
"""
    # write_text dipakai karena seluruh dokumen HTML sudah disusun sebagai string Unicode.
    jalur.write_text(html, encoding="utf-8")