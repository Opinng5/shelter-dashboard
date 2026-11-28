"""Olah data karyawan dan susun HTML dashboard.

File ini tidak memakai Streamlit, jadi bisa diuji terpisah:
    python core.py            -> membuat preview.html dari data cadangan (data bersih + clustering)
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import io
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

BASE = Path(__file__).parent
ASSETS = BASE / "assets"
TEMPLATE = BASE / "templates" / "dashboard.html"
LOCAL_FILE = BASE / "data" / "DATABASE_LABOUR_KARYAWAN.xlsx"
SHEET_NAME = "DATA_KARYAWAN"

# ---------------------------------------------------------------- sumber data
def sheet_id(url: str) -> str | None:
    m = re.search(r"/spreadsheets/d/([a-zA-Z0-9-_]+)", url or "")
    return m.group(1) if m else None


def read_google_sheet(url: str) -> pd.DataFrame:
    """Baca tab DATA_KARYAWAN dari Google Sheets yang dibagikan 'Siapa saja yang memiliki link'."""
    sid = sheet_id(url)
    if not sid:
        raise ValueError("Link Google Sheets tidak valid")
    # 1) unduh sebagai xlsx: tipe data (tanggal, angka) tetap utuh
    try:
        xurl = f"https://docs.google.com/spreadsheets/d/{sid}/export?format=xlsx"
        return pd.read_excel(xurl, sheet_name=SHEET_NAME, dtype={"NIK": str})
    except Exception:
        pass
    # 2) cadangan: CSV per tab lewat gviz
    curl = f"https://docs.google.com/spreadsheets/d/{sid}/gviz/tq?tqx=out:csv&sheet={SHEET_NAME}"
    return pd.read_csv(curl, dtype=str)


def read_local() -> pd.DataFrame:
    return pd.read_excel(LOCAL_FILE, sheet_name=SHEET_NAME, dtype={"NIK": str})


# Kolom tabel MySQL `data_karyawan` -> judul kolom asli di spreadsheet.
# Dengan begitu fungsi prepare() di bawah tetap dipakai apa adanya.
DB_TABLE = "data_karyawan"
DB_COLUMNS = {
    "no": "NO", "nama_lengkap": "NAMA LENGKAP", "doj": "DOJ", "site": "SITE", "status": "STATUS",
    "tipe_kontrak": "TIPE KONTRAK", "end": "END", "kab_kota": "KAB KOTA", "posisi": "POSISI",
    "tanggal_lahir": "TANGGAL LAHIR", "jenis_kelamin": "JENIS KELAMIN",
}
# Salinan isi database (data bersih + hasil clustering) untuk Streamlit Cloud yang tidak bisa membaca Laragon
CLEAN_FILE = BASE / "data" / "DATA_BERSIH_CLUSTERING.xlsx"


def _connect(cfg: dict):
    import pymysql  # diimpor di sini supaya `python core.py` tetap jalan tanpa pymysql

    return pymysql.connect(
        host=cfg.get("host", "127.0.0.1"), port=int(cfg.get("port", 3306)),
        user=cfg.get("user", "root"), password=cfg.get("password", ""),
        database=cfg.get("database", "shelter_dashboard"),
        charset="utf8mb4", connect_timeout=5, read_timeout=30,
    )


def _query(conn, sql: str) -> pd.DataFrame:
    with conn.cursor() as cur:
        cur.execute(sql)
        cols = [d[0] for d in cur.description]
        return pd.DataFrame(list(cur.fetchall()), columns=cols)


def read_mysql(cfg: dict) -> pd.DataFrame:
    """Baca tabel data_karyawan (data bersih) dari MySQL. Hanya kolom yang dipakai dashboard yang diambil."""
    cols = ", ".join(f"`{c}`" for c in DB_COLUMNS)
    conn = _connect(cfg)
    try:
        df = _query(conn, f"SELECT {cols} FROM `{DB_TABLE}` ORDER BY `id`")
    finally:
        conn.close()
    return df.rename(columns=DB_COLUMNS)


def read_clean_file() -> pd.DataFrame:
    """Cadangan: data bersih yang sama dengan isi tabel data_karyawan."""
    df = pd.read_excel(CLEAN_FILE, sheet_name=DB_TABLE, usecols=list(DB_COLUMNS), dtype={"nik": str})
    return df[list(DB_COLUMNS)].rename(columns=DB_COLUMNS)


# ---------------------------------------------------------------- hasil clustering
CLUSTER_SQL = {
    "hasil": "SELECT `klaster`, `kelompok_status`, `jenis_kontrak`, `jenis_kelamin`, `area`, `kelompok_posisi`, "
             "`usia`, `masa_kerja`, `upah_bulanan`, `durasi_kontrak`, `pc1`, `pc2` FROM `v_hasil_klaster` ORDER BY `karyawan_id`",
    "profil": "SELECT * FROM `profil_klaster` ORDER BY `klaster`",
    "evaluasi": "SELECT * FROM `evaluasi_k` ORDER BY `k`",
    "parameter": "SELECT `parameter`, `nilai` FROM `parameter_model`",
    "validasi": "SELECT `aturan`, `jumlah_baris` FROM `validasi_data` ORDER BY `id`",
    "kualitas": "SELECT `kolom`, `kosong`, `persen_kosong` FROM `kualitas_data` ORDER BY `id`",
    "analisis": "SELECT `usia`, `masa_kerja`, `upah_bulanan`, `durasi_kontrak`, `jenis_kelamin`, `jenis_kontrak`, `area`, "
                "`status_perkawinan`, `kelompok_posisi`, `kelompok_status`, `kelompok_usia`, `klien`, YEAR(`doj`) AS `tahun_masuk` "
                "FROM `data_karyawan` ORDER BY `id`",
}
CLUSTER_SHEETS = {"hasil": "v_hasil_klaster", "profil": "profil_klaster", "evaluasi": "evaluasi_k",
                  "parameter": "parameter_model", "validasi": "validasi_data", "kualitas": "kualitas_data",
                  "analisis": "data_analisis"}
STATUS_ORDER = ["AKTIF", "RESIGN", "KONTRAK BERAKHIR", "DIBERHENTIKAN", "NON AKTIF"]


def read_cluster_mysql(cfg: dict) -> dict:
    conn = _connect(cfg)
    try:
        return {k: _query(conn, q) for k, q in CLUSTER_SQL.items()}
    finally:
        conn.close()


def read_cluster_file() -> dict:
    t = {k: pd.read_excel(CLEAN_FILE, sheet_name=s) for k, s in CLUSTER_SHEETS.items()}
    t["hasil"] = t["hasil"][["klaster", "kelompok_status", "jenis_kontrak", "jenis_kelamin", "area", "kelompok_posisi",
                             "usia", "masa_kerja", "upah_bulanan", "durasi_kontrak", "pc1", "pc2"]]
    t["parameter"] = t["parameter"][["parameter", "nilai"]]
    return t


def cluster_payload(t: dict) -> dict:
    """Ringkas tabel hasil clustering menjadi data kecil untuk halaman Clustering."""
    h = t["hasil"].copy()
    h["klaster"] = h["klaster"].astype(int)
    h[["pc1", "pc2"]] = h[["pc1", "pc2"]].astype(float)
    prof = t["profil"].copy()
    ev = t["evaluasi"].copy()
    par = dict(zip(t["parameter"]["parameter"], t["parameter"]["nilai"].astype(str)))

    def pct(col, nilai):
        return (h.groupby("klaster")[col].apply(lambda s: (s == nilai).mean() * 100)).round(1)

    status = (pd.crosstab(h["klaster"], h["kelompok_status"], normalize="index") * 100)
    status = status.reindex(columns=STATUS_ORDER, fill_value=0).round(1)
    kontrak, laki, jatim = pct("jenis_kontrak", "PKWT"), pct("jenis_kelamin", "Laki-laki"), pct("area", "Jawa Timur")

    cl = []
    for _, r in prof.iterrows():
        k = int(r["klaster"])
        pos = h.loc[h["klaster"] == k, "kelompok_posisi"].value_counts(normalize=True).head(3) * 100
        cl.append({
            "id": k, "nama": str(r["nama_klaster"]), "n": int(r["jumlah"]),
            "usia": float(r["usia"]), "mk": float(r["masa_kerja"]), "upah": float(r["upah_juta"]),
            "dur": float(r["durasi_kontrak"]), "pkhl": float(r["pkhl_persen"]), "pr": float(r["perempuan_persen"]),
            "akt": float(r["aktif_persen"]), "res": float(r["resign_persen"]),
            "z": [round(float(r[c]), 2) for c in ("z_usia", "z_masa_kerja", "z_upah", "z_durasi")],
            "ciri": str(r.get("ciri") or ""), "reko": str(r.get("rekomendasi") or ""),
            "pos": [[n, round(float(v), 1)] for n, v in pos.items()],
            "st": [float(v) for v in status.loc[k]],
            "kom": [float(kontrak.get(k, 0)), float(laki.get(k, 0)), float(jatim.get(k, 0))],
        })
    return {
        "k": [int(v) for v in ev["k"]], "biaya": [round(float(v), 1) for v in ev["biaya"]],
        "sil": [round(float(v), 4) for v in ev["silhouette"]],
        "kp": int(ev.loc[ev["terpilih"].astype(int) == 1, "k"].iloc[0]),
        "cl": cl, "st": STATUS_ORDER,
        "pts": [[round(a, 3), round(b, 3), k] for a, b, k in zip(h["pc1"], h["pc2"], h["klaster"])],
        "var": [float(par.get("pca_var_pc1", 0)), float(par.get("pca_var_pc2", 0))],
        "n": len(h), "gamma": par.get("gamma", ""),
        "val": [[str(a), int(b)] for a, b in zip(t["validasi"]["aturan"], t["validasi"]["jumlah_baris"])],
        "eda": eda_payload(t, h),
    }


# ---------------------------------------------------------------- grafik praproses & EDA
NUM = [("usia", "Usia (tahun)"), ("masa_kerja", "Masa Kerja (tahun)"),
       ("upah_bulanan", "Upah Setara Bulanan (Rp juta)"), ("durasi_kontrak", "Durasi Kontrak (bulan)")]
STATUS6 = STATUS_ORDER + ["BATAL / BELUM JOIN"]


def _box(s: pd.Series) -> dict:
    """Statistik boxplot: kuartil, batas IQR, ujung whisker, dan jumlah outlier."""
    s = pd.to_numeric(s, errors="coerce").dropna()
    q1, med, q3 = s.quantile([0.25, 0.5, 0.75])
    lo, hi = q1 - 1.5 * (q3 - q1), q3 + 1.5 * (q3 - q1)
    dalam = s[(s >= lo) & (s <= hi)]
    r = lambda v: round(float(v), 3)
    return {"q1": r(q1), "med": r(med), "q3": r(q3), "lo": r(lo), "hi": r(hi), "wlo": r(dalam.min()), "whi": r(dalam.max()),
            "min": r(s.min()), "max": r(s.max()), "out": int(((s < lo) | (s > hi)).sum()), "n": int(len(s))}


def _hist(s: pd.Series, bins: int = 24, atas: float | None = None) -> dict:
    s = pd.to_numeric(s, errors="coerce").dropna()
    a, b = float(s.min()), float(atas if atas is not None else s.max())
    cnt, edges = np.histogram(s.clip(upper=b), bins=bins, range=(a, b))
    return {"e": [round(float(v), 3) for v in edges], "c": [int(v) for v in cnt], "med": round(float(s.median()), 2),
            "potong": int((s > b).sum())}


def eda_payload(t: dict, h: pd.DataFrame) -> dict:
    a = t["analisis"].copy()
    for c, _ in NUM:
        a[c] = pd.to_numeric(a[c], errors="coerce").astype(float)
    a["upah_bulanan"] = a["upah_bulanan"] / 1e6
    hh = h.copy()
    for c, _ in NUM:
        hh[c] = pd.to_numeric(hh[c], errors="coerce").astype(float)
    hh["upah_bulanan"] = hh["upah_bulanan"] / 1e6

    kual = t["kualitas"].copy()
    kual["persen_kosong"] = kual["persen_kosong"].astype(float)
    kual = kual[kual["kosong"].astype(int) > 0].sort_values("persen_kosong", ascending=False)

    def hitung(col):
        return [[str(k), int(v)] for k, v in a[col].value_counts().items()]

    st_kontrak = (pd.crosstab(a["jenis_kontrak"], a["kelompok_status"], normalize="index") * 100).reindex(columns=STATUS6, fill_value=0)
    res_usia = a.assign(r=a["kelompok_status"].eq("RESIGN")).groupby("kelompok_usia")["r"].mean() * 100
    res_usia = res_usia.reindex([u for u in ["<=25", "26-35", "36-45", ">45"] if u in res_usia.index])
    urut_pos = a.groupby("kelompok_posisi")["upah_bulanan"].median().sort_values(ascending=False).index
    korelasi = a[[c for c, _ in NUM]].corr(method="spearman")
    klaster = sorted(hh["klaster"].unique())
    pos_cl = pd.crosstab(hh["kelompok_posisi"], hh["klaster"], normalize="columns") * 100
    pos_cl = pos_cl.reindex(hh["kelompok_posisi"].value_counts().index)

    return {
        "kual": [[str(k), float(p), int(n)] for k, p, n in zip(kual["kolom"], kual["persen_kosong"], kual["kosong"])],
        "nkol": int(len(t["kualitas"])),
        "num": [lb for _, lb in NUM],
        "out": [_box(a[c]) for c, _ in NUM],
        "hist": [_hist(a[c], atas=(float(a[c].quantile(0.995)) * 1.3 if c == "upah_bulanan" else None)) for c, _ in NUM],
        "kat": [[lb, hitung(c)] for c, lb in [("jenis_kelamin", "Jenis Kelamin"), ("jenis_kontrak", "Jenis Kontrak"),
                                              ("area", "Area"), ("status_perkawinan", "Status Perkawinan")]],
        "pos": hitung("kelompok_posisi"),
        "tahun": [[int(k), int(v)] for k, v in a["tahun_masuk"].dropna().astype(int).value_counts().sort_index().items()],
        "klien": [[str(k), int(v)] for k, v in a["klien"].value_counts().head(10).items()],
        "st6": STATUS6,
        "st_kontrak": [[str(k), [round(float(v), 1) for v in row]] for k, row in st_kontrak.iterrows()],
        "mk_status": [[s_, _box(a.loc[a["kelompok_status"] == s_, "masa_kerja"])] for s_ in STATUS6 if (a["kelompok_status"] == s_).any()],
        "upah_pos": [[p_, _box(a.loc[a["kelompok_posisi"] == p_, "upah_bulanan"])] for p_ in urut_pos],
        "res_usia": [[str(k), round(float(v), 1)] for k, v in res_usia.items()],
        "corr": [[round(float(v), 2) for v in row] for row in korelasi.values],
        "cl_box": [[_box(hh.loc[hh["klaster"] == k, c]) for k in klaster] for c, _ in NUM],
        "pos_cl": [[str(p_), [round(float(v), 1) for v in row]] for p_, row in pos_cl.iterrows()],
    }


# ---------------------------------------------------------------- pembersihan
def to_date(s: pd.Series) -> pd.Series:
    if pd.api.types.is_datetime64_any_dtype(s):
        return s
    out = pd.Series(pd.NaT, index=s.index, dtype="datetime64[ns]")
    for v_idx, v in s.items():
        if isinstance(v, (dt.datetime, dt.date, pd.Timestamp)):
            out[v_idx] = pd.Timestamp(v)
            continue
        if v is None or (isinstance(v, float) and pd.isna(v)):
            continue
        t = str(v).strip()
        for f in ("%d/%m/%y", "%d/%m/%Y", "%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%d-%m-%Y", "%d-%m-%y"):
            try:
                d = dt.datetime.strptime(t, f)
                if f.endswith("%y") and d.year > dt.date.today().year + 2:
                    d = d.replace(year=d.year - 100)  # 15/03/65 -> 1965, bukan 2065
                out[v_idx] = pd.Timestamp(d)
                break
            except ValueError:
                continue
    return out


POS_RULES = [
    ("Produksi", r"produksi|production|enamel|emulsion|mixing|filling|press|welding|las\b|painting|finishing|cutting|assembl|kiln|molding|gilas|giling|glaze"),
    ("Helper", r"helper|asisten|kenek|pembantu|labour|buruh"),
    ("Packing", r"pack|kemas|labeling|sortir|sorting|pilah"),
    ("Driver / Transport", r"driver|sopir|supir|kurir|forklift|pengemudi|rider|delivery|reach truck"),
    ("Gudang / Logistik", r"gudang|warehouse|logistic|logistik|inventory|bongkar|muat|checker|loading|tkbm|e-commerce|ecommerce|reliever|picker|stock"),
    ("Sales / SPG / BA", r"spg|spb|\bba\b|sales|promotor|merchandis|host|live|kasir|toko|store"),
    ("Teknisi / Maintenance", r"mekanik|mechanic|teknisi|technician|maintenance|electric|listrik|genset|utility|engineer"),
    ("Quality (QC / QA)", r"\bqc\b|\bqa\b|quality|inspect"),
    ("Admin / Office", r"inputor|input|admin|staff|staf|office|clerk|sekretar|\bhr|finance|accounting|purchasing|data entry|reception|resepsionis"),
    ("Keamanan / Kebersihan", r"security|satpam|cleaning|kebersihan|office boy|\bob\b|\bcs\b|janitor|garden|taman"),
    ("Operator mesin", r"operator|extruder|injection|injectition|moulding|mold|\bim\b|im\.|dry fact|printing|assy|reach"),
    ("Project / Supervisor", r"project|supervisor|leader|koordinator|coordinator|foreman|manager|\bspv\b"),
]


def pos_group(v) -> str:
    if not isinstance(v, str) or not v.strip():
        return "Lainnya"
    s = v.lower()
    for g, pat in POS_RULES:
        if re.search(pat, s):
            return g
    return "Lainnya"


def clean_kota(v) -> str:
    if not isinstance(v, str) or not v.strip():
        return "Tidak diketahui"
    v = re.sub(r"^(kab\.?|kota)\s*", "", v.strip(), flags=re.I).strip()
    v = v.title()
    return {"Jogja": "Yogyakarta", "Tebingtinggi": "Tebing Tinggi"}.get(v, v)


def prepare(raw: pd.DataFrame, today: dt.date) -> dict:
    """Ubah data mentah jadi data ringkas untuk dashboard (tanpa NIK, alamat, telepon)."""
    df = raw.copy()
    df.columns = [str(c).strip().upper() for c in df.columns]
    df = df[df["NAMA LENGKAP"].notna() & (df["NAMA LENGKAP"].astype(str).str.strip() != "")]
    T = pd.Timestamp(today)

    txt = lambda c: df[c].astype(str).str.strip().where(df[c].notna(), "")
    status = txt("STATUS").str.upper().replace({"MENINGGAL": "MENINGGAL DUNIA", "": "TIDAK DIKETAHUI"})
    site = txt("SITE")
    klien = site.str.replace(r"\s*\(.*?\)\s*", " ", regex=True).str.strip().replace("", "Tidak diketahui")
    gender = txt("JENIS KELAMIN").str.lower().map({"laki-laki": 0, "perempuan": 1}).fillna(0).astype(int)
    tl = to_date(df["TANGGAL LAHIR"])
    age = ((T - tl).dt.days / 365.25).fillna(30).round(1)
    doj = to_date(df["DOJ"])
    mk = ((T - doj).dt.days / 365.25).clip(lower=0).fillna(0).round(1)
    end = to_date(df["END"]) if "END" in df else pd.Series(pd.NaT, index=df.index)
    sisa = (end - T).dt.days
    tipe = txt("TIPE KONTRAK").str.upper().str.split(" - ").str[0].replace("", "PKWT")
    posisi = txt("POSISI").replace("", "Tidak diketahui")

    def kflag(s, st):
        if st != "AKTIF" or pd.isna(s):
            return 0
        return 1 if s < 0 else 2 if s <= 30 else 3 if s <= 60 else 4 if s <= 90 else 5

    def idx(series):
        order = series.value_counts().index.tolist()
        m = {v: i for i, v in enumerate(order)}
        return order, series.map(m).astype(int).tolist()

    K, ki = idx(klien)
    W, wi = idx(txt("KAB KOTA").map(clean_kota))
    P, pi = idx(posisi.map(pos_group))
    S, si = idx(status)
    TT, ti = idx(tipe)
    PR, pri = idx(posisi)
    no = pd.to_numeric(df["NO"], errors="coerce").fillna(0).astype(int).tolist() if "NO" in df else list(range(1, len(df) + 1))

    rows = []
    for j, i in enumerate(df.index):
        d = doj[i]
        if pd.isna(d):
            continue
        rows.append([str(df.at[i, "NAMA LENGKAP"]).strip(), ki[j], wi[j], pi[j], si[j], d.strftime("%Y-%m-%d"),
                     int(gender[i]), float(age[i]), ti[j], float(mk[i]), kflag(sisa[i], status[i]), pri[j], int(no[j])])
    return {"k": K, "w": W, "p": P, "s": S, "t": TT, "pr": PR, "r": rows}


# ---------------------------------------------------------------- HTML
def _uri(name: str) -> str:
    p = ASSETS / name
    mime = "image/png" if p.suffix == ".png" else "image/jpeg"
    return f"data:{mime};base64," + base64.b64encode(p.read_bytes()).decode()


_IMG_CACHE: dict[str, str] = {}


def build_html(data: dict, today: dt.date, sumber: str) -> str:
    if not _IMG_CACHE:
        for key, f in {"HERO": "hero.jpg", "LOGO_TUTWURI": "logo_tutwuri.png", "LOGO_UPN": "logo_upn.png",
                       "LOGO_BLU": "logo_blu.png", "GEDUNG_UPN": "gedung_upn.jpg"}.items():
            _IMG_CACHE[key] = _uri(f)
    html = TEMPLATE.read_text(encoding="utf-8")
    for k, v in _IMG_CACHE.items():
        html = html.replace("{{" + k + "}}", v)
    meta = {"today": today.isoformat(), "sumber": sumber}
    html = html.replace("__DATA__", json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    html = html.replace("__META__", json.dumps(meta, ensure_ascii=False))
    return _ascii_safe(html)


def _ascii_safe(html: str) -> str:
    """Ubah karakter non-ASCII (▲, ≤, “ ”) jadi kode aman agar tampil benar di bingkai Streamlit."""
    parts = re.split(r"(<script>.*?</script>)", html, flags=re.S)
    out = []
    for p in parts:
        if p.startswith("<script>"):
            out.append("".join(c if ord(c) < 128 else
                               (f"\\u{ord(c):04x}" if ord(c) < 0x10000 else
                                "".join(f"\\u{u:04x}" for u in (0xD800 + ((ord(c) - 0x10000) >> 10), 0xDC00 + ((ord(c) - 0x10000) & 0x3FF))))
                               for c in p))
        else:
            out.append(p.encode("ascii", "xmlcharrefreplace").decode())
    return "".join(out)


def data_hash(data: dict) -> str:
    return hashlib.md5(json.dumps(data, sort_keys=True).encode()).hexdigest()[:10]


if __name__ == "__main__":
    today = dt.date(2026, 10, 29)
    d = prepare(read_clean_file(), today)
    d["c"] = cluster_payload(read_cluster_file())
    out = BASE / "preview.html"
    out.write_text(build_html(d, today, "File cadangan (data/DATA_BERSIH_CLUSTERING.xlsx)"), encoding="utf-8")
    print(len(d["r"]), "baris ->", out)
