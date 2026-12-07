import streamlit as st
import gspread
import requests
from bs4 import BeautifulSoup
from google.oauth2.service_account import Credentials
from google import genai
from datetime import datetime, timedelta

# --- Configuration ---------------------------------------------------------
SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

SHEET_NAME = "Daf-Daz-JobSearch"

# Add / remove URLs here. All of them are fetched and evaluated together
# and saved as ONE entry under a single timestamp.
TARGET_URLS = [
    "https://www.uni-jena.de/122166/stellenangebote",
    "https://www.fu-berlin.de/universitaet/beruf-karriere/jobs/wiss/index.html",
    "https://www.lmu.de/de/die-lmu/arbeiten-an-der-lmu/stellenportal/wissenschaft/"
    # "https://example.com/yet-another-page",
]

LLM_PROMPT = "Liste alle Stellenangebote auf, die für Germanisten und Deutschlehrer geeignet sind."
MODEL_NAME = "gemini-3.5-flash-lite"   # kept from your working code
COOLDOWN = timedelta(hours=12)
TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M:%S"


# --- Google Sheets Setup ---------------------------------------------------
def get_sheet():
    """Authenticate with Google Sheets using Streamlit secrets."""
    creds_dict = dict(st.secrets["gcp_service_account"])
    creds = Credentials.from_service_account_info(creds_dict, scopes=SCOPES)
    client = gspread.authorize(creds)
    sheet = client.open(SHEET_NAME).sheet1
    ensure_sheet_headers(sheet)
    return sheet


def ensure_sheet_headers(sheet):
    """Make sure the sheet has the expected header row."""
    try:
        first_row = sheet.row_values(1)
    except Exception:
        first_row = []
    if not first_row:  # completely empty sheet
        sheet.insert_row(["Timestamp", "Text"], index=1)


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

    for tag in soup(["script", "style", "noscript", "header", "footer", "nav", "aside"]):
        tag.decompose()

    text = soup.get_text(separator="\n")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    text = "\n".join(lines)

    if len(text) > max_chars:
        text = text[:max_chars] + "\n\n[... content truncated ...]"

    return text


# --- Per-page evaluation ---------------------------------------------------
def evaluate_page(client, url: str) -> str:
    """Fetch a URL, ask Gemini about it, and return a labelled markdown section.

    Errors are caught and returned as a short note so one bad URL does not
    abort the whole run.
    """
    header = f"### Quelle: {url}\n"
    try:
        page_text = fetch_page_text(url)
    except requests.exceptions.RequestException as e:
        return header + f"_Seite konnte nicht geladen werden: {e}_"

    if not page_text.strip():
        return header + "_Seite geladen, aber kein lesbarer Text gefunden._"

    try:
        full_prompt = (
            f"{LLM_PROMPT}\n\n"
            f"--- WEB PAGE CONTENT START ---\n"
            f"{page_text}\n"
            f"--- WEB PAGE CONTENT END ---"
        )
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=full_prompt,
        )
        result_text = (response.text or "").strip()
    except Exception as e:
        return header + f"_KI-Auswertung fehlgeschlagen: {e}_"

    if not result_text:
        return header + "_Keine Antwort von der KI._"
    return header + result_text


# --- Helpers ---------------------------------------------------------------
def parse_timestamp(value):
    """Convert a sheet cell into a datetime (or None if unparseable)."""
    if isinstance(value, datetime):
        return value
    try:
        return datetime.strptime(str(value).strip(), TIMESTAMP_FORMAT)
    except (ValueError, TypeError):
        return None


def get_newest_entry(sheet):
    """Return (row_dict, datetime) of the newest entry, or (None, None)."""
    records = sheet.get_all_records()
    newest_row, newest_time = None, None
    for row in records:
        ts = parse_timestamp(row.get("Timestamp"))
        if ts is None:
            continue
        if newest_time is None or ts > newest_time:
            newest_time, newest_row = ts, row
    return newest_row, newest_time


def format_timedelta(td: timedelta) -> str:
    total_minutes = max(int(td.total_seconds() // 60), 0)
    hours, minutes = divmod(total_minutes, 60)
    if hours:
        return f"{hours} Std. {minutes} Min."
    return f"{minutes} Min."


# --- Streamlit UI ----------------------------------------------------------
st.title("📝 Stellenangebote für Germanisten & Deutschlehrer")

# Show a success message once after saving (survives st.rerun)
if st.session_state.pop("just_updated", False):
    st.success("Neue Auswertung gespeichert!")

try:
    sheet = get_sheet()
    newest_row, newest_time = get_newest_entry(sheet)

    now = datetime.now()
    can_request = True
    cooldown_remaining = timedelta(0)

    if newest_time is not None:
        age = now - newest_time
        if age < COOLDOWN:
            can_request = False
            cooldown_remaining = COOLDOWN - age

    # ----- Display newest saved entry -------------------------------------
    st.subheader("📌 Neuester gespeicherter Eintrag")
    if newest_row is not None:
        st.caption(f"Gespeichert am {newest_time.strftime(TIMESTAMP_FORMAT)}")
        st.markdown(newest_row.get("Text", "") or "_(leer)_")
    else:
        st.info("Noch keine Einträge in der Tabelle vorhanden.")

    st.divider()

    # ----- Trigger a new request ------------------------------------------
    st.subheader("🔍 Neue Auswertung")

    with st.expander("🌐 Zu ladende Seiten", expanded=False):
        for url in TARGET_URLS:
            st.write(f"- {url}")

    if can_request:
        if st.button("Seiten abrufen & auswerten", type="primary"):
            client = get_gemini_client()
            total = len(TARGET_URLS)
            results = []

            progress = st.progress(0.0, text="Starte...")
            for i, url in enumerate(TARGET_URLS, start=1):
                progress.progress(
                    (i - 1) / total,
                    text=f"[{i}/{total}] Lade & werte aus: {url}",
                )
                results.append(evaluate_page(client, url))
            progress.progress(1.0, text="Fertig.")

            combined_text = "\n\n".join(results).strip()

            if not combined_text:
                st.warning("Es konnte kein Ergebnis erzeugt werden.")
            else:
                timestamp = now.strftime(TIMESTAMP_FORMAT)
                sheet.append_row([timestamp, combined_text])
                st.session_state["just_updated"] = True
                st.rerun()
    else:
        next_possible = (newest_time + COOLDOWN).strftime(TIMESTAMP_FORMAT)
        st.info(
            f"Ein neuer Abruf ist erst ab **{next_possible}** möglich "
            f"(noch {format_timedelta(cooldown_remaining)})."
        )
        st.button("Seiten abrufen & auswerten", disabled=True)

except Exception as e:
    st.error(f"Google Sheets connection failed: {e}")
