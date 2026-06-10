from __future__ import annotations

import urllib.request
import zipfile
from pathlib import Path


# URL dataset Kaggle yang dipakai sebagai sumber data jadwal ujian.
URL_DATASET = "https://www.kaggle.com/api/v1/datasets/download/smrezwanulazad/exam-schedule"
# Lokasi sementara file ZIP setelah diunduh.
JALUR_ZIP = Path("data/jadwal-ujian.zip")
# Folder tujuan hasil ekstraksi CSV mentah.
DIREKTORI_MENTAH = Path("data/mentah")


def utama() -> int:
    # Buat folder tujuan lebih dulu agar proses unduh dan ekstraksi tidak gagal karena path belum ada.
    JALUR_ZIP.parent.mkdir(parents=True, exist_ok=True)
    DIREKTORI_MENTAH.mkdir(parents=True, exist_ok=True)

    # Unduh ZIP dataset dari Kaggle API ke folder data lokal.
    print(f"Mengunduh dataset dari {URL_DATASET}")
    urllib.request.urlretrieve(URL_DATASET, JALUR_ZIP)

    # Ekstrak seluruh isi ZIP sehingga CSV siap dibaca oleh pemuat data.
    print(f"Mengekstrak ke {DIREKTORI_MENTAH}")
    with zipfile.ZipFile(JALUR_ZIP) as arsip:
        arsip.extractall(DIREKTORI_MENTAH)

    # Nilai 0 menandakan script selesai tanpa galat.
    print("Selesai.")
    return 0


if __name__ == "__main__":
    # Jadikan nilai balik utama() sebagai exit code proses terminal.
    raise SystemExit(utama())
