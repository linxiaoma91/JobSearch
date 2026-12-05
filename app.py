import streamlit as st
import gspread
from google.oauth2.service_account import Credentials
from datetime import datetime

# --- Google Sheets Setup ---------------------------------------------------
SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

def get_sheet():
    """Authenticate with Google Sheets using Streamlit secrets."""
    creds_dict = dict(st.secrets["gcp_service_account"])
    creds = Credentials.from_service_account_info(creds_dict, scopes=SCOPES)
    client = gspread.authorize(creds)
    # Replace with your sheet name (the tab name inside the spreadsheet)
    return client.open("Daf-Daz-JobSearch").sheet1

# --- Streamlit UI ----------------------------------------------------------
st.title("📝 Text Store & Recall")

try:
    sheet = get_sheet()

    # Input and Save
    user_input = st.text_area("Enter the text you want to store:")
    if st.button("💾 Save to Google Sheet"):
        if user_input.strip():
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            sheet.append_row([timestamp, user_input])
            st.success("Text saved successfully!")
        else:
            st.warning("Please enter some text before saving.")

    st.divider()

    # Recall
    if st.button("🔄 Recall Stored Text"):
        records = sheet.get_all_records()
        if records:
            st.subheader("Stored Entries")
            for row in reversed(records):          # latest first
                st.write(f"**{row['Timestamp']}** — {row['Text']}")
        else:
            st.info("No entries found in the sheet yet.")

except Exception as e:
    st.error(f"Connection failed: {e}")
    st.stop()
