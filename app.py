"""Dashboard Analisis Karyawan - PT Shelter Indonesia Gemilang (Streamlit).

Jalankan:  streamlit run app.py
Data dibaca dari database MySQL (Laragon): tabel data_karyawan (data bersih) dan hasil clustering.
Bila MySQL tidak bisa dihubungi, dashboard memakai file data bersih (data/DATA_BERSIH_CLUSTERING.xlsx).
"""
import datetime as dt
from zoneinfo import ZoneInfo

import streamlit as st
import streamlit.components.v1 as components

import core

# Link Google Sheets. Bisa diganti lewat Secrets: SHEET_URL = "https://docs.google.com/..."
DEFAULT_SHEET_URL = "https://docs.google.com/spreadsheets/d/1RJzsCjuPdPftZnmSHl9HmFXRJ-mNiVX5gQtqAvdt1SU/edit"


def secret(key, default):
    try:
        return st.secrets.get(key, default)
    except Exception:  # belum ada secrets.toml
        return default


SHEET_URL = secret("SHEET_URL", DEFAULT_SHEET_URL)
REFRESH_SECONDS = int(secret("REFRESH_SECONDS", 60))

# Koneksi MySQL Laragon. Bawaan Laragon: user root tanpa password di 127.0.0.1:3306.
DB_CONFIG = {
    "host": secret("DB_HOST", "127.0.0.1"),
    "port": int(secret("DB_PORT", 3306)),
    "user": secret("DB_USER", "root"),
    "password": secret("DB_PASSWORD", ""),
    "database": secret("DB_NAME", "shelter_dashboard"),
}

st.set_page_config(
    page_title="Dashboard Analisis Karyawan | SHELTER",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Sembunyikan elemen bawaan Streamlit supaya dashboard tampil penuh seperti desain
st.markdown(
    """
    <style>
      header[data-testid="stHeader"], footer, #MainMenu,
      [data-testid="stToolbar"], [data-testid="stDecoration"], [data-testid="stStatusWidget"] {display:none !important;}
      .block-container, [data-testid="stMainBlockContainer"] {padding:0 !important; max-width:100% !important;}
      [data-testid="stAppViewContainer"], .stApp {background:#EEF6FD;}
      [data-testid="stVerticalBlock"] {gap:0 !important;}
      iframe {display:block; border:0; width:100%;}
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data(ttl=REFRESH_SECONDS, show_spinner=False)
def load_data(db: dict, url: str):
    """Ambil data terbaru. Disimpan sementara selama REFRESH_SECONDS detik.

    Urutan sumber: MySQL Laragon -> file data bersih -> Google Sheets -> file Excel lama.
    """
    try:
        return core.read_mysql(db), f"Database MySQL {db['database']}.{core.DB_TABLE}"
    except Exception as e:  # Laragon belum dinyalakan / database belum diimpor
        gagal = f"MySQL gagal dibaca: {type(e).__name__}"
    try:
        return core.read_clean_file(), f"File data bersih ({gagal})"
    except Exception as e:
        gagal += f"; file data bersih gagal dibaca: {type(e).__name__}"
    if url:
        try:
            return core.read_google_sheet(url), f"Google Sheets DATA KARYAWAN ({gagal})"
        except Exception as e:  # jaringan putus / sheet belum dibagikan
            gagal += f"; Google Sheets gagal dibaca: {type(e).__name__}"
    return core.read_local(), f"File cadangan ({gagal})"


@st.cache_data(ttl=REFRESH_SECONDS, show_spinner=False)
def load_cluster(db: dict):
    """Hasil clustering dari MySQL; cadangannya file data bersih."""
    try:
        return core.cluster_payload(core.read_cluster_mysql(db))
    except Exception:
        pass
    try:
        return core.cluster_payload(core.read_cluster_file())
    except Exception:
        return None


@st.fragment(run_every=REFRESH_SECONDS)
def dashboard():
    raw, sumber = load_data(DB_CONFIG, SHEET_URL)
    today = dt.datetime.now(ZoneInfo("Asia/Jakarta")).date()
    data = core.prepare(raw, today)
    data["c"] = load_cluster(DB_CONFIG)
    html = core.build_html(data, today, sumber)
    # Tinggi awal 941px (ukuran desain); halaman menyesuaikan sendiri dengan lebar layar.
    components.html(html, height=941, scrolling=False)


dashboard()
