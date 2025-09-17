import streamlit as st
import pandas as pd
import zipfile
import time
import gspread
from google.oauth2.service_account import Credentials

# ================================
# CONFIG
# ================================
SPREADSHEET_ID = "1ls1mRLlIqqt3J7JlfcVusrGYkAMA-PxMSuj9zsFuqqg"   # paste only the ID, not full URL
WORKSHEET_NAME = "exported_data"               # or replace with your tab name
DATE_COLUMN = "Complete Time"                  # column header for sorting

# Google API scopes
SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive"
]

# ================================
# GOOGLE AUTH (from secrets)
# ================================
service_account_info = st.secrets["gcp_service_account"]

creds = Credentials.from_service_account_info(
    service_account_info,
    scopes=SCOPES
)
client = gspread.authorize(creds)

# ================================
# STREAMLIT APP
# ================================
st.title("📊 Generated SOCPacked Report")

uploaded_zip = st.file_uploader("Upload ZIP file containing CSV files", type="zip")

if uploaded_zip is not None:
    dfs = []
    with zipfile.ZipFile(uploaded_zip, "r") as z:
        file_list = [f for f in z.namelist() if f.endswith(".csv")]

        # Setup progress bar + status text
        progress_bar = st.progress(0)
        status_text = st.empty()
        estimated_time_per_file = 0.5  # tweak this based on testing

        for i, filename in enumerate(file_list):
            with z.open(filename) as f:
                df = pd.read_csv(f)

                # 🔹 Step 1: Filter rows
                df = df[
                    (df.iloc[:, 10].astype(str) == "Station") &
                    (df.iloc[:, 12].astype(str) == "SOC 5") &
                    (df.iloc[:, 28].astype(str).isin(["Pending Receive", "Abnormal"]))
                ]

                # 🔹 Step 2: Drop unwanted columns
                df = df.drop(columns=[
                    *df.columns[2:9],   # C:I
                    *df.columns[10:13], # K:M
                    *df.columns[14:21], # O:U
                    *df.columns[24:27], # Y:AA
                    *df.columns[30:34], # AE:AH
                ], errors="ignore")

                dfs.append(df)

            # update progress bar + remaining time
            percent = int((i+1)/len(file_list)*100)
            progress_bar.progress(percent)

            remaining = (len(file_list) - (i+1)) * estimated_time_per_file
            status_text.text(
                f"⏳ Processing {i+1}/{len(file_list)} files ... ~{remaining:.1f}s left"
            )

        status_text.text("✅ All files processed!")

    if dfs:
        # Merge all files, keep only one header
        merged = pd.concat(dfs, ignore_index=True)

        # Convert date column and sort
        merged[DATE_COLUMN] = pd.to_datetime(merged[DATE_COLUMN], errors="coerce")
        merged = merged.sort_values(by=DATE_COLUMN, ascending=False)

        st.success(f"✅ Processed {len(dfs)} files, {len(merged)} rows")

        # Show preview
        st.dataframe(merged.head(20))

        # ================================
        # Upload to Google Sheets
        # ================================
        with st.spinner("🚀 Uploading to Google Sheets... please wait"):
            spreadsheet = client.open_by_key(SPREADSHEET_ID)
            sheet = spreadsheet.worksheet(WORKSHEET_NAME)

            # Clear previous data
            sheet.clear()

            # Convert all datetime-like columns to strings
            for col in merged.select_dtypes(include=["datetime64[ns]"]).columns:
                merged[col] = merged[col].dt.strftime("%Y-%m-%d %H:%M:%S")

            # Now safe to push to Google Sheets
            sheet.update([merged.columns.values.tolist()] + merged.astype(str).values.tolist())

        st.success("🚀 Data uploaded to Google Sheet successfully!")
    