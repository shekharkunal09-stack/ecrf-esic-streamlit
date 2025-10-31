# Streamlit Cloud – ESIC eCRF App

This repository contains a Streamlit application for the study **Association Between Diabetes Mellitus and Left Atrial Strain in Individuals With Hypertension**.

## Files
- `app.py` – Main app
- `requirements.txt` – Python packages
- `.streamlit/config.toml` – Theme
- `assets/esi_logo.png` – Replace with official ESIC logo (optional)

## Deploy on Streamlit Community Cloud
1. Create a new **GitHub** repository (public or private) and add these files.
2. Go to **share.streamlit.io** and click **New app** → Connect your GitHub repo.
3. Set **Main file path** to `app.py`. Keep default branch.
4. Click **Deploy**. Streamlit Cloud will install from `requirements.txt` and boot the app.

### Secrets (Optional - Password)
- In Streamlit Cloud, open your app → **Settings → Secrets** and add:
```
ECRF_PASSWORD = "yourpassword"
```
The app will prompt for this password on load.

### Data Storage
- Data writes to the app’s filesystem (`data/` folder). For persistent storage, periodically **download the CSV/Excel** or connect external storage (S3, GDrive via API, etc.).

### Local Run (optional)
```bash
pip install -r requirements.txt
streamlit run app.py
```
