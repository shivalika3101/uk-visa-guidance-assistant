# Streamlit app for the UK Visa Guidance Assistant: Chat page + Updates page.
# Run:  streamlit run app.py

import pandas as pd
import streamlit as st

from src.build_index import ensure_index
from src.rag import CHANGELOG, answer_question, nice_date

st.set_page_config(page_title="UK Visa Guidance Assistant", page_icon="🛂", layout="centered")

NOTICE = (
    "**Information only, not legal advice.** Answers come from official GOV.UK pages "
    "and may be incomplete or out of date. Always check the linked GOV.UK page or speak "
    "to a regulated immigration adviser before making decisions."
)

ROUTES = {
    "All visas": None,
    "Student": "student",
    "Graduate": "graduate",
    "Skilled Worker": "skilled_worker",
}


@st.cache_resource(ttl=24 * 60 * 60, show_spinner="Loading the search index (the first time can take a few minutes)...")
def load_index():
    """Load ChromaDB once a day, and rebuild it only if the saved pages changed."""
    return ensure_index()


def show_sources(sources, freshness=""):
    """List the GOV.UK pages the answer was based on, with freshness dates."""
    if not sources:
        return
    st.markdown("**Sources**")
    for s in sources:
        st.markdown(f"- [{s['n']}] [{s['title']}]({s['url']}) · last updated {nice_date(s['updated'])}")
    if freshness:
        st.caption(f"🕒 Freshness: the newest source was last updated on {nice_date(freshness)}.")


def chat_page():
    with st.sidebar:
        st.header("Settings")
        route_label = st.selectbox("Search only in", list(ROUTES))
        if st.button("Clear chat"):
            st.session_state.messages = []
        st.caption("Covers the UK Student, Graduate and Skilled Worker visas, using 24 official GOV.UK pages.")

    st.title("🛂 UK Visa Guidance Assistant")
    st.info(NOTICE)
    load_index()

    # Chat history survives between reruns thanks to session_state
    if "messages" not in st.session_state:
        st.session_state.messages = []

    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            show_sources(msg.get("sources", []), msg.get("freshness", ""))

    question = st.chat_input("Ask about Student, Graduate or Skilled Worker visas...")
    if not question:
        return

    st.session_state.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)

    with st.chat_message("assistant"):
        with st.spinner("Searching GOV.UK guidance..."):
            try:
                result = answer_question(question, route=ROUTES[route_label])
                answer, sources, freshness = result["answer"], result["sources"], result["freshness"]
            except Exception as error:
                answer, sources, freshness = f"Sorry, something went wrong: {error}", [], ""
        st.markdown(answer)
        show_sources(sources, freshness)

    st.session_state.messages.append(
        {"role": "assistant", "content": answer, "sources": sources, "freshness": freshness}
    )


def updates_page():
    st.title("📅 Recent GOV.UK changes")
    st.caption("Tracked every week from the GOV.UK Content API.")
    if not CHANGELOG.exists():
        st.warning("No change log yet. Run:  python -m src.check_updates")
        return

    log = pd.read_csv(CHANGELOG).fillna("")
    route = ROUTES[st.selectbox("Visa", list(ROUTES))]
    if route:
        log = log[log["route"].isin([route, "general"])]
    count = st.slider("Number of changes to show", 10, 100, 30)

    for row in log.sort_values("date", ascending=False).head(count).itertuples():
        st.markdown(f"**{nice_date(row.date)}** · [{row.page_title}]({row.url})  \n{row.note}")


# ---------- Pick a page ----------
page = st.sidebar.radio("Go to", ["Chat", "Updates"])
if page == "Chat":
    chat_page()
else:
    updates_page()