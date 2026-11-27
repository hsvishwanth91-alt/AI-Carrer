import streamlit as st

from frontend import api_client
from frontend.components import explain, role_input


def render() -> None:
    st.title("Resume Intelligence")
    st.caption("Scores your resume against a fixed 100-point rubric. Contact details are reduced to yes/no flags and not stored; PDFs are not saved.")
    role = role_input("resume_role", "Target role (optional)")
    use_ai = st.checkbox("Add AI wording suggestions (does not change the score)", value=True)
    tab_text, tab_pdf = st.tabs(["Paste text", "Upload PDF"])
    result = None
    with tab_text:
        text = st.text_area("Resume text", height=260, placeholder="Paste your full resume text here")
        if st.button("Analyse pasted text", type="primary"):
            if len(text.strip()) < 80:
                st.warning("Paste your full resume (at least a few lines).")
            else:
                with st.spinner("Analysing resume..."):
                    result = _call(lambda: api_client.analyze_resume({"resume_text": text, "target_role": role, "use_ai": use_ai}))
    with tab_pdf:
        f = st.file_uploader("PDF resume", type=["pdf"])
        if st.button("Analyse PDF", type="primary", disabled=f is None):
            with st.spinner("Reading and analysing the PDF..."):
                result = _call(lambda: api_client.analyze_resume_pdf(f.name, f.getvalue(), role, use_ai))
    if result:
        st.session_state["resume_report"] = result
        st.success(f"Resume analysed and saved (score {result['resume_score']}/100).")
    r = st.session_state.get("resume_report")
    if r:
        _show(r)
    else:
        st.info("**No resume analysed yet.** Paste text or upload a PDF above. Skill Verification, Readiness and the Roadmap all build on this.")


def _call(fn):
    try:
        return fn()
    except api_client.ApiError as exc:
        st.error(str(exc))


def _show(r: dict) -> None:
    c1, c2, c3 = st.columns(3)
    c1.metric("Resume score", f"{r['resume_score']}/100", r["score_label"], delta_color="off")
    c2.metric("Skills identified", len(r["skills"]))
    c3.metric("Projects detected", len(r["projects"]))
    st.progress(r["resume_score"] / 100)
    explain("Resume score", r["scoring_method"])
    st.subheader("Score by section")
    st.dataframe([{"Section": c["section"], "Points": f"{c['points']}/{c['max_points']}", "Status": c["status"],
                   "Met": "; ".join(c["met"]) or "-", "Missing": "; ".join(c["missing"]) or "-"} for c in r["criteria"]],
                 width="stretch", hide_index=True)
    left, right = st.columns(2)
    with left:
        st.subheader("Missing sections")
        if r["missing_sections"]:
            for m in r["missing_sections"]:
                st.markdown(f"- {m}")
        else:
            st.success("All expected sections found.")
        st.subheader("Skills identified")
        st.write(", ".join(r["skills"]) or "None recognised")
    with right:
        st.subheader("How to improve")
        for i in r["improvements"] or ["No rubric-based improvements found."]:
            st.markdown(f"- {i}")
        if r["ai_suggestions"]:
            st.markdown("**AI suggestions**")
            for s in r["ai_suggestions"]:
                st.markdown(f"- {s}")
        st.caption(r["ai_status"])
    if r["projects"]:
        st.subheader("Projects detected")
        st.dataframe([{"Project": p["summary"], "Technologies": ", ".join(p["technologies"]) or "-", "Action verb": p["has_action_verb"],
                       "Measurable result": p["has_metric"], "Link": p["has_link"], "Quality": f"{p['quality']}/10"} for p in r["projects"]],
                     width="stretch", hide_index=True)
    for n in r["input_notes"]:
        st.warning(n)
    with st.expander("Limitations"):
        for l in r["limitations"]:
            st.markdown(f"- {l}")
