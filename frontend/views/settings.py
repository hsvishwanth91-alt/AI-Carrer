import streamlit as st

from frontend import api_client
from frontend.components import pill


def render() -> None:
    st.title("System status")
    try:
        health = api_client.get_health()
        ai = api_client.get_ai_status()
    except api_client.ApiError as exc:
        st.error(str(exc))
        return

    st.markdown("**Backend** " + pill("running", True) + f" &nbsp; version {health['version']}", unsafe_allow_html=True)
    st.markdown("**Database** " + pill("connected" if health["database_ok"] else "error", health["database_ok"]),
                unsafe_allow_html=True)
    st.markdown(f"**AI provider** ({ai['provider']}, model {ai['model'] or 'n/a'}) "
                + pill("key set" if ai["configured"] else "key missing", ai["configured"]), unsafe_allow_html=True)
    st.markdown("**GitHub token** " + pill("set" if ai["github_token_configured"] else "not set (optional)",
                                           ai["github_token_configured"]), unsafe_allow_html=True)

    st.divider()
    st.subheader("Test the AI connection")
    st.write("Step 1 checks that the configured model exists on OpenRouter (free, uses no tokens). Step 2 sends one short real request.")
    if st.button("Check model on OpenRouter"):
        with st.spinner("Reading the OpenRouter model catalogue..."):
            try:
                m = api_client.ai_model_check()
                if m["available"]:
                    st.success(f"Model `{m['model']}` is available ({'free' if m['free'] else 'paid'}; context {m.get('context_length') or 'n/a'} tokens).")
                else:
                    st.error(f"Model `{m['model']}` was not found in the catalogue. Set OPENROUTER_MODEL to a valid id from openrouter.ai/models." + (f" Similar: {', '.join(m['similar'])}" if m["similar"] else ""))
            except api_client.ApiError as exc:
                st.error(str(exc))
    if st.button("Send a test request"):
        with st.spinner("Contacting the model..."):
            try:
                r = api_client.ping_ai()
                st.success(f"{r['provider']} / {r['model']} replied in {r['latency_ms']} ms: {r['reply']}")
            except api_client.ApiError as exc:
                st.error(str(exc))

    st.divider()
    st.subheader("Local data")
    st.write("Reports, skill evidence, interview answers and roadmaps are stored only in this app's local database. Uploaded PDFs are read in memory and are not stored.")
    confirm_delete = st.checkbox("I understand this permanently deletes all saved local data.", key="confirm_delete_all_data")
    if st.button("Delete all local data", type="secondary", disabled=not confirm_delete):
        try:
            deleted = api_client.delete_all_local_data()["deleted"]
            st.success(f"Deleted saved local data: {sum(deleted.values())} record(s).")
        except api_client.ApiError as exc:
            st.error(str(exc))
