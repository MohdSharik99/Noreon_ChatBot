import os
import io
import requests
import streamlit as st
from datetime import datetime, timezone
from dotenv import load_dotenv
import uuid
import time

# --- Load environment ---
load_dotenv()
API_BASE = os.getenv("API_BASE_URL", "http://localhost:8000").rstrip("/")

st.set_page_config(page_title="Document Chat Assistant", page_icon="📑", layout="wide")

# --- CSS styling ---
st.markdown(
    """
    <style>
    .block-container { padding-top: 2rem; padding-bottom: 1.5rem; }
    .chat-user { 
        text-align: right; display: block; margin: 0.25rem 0; 
    }
    .chat-assistant { text-align: left; display: block; margin: 0.25rem 0; }
    .doc-badge { display: inline-flex; align-items: center; gap: 0.4rem; padding: 0.35rem 0.6rem; background: #f1f5f9; border: 1px solid #e2e8f0; border-radius: 999px; font-size: 0.85rem; color: #0f172a; }
    .doc-meta { color: #64748b; font-size: 0.8rem; }
    .hr { border: none; height: 1px; background: #e2e8f0; margin: 0.6rem 0 0.8rem 0; }
    button[data-baseweb="button"] { font-size: 0.75rem !important; padding: 0.25rem 0.5rem !important; min-height: 1.5rem !important; }
    </style>
    """,
    unsafe_allow_html=True,
)

# --- Utility functions ---
def utc_iso(ts=None):
    ts = ts or datetime.now(timezone.utc)
    return ts.isoformat(timespec="seconds")

def human_size(nbytes: int) -> str:
    for unit in ["B", "KB", "MB", "GB"]:
        if nbytes < 1024:
            return f"{nbytes:.0f} {unit}"
        nbytes /= 1024
    return f"{nbytes:.1f} TB"

# --- Session state ---
if "user_id" not in st.session_state:
    st.session_state.user_id = str(uuid.uuid4())
if "full_messages" not in st.session_state:
    st.session_state.full_messages = [{"role": "assistant", "content": "Hello! You can attach a document or start chatting."}]
if "doc_name" not in st.session_state:
    st.session_state.doc_name = None
if "doc_size" not in st.session_state:
    st.session_state.doc_size = None
if "doc_uploaded_at" not in st.session_state:
    st.session_state.doc_uploaded_at = None
if "awaiting_confirm" not in st.session_state:
    st.session_state.awaiting_confirm = False
if "pending_user" not in st.session_state:
    st.session_state.pending_user = None
if "pending_assistant" not in st.session_state:
    st.session_state.pending_assistant = None

# --- Sidebar ---
with st.sidebar:
    st.markdown("### Noreon-ChatBot")
    st.markdown("### ⚙️ Chat Settings")
    if st.session_state.doc_name:
        st.markdown(f"<span class='doc-badge'>📎 {st.session_state.doc_name}</span>", unsafe_allow_html=True)
        meta = []
        if st.session_state.doc_size:
            meta.append(f"Size: {human_size(st.session_state.doc_size)}")
        if st.session_state.doc_uploaded_at:
            meta.append(f"Uploaded: {st.session_state.doc_uploaded_at}")
        if meta:
            st.markdown(f"<div class='doc-meta'>{' • '.join(meta)}</div>", unsafe_allow_html=True)
    else:
        st.info("No document currently attached.")
    st.markdown("<div class='hr'></div>", unsafe_allow_html=True)

    st.markdown("### Controls")
    if st.button("🧹 Clear Chat", use_container_width=True):
        st.session_state.full_messages = [{"role": "assistant", "content": "Chat cleared, document remains."}]
        st.rerun()
    if st.button("🗑️ Clear All", use_container_width=True):
        for k in list(st.session_state.keys()):
            del st.session_state[k]
        st.rerun()

# --- Top padding ---
st.markdown("<div style='height: 1rem;'></div>", unsafe_allow_html=True)

# --- Display chat history ---
for msg in st.session_state.full_messages:
    if msg["role"] == "user":
        st.markdown(f"<div class='chat-user'>{msg['content']}</div>", unsafe_allow_html=True)
    else:
        st.markdown(f"<div class='chat-assistant'>{msg['content']}</div>", unsafe_allow_html=True)

# --- Confirmation prompt ---
if st.session_state.awaiting_confirm:
    st.markdown("---")
    st.write("Add this turn to memory/context?")
    col_yes, col_no = st.columns(2)
    with col_yes:
        if st.button("✅ Yes"):
            st.session_state.awaiting_confirm = False
            st.rerun()
    with col_no:
        if st.button("❌ No"):
            st.session_state.awaiting_confirm = False
            st.rerun()
    st.stop()

# --- Chat input with file support ---
user_input = st.chat_input("Ask about the document or anything else…", accept_file=True,
                           file_type=["pdf", "docx", "txt"])

if user_input:
    if isinstance(user_input, str):
        text = user_input
        files = []
    else:
        text = getattr(user_input, "text", "") or user_input.get("text", "")
        files = getattr(user_input, "files", []) or user_input.get("files", [])

    # --- Handle file upload ---
    for f in files:
        file_bytes = f.getvalue()
        new_name = f.name
        try:
            with st.spinner(f"Uploading {new_name}..."):
                url = f"{API_BASE}/api/upload"
                resp = requests.post(
                    url,
                    params={"user_id": st.session_state.user_id},
                    files={"file": (new_name, io.BytesIO(file_bytes))}
                )
                resp.raise_for_status()
                st.session_state.doc_name = new_name
                st.session_state.doc_size = len(file_bytes)
                st.session_state.doc_uploaded_at = utc_iso()
                st.session_state.full_messages.append(
                    {"role": "assistant", "content": f"📎 Document '{new_name}' uploaded successfully."})
        except requests.exceptions.RequestException as e:
            st.session_state.full_messages.append({"role": "assistant", "content": f"⚠️ Upload failed: {e}"})

    # --- Handle chat text ---
    if text.strip():
        st.session_state.full_messages.append({"role": "user", "content": text})
        st.markdown(f"<div class='chat-user'>{text}</div>", unsafe_allow_html=True)

        # --- Interactive placeholder ---
        placeholder = st.empty()
        placeholder.markdown("<div class='chat-assistant'>🤖 Thinking...</div>", unsafe_allow_html=True)

        collected = ""
        try:
            url = f"{API_BASE}/api/chat"
            headers = {"Content-Type": "application/json"}
            with requests.post(
                    url,
                    headers=headers,
                    json={"prompt": text, "user_id": st.session_state.user_id},
                    stream=True
            ) as r:
                r.raise_for_status()
                for chunk in r.iter_content(chunk_size=1024, decode_unicode=True):
                    if chunk:
                        collected += chunk
                        placeholder.markdown(f"<div class='chat-assistant'>{collected}</div>", unsafe_allow_html=True)
                        time.sleep(0.05)  # small delay for streaming effect
        except Exception as e:
            collected = f"⚠️ API error: {e}"
            placeholder.markdown(f"<div class='chat-assistant'>{collected}</div>", unsafe_allow_html=True)

        st.session_state.full_messages.append({"role": "assistant", "content": collected})
        st.session_state.awaiting_confirm = True
        st.session_state.pending_user = text
        st.session_state.pending_assistant = collected
        st.rerun()
