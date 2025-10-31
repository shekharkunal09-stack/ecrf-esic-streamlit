
import os
import io
from datetime import datetime
from pathlib import Path
import pandas as pd
import numpy as np
import streamlit as st

st.set_page_config(page_title="Hypertension–Diabetes LA Strain eCRF", layout="wide")

APP_TITLE = "Hypertension–Diabetes LA Strain eCRF"
INSTITUTION = "ESIC Medical College & Hospital, Faridabad"
VERSION = "v1.1 (ESIC Cloud)"

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
ASSETS_DIR = BASE_DIR / "assets"
DATA_DIR.mkdir(exist_ok=True)
DATASET_CSV = DATA_DIR / "ecrf_dataset.csv"
DATASET_XLSX = DATA_DIR / "ecrf_dataset.xlsx"
AUDIT_LOG = DATA_DIR / "audit_log.csv"
LOGO_PATH = ASSETS_DIR / "esi_logo.png"

# --- Auth via Streamlit Cloud secrets or env ---
def get_secret(key):
    try:
        return st.secrets.get(key, None)  # type: ignore[attr-defined]
    except Exception:
        return None

def is_auth_enabled():
    return bool(get_secret("ECRF_PASSWORD") or os.environ.get("ECRF_PASSWORD"))

def check_password():
    expected = get_secret("ECRF_PASSWORD") or os.environ.get("ECRF_PASSWORD")
    if not expected:
        return True
    def on_enter():
        if st.session_state["password"] == expected:
            st.session_state["password_ok"] = True
            del st.session_state["password"]
        else:
            st.session_state["password_ok"] = False
    if "password_ok" not in st.session_state:
        st.text_input("Password", type="password", key="password", on_change=on_enter)
        st.stop()
    elif not st.session_state["password_ok"]:
        st.text_input("Password", type="password", key="password", on_change=on_enter)
        st.error("Incorrect password")
        st.stop()
    return True

if is_auth_enabled():
    check_password()

# --- Header ---
cols = st.columns([1,6,1])
with cols[0]:
    if LOGO_PATH.exists():
        st.image(str(LOGO_PATH), caption="ESIC", use_container_width=True)
with cols[1]:
    st.markdown(f"### {APP_TITLE}")
    st.caption(f"{INSTITUTION} • {VERSION}")
with cols[2]:
    st.write("")
st.divider()

# --- Helpers ---
def calc_bmi(h, w):
    try:
        return round(w/((h/100)**2), 2) if h and w and h>0 else None
    except Exception:
        return None

def calc_bsa(h, w):
    try:
        return round(((h*w)/3600)**0.5, 2) if h and w and h>0 else None
    except Exception:
        return None

def fancy_badge(text, color="#2f6df2"):
    st.markdown(f"<span style='background:{color};color:#fff;padding:4px 8px;border-radius:8px;font-size:0.85rem'>{text}</span>", unsafe_allow_html=True)

def append_record(rec):
    row = pd.DataFrame([rec])
    if DATASET_CSV.exists():
        df = pd.read_csv(DATASET_CSV)
        df = pd.concat([df, row], ignore_index=True)
    else:
        df = row
    df.to_csv(DATASET_CSV, index=False)
    try:
        df.to_excel(DATASET_XLSX, index=False)
    except Exception:
        pass

def add_audit(study_id, operator, action):
    r = {"timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "operator": operator or "", "action": action, "study_id": study_id or ""}
    if AUDIT_LOG.exists():
        adf = pd.read_csv(AUDIT_LOG)
        adf = pd.concat([adf, pd.DataFrame([r])], ignore_index=True)
    else:
        adf = pd.DataFrame([r])
    adf.to_csv(AUDIT_LOG, index=False)

def load_dataset():
    return pd.read_csv(DATASET_CSV) if DATASET_CSV.exists() else pd.DataFrame()

def derive(d):
    d["bmi"] = calc_bmi(d.get("height_cm"), d.get("weight_kg"))
    d["bsa"] = calc_bsa(d.get("height_cm"), d.get("weight_kg"))
    e, a = d.get("e_wave"), d.get("a_wave")
    d["e_a_ratio"] = round(e/a, 2) if e and a and a!=0 else None
    sep, lat = d.get("septal_eprime"), d.get("lateral_eprime")
    d["e_eprime_avg"] = round(e/((sep+lat)/2), 2) if e and sep and lat and (sep+lat)!=0 else None
    for comp in ["lasr","lascd","lasct"]:
        v1, v2 = d.get(f"{comp}_4c"), d.get(f"{comp}_2c")
        d[f"{comp}_avg"] = round((v1+v2)/2, 2) if (v1 is not None and v2 is not None) else None
    hba1c = d.get("hba1c")
    dm_dur = d.get("dm_duration") or 0
    d["dm_category"] = "Non-DM"
    if d.get("dm_status") and d.get("dm_status")!="None":
        d["dm_category"] = "DM <5y" if dm_dur < 5 else "DM ≥5y"
    if hba1c is not None:
        d["glycemic_control"] = "<7" if hba1c < 7 else ("7–8.9" if hba1c < 9 else "≥9")
    lasr_avg, lavi = d.get("lasr_avg"), d.get("lavi")
    if lasr_avg is None and lavi is None:
        d["atrial_myopathy"] = None
    else:
        d["atrial_myopathy"] = bool((lasr_avg is not None and lasr_avg < 23) or (lavi is not None and lavi > 34))
    return d

def validate(d):
    issues, W = [], lambda x,lo,hi: (x is None) or (x<lo or x>hi)
    def ck(val, lo, hi, label):
        if val is None:
            issues.append(f"{label}: missing value.")
        elif val<lo or val>hi:
            issues.append(f"{label}: {val} out of range [{lo}, {hi}]")
    ck(d.get("age"),18,90,"Age")
    ck(d.get("height_cm"),100,220,"Height (cm)")
    ck(d.get("weight_kg"),30,150,"Weight (kg)")
    ck(d.get("sbp"),80,220,"SBP")
    ck(d.get("dbp"),40,120,"DBP")
    ck(d.get("heart_rate"),40,130,"Heart rate")
    ck(d.get("lvef"),30,80,"LVEF")
    # Optional checks
    o = [("lv_mass_index",40,200,"LV Mass Index"),("rwt",0.2,0.6,"RWT"),
         ("e_wave",30,120,"E wave"),("a_wave",20,120,"A wave"),
         ("septal_eprime",4,15,"Septal e'"),("lateral_eprime",5,20,"Lateral e'"),
         ("tr_vmax",1,4,"TR Vmax"),("lavi",10,70,"LAVI"),("lv_gls",-30,-5,"LV GLS"),
         ("lasr_4c",5,45,"LASr 4C"),("lasr_2c",5,45,"LASr 2C"),
         ("lascd_4c",-25,0,"LAScd 4C"),("lascd_2c",-25,0,"LAScd 2C"),
         ("lasct_4c",-20,0,"LASct 4C"),("lasct_2c",-20,0,"LASct 2C")]
    for key,lo,hi,label in o:
        v = d.get(key)
        if v is not None and (v<lo or v>hi):
            issues.append(f"{label}: {v} out of range [{lo}, {hi}]")
    return issues

# --- Sidebar ---
st.sidebar.image(str(LOGO_PATH)) if LOGO_PATH.exists() else None
st.sidebar.title("Study Console")
operator = st.sidebar.text_input("Operator initials", value=st.session_state.get("operator",""))
st.session_state["operator"] = operator
mode = st.sidebar.radio("Mode", ["New Entry", "View / Export", "About"], index=0)

# --- New Entry ---
if mode == "New Entry":
    fancy_badge("New Data Entry")
    with st.form("ecrf_form"):
        t1, t2, t3 = st.tabs(["Patient", "Echo", "LA Strain"])

        with t1:
            c1,c2,c3,c4 = st.columns(4)
            study_id = c1.text_input("Study ID *", placeholder="HTN-DM-001")
            visit_date = c2.date_input("Visit Date", value=datetime.today())
            age = c3.number_input("Age (years) *", 18, 120, 50)
            sex = c4.selectbox("Sex *", ["M","F","Other"], index=0)

            c1,c2,c3,c4 = st.columns(4)
            height_cm = c1.number_input("Height (cm) *", 100, 220, 168)
            weight_kg = c2.number_input("Weight (kg) *", 30.0, 200.0, 70.0, step=0.1)
            sbp = c3.number_input("SBP (mmHg) *", 80, 260, 138)
            dbp = c4.number_input("DBP (mmHg) *", 40, 160, 84)

            c1,c2,c3,c4 = st.columns(4)
            heart_rate = c1.number_input("Heart Rate (bpm) *", 30, 200, 76)
            htn_duration = c2.number_input("Hypertension Duration (years)", 0, 60, 8)
            dm_status = c3.selectbox("Diabetes Status", ["None","Type 1","Type 2"], index=2)
            dm_duration = c4.number_input("Diabetes Duration (years)", 0, 60, 6)

            c1,c2,c3,c4 = st.columns(4)
            hba1c = c1.number_input("HbA1c (%)", 0.0, 20.0, 7.8, step=0.1)
            egfr = c2.number_input("eGFR (mL/min/1.73m²)", 0.0, 200.0, 82.0, step=0.1)
            uacr = c3.number_input("UACR (mg/g)", 0.0, 5000.0, 45.0, step=0.1)
            lv_gls = c4.number_input("LV GLS (%) (negative)", -50.0, 0.0, -18.5, step=0.1)

            c1,c2,c3,c4 = st.columns(4)
            ldl = c1.number_input("LDL-C (mg/dL)", 0.0, 400.0, 105.0, step=0.1)
            hdl = c2.number_input("HDL-C (mg/dL)", 0.0, 200.0, 45.0, step=0.1)
            triglycerides = c3.number_input("Triglycerides (mg/dL)", 0.0, 1500.0, 160.0, step=0.1)
            smoker = c4.selectbox("Smoking", ["Never","Former","Current"], index=0)

            c1,c2,c3,c4 = st.columns(4)
            alcohol = c1.selectbox("Alcohol", ["None","Moderate","Heavy"], index=0)
            family_cvd = c2.selectbox("Family history premature CVD", ["No","Yes"], index=0)
            meds = c3.multiselect("Medications", ["ACEi","ARB","CCB","BB","Thiazide","MRA","SGLT2i","GLP1","Statin","Insulin"], default=["ACEi","Statin"])
            notes = c4.text_input("Notes / Comments", value="")

            st.info(f"Derived: BMI = {calc_bmi(height_cm,weight_kg) or '—'} kg/m² | BSA = {calc_bsa(height_cm,weight_kg) or '—'} m²")

        with t2:
            c1,c2,c3,c4 = st.columns(4)
            lvef = c1.number_input("LVEF (%) *", 10.0, 90.0, 60.0, step=0.1)
            lv_mass_index = c2.number_input("LV Mass Index (g/m²)", 0.0, 400.0, 100.0, step=0.1)
            rwt = c3.number_input("Relative Wall Thickness", 0.0, 3.0, 0.42, step=0.01)
            tr_vmax = c4.number_input("TR Vmax (m/s)", 0.0, 6.0, 2.5, step=0.1)

            c1,c2,c3,c4 = st.columns(4)
            e_wave = c1.number_input("Mitral E (cm/s)", 0.0, 300.0, 80.0, step=0.1)
            a_wave = c2.number_input("Mitral A (cm/s)", 0.0, 300.0, 65.0, step=0.1)
            septal_eprime = c3.number_input("Septal e' (cm/s)", 0.0, 50.0, 8.0, step=0.1)
            lateral_eprime = c4.number_input("Lateral e' (cm/s)", 0.0, 50.0, 10.0, step=0.1)

            c1,c2,c3,c4 = st.columns(4)
            la_area_4c = c1.number_input("LA Area 4C (cm²)", 0.0, 100.0, 19.0, step=0.1)
            la_area_2c = c2.number_input("LA Area 2C (cm²)", 0.0, 100.0, 18.0, step=0.1)
            lavi = c3.number_input("LAVI (mL/m²)", 0.0, 150.0, 30.0, step=0.1)
            vendor = c4.text_input("Vendor/Model", value="GE Vivid / Philips / Siemens")

            c1,c2,c3 = st.columns(3)
            software_version = c1.text_input("Software version", value="EchoPAC 204")
            frame_rate = c2.number_input("Frame rate (fps)", 10, 240, 70)
            cycles_avg = c3.selectbox("Cycles averaged", [3,5], index=0)

        with t3:
            c1,c2,c3 = st.columns(3)
            strain_reference = c1.selectbox("Strain reference", ["R-wave","P-wave"], index=0)
            image_quality = c2.selectbox("Image Quality", ["Good","Moderate","Poor"], index=0)
            strain_feasibility = c3.selectbox("Strain Feasibility", ["Adequate","Borderline","Inadequate"], index=0)
            st.markdown("**Reservoir (LASr)**")
            c1,c2 = st.columns(2)
            lasr_4c = c1.number_input("LASr 4C (%)", -100.0, 100.0, 24.5, step=0.1)
            lasr_2c = c2.number_input("LASr 2C (%)", -100.0, 100.0, 23.0, step=0.1)
            st.markdown("**Conduit (LAScd)** (negative expected)")
            c1,c2 = st.columns(2)
            lascd_4c = c1.number_input("LAScd 4C (%)", -100.0, 100.0, -13.5, step=0.1)
            lascd_2c = c2.number_input("LAScd 2C (%)", -100.0, 100.0, -12.0, step=0.1)
            st.markdown("**Contraction (LASct)** (negative expected)")
            c1,c2 = st.columns(2)
            lasct_4c = c1.number_input("LASct 4C (%)", -100.0, 100.0, -8.0, step=0.1)
            lasct_2c = c2.number_input("LASct 2C (%)", -100.0, 100.0, -7.5, step=0.1)

        submit = st.form_submit_button("✅ Save Entry", type="primary")
        if submit:
            if not study_id:
                st.error("Study ID is required."); st.stop()
            rec = {
                "study_id": study_id, "visit_date": str(visit_date), "operator": st.session_state.get("operator",""),
                "age": age, "sex": sex, "height_cm": height_cm, "weight_kg": weight_kg,
                "sbp": sbp, "dbp": dbp, "heart_rate": heart_rate,
                "htn_duration": htn_duration, "dm_status": dm_status, "dm_duration": dm_duration,
                "hba1c": hba1c, "egfr": egfr, "uacr": uacr, "ldl": ldl, "hdl": hdl, "triglycerides": triglycerides,
                "smoker": smoker, "alcohol": alcohol, "family_cvd": family_cvd,
                "medications": ";".join(meds) if meds else "", "notes": notes,
                "lvef": lvef, "lv_mass_index": lv_mass_index, "rwt": rwt, "tr_vmax": tr_vmax,
                "e_wave": e_wave, "a_wave": a_wave, "septal_eprime": septal_eprime, "lateral_eprime": lateral_eprime,
                "la_area_4c": la_area_4c, "la_area_2c": la_area_2c, "lavi": lavi, "lv_gls": lv_gls,
                "vendor": vendor, "software_version": software_version, "frame_rate": frame_rate, "cycles_avg": cycles_avg,
                "strain_reference": strain_reference, "image_quality": image_quality, "strain_feasibility": strain_feasibility,
                "lasr_4c": lasr_4c, "lasr_2c": lasr_2c, "lascd_4c": lascd_4c, "lascd_2c": lascd_2c,
                "lasct_4c": lasct_4c, "lasct_2c": lasct_2c,
            }
            rec = derive(rec)
            issues = validate(rec)
            if issues:
                st.warning("Validation issues:"); [st.write("• " + i) for i in issues]
                if st.checkbox("Override and save anyway (not recommended)"):
                    append_record(rec); add_audit(study_id, st.session_state.get("operator",""), "SAVE_OVERRIDE"); st.success("Saved (override).")
            else:
                append_record(rec); add_audit(study_id, st.session_state.get("operator",""), "SAVE"); st.success("Saved."); st.balloons()

# --- View/Export ---
elif mode == "View / Export":
    fancy_badge("View & Export", "#08945a")
    df = load_dataset()
    if df.empty:
        st.info("No records yet."); 
    else:
        with st.expander("Filters", expanded=True):
            c1,c2,c3,c4 = st.columns(4)
            f_dm = c1.multiselect("DM status", sorted(df["dm_status"].dropna().unique().tolist()), default=None)
            f_sex = c2.multiselect("Sex", sorted(df["sex"].dropna().unique().tolist()), default=None)
            f_am = c3.selectbox("Atrial myopathy", ["All","True","False"], index=0)
            f_op = c4.text_input("Operator contains", value="")
        m = pd.Series([True]*len(df))
        if f_dm: m &= df["dm_status"].isin(f_dm)
        if f_sex: m &= df["sex"].isin(f_sex)
        if f_am != "All" and "atrial_myopathy" in df.columns:
            m &= df["atrial_myopathy"].astype(str) == (f_am=="True").__str__()
        if f_op: m &= df.get("operator", pd.Series([""]*len(df))).astype(str).str.contains(f_op, case=False, na=False)
        fdf = df[m].copy()
        st.write(f"**Records:** {len(fdf)}")
        st.dataframe(fdf, use_container_width=True, height=480)
        st.download_button("⬇️ Download CSV", data=fdf.to_csv(index=False).encode("utf-8"), file_name="ecrf_dataset.csv", mime="text/csv")

        st.markdown("---")
        st.caption("Audit log")
        if AUDIT_LOG.exists():
            adf = pd.read_csv(AUDIT_LOG)
            st.dataframe(adf, use_container_width=True, height=200)
            st.download_button("⬇️ Audit CSV", data=adf.to_csv(index=False).encode("utf-8"), file_name="audit_log.csv", mime="text/csv")
        else:
            st.info("No audit entries yet.")

# --- About ---
else:
    st.header(APP_TITLE)
    st.write(f"**Institution:** {INSTITUTION}")
    st.write("Streamlit Cloud-ready eCRF app for the study on diabetes and LA strain in hypertension.")
    st.markdown(\"\"\"\n**Notes for Streamlit Cloud**\n- Data saves to the ephemeral filesystem of your app instance. For persistence, connect a cloud storage or periodically download CSV.\n- Password can be set via Streamlit Cloud **Secrets**: `ECRF_PASSWORD`.\n- Replace `assets/esi_logo.png` with your official logo.\n    \"\"\" )
