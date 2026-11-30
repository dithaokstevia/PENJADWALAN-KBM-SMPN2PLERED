import io
import os
import random
import re
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import streamlit as st

st.set_page_config(
    page_title="Simulator Penjadwalan KBM SMPN 2 Plered",
    page_icon="🏫",
    layout="wide",
)

st.title("🏫 Simulator & Optimasi Penjadwalan KBM SMPN 2 Plered")
st.markdown(
    "Aplikasi berbasis **Streamlit** dan **Algoritma Genetika (Genetic Algorithm / GA)** "
    "untuk mengoptimalkan jadwal mengajar guru secara dinamis dengan evaluasi diagnostik lengkap."
)

def clean_str(val):
    if val is None:
        return ""
    if isinstance(val, (pd.Series, pd.DataFrame, np.ndarray, list, tuple)):
        if hasattr(val, "values"):
            vals = val.values.flatten()
        else:
            vals = list(val)
        for item in vals:
            s = clean_str(item)
            if s:
                return s
        return ""
    try:
        if pd.isna(val):
            return ""
    except Exception:
        pass
    s = str(val).strip()
    if not s or s.upper() in ["NAN", "NONE", "NULL", "NAT", "<NA>"]:
        return ""
    return s

def clean_int(val, default=0):
    s = clean_str(val)
    if not s:
        return default
    try:
        return int(float(s))
    except Exception:
        return default

def safe_var_name(s):
    sc = clean_str(s)
    res = re.sub(r"\W+", "_", sc).strip("_")
    return res if res else "X"

def sanitize_dataframe(df):
    if df is None or not isinstance(df, pd.DataFrame) or df.empty:
        return pd.DataFrame()
    df = df.copy()
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = ["_".join([str(c).strip() for c in col if str(c).strip()]) for col in df.columns]
    df.columns = [str(c).strip() for c in df.columns]
    seen = {}
    new_cols = []
    for c in df.columns:
        if c in seen:
            seen[c] += 1
            new_cols.append(f"{c}_{seen[c]}")
        else:
            seen[c] = 0
            new_cols.append(c)
    df.columns = new_cols
    return df

def find_col(df, candidate_names, default_name=""):
    if df is None or not isinstance(df, pd.DataFrame) or df.empty:
        return str(default_name)
    cols = [str(c).strip() for c in df.columns]
    for name in candidate_names:
        for idx, c in enumerate(cols):
            if c.lower() == name.lower():
                return str(df.columns[idx])
    for name in candidate_names:
        for idx, c in enumerate(cols):
            if name.lower() in c.lower() or c.lower() in name.lower():
                return str(df.columns[idx])
    return str(default_name)

# ==========================================
# SIDEBAR CONTROL: SAKELAR ATURAN & GA
# ==========================================
st.sidebar.header("📂 1. Sumber Data Excel")
uploaded_file = st.sidebar.file_uploader(
    "Unggah file Excel (misal: data_jadwal(1).xlsx)", type=["xlsx", "xls"]
)

default_file = "data_jadwal(1).xlsx"
if not os.path.exists(default_file):
    default_file = "data_jadwal.xlsx"

if uploaded_file is not None:
    excel_path = uploaded_file
elif os.path.exists(default_file):
    excel_path = default_file
else:
    excel_path = None

st.sidebar.markdown("---")
st.sidebar.header("🎛️ 2. Sakelar Aturan & Batasan")
st.sidebar.caption("Aktifkan atau nonaktifkan aturan optimasi sesuai kebutuhan:")

toggle_c1 = st.sidebar.toggle("1. Maksimal 1 Kelas per Guru per Jam", value=True)
toggle_c2 = st.sidebar.toggle("2. Tepat 1 Guru per Kelas per Jam (Tidak Ada Jam Kosong)", value=True)
toggle_c3 = st.sidebar.toggle("3. Pemenuhan Target Wajib Jam Mengajar (Guru-Kelas)", value=True)
toggle_contig = st.sidebar.toggle("4. Aturan Jam Berurutan / Anti-Diselang (Tanpa Jam Bolong)", value=True)
toggle_jam1_guru = st.sidebar.toggle("5. Pemerataan Jam ke-1 per Guru", value=True)

toggle_mgmp = st.sidebar.toggle("6. Aturan Penanggung Jawab / Pengurus MGMP (Maksimal Jam ke-2)", value=True)
mgmp_mode = "Gunakan Pengurus MGMP (Is_MGMP_P) + Bagi Sisa Mapel ke Pengurus"
if toggle_mgmp:
    mgmp_mode = st.sidebar.radio(
        "Mode Pemilihan Guru MGMP:",
        [
            "Gunakan Pengurus MGMP (Is_MGMP_P) + Bagi Sisa Mapel ke Pengurus",
            "Gunakan Status Penanggung Jawab (Is_MGMP)",
            "Otomatis 1 Guru per Mapel MGMP",
        ],
        key="mgmp_mode_radio",
    )

toggle_wali = st.sidebar.toggle("7. Aturan Wali Kelas (Jumat Jam ke-1)", value=True)
toggle_wakasek = st.sidebar.toggle("8. Aturan Wakasek (Maksimal 1 di Jam ke-1 per Hari)", value=True)
toggle_pjok = st.sidebar.toggle("9. Aturan PJOK (Maksimal Jam 1 s.d. 4)", value=True)
toggle_beban_harian = st.sidebar.toggle("10. Pemerataan Jam Mengajar Guru per Hari", value=True)

st.sidebar.markdown("---")
st.sidebar.header("🧬 3. Parameter Algoritma Genetika")
pop_size = st.sidebar.slider("Ukuran Populasi (Pop Size)", 20, 200, 80, step=10)
generations = st.sidebar.slider("Jumlah Generasi (Generations)", 50, 500, 150, step=25)
mutation_rate = st.sidebar.slider("Tingkat Mutasi (Mutation Rate)", 0.01, 0.30, 0.08, step=0.01)

df_config_init = pd.DataFrame({
    "Hari": ["Senin", "Selasa", "Rabu", "Kamis", "Jumat"],
    "Jumlah_Jam_KBM": [7, 6, 6, 6, 6],
})
df_mgmp_init = pd.DataFrame({
    "Mata_Pelajaran": ["IPA", "MATEMATIKA"],
    "Hari_MGMP": ["Kamis", "Rabu"],
})
df_status_init = pd.DataFrame({
    "Guru": ["Guru A", "Guru B", "Guru C"],
    "Mata_Pelajaran": ["IPA", "MATEMATIKA", "BAHASA INDONESIA"],
    "Is_Wali": ["0", "0", "0"],
    "Kelas_Wali": ["", "", ""],
    "Is_Wakasek": ["0", "0", "0"],
    "Is_PJOK": ["0", "0", "0"],
    "Is_MGMP": ["1", "0", "0"],
    "Is_MGMP_P": ["1", "1", "1"],
})
df_beban_init = pd.DataFrame({
    "Guru": ["Guru A", "Guru B", "Guru C"],
    "Kelas": ["7A", "7B", "7C"],
    "Mata_Pelajaran": ["IPA", "MATEMATIKA", "BAHASA INDONESIA"],
    "Jam_Wajib": [4, 4, 4],
})

if excel_path is not None:
    try:
        xls = pd.ExcelFile(excel_path)
        if "Config_Sekolah" in xls.sheet_names:
            df_config_init = pd.read_excel(xls, sheet_name="Config_Sekolah")
        if "Aturan_MGMP" in xls.sheet_names:
            df_mgmp_init = pd.read_excel(xls, sheet_name="Aturan_MGMP")
        if "Status_Guru" in xls.sheet_names:
            df_status_init = pd.read_excel(xls, sheet_name="Status_Guru")
        if "Guru_Kelas" in xls.sheet_names:
            df_beban_init = pd.read_excel(xls, sheet_name="Guru_Kelas")
    except Exception as e:
        st.error(f"Gagal membaca file Excel: {e}")

if "solved" not in st.session_state:
    st.session_state["solved"] = False
if "df_hasil" not in st.session_state:
    st.session_state["df_hasil"] = None
if "df_beban_clean" not in st.session_state:
    st.session_state["df_beban_clean"] = None
if "df_config_clean" not in st.session_state:
    st.session_state["df_config_clean"] = None
if "mgmp_selected_info" not in st.session_state:
    st.session_state["mgmp_selected_info"] = []

st.header("⚙️ Editor Parameter & Input Semester")
tab_cfg, tab_mgmp, tab_status, tab_beban = st.tabs([
    "1. Format Jam & Hari KBM",
    "2. Hari MGMP Mapel",
    "3. Status & Jabatan Guru",
    "4. Beban Mengajar (Guru_Kelas)",
])

with tab_cfg:
    st.subheader("Pengaturan Jumlah Jam KBM per Hari")
    df_config_edited = st.data_editor(df_config_init, num_rows="dynamic", use_container_width=True, key="ed_cfg")

with tab_mgmp:
    st.subheader("Pengaturan Hari Kegiatan MGMP per Mapel")
    df_mgmp_edited = st.data_editor(df_mgmp_init, num_rows="dynamic", use_container_width=True, key="ed_mgmp")

with tab_status:
    st.subheader("Daftar Guru, Mata Pelajaran, dan Jabatan Khusus")
    df_status_edited = st.data_editor(df_status_init, num_rows="dynamic", use_container_width=True, key="ed_status")

with tab_beban:
    st.subheader("Target Jam Wajib Pasangan Guru & Kelas")
    df_beban_edited = st.data_editor(df_beban_init, num_rows="dynamic", use_container_width=True, key="ed_beban")

st.divider()

# Solver Execution Button
if st.button("🚀 Jalankan Optimasi Jadwal (Algoritma Genetika)", type="primary", use_container_width=True):
    with st.spinner("Sedang menjalankan evolusi Algoritma Genetika (GA)..."):
        df_beban_raw = sanitize_dataframe(df_beban_edited)
        df_config_raw = sanitize_dataframe(df_config_edited)
        df_status_raw = sanitize_dataframe(df_status_edited)
        df_mgmp_raw = sanitize_dataframe(df_mgmp_edited)

        # 1. Config KBM
        col_hari = find_col(df_config_raw, ["Hari", "Nama_Hari", "Day"], "Hari")
        col_jam_cnt = find_col(df_config_raw, ["Jumlah_Jam_KBM", "Jumlah_Jam", "Jam_KBM", "Jam"], "Jumlah_Jam_KBM")
        HARI = []
        JAM_HARI = {}
        if not df_config_raw.empty and col_hari in df_config_raw.columns:
            for _, r in df_config_raw.iterrows():
                h_val = clean_str(r.get(col_hari))
                j_cnt = clean_int(r.get(col_jam_cnt), 6)
                if h_val:
                    HARI.append(h_val)
                    JAM_HARI[h_val] = list(range(1, j_cnt + 1))

        if not HARI:
            HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat"]
            JAM_HARI = {
                "Senin": list(range(1, 8)),
                "Selasa": list(range(1, 7)),
                "Rabu": list(range(1, 7)),
                "Kamis": list(range(1, 7)),
                "Jumat": list(range(1, 7)),
            }

        ALL_SLOTS = []
        for h in HARI:
            for j in JAM_HARI.get(h, []):
                ALL_SLOTS.append((h, j))

        # 2. MGMP Rule
        col_mgmp_mapel = find_col(df_mgmp_raw, ["Mata_Pelajaran", "Mapel", "Mata Pelajaran"], "Mata_Pelajaran")
        col_mgmp_hari = find_col(df_mgmp_raw, ["Hari_MGMP", "Hari MGMP", "Hari"], "Hari_MGMP")
        HARI_MGMP_MAPEL = {}
        if not df_mgmp_raw.empty:
            for _, r in df_mgmp_raw.iterrows():
                m_name = clean_str(r.get(col_mgmp_mapel)).upper()
                h_mgmp = clean_str(r.get(col_mgmp_hari))
                if m_name and h_mgmp:
                    HARI_MGMP_MAPEL[m_name] = h_mgmp

        # 3. Status Guru
        col_status_guru = find_col(df_status_raw, ["Guru", "Nama_Guru", "Nama Guru"], "Guru")
        status_dict = {}
        if not df_status_raw.empty and col_status_guru in df_status_raw.columns:
            for _, r in df_status_raw.iterrows():
                g_key = clean_str(r.get(col_status_guru))
                if g_key and g_key.upper() not in ["NAN", "NONE", "", "NULL"] and g_key not in status_dict:
                    status_dict[g_key] = {k: clean_str(v) for k, v in r.to_dict().items()}

        # 4. Beban Mengajar (Guru_Kelas)
        col_guru = find_col(df_beban_raw, ["Guru", "Nama_Guru", "Nama Guru"], "Guru")
        col_kelas = find_col(df_beban_raw, ["Kelas", "Nama_Kelas", "Rombel"], "Kelas")
        col_jw = find_col(df_beban_raw, ["Jam_Wajib", "Jam Wajib", "Target_Jam", "Jam"], "Jam_Wajib")
        col_mapel_b = find_col(df_beban_raw, ["Mata_Pelajaran", "Mapel", "Mata Pelajaran"], "Mata_Pelajaran")

        LESSON_TOKENS = []
        pair_mapel = {}
        if not df_beban_raw.empty and col_guru in df_beban_raw.columns:
            last_guru = None
            token_id = 0
            for _, r in df_beban_raw.iterrows():
                g_val = clean_str(r.get(col_guru))
                if g_val:
                    last_guru = g_val
                else:
                    g_val = last_guru
                k_val = clean_str(r.get(col_kelas)).upper()
                jw_val = clean_int(r.get(col_jw), 0)
                m_val = clean_str(r.get(col_mapel_b))
                if not m_val and g_val in status_dict:
                    m_val = clean_str(status_dict[g_val].get("Mata_Pelajaran"))

                if g_val and k_val and jw_val > 0:
                    pair_mapel[(g_val, k_val)] = m_val
                    for i in range(jw_val):
                        LESSON_TOKENS.append({
                            "id": token_id,
                            "guru": g_val,
                            "kelas": k_val,
                            "mapel": m_val,
                            "total_jw": jw_val,
                        })
                        token_id += 1

        if not LESSON_TOKENS:
            st.error("❌ Data Beban Mengajar (Guru_Kelas) kosong atau tidak valid!")
            st.stop()

        df_beban_clean = pd.DataFrame(LESSON_TOKENS)[["guru", "kelas", "mapel", "total_jw"]].drop_duplicates()
        df_beban_clean.columns = ["Guru", "Kelas", "Mata_Pelajaran", "Jam_Wajib"]

        GURU_LIST = sorted(list(set(t["guru"] for t in LESSON_TOKENS)))
        mgmp_teacher_restrictions = {}
        mgmp_selected_info = []

        if toggle_mgmp:
            for g in GURU_LIST:
                st_info = status_dict.get(g, {})
                val_mgmp = clean_str(st_info.get("Is_MGMP")).upper()
                val_mgmp_p = clean_str(st_info.get("Is_MGMP_P")).upper()

                is_mgmp_candidate = False
                if mgmp_mode == "Gunakan Status Penanggung Jawab (Is_MGMP)":
                    is_mgmp_candidate = val_mgmp in ["1", "1.0", "TRUE", "Y", "YES"]
                else:
                    is_mgmp_candidate = (val_mgmp_p in ["1", "1.0", "TRUE", "Y", "YES"]) or (val_mgmp in ["1", "1.0", "TRUE", "Y", "YES"])

                if is_mgmp_candidate:
                    m_raw = clean_str(st_info.get("Mata_Pelajaran"))
                    m_list = [x.strip().upper() for x in m_raw.split(",") if x.strip()]
                    for m_upper in m_list:
                        h_mgmp = HARI_MGMP_MAPEL.get(m_upper)
                        if h_mgmp:
                            mgmp_teacher_restrictions[g] = h_mgmp
                            mgmp_selected_info.append({
                                "Guru": g,
                                "Mata_Pelajaran": m_upper,
                                "Hari_MGMP": h_mgmp,
                            })

        st.session_state["mgmp_selected_info"] = mgmp_selected_info

        # =========================================================
        # ALGORITMA GENETIKA (GA) ENGINE IMPLEMENTATION
        # =========================================================
        num_tokens = len(LESSON_TOKENS)

        def create_individual():
            return [random.randint(0, len(ALL_SLOTS) - 1) for _ in range(num_tokens)]

        def evaluate_fitness(chromo):
            penalty = 0.0
            guru_slot_count = {}
            kelas_slot_count = {}
            pair_day_jams = {}
            guru_day_jams = {}

            for idx, slot_idx in enumerate(chromo):
                token = LESSON_TOKENS[idx]
                g = token["guru"]
                k = token["kelas"]
                h, j = ALL_SLOTS[slot_idx]

                g_key = (g, h, j)
                guru_slot_count[g_key] = guru_slot_count.get(g_key, 0) + 1

                k_key = (k, h, j)
                kelas_slot_count[k_key] = kelas_slot_count.get(k_key, 0) + 1

                pair_key = (g, k, h)
                if pair_key not in pair_day_jams:
                    pair_day_jams[pair_key] = []
                pair_day_jams[pair_key].append(j)

                g_day_key = (g, h)
                if g_day_key not in guru_day_jams:
                    guru_day_jams[g_day_key] = []
                guru_day_jams[g_day_key].append(j)

                if toggle_mgmp and g in mgmp_teacher_restrictions:
                    if h == mgmp_teacher_restrictions[g] and j > 2:
                        penalty += 2000.0

                if toggle_pjok:
                    is_pjok = clean_str(status_dict.get(g, {}).get("Is_PJOK")).upper() in ["1", "1.0", "TRUE", "Y", "YES"]
                    if is_pjok and j > 4:
                        penalty += 500.0

                if toggle_wali and h == "Jumat" and j == 1:
                    is_wali = clean_str(status_dict.get(g, {}).get("Is_Wali")).upper() in ["1", "1.0", "TRUE", "Y", "YES"]
                    k_wali = clean_str(status_dict.get(g, {}).get("Kelas_Wali")).upper()
                    if is_wali and k != k_wali:
                        penalty += 1000.0

            if toggle_c1:
                for cnt in guru_slot_count.values():
                    if cnt > 1:
                        penalty += 50000.0 * (cnt - 1)

            if toggle_c2:
                for cnt in kelas_slot_count.values():
                    if cnt > 1:
                        penalty += 50000.0 * (cnt - 1)

            for (g, k, h), jams in pair_day_jams.items():
                jams_sorted = sorted(jams)
                n = len(jams_sorted)
                if n > 1 and toggle_contig:
                    for i_idx in range(n - 1):
                        gap = jams_sorted[i_idx + 1] - jams_sorted[i_idx]
                        if gap > 1:
                            penalty += 5000.0 * (gap - 1)

                total_jw = LESSON_TOKENS[0]["total_jw"]
                for t in LESSON_TOKENS:
                    if t["guru"] == g and t["kelas"] == k:
                        total_jw = t["total_jw"]
                        break

                if total_jw == 2 and n not in [0, 2]:
                    penalty += 3000.0
                elif total_jw == 3 and n not in [0, 1, 2, 3]:
                    penalty += 2000.0
                elif total_jw == 4 and n not in [0, 2]:
                    penalty += 3000.0
                elif total_jw == 5 and n not in [0, 2, 3]:
                    penalty += 3000.0

            if toggle_wakasek:
                wakasek_jam1_count = 0
                for (g, h, j), cnt in guru_slot_count.items():
                    if j == 1:
                        is_wks = clean_str(status_dict.get(g, {}).get("Is_Wakasek")).upper() in ["1", "1.0", "TRUE", "Y", "YES"]
                        if is_wks and cnt > 0:
                            wakasek_jam1_count += 1
                if wakasek_jam1_count > 1:
                    penalty += 2000.0 * (wakasek_jam1_count - 1)

            if toggle_jam1_guru or toggle_beban_harian:
                day_counts = [len(jams) for jams in guru_day_jams.values()]
                if day_counts:
                    penalty += 10.0 * float(np.std(day_counts))

            return penalty

        population = [create_individual() for _ in range(pop_size)]
        progress_bar = st.progress(0)
        status_text = st.empty()

        best_individual = None
        best_fitness = float("inf")

        for gen in range(generations):
            scores = [(ind, evaluate_fitness(ind)) for ind in population]
            scores.sort(key=lambda x: x[1])

            if scores[0][1] < best_fitness:
                best_fitness = scores[0][1]
                best_individual = scores[0][0]

            pct = int((gen + 1) / generations * 100)
            progress_bar.progress(pct)
            status_text.caption(f"Generasi {gen + 1}/{generations} | Fitness Score Penalti Terbaik: {best_fitness:.1f}")

            if best_fitness == 0:
                break

            new_pop = [ind for ind, _ in scores[: int(pop_size * 0.10)]]

            while len(new_pop) < pop_size:
                t1 = random.sample(scores[: int(pop_size * 0.5)], 3)
                p1 = min(t1, key=lambda x: x[1])[0]

                t2 = random.sample(scores[: int(pop_size * 0.5)], 3)
                p2 = min(t2, key=lambda x: x[1])[0]

                child = []
                for idx in range(num_tokens):
                    child.append(p1[idx] if random.random() < 0.5 else p2[idx])

                for idx in range(num_tokens):
                    if random.random() < mutation_rate:
                        child[idx] = random.randint(0, len(ALL_SLOTS) - 1)

                new_pop.append(child)

            population = new_pop

        progress_bar.empty()
        status_text.empty()

        records = []
        for idx, slot_idx in enumerate(best_individual):
            token = LESSON_TOKENS[idx]
            h, j = ALL_SLOTS[slot_idx]
            g = token["guru"]
            k = token["kelas"]
            m = token["mapel"]
            records.append({
                "Hari": h,
                "Jam_Ke": j,
                "Kelas": k,
                "Mata_Pelajaran": m,
                "Guru": g,
                "Tampilan_Kelas": f"{m}\n({g})" if m else str(g),
                "Tampilan_Guru": f"{k}\n({m})" if m else str(k),
            })

        df_hasil = pd.DataFrame(records)
        df_hasil.sort_values(by=["Hari", "Jam_Ke", "Kelas"], inplace=True)

        st.session_state["df_hasil"] = df_hasil
        st.session_state["df_beban_clean"] = df_beban_clean
        st.session_state["df_config_clean"] = pd.DataFrame({
            "Hari": HARI,
            "Jumlah_Jam_KBM": [len(JAM_HARI[h]) for h in HARI],
        })
        st.session_state["solved"] = True
        st.success("🎉 OPTIMASI SELESAI & BERHASIL DENGAN ALGORITMA GENETIKA!")

# ==========================================
# DISPLAY HASIL & ANALISIS EVALUASI LENGKAP
# ==========================================
if st.session_state["solved"] and st.session_state["df_hasil"] is not None:
    df_hasil = st.session_state["df_hasil"]
    df_beban = st.session_state["df_beban_clean"]
    df_config = st.session_state["df_config_clean"]

    GURU = sorted(list(df_hasil["Guru"].unique()))
    KELAS = sorted(list(df_hasil["Kelas"].unique()))
    HARI = [
        str(h).strip()
        for h in df_config["Hari"]
        if pd.notna(h) and str(h).strip() and str(h).strip().upper() not in ["NAN", "NONE", "", "NULL"]
    ]

    JAM_HARI = {}
    for _, r in df_config.iterrows():
        JAM_HARI[str(r["Hari"]).strip()] = list(range(1, int(r["Jumlah_Jam_KBM"]) + 1))

    total_target_jam_guru = int(df_beban["Jam_Wajib"].sum())
    total_realisasi_jam_guru = int(len(df_hasil))
    pct_guru = (total_realisasi_jam_guru / total_target_jam_guru * 100) if total_target_jam_guru > 0 else 100.0

    total_slot_kbm_sekolah = int(sum(int(r["Jumlah_Jam_KBM"]) for _, r in df_config.iterrows()) * len(KELAS))
    pct_kelas = (total_realisasi_jam_guru / total_slot_kbm_sekolah * 100) if total_slot_kbm_sekolah > 0 else 100.0

    st.subheader("📊 Ringkasan Evaluasi Optimasi Jadwal")
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Total Guru Terjadwal", len(GURU))
    col2.metric("Total Kelas (Rombel)", len(KELAS))
    col3.metric("Keterpenuhan Jam Wajib Guru", f"{pct_guru:.1f}%", f"{total_realisasi_jam_guru}/{total_target_jam_guru} Jam Terpenuhi")
    col4.metric("Keterisian Jam KBM Kelas", f"{pct_kelas:.1f}%", f"{total_realisasi_jam_guru}/{total_slot_kbm_sekolah} Slot Terisi")

    if st.session_state["mgmp_selected_info"]:
        with st.expander("👥 Penugasan Utusan Guru yang Harus Datang MGMP per Mata Pelajaran", expanded=True):
            df_info_mgmp = pd.DataFrame(st.session_state["mgmp_selected_info"])
            st.dataframe(df_info_mgmp, use_container_width=True)

    all_scheduled_slots = set(zip(df_hasil["Kelas"], df_hasil["Hari"], df_hasil["Jam_Ke"]))
    empty_slots = []
    for k in KELAS:
        for _, r in df_config.iterrows():
            h = str(r["Hari"]).strip()
            j_count = int(r["Jumlah_Jam_KBM"])
            for j in range(1, j_count + 1):
                if (k, h, j) not in all_scheduled_slots:
                    empty_slots.append({"Kelas": k, "Hari": h, "Jam_Ke": j})
    df_empty_slots = pd.DataFrame(empty_slots)

    df_real_g = df_hasil.groupby(["Guru", "Kelas"], as_index=False)["Jam_Ke"].count().rename(columns={"Jam_Ke": "Realisasi_Jam"})
    df_unfulfilled_g = pd.merge(df_beban, df_real_g, on=["Guru", "Kelas"], how="left").fillna(0)
    df_unfulfilled_g["Kurang_Jam"] = df_unfulfilled_g["Jam_Wajib"] - df_unfulfilled_g["Realisasi_Jam"]
    df_unfulfilled_g = df_unfulfilled_g[df_unfulfilled_g["Kurang_Jam"] > 0]

    st.markdown("---")
    c_det1, c_det2 = st.columns(2)
    with c_det1:
        if not df_empty_slots.empty:
            st.warning(f"⚠️ **Terdapat {len(df_empty_slots)} Slot Jam Kosong pada Kelas**")
            with st.expander("🔍 Lihat Rincian Jam Kosong Kelas per Hari (Kelas & Jam Ke-berapa)"):
                st.dataframe(df_empty_slots, use_container_width=True)
        else:
            st.success("✅ **100% Seluruh Slot Jam Kelas Terisi Penuh (0 Jam Kosong)**")

    with c_det2:
        if not df_unfulfilled_g.empty:
            st.error(f"❌ **Terdapat {len(df_unfulfilled_g)} Pasangan Guru-Kelas Belum Terpenuhi Jam Wajibnya**")
            with st.expander("🔍 Lihat Rincian Guru yang Kurang Jam (Guru Siapa, Kelas Apa, Berapa Jam)"):
                st.dataframe(df_unfulfilled_g[["Guru", "Kelas", "Jam_Wajib", "Realisasi_Jam", "Kurang_Jam"]], use_container_width=True)
        else:
            st.success("✅ **100% Jam Wajib Seluruh Guru Terpenuhi Sesuai Target**")

    pivot_kelas = df_hasil.pivot(index=["Hari", "Jam_Ke"], columns="Kelas", values="Tampilan_Kelas").fillna("-")
    pivot_guru = df_hasil.pivot(index=["Hari", "Jam_Ke"], columns="Guru", values="Tampilan_Guru").fillna("-")
    df_master = df_hasil[["Hari", "Jam_Ke", "Kelas", "Mata_Pelajaran", "Guru"]]

    res_tab1, res_tab2, res_tab3, res_tab4, res_tab5, res_tab6, res_tab7 = st.tabs([
        "📅 Jadwal Setiap Kelas",
        "🏫 Jadwal per Kelas",
        "👨‍🏫 Jadwal per Guru",
        "🖼️ Visualisasi Jadwal per Kelas",
        "🖼️ Visualisasi Jadwal per Guru",
        "📊 Visualisasi Grafik Keterisian",
        "📋 Master Data & Export Excel",
    ])

    def draw_schedule_grid(title, df_grid):
        fig, ax = plt.subplots(figsize=(10, max(4, len(df_grid) * 0.7)))
        ax.axis("off")
        ax.set_title(title, fontsize=14, fontweight="bold", pad=15, color="#1a365d")

        table_data = []
        headers = ["Jam Ke"] + list(df_grid.columns)
        table_data.append(headers)

        for idx, row in df_grid.iterrows():
            r_vals = [f"Jam {idx}"] + [str(v) if str(v) != "-" else "" for v in row.values]
            table_data.append(r_vals)

        table = ax.table(cellText=table_data, loc="center", cellLoc="center")
        table.auto_set_font_size(False)
        table.set_fontsize(9)
        table.scale(1.2, 1.8)

        for (r, c), cell in table.get_celld().items():
            if r == 0:
                cell.set_facecolor("#2b5c8f")
                cell.get_text().set_color("white")
                cell.get_text().set_weight("bold")
            elif c == 0:
                cell.set_facecolor("#e2e8f0")
                cell.get_text().set_weight("bold")
            else:
                txt = cell.get_text().get_text()
                if txt.strip():
                    cell.set_facecolor("#ebf8ff")
                else:
                    cell.set_facecolor("#f7fafc")
        plt.tight_layout()
        return fig

    # TAB 1
    with res_tab1:
        st.subheader("📅 Matriks Jadwal KBM Setiap Kelas (Seluruh Rombel)")
        st.dataframe(pivot_kelas, use_container_width=True)

        out_setiap_k = io.BytesIO()
        with pd.ExcelWriter(out_setiap_k, engine="openpyxl") as w_sk:
            pivot_kelas.to_excel(w_sk, sheet_name="Jadwal_Setiap_Kelas")
        out_setiap_k.seek(0)

        st.download_button(
            label="📥 Download Excel Jadwal Setiap Kelas (.xlsx)",
            data=out_setiap_k,
            file_name="Jadwal_Setiap_Kelas_SMPN2Plered.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
            key="dl_tab1",
        )

    # TAB 2
    with res_tab2:
        st.subheader("🏫 Tabel Jadwal Spesifik per Kelas")
        sel_k_tab2 = st.selectbox("Pilih Kelas (Rombel):", options=KELAS, key="sel_k_tab2")

        df_k_t2 = df_hasil[df_hasil["Kelas"] == sel_k_tab2]
        max_j_k2 = max([len(JAM_HARI.get(h, [])) for h in HARI]) if HARI else 7
        grid_k2 = pd.DataFrame("-", index=list(range(1, max_j_k2 + 1)), columns=HARI)
        for _, row in df_k_t2.iterrows():
            grid_k2.loc[row["Jam_Ke"], row["Hari"]] = f"{row['Mata_Pelajaran']}\n({row['Guru']})"

        st.markdown(f"##### Jadwal Pelajaran Kelas {sel_k_tab2}")
        st.dataframe(grid_k2, use_container_width=True)

        out_k_single = io.BytesIO()
        with pd.ExcelWriter(out_k_single, engine="openpyxl") as w_ks:
            grid_k2.to_excel(w_ks, sheet_name=f"Jadwal_Kelas_{sel_k_tab2}")
        out_k_single.seek(0)

        st.download_button(
            label=f"📥 Download Excel Jadwal Kelas {sel_k_tab2} (.xlsx)",
            data=out_k_single,
            file_name=f"Jadwal_Kelas_{sel_k_tab2}_SMPN2Plered.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
            key="dl_tab2",
        )

    # TAB 3
    with res_tab3:
        st.subheader("👨‍🏫 Matriks & Tabel Jadwal per Guru")
        sel_g_tab3 = st.selectbox("Pilih Nama Guru:", options=GURU, key="sel_g_tab3")

        df_g_t3 = df_hasil[df_hasil["Guru"] == sel_g_tab3]
        max_j_g3 = max([len(JAM_HARI.get(h, [])) for h in HARI]) if HARI else 7
        grid_g3 = pd.DataFrame("-", index=list(range(1, max_j_g3 + 1)), columns=HARI)
        for _, row in df_g_t3.iterrows():
            grid_g3.loc[row["Jam_Ke"], row["Hari"]] = f"Kelas {row['Kelas']}\n({row['Mata_Pelajaran']})"

        st.markdown(f"##### Jadwal Mengajar Guru: {sel_g_tab3}")
        st.dataframe(grid_g3, use_container_width=True)

        out_g_single = io.BytesIO()
        with pd.ExcelWriter(out_g_single, engine="openpyxl") as w_gs:
            pivot_guru.to_excel(w_gs, sheet_name="Matriks_Semua_Guru")
            grid_g3.to_excel(w_gs, sheet_name=f"Guru_{clean_str(sel_g_tab3)[:20]}")
        out_g_single.seek(0)

        st.download_button(
            label=f"📥 Download Excel Jadwal Guru {sel_g_tab3} (.xlsx)",
            data=out_g_single,
            file_name=f"Jadwal_Guru_{clean_str(sel_g_tab3)}_SMPN2Plered.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
            key="dl_tab3",
        )

    # TAB 4
    with res_tab4:
        st.subheader("🖼️ Visualisasi Grafik Gambar Jadwal per Kelas")
        sel_k_img = st.selectbox("Pilih Kelas (Rombel) untuk Visual Gambar:", options=KELAS, key="sel_k_img")

        df_k_img = df_hasil[df_hasil["Kelas"] == sel_k_img]
        max_j_ki = max([len(JAM_HARI.get(h, [])) for h in HARI]) if HARI else 7
        grid_k_img = pd.DataFrame("-", index=list(range(1, max_j_ki + 1)), columns=HARI)
        for _, row in df_k_img.iterrows():
            grid_k_img.loc[row["Jam_Ke"], row["Hari"]] = f"{row['Mata_Pelajaran']}\n({row['Guru']})"

        fig_k_grid = draw_schedule_grid(f"VISUALISASI JADWAL KELAS {sel_k_img}", grid_k_img)
        st.pyplot(fig_k_grid)

        img_buf_k = io.BytesIO()
        fig_k_grid.savefig(img_buf_k, format="png", dpi=200, bbox_inches="tight")
        img_buf_k.seek(0)
        plt.close(fig_k_grid)

        col_dl_img1, col_dl_img2 = st.columns(2)
        with col_dl_img1:
            st.download_button(
                label=f"🖼️ Download Gambar Visual Kelas {sel_k_img} (.png)",
                data=img_buf_k,
                file_name=f"Visual_Jadwal_Kelas_{sel_k_img}.png",
                mime="image/png",
                use_container_width=True,
                key="dl_tab4_img",
            )
        with col_dl_img2:
            out_k_img_xl = io.BytesIO()
            with pd.ExcelWriter(out_k_img_xl, engine="openpyxl") as w_kix:
                grid_k_img.to_excel(w_kix, sheet_name=f"Visual_Kelas_{sel_k_img}")
            out_k_img_xl.seek(0)
            st.download_button(
                label=f"📥 Download Excel Visual Kelas {sel_k_img} (.xlsx)",
                data=out_k_img_xl,
                file_name=f"Visual_Jadwal_Kelas_{sel_k_img}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
                key="dl_tab4_xl",
            )

    # TAB 5
    with res_tab5:
        st.subheader("🖼️ Visualisasi Grafik Gambar Jadwal per Guru")
        sel_g_img = st.selectbox("Pilih Nama Guru untuk Visual Gambar:", options=GURU, key="sel_g_img")

        df_g_img = df_hasil[df_hasil["Guru"] == sel_g_img]
        max_j_gi = max([len(JAM_HARI.get(h, [])) for h in HARI]) if HARI else 7
        grid_g_img = pd.DataFrame("-", index=list(range(1, max_j_gi + 1)), columns=HARI)
        for _, row in df_g_img.iterrows():
            grid_g_img.loc[row["Jam_Ke"], row["Hari"]] = f"Kelas {row['Kelas']}\n({row['Mata_Pelajaran']})"

        fig_g_grid = draw_schedule_grid(f"VISUALISASI JADWAL MENGAJAR GURU: {sel_g_img}", grid_g_img)
        st.pyplot(fig_g_grid)

        img_buf_g = io.BytesIO()
        fig_g_grid.savefig(img_buf_g, format="png", dpi=200, bbox_inches="tight")
        img_buf_g.seek(0)
        plt.close(fig_g_grid)

        col_dl_gimg1, col_dl_gimg2 = st.columns(2)
        with col_dl_gimg1:
            st.download_button(
                label=f"🖼️ Download Gambar Visual Guru {sel_g_img} (.png)",
                data=img_buf_g,
                file_name=f"Visual_Jadwal_Guru_{clean_str(sel_g_img)}.png",
                mime="image/png",
                use_container_width=True,
                key="dl_tab5_img",
            )
        with col_dl_gimg2:
            out_g_img_xl = io.BytesIO()
            with pd.ExcelWriter(out_g_img_xl, engine="openpyxl") as w_gix:
                grid_g_img.to_excel(w_gix, sheet_name=f"Visual_Guru_{clean_str(sel_g_img)[:20]}")
            out_g_img_xl.seek(0)
            st.download_button(
                label=f"📥 Download Excel Visual Guru {sel_g_img} (.xlsx)",
                data=out_g_img_xl,
                file_name=f"Visual_Jadwal_Guru_{clean_str(sel_g_img)}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
                key="dl_tab5_xl",
            )

    # TAB 6
    with res_tab6:
        st.subheader("📊 Visualisasi Grafik Keterisian Jam")

        st.markdown("##### 1. Grafik Keterpenuhan Jam Wajib per Guru")
        df_real_total_g = df_hasil.groupby("Guru", as_index=False)["Jam_Ke"].count().rename(columns={"Jam_Ke": "Realisasi_Jam"})
        df_target_g = df_beban.groupby("Guru", as_index=False)["Jam_Wajib"].sum().rename(columns={"Jam_Wajib": "Target_Jam"})
        df_chart_g = pd.merge(df_target_g, df_real_total_g, on="Guru", how="left").fillna(0)

        fig_g, ax_g = plt.subplots(figsize=(10, max(5, len(df_chart_g) * 0.4)))
        y_pos = np.arange(len(df_chart_g))
        bars_g = ax_g.barh(y_pos, df_chart_g["Realisasi_Jam"], color="#2b5c8f", height=0.55, label="Realisasi")
        ax_g.scatter(df_chart_g["Target_Jam"], y_pos, color="#d9534f", s=70, zorder=5, label="Target Wajib")

        for bar_i, target_i in zip(bars_g, df_chart_g["Target_Jam"]):
            w = bar_i.get_width()
            pct_i = int((w / target_i * 100)) if target_i > 0 else 100
            ax_g.text(
                w + 0.3,
                bar_i.get_y() + bar_i.get_height() / 2,
                f"{int(w)}/{int(target_i)} Jam ({pct_i}%)",
                ha="left",
                va="center",
                fontsize=9,
                fontweight="bold",
                color="#1a365d",
            )

        ax_g.set_yticks(y_pos)
        ax_g.set_yticklabels(df_chart_g["Guru"], fontsize=9.5, fontweight="bold")
        ax_g.invert_yaxis()
        ax_g.set_xlabel("Jumlah Jam Mengajar", fontsize=10, fontweight="bold")
        ax_g.set_title("Keterpenuhan Jam Mengajar Guru (Target Wajib vs Realisasi)", fontsize=12, fontweight="bold")
        ax_g.legend(loc="lower right")
        plt.tight_layout()
        st.pyplot(fig_g)
        plt.close(fig_g)

        st.divider()

        st.markdown("##### 2. Grafik Keterisian Jam KBM per Kelas (Target 31 Jam)")
        df_kelas_jam = df_hasil.groupby("Kelas", as_index=False)["Jam_Ke"].count().rename(columns={"Jam_Ke": "Total_Jam"})
        fig_k, ax_k = plt.subplots(figsize=(11, 5))
        bars_k = ax_k.bar(df_kelas_jam["Kelas"], df_kelas_jam["Total_Jam"], color="#4682b4", width=0.55)
        ax_k.axhline(31, color="#d9534f", linestyle="--", linewidth=1.5, label="Target Full 31 Jam")

        for b_k in bars_k:
            h_k = b_k.get_height()
            ax_k.text(
                b_k.get_x() + b_k.get_width() / 2,
                h_k / 2,
                f"{int(h_k)} Jam",
                ha="center",
                va="center",
                color="white",
                fontsize=9,
                fontweight="bold",
            )

        ax_k.set_xlabel("Rombongan Belajar (Kelas)", fontsize=10, fontweight="bold")
        ax_k.set_ylabel("Total Jam KBM Terisi", fontsize=10, fontweight="bold")
        ax_k.set_title("Distribusi Total Jam KBM Terisi per Kelas", fontsize=12, fontweight="bold")
        ax_k.legend(loc="upper right")
        plt.tight_layout()
        st.pyplot(fig_k)
        plt.close(fig_k)

        out_vis = io.BytesIO()
        with pd.ExcelWriter(out_vis, engine="openpyxl") as writer_vis:
            df_chart_g.to_excel(writer_vis, sheet_name="Keterpenuhan_Guru", index=False)
            df_kelas_jam.to_excel(writer_vis, sheet_name="Keterisian_Kelas", index=False)
        out_vis.seek(0)

        st.download_button(
            label="📥 Download Excel Data Visualisasi Grafik Keterisian (.xlsx)",
            data=out_vis,
            file_name="Data_Visualisasi_Keterisian_SMPN2Plered.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
            key="dl_tab6",
        )

    # TAB 7
    with res_tab7:
        st.subheader("📋 Master Data Penugasan & Download Paket Excel Lengkap")
        st.dataframe(df_master, use_container_width=True)

        output = io.BytesIO()
        with pd.ExcelWriter(output, engine="openpyxl") as writer:
            df_master.to_excel(writer, sheet_name="Data_Penugasan", index=False)
            pivot_kelas.to_excel(writer, sheet_name="Jadwal_Setiap_Kelas")
            pivot_guru.to_excel(writer, sheet_name="Jadwal_per_Guru")
            if not df_empty_slots.empty:
                df_empty_slots.to_excel(writer, sheet_name="Jam_Kosong_Kelas", index=False)
            if not df_unfulfilled_g.empty:
                df_unfulfilled_g.to_excel(writer, sheet_name="Guru_Kurang_Jam", index=False)
            if st.session_state["mgmp_selected_info"]:
                pd.DataFrame(st.session_state["mgmp_selected_info"]).to_excel(writer, sheet_name="Utusan_MGMP_Mapel", index=False)
        output.seek(0)

        st.download_button(
            label="📥 Download Paket Jadwal Excel Lengkap (.xlsx)",
            data=output,
            file_name="Jadwal_Guru_SMPN2Plered_Hasil.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
            key="dl_tab7",
        )
