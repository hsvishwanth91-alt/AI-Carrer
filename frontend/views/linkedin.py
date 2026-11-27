import plotly.graph_objects as go
import streamlit as st

from frontend import api_client
from frontend.components import AMBER, BRICK, INK, TEAL

STATUS_COLOR = {"Strong": TEAL, "Partial": AMBER, "Weak": BRICK, "Missing": "#b9c5c3"}


def render() -> None:
    st.title("LinkedIn Profile Analyzer")
    st.caption("Paste your profile text or upload the PDF you export from LinkedIn. LinkedIn is never accessed or scraped.")
    mode = st.radio("How do you want to provide your profile?", ["Fill in sections", "Paste whole profile", "Upload PDF export"],
                    horizontal=True)
    role = st.text_input("Target role (optional)", placeholder="e.g. Data Analyst Intern")
    url = st.text_input("LinkedIn URL (optional, reference only, not opened)")
    use_ai = st.checkbox("Use AI to draft the rewritten About section", value=True)
    payload: dict = {"target_role": role, "linkedin_url": url, "use_ai": use_ai}
    pdf = None
    if mode == "Fill in sections":
        payload["headline"] = st.text_input("Headline")
        payload["about"] = st.text_area("About", height=140)
        payload["skills"] = st.text_area("Skills (comma or line separated)", height=80)
        payload["experience"] = st.text_area("Experience", height=140)
        payload["projects"] = st.text_area("Projects", height=140)
        payload["education"] = st.text_area("Education", height=80)
        payload["certifications"] = st.text_area("Certifications", height=80)
    elif mode == "Paste whole profile":
        payload["profile_text"] = st.text_area("Profile text", height=320, help="Include headings such as About, Experience, Education, Skills.")
    else:
        pdf = st.file_uploader("LinkedIn PDF export", type=["pdf"])
        st.caption("On LinkedIn: your profile > Resources > Save to PDF. The file is read in memory and not stored.")
    if st.button("Analyze profile", type="primary"):
        with st.spinner("Analysing..."):
            try:
                if mode == "Upload PDF export":
                    if pdf is None:
                        st.warning("Choose a PDF first.")
                        return
                    res = api_client.analyze_linkedin_pdf(pdf.name, pdf.getvalue(), role, use_ai)
                else:
                    res = api_client.analyze_linkedin(payload)
                st.session_state["li_report"] = res
            except api_client.ApiError as exc:
                st.session_state.pop("li_report", None)
                st.error(str(exc))
    r = st.session_state.get("li_report")
    if r:
        _show(r)


def _show(r: dict) -> None:
    c1, c2 = st.columns([1, 2])
    with c1:
        fig = go.Figure(go.Indicator(mode="gauge+number", value=r["quality_score"], number={"suffix": "/100"},
                                     gauge={"axis": {"range": [0, 100]}, "bar": {"color": TEAL}}))
        fig.update_layout(height=220, margin=dict(l=10, r=10, t=20, b=0), font=dict(color=INK))
        st.plotly_chart(fig, width="stretch")
        st.markdown(f"### {r['score_label']}")
    with c2:
        fig = go.Figure(go.Bar(x=[c["points"] for c in r["criteria"]], y=[c["section"] for c in r["criteria"]], orientation="h",
                               marker_color=[STATUS_COLOR[c["status"]] for c in r["criteria"]],
                               text=[f"{c['points']}/{c['max_points']}" for c in r["criteria"]], textposition="outside"))
        fig.update_layout(height=280, margin=dict(l=0, r=30, t=10, b=0), yaxis=dict(autorange="reversed"), font=dict(color=INK),
                          xaxis_title="Points earned")
        st.plotly_chart(fig, width="stretch")
    st.caption(r["scoring_method"])
    for n in r["input_notes"]:
        st.info(n)

    st.subheader("Why this score")
    for c in r["criteria"]:
        with st.expander(f"{c['section']}: {c['points']}/{c['max_points']} ({c['status']})"):
            st.write(c["reason"])
            for m in c["met"]:
                st.markdown(f"- Met: {m}")
            for m in c["missing"]:
                st.markdown(f"- Missing: {m}")

    if r["missing_sections"]:
        st.warning("Missing sections: " + ", ".join(r["missing_sections"]))
    a, b = st.columns(2)
    with a:
        st.subheader("Headline suggestions")
        for h in r["headline_suggestions"]:
            st.markdown(f"- {h}")
        st.subheader("Skills to highlight")
        st.write(", ".join(r["skills_to_highlight"]) or "No technical skills detected. Add the tools you use.")
    with b:
        st.subheader("Rewritten About")
        st.caption(f"Source: {r['rewritten_about_source']}. Replace [bracketed] parts and check accuracy.")
        st.text_area("About draft", r["rewritten_about"], height=220, label_visibility="collapsed")
        st.caption(r["ai_status"])
    if r["project_improvements"]:
        st.subheader("Project description improvements")
        for p in r["project_improvements"]:
            with st.expander(p["project"]):
                st.markdown("**Issues:** " + "; ".join(p["issues"]))
                for s in p["suggestions"]:
                    st.markdown(f"- {s}")
                st.caption("Template: " + p["template"])
    st.subheader("Internship-focused recommendations")
    for x in r["internship_recommendations"]:
        st.markdown(f"- {x}")
    st.caption("Internship keywords found: " + (", ".join(r["internship_keywords_found"]) or "none"))
    with st.expander("Limitations"):
        for l in r["limitations"]:
            st.markdown(f"- {l}")
