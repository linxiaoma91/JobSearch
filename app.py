import streamlit as st
import gspread
import requests
from bs4 import BeautifulSoup
from google.oauth2.service_account import Credentials
from google import genai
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
def get_gemini_client():
    return genai.Client(api_key=st.secrets["GEMINI_API_KEY"])

# --- Web Page Fetcher ------------------------------------------------------
def fetch_page_text(url: str, max_chars: int = 15000) -> str:
    """Download a web page and return its visible text (trimmed)."""
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0 Safari/537.36"
        )
    }
    response = requests.get(url, headers=headers, timeout=15)
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")

    # Remove scripts/styles/nav so we only send meaningful text
    for tag in soup(["script", "style", "noscript", "header", "footer", "nav", "aside"]):
        tag.decompose()

    text = soup.get_text(separator="\n")
    # Collapse blank lines
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    text = "\n".join(lines)

    # Trim to avoid blowing up token limits
    if len(text) > max_chars:
        text = text[:max_chars] + "\n\n[... content truncated ...]"

    return text

# --- Streamlit UI ----------------------------------------------------------
st.title("📝 Text Store & Recall + Web Page Summarizer")

# =========================================================================
# SECTION 1: Google Sheet functionality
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
# SECTION 2: Web Page → LLM
# =========================================================================
st.subheader("🤖 Summarize / Ask About a Web Page (Google Gemini)")

try:
    gemini_client = get_gemini_client()

    url_input = st.text_input("Enter a web page URL:", key="url_input")
    prompt_input = st.text_area(
        "Prompt (what do you want to know about the page?):",
        value="Summarize the main points of this page in 5 bullet points.",
        key="prompt_input",
    )

    if st.button("✨ Fetch Page & Ask AI"):
        if not url_input.strip():
            st.warning("Please enter a URL.")
        elif not prompt_input.strip():
            st.warning("Please enter a prompt.")
        else:
            try:
                with st.spinner("Fetching page..."):
                    page_text = fetch_page_text(url_input)

                if not page_text.strip():
                    st.warning("The page was fetched but no readable text was found.")
                else:
                    with st.spinner("Asking Gemini..."):
                        full_prompt = (
                            f"{prompt_input}\n\n"
                            f"--- WEB PAGE CONTENT START ---\n"
                            f"{page_text}\n"
                            f"--- WEB PAGE CONTENT END ---"
                        )
                        response = gemini_client.models.generate_content(
                            model="gemini-3.5-flash-lite",
                            contents=full_prompt,
                        )

                    st.success("AI Response:")
                    st.write(response.text)

                    with st.expander("🔍 View extracted page text"):
                        st.text(page_text)

            except requests.exceptions.RequestException as e:
                st.error(f"Could not fetch the page: {e}")
            except Exception as e:
                st.error(f"Something went wrong: {e}")

except Exception as e:
    st.error(f"Gemini API connection failed: {e}")
