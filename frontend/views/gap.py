import plotly.graph_objects as go
import streamlit as st

from frontend import api_client
from frontend.components import INK, PRIORITY_ICON, STATUS_ICON, TEAL, empty_state, explain, role_input


def render() -> None:
    st.title("Career Gap Analysis")
    st.caption("Ranks the skills your target role (and your saved internships) need that you do not yet demonstrate.")
    role = role_input("gap_role")
    if st.button("Analyse gaps", type="primary", disabled=not role):
        with st.spinner("Ranking gaps..."):
            try:
                st.session_state["gap_report"] = api_client.analyze_gap({"target_role": role})
                st.success("Gap analysis saved.")
            except api_client.ApiError as exc:
                st.warning(str(exc))
    r = st.session_state.get("gap_report")
    if not r:
        empty_state("No gap analysis yet.", "Analyse your resume (and ideally run Skill Verification) first.")
        return
    c1, c2, c3 = st.columns(3)
    c1.metric("Requirement coverage", "n/a" if r["coverage_percent"] is None else f"{r['coverage_percent']:g}%")
    c2.metric("Gaps found", len(r["gaps"]))
    c3.metric("Internships considered", r["internships_considered"])
    st.caption(f"Skill status source: {r['status_source']}")
    explain("Priority", r["method"])
    if r["gaps"]:
        top = r["gaps"][:12][::-1]
        fig = go.Figure(go.Bar(x=[g["priority_score"] for g in top], y=[g["skill"] for g in top], orientation="h", marker_color=TEAL))
        fig.update_layout(height=max(220, 28 * len(top)), margin=dict(l=0, r=10, t=10, b=0), xaxis_title="Priority score", font=dict(color=INK))
        st.plotly_chart(fig, width="stretch")
        for g in r["gaps"]:
            with st.expander(f"{PRIORITY_ICON[g['priority']]} {g['priority']}: {g['skill']}  ({STATUS_ICON[g['status']]} {g['status']})"):
                st.write(g["reason"])
                st.markdown(f"**What to do:** {g['action']}")
    else:
        st.success("No gaps: every required skill is demonstrated.")
    if r["strengths"]:
        st.write("**Demonstrated:** " + ", ".join(r["strengths"]))
