import streamlit as st
import gspread
from google.oauth2.service_account import Credentials
from google import genai  # New import for the LLM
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
    return client.open("Daf-Daz-JobSearch").sheet1

# --- Gemini LLM Setup ------------------------------------------------------
# The API key is read from Streamlit secrets.
# Get a free key from https://aistudio.google.com/
def get_gemini_client():
    """Create a Gemini API client using the key from Streamlit secrets."""
    return genai.Client(api_key=st.secrets["GEMINI_API_KEY"])

# --- Streamlit UI ----------------------------------------------------------
st.title("📝 Text Store & Recall + AI Assistant")

# =========================================================================
# SECTION 1: Your existing Google Sheet functionality
# =========================================================================
try:
    sheet = get_sheet()

    st.subheader("🗂️ Google Sheet Store")
    user_input = st.text_area("Enter the text you want to store:", key="sheet_input")
    if st.button("💾 Save to Google Sheet"):
        if user_input.strip():
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            sheet.append_row([timestamp, user_input])
            st.success("Text saved successfully!")
        else:
            st.warning("Please enter some text before saving.")

    if st.button("🔄 Recall Stored Text"):
        records = sheet.get_all_records()
        if records:
            st.write("Stored Entries")
            for row in reversed(records):
                st.write(f"**{row['Timestamp']}** — {row['Text']}")
        else:
            st.info("No entries found in the sheet yet.")

except Exception as e:
    st.error(f"Google Sheets connection failed: {e}")

st.divider()

# =========================================================================
# SECTION 2: New AI (Gemini) Assistant
# =========================================================================
st.subheader("🤖 Ask a Free LLM (Google Gemini)")

try:
    gemini_client = get_gemini_client()

    llm_input = st.text_area("Enter your prompt for the AI:", key="llm_input")
    if st.button("✨ Get AI Response"):
        if llm_input.strip():
            with st.spinner("Thinking..."):
                response = gemini_client.models.generate_content(
                    model="gemini-3.5-flash-lite",  # Free-tier model
                    contents=llm_input
                )
            st.success("AI Response:")
            st.write(response.text)
        else:
            st.warning("Please enter a prompt before asking the AI.")

except Exception as e:
    st.error(f"Gemini API connection failed: {e}")
