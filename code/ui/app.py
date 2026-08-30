"""Streamlit UI (architecture §4; PRD §5.3). Groww-like colors; facts-only.

Welcome line -> three example chips -> persistent disclaimer -> chat
(user input -> guardrails -> retrieve -> Mistral -> answer + one citation +
last-updated). A sidebar button re-indexes the store on demand (or on first run).
The Mistral key must come from the environment (MISTRAL_API_KEY).
"""

from __future__ import annotations

import os

import streamlit as st

from code.ingest import chunking, embedding, loading, vector_store
from code.retrieval.generate import MISTRAL_KEY_ENV, answer

# Groww palette (PRD open question: match public site as closely as practical).
GROWW_GREEN = "#00d09c"
DARK_TEXT = "#1d252d"
LIGHT_BG = "#f8fbfa"
WHITE = "#ffffff"

_EXAMPLES = [
    "What is the expense ratio of HDFC Large Cap Fund Direct Growth?",
    "What is the lock-in for HDFC ELSS Tax Saver?",
    "What is the minimum SIP for HDFC Small Cap Fund Direct Growth?",
]

_DISCLAIMER = "Facts-only. No investment advice."

_CSS = f"""
<style>
    .stApp {{ background-color: {LIGHT_BG}; color: {DARK_TEXT}; }}
    .block-container {{ padding-top: 2rem; max-width: 820px; }}
    [data-testid="stSidebar"] {{ background-color: {WHITE}; }}
    h1, h2, h3 {{ color: {DARK_TEXT}; }}
    .groww-title {{ color: {GROWW_GREEN}; font-weight: 700; }}
    .groww-disclaimer {{
        background-color: {GROWW_GREEN}22;
        color: {DARK_TEXT};
        border-left: 4px solid {GROWW_GREEN};
        padding: 0.5rem 0.9rem;
        border-radius: 6px;
        font-weight: 600;
        margin: 0.6rem 0;
    }}
    .citation {{ font-size: 0.9rem; }}
    .last-updated {{ color: #6b7280; font-size: 0.85rem; }}
    [data-testid="stChatMessage"] {{ background-color: {WHITE}; border-radius: 10px; }}
</style>
"""


def _set_page() -> None:
    st.set_page_config(page_title="HDFC Funds FAQ", page_icon="📈", layout="centered")
    st.markdown(_CSS, unsafe_allow_html=True)


def _has_key() -> bool:
    return bool(os.environ.get(MISTRAL_KEY_ENV))


def _run_index_button() -> None:
    st.sidebar.markdown("### Ingest")
    if st.sidebar.button("Re-index from sources", type="primary"):
        with st.spinner("Refreshing the five Groww pages and rebuilding the store…"):
            report = _full_ingest()
        st.sidebar.success("Index rebuilt.")
        st.sidebar.caption(f"Documents: {report['loaded']}/5  |  Chunks: {report['chunks']}")


def _full_ingest() -> dict:
    """Full pipeline refresh: load -> chunk -> embed -> vector store re-index."""
    load_results = loading.load_all()
    loaded = sum(1 for r in load_results if r.ok)
    chunk_results = chunking.chunk_all()
    chunks = sum(len(c.chunks) for c in chunk_results if c.ok)
    embedding.embed_all()
    vector_store.reindex()
    return {"loaded": loaded, "chunks": chunks}


def _ingest_if_needed() -> None:
    # First-run default: ensure the vector store is populated (PRD §10 default).
    try:
        collection = vector_store.get_collection(create=False)
        if collection.count() == 0:
            with st.spinner("Building the index for the first time…"):
                _full_ingest()
    except Exception:
        with st.spinner("Building the index for the first time…"):
            _full_ingest()


def _init_state() -> None:
    if "messages" not in st.session_state:
        st.session_state.messages = []
    if "pending_query" not in st.session_state:
        st.session_state.pending_query = None


def _render_header() -> None:
    st.markdown('<h1 class="groww-title">Groww HDFC Funds FAQ</h1>', unsafe_allow_html=True)
    st.markdown(
        '<div class="groww-disclaimer">' + _DISCLAIMER + "</div>",
        unsafe_allow_html=True,
    )
    if not _has_key():
        st.caption(
            "⚠️ Full answers need MISTRAL_API_KEY in the environment. "
            "Refusals and clarifying questions still work without it."
        )


def _render_examples() -> None:
    st.markdown("**Try asking:**")
    cols = st.columns(len(_EXAMPLES))
    for col, (idx, question) in zip(cols, enumerate(_EXAMPLES)):
        with col:
            if st.button(question, key=f"ex-{idx}"):
                st.session_state.pending_query = question
                st.rerun()


def _answer(user_text: str) -> dict:
    try:
        result = answer(user_text)
        return {
            "text": result.text,
            "citation": result.citation_url,
            "last_updated": result.last_updated,
            "refused": result.refused,
            "ok": True,
        }
    except RuntimeError as exc:
        # Typically the missing MISTRAL_API_KEY path (retrieval already ran).
        return {
            "text": f"I couldn't generate a full answer: {exc}",
            "citation": None,
            "last_updated": None,
            "refused": False,
            "ok": False,
        }
    except Exception as exc:  # noqa: BLE001 - surface to the user in the chat
        return {
            "text": f"Sorry, something went wrong: {exc}",
            "citation": None,
            "last_updated": None,
            "refused": False,
            "ok": False,
        }


def _render_messages() -> None:
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.write(msg["content"])
            if msg["role"] == "assistant":
                if msg.get("citation"):
                    st.markdown(
                        f'<div class="citation">Source: <a href="{msg["citation"]}">'
                        f'{msg["citation"]}</a></div>',
                        unsafe_allow_html=True,
                    )
                if msg.get("last_updated"):
                    st.markdown(
                        f'<div class="last-updated">Last updated from sources: '
                        f'{msg["last_updated"]}</div>',
                        unsafe_allow_html=True,
                    )


def _handle_pending() -> None:
    pending = st.session_state.pop("pending_query", None)
    if pending:
        _submit(pending)


def _submit(user_text: str) -> None:
    user_text = user_text.strip()
    if not user_text:
        return
    st.session_state.messages.append({"role": "user", "content": user_text})
    with st.chat_message("user"):
        st.write(user_text)
    with st.chat_message("assistant"):
        with st.spinner("Thinking…"):
            result = _answer(user_text)
        st.write(result["text"])
        if result.get("citation"):
            st.markdown(
                f'<div class="citation">Source: <a href="{result["citation"]}">'
                f'{result["citation"]}</a></div>',
                unsafe_allow_html=True,
            )
        if result.get("last_updated"):
            st.markdown(
                f'<div class="last-updated">Last updated from sources: '
                f'{result["last_updated"]}</div>',
                unsafe_allow_html=True,
            )
    st.session_state.messages.append(
        {
            "role": "assistant",
            "content": result["text"],
            "citation": result.get("citation"),
            "last_updated": result.get("last_updated"),
        }
    )


def main() -> None:
    _set_page()
    _init_state()
    _ingest_if_needed()
    _run_index_button()

    _render_header()
    _render_examples()
    _render_messages()
    _handle_pending()

    prompt = st.chat_input(_DISCLAIMER)
    if prompt:
        _submit(prompt)


if __name__ == "__main__":
    main()
