import streamlit as st

from frontend import api_client
from frontend.components import STATUS_ICON, empty_state, explain


def render() -> None:
    st.title("Internship Intelligence")
    st.caption("Extracts required and preferred skills from an internship description and compares them with your saved skill evidence.")
    with st.form("intern_form"):
        c1, c2 = st.columns(2)
        title = c1.text_input("Internship title")
        company = c2.text_input("Company")
        desc = st.text_area("Internship description *", height=240, placeholder="Paste the full description, including requirements")
        go = st.form_submit_button("Analyse internship", type="primary")
    if go:
        if len(desc.strip()) < 40:
            st.warning("Paste the full internship description (at least a few sentences).")
        else:
            with st.spinner("Analysing..."):
                try:
                    st.session_state["intern_report"] = api_client.analyze_internship({"description": desc, "title": title, "company": company})
                    st.success("Internship analysed and saved. It now feeds skill verification, gap analysis, readiness and the roadmap.")
                except api_client.ApiError as exc:
                    st.error(str(exc))
    r = st.session_state.get("intern_report")
    if r:
        _show(r)
    st.subheader("Saved internship analyses")
    try:
        rows = api_client.list_analyses("internship", 20)
    except api_client.ApiError as exc:
        st.error(str(exc))
        return
    if rows:
        st.dataframe([{"ID": x["id"], "Internship": x["title"], "Match %": x["score"], "Saved": x["created_at"]} for x in rows], width="stretch", hide_index=True)
    else:
        empty_state("No internships analysed yet.", "Analyse two or three postings to see which skills employers ask for most.")


def _show(r: dict) -> None:
    c1, c2, c3 = st.columns(3)
    c1.metric("Required skills found", len(r["required_skills"]))
    c2.metric("Preferred skills found", len(r["preferred_skills"]))
    c3.metric("Your match", "Unavailable" if r["match_percent"] is None else f"{r['match_percent']:g}%")
    if r["likely_role"]:
        st.write(f"Closest role profile: **{r['likely_role']}**")
    st.markdown("**Required:** " + (", ".join(r["required_skills"]) or "none recognised"))
    st.markdown("**Preferred:** " + (", ".join(r["preferred_skills"]) or "none recognised"))
    for n in r["experience_notes"]:
        st.info(n)
    if r["match_percent"] is None:
        st.info(r["match_source"])
    else:
        st.caption(f"Skill status source: {r['match_source']}")
        st.dataframe([{"Skill": m["skill"], "Type": m["kind"], "Your status": f"{STATUS_ICON[m['status']]} {m['status']}"} for m in r["matches"]],
                     width="stretch", hide_index=True)
    explain("Match %", r["method"])
