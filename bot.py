import sys
import re
from datetime import datetime, date
from typing import Optional

# Pastikan output konsol Windows mendukung UTF-8 jika tersedia
if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
if hasattr(sys.stdin, 'reconfigure'):
    try:
        sys.stdin.reconfigure(encoding='utf-8')
    except Exception:
        pass

from kalkulator import (
    kalkulasi_lengkap,
    generate_hasil_teks,
    hitung_umur,
    format_rupiah,
    ExcelInsuranceReader
)


def parse_nominal(text: str) -> Optional[float]:
    """
    Mengubah input teks nominal menjadi float dalam Rupiah.
    Mendukung:
    - Input ringkas jutaan: '10' -> 10.000.000 s/d '500' -> 500.000.000
    - Desimal ringkas: '10.5' / '10,5' -> 10.500.000
    - Singkatan 'jt' atau 'juta': '110jt', '110 juta', '10.5jt'
    - Singkatan 'rb' atau 'ribu' atau 'k': '500rb', '50k'
    - Angka penuh dengan titik/koma ribuan: '110.000.000', '110000000'
    """
    if not text:
        return None
    cleaned = text.strip().lower()

    # Tolak nilai negatif: tanda minus sebelumnya ikut ter-strip oleh
    # regex di bawah sehingga "-10" lolos jadi Rp 10.000.000.
    if "-" in cleaned:
        return None
    
    # Handle singkatan 'jt' atau 'juta'
    if "jt" in cleaned or "juta" in cleaned:
        num_str = re.sub(r"[^\d.,]", "", cleaned)
        num_str = num_str.replace(",", ".")
        try:
            return float(num_str) * 1_000_000
        except ValueError:
            return None
            
    # Handle singkatan 'rb' atau 'ribu' atau 'k'
    if "rb" in cleaned or "ribu" in cleaned or cleaned.endswith("k"):
        num_str = re.sub(r"[^\d.,]", "", cleaned)
        num_str = num_str.replace(",", ".")
        try:
            return float(num_str) * 1_000
        except ValueError:
            return None

    # Handle desimal ringkas jika hanya 1 titik/koma dengan 1-2 digit di belakangnya (misal 10.5 atau 12,5)
    match_decimal = re.match(r"^(\d+)[.,](\d{1,2})$", cleaned)
    if match_decimal:
        int_part = match_decimal.group(1)
        dec_part = match_decimal.group(2)
        try:
            val = float(f"{int_part}.{dec_part}")
            if 0 < val <= 500:
                return val * 1_000_000
            return val
        except ValueError:
            pass

    # Handle angka standar dengan titik/koma ribuan
    num_str = cleaned.replace(".", "").replace(",", ".")
    num_str = re.sub(r"[^\d.]", "", num_str)
    try:
        val = float(num_str)
        # Jika user hanya menulis angka ringkas 1 s/d 500 (misal: 10 untuk 10jt, 110 untuk 110jt, s/d 500)
        if 0 < val <= 500:
            return val * 1_000_000
        return val
    except ValueError:
        return None


def parse_persen(text: str) -> Optional[float]:
    """Mengubah teks persentase seperti '6%', '6.5', '7' menjadi float."""
    cleaned = text.strip().replace("%", "").replace(",", ".")
    try:
        return float(cleaned)
    except ValueError:
        return None


def parse_tanggal(text: str) -> Optional[date]:
    """Mendukung format DD-MM-YYYY, DD/MM/YYYY, YYYY-MM-DD, dll."""
    cleaned = text.strip()
    formats = [
        "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%d %m %Y",
        "%Y-%m-%d", "%Y/%m/%d", "%d-%m-%y", "%d/%m/%y"
    ]
    for fmt in formats:
        try:
            dt = datetime.strptime(cleaned, fmt)
            return dt.date()
        except ValueError:
            continue
    return None


def tanya_dengan_validasi(prompt_text: str, validator_fn, error_msg: str):
    """Menanyakan input ke user berulang kali sampai valid."""
    while True:
        user_input = input(prompt_text).strip()
        hasil = validator_fn(user_input)
        if hasil is not None:
            return hasil
        print(f"⚠️  {error_msg}\n")


def jalankan_bot():
    print("=" * 70)
    print("   🤖 BOT KALKULATOR KREDIT (KUR & KUM) - ANGSURAN & BIAYA")
    print("=" * 70)
    print("Ketik data sesuai pertanyaan di bawah ini.\n")

    # 1. Jenis Pengajuan
    def validate_jenis(inp: str):
        val = inp.upper()
        if val == "1" or val == "KUR":
            return "KUR"
        if val == "2" or val == "KUM":
            return "KUM"
        if val == "3" or "TOP UP" in val or "TOPUP" in val:
            return "Top Up KUM"
        return None

    print("1. Haloo, mau pengajuan apa nih?")
    print("   [1] KUR (Kredit Usaha Rakyat)")
    print("   [2] KUM (Kredit Usaha Mikro)")
    print("   [3] Top Up KUM")
    jenis_kredit = tanya_dengan_validasi(
        "👉 Pilih (1 s/d 3): ",
        validate_jenis,
        "Pilihan tidak valid! Silakan ketik angka 1, 2, atau 3."
    )
    print(f"   -> Anda memilih: {jenis_kredit}\n")

    is_topup = "Top Up" in jenis_kredit
    sisa_bade = 0.0
    if is_topup:
        def validate_sisa(inp: str):
            nom = parse_nominal(inp)
            if nom is not None and nom >= 0:
                return nom
            return None

        sisa_bade = tanya_dengan_validasi(
            "👉 Berapa Sisa Bade / Pokok hutangnya? (cukup ketik angka jutanya: contoh 25 untuk 25jt, atau tulis lengkap): ",
            validate_sisa,
            "Format nominal sisa pokok hutang tidak valid!"
        )
        print(f"   -> Sisa pokok / bade: {format_rupiah(sisa_bade)}\n")

    # Limit Pengajuan
    def validate_limit(inp: str):
        nom = parse_nominal(inp)
        if nom and nom > 0:
            if is_topup and nom <= sisa_bade:
                print(f"⚠️ Limit pengajuan baru harus lebih besar dari sisa hutang ({format_rupiah(sisa_bade)}).")
                return None
            return nom
        return None

    limit = tanya_dengan_validasi(
        "👉 Limit / Plafond pengajuan berapa? (cukup ketik angka jutanya: 10 untuk 10jt, 110 untuk 110jt s/d 500, atau tulis lengkap): ",
        validate_limit,
        "Format limit tidak valid! Cukup ketik angka seperti 10, 50, 110, atau tulis lengkap 110jt / 110000000."
    )
    print(f"   -> Limit pengajuan: {format_rupiah(limit)}\n")

    # 2. Tipe Bunga (Flat perbulan atau Efektif per tahun)
    tipe_bunga = "efektif"
    if "KUR" in jenis_kredit:
        tipe_bunga = "efektif"
        print("2. Tipe Bunga: Otomatis 'Efektif per tahun' (Ketentuan baku KUR).\n")
    else:
        def validate_tipe_bunga(inp: str):
            val = inp.lower()
            if "flat" in val or val == "1":
                return "flat"
            if "efektif" in val or val == "2":
                return "efektif"
            return None

        print("2. Mau Flat perbulan apa Efektif per tahun?")
        print("   [1] Flat per bulan")
        print("   [2] Efektif per tahun")
        tipe_bunga = tanya_dengan_validasi(
            "👉 Pilih tipe bunga (1/flat atau 2/efektif): ",
            validate_tipe_bunga,
            "Pilihan tidak valid! Ketik 1 untuk Flat per bulan atau 2 untuk Efektif per tahun."
        )
        print(f"   -> Tipe bunga: {'Flat per bulan' if tipe_bunga == 'flat' else 'Efektif per tahun'}\n")

    # 3. Bunga
    def validate_bunga(inp: str):
        b = parse_persen(inp)
        if b is not None and b >= 0:
            return b
        return None

    if jenis_kredit == "KUR":
        print("3. Mau pakai bunga berapa? (untuk KUR biasanya 6% untuk ke-1, atau 7% untuk ke-2)")
        bunga = tanya_dengan_validasi(
            "👉 Masukkan bunga KUR (% per tahun, contoh: 6): ",
            validate_bunga,
            "Format bunga tidak valid! Masukkan angka persentase (contoh: 6 atau 7)."
        )
    else:
        if tipe_bunga == "flat":
            print("3. Mau pakai bunga berapa? (bunga flat per bulan)")
            bunga = tanya_dengan_validasi(
                "👉 Masukkan bunga flat KUM (% per bulan, contoh: 0.9 atau 1): ",
                validate_bunga,
                "Format bunga tidak valid! Masukkan angka persentase."
            )
        else:
            print("3. Mau pakai bunga berapa? (bunga efektif per tahun)")
            bunga = tanya_dengan_validasi(
                "👉 Masukkan bunga efektif KUM (% per tahun, contoh: 11 atau 12): ",
                validate_bunga,
                "Format bunga tidak valid! Masukkan angka persentase."
            )
    print(f"   -> Bunga: {bunga}%\n")

    # 4. Tenor
    def validate_tenor(inp: str):
        match = re.search(r"\d+", inp)
        if match:
            t = int(match.group(0))
            if t > 0:
                return t
        return None

    tenor = tanya_dengan_validasi(
        "4. Tenor mau berapa? (dalam satuan bulan, contoh: 36): ",
        validate_tenor,
        "Tenor harus berupa angka bulat dalam bulan (contoh: 12, 24, 36)."
    )
    print(f"   -> Tenor: {tenor} bulan\n")

    # 5. Nama Calon Debitur
    nama_debitur = input("5. Nama calon debitur?: ").strip()
    if not nama_debitur:
        nama_debitur = "Calon Debitur"
    print(f"   -> Nama: {nama_debitur}\n")

    # 6. Tanggal Lahir
    def validate_tgl_lahir(inp: str):
        tgl = parse_tanggal(inp)
        if tgl:
            umur = hitung_umur(tgl)
            if 17 <= umur <= 85:
                return tgl
            print(f"   (Perhatian: Umur terhitung {umur} tahun, di luar batas wajar 17-85 tahun)")
            return tgl
        return None

    tgl_lahir = tanya_dengan_validasi(
        "6. Tanggal Lahir? (Format: DD-MM-YYYY, contoh: 17-08-1985): ",
        validate_tgl_lahir,
        "Format tanggal tidak dikenali. Gunakan format DD-MM-YYYY (contoh: 15-05-1980)."
    )
    umur_hitung = hitung_umur(tgl_lahir)
    print(f"   -> Tanggal Lahir: {tgl_lahir.strftime('%d-%m-%Y')} (Umur: {umur_hitung} tahun)\n")

    # 7. Biaya Notaris (Poin 4: Manual input)
    def validate_notaris(inp: str):
        if not inp:
            return 0.0
        nom = parse_nominal(inp)
        if nom is not None and nom >= 0:
            return nom
        return None

    biaya_notaris = tanya_dengan_validasi(
        "👉 Biaya Notaris (input manual, ketik 0 jika tidak ada, atau contoh: 1.500.000): ",
        validate_notaris,
        "Format biaya notaris tidak valid. Masukkan angka (misal: 1500000 atau 0)."
    )
    print(f"   -> Biaya Notaris: {format_rupiah(biaya_notaris)}\n")

    # 8. Promo Biaya Admin & Provisi (Rp 1)
    def validate_promo_admin(inp: str):
        val = inp.strip().lower()
        if not val or val in ["1", "y", "ya", "yes", "promo"]:
            return True
        if val in ["2", "t", "tidak", "no", "normal"]:
            return False
        return None

    print("👉 Mau pakai promo biaya Admin & Provisi?")
    print("   [1] Ya, Pakai Promo (Biaya Admin & Provisi otomatis menjadi Rp 1) [Default]")
    print("   [2] Tidak (Gunakan Tarif Normal)")
    promo_admin = tanya_dengan_validasi(
        "👉 Pilih (1 atau 2, tekan Enter untuk Promo Rp 1): ",
        validate_promo_admin,
        "Pilihan tidak valid! Ketik 1 untuk Ya, atau 2 untuk Tidak."
    )
    print(f"   -> Promo Admin & Provisi: {'Ya (Biaya Rp 1)' if promo_admin else 'Tidak (Tarif Normal)'}\n")

    # 9. Asuransi Kerugian (Jika memenuhi syarat plafon)
    jenis_kerugian = "kebakaran"
    dibebankan_kerugian, _ = is_asuransi_kerugian_dibebankan(jenis_kredit, limit)
    if dibebankan_kerugian:
        def validate_kerugian(inp: str):
            val = inp.strip().lower()
            if not val or val in ["1", "kebakaran", "bangunan", "rumah"]:
                return "kebakaran"
            if val in ["2", "mobil", "roda 4", "mobil pribadi"]:
                return "mobil"
            if val in ["3", "motor", "roda 2", "sepeda motor"]:
                return "motor"
            if val in ["4", "truk", "truck", "pickup", "pick up"]:
                return "truk"
            return None

        print("👉 Pilih Jenis Agunan untuk Asuransi Kerugian:")
        print("   [1] Bangunan / Rumah / Tempat Usaha (Kebakaran FLEXAS) [Default]")
        print("   [2] Kendaraan Mobil Pribadi (TLO)")
        print("   [3] Kendaraan Sepeda Motor (TLO)")
        print("   [4] Kendaraan Truk / Pick Up (TLO)")
        jenis_kerugian = tanya_dengan_validasi(
            "👉 Pilih (1 s/d 4, tekan Enter untuk default Kebakaran): ",
            validate_kerugian,
            "Pilihan tidak valid! Ketik 1, 2, 3, atau 4."
        )
        print(f"   -> Jenis Agunan Kerugian: {jenis_kerugian.title()}\n")

        def validate_nominal_cover(inp: str):
            if not inp.strip():
                return limit
            nom = parse_nominal(inp)
            if nom is not None and nom > 0:
                return nom
            return None

        nilai_pertanggungan = tanya_dengan_validasi(
            f"👉 Mau berapa nominal yang akan dicover untuk Asuransi Kerugian? (cukup ketik angka jutanya: contoh 150 untuk 150jt, atau tekan Enter untuk sama dengan limit {format_rupiah(limit)}): ",
            validate_nominal_cover,
            "Format nominal tidak valid! Masukkan angka seperti 150 atau tulis lengkap 150jt."
        )
        print(f"   -> Nominal dicover: {format_rupiah(nilai_pertanggungan)}\n")
    else:
        nilai_pertanggungan = limit

    biaya_bpjstk = 0.0
    punya_bpjstk = None
    if jenis_kredit == "KUR" and limit > 100_000_000:
        def validate_bpjstk(inp: str):
            val = inp.strip().lower()
            if val in ["1", "ya", "punya", "ada", "y", "sudah"]:
                return True
            if val in ["2", "tidak", "belum", "tidak punya", "ga", "t", "n"]:
                return False
            return None

        print("👉 Apakah calon debitur punya kartu BPJSTK (BPJS Ketenagakerjaan)?")
        print("   [1] Punya (Bebas Biaya Rp 0)")
        print("   [2] Tidak Punya (Biaya Rp 170.000)")
        punya_bpjstk = tanya_dengan_validasi(
            "👉 Pilih (1 untuk Punya / 2 untuk Tidak Punya): ",
            validate_bpjstk,
            "Pilihan tidak valid! Ketik 1 (Punya) atau 2 (Tidak Punya)."
        )
        if not punya_bpjstk:
            biaya_bpjstk = 170_000.0
            print("   -> Calon debitur tidak punya kartu BPJSTK (Biaya Rp 170.000 ditambahkan).\n")
        else:
            biaya_bpjstk = 0.0
            print("   -> Calon debitur sudah punya kartu BPJSTK (Bebas Biaya Rp 0).\n")

    print("\n" + "=" * 70)
    print("   📊 HASIL KALKULASI KREDIT")
    print("=" * 70)

    # Lakukan kalkulasi
    data_input = {
        "jenis_kredit": jenis_kredit,
        "is_topup": is_topup,
        "sisa_bade": sisa_bade,
        "limit": limit,
        "tenor": tenor,
        "bunga": bunga,
        "tipe_bunga": tipe_bunga,
        "tanggal_lahir": tgl_lahir,
        "nama": nama_debitur,
        "biaya_notaris": biaya_notaris,
        "promo_admin": promo_admin,
        "jenis_kerugian": jenis_kerugian,
        "nilai_pertanggungan": nilai_pertanggungan,
        "biaya_bpjstk": biaya_bpjstk,
        "punya_bpjstk": punya_bpjstk
    }

    excel_reader = ExcelInsuranceReader(data_folder="E:\\kalkulator-kredit-bot\\excel_data")
    hasil = kalkulasi_lengkap(data_input, excel_reader)
    teks_output = generate_hasil_teks(hasil)

    print("\n" + teks_output + "\n")
    print("=" * 70)


def main():
    while True:
        jalankan_bot()
        ulang = input("\nApakah ingin menghitung simulasi kredit lainnya? (y/n): ").strip().lower()
        if ulang not in ["y", "ya", "yes"]:
            print("\nTerima kasih telah menggunakan Bot Kalkulator Kredit KUR & KUM!")
            break
        print("\n\n")


if __name__ == "__main__":
    main()
