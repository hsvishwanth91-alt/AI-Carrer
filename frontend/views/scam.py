import plotly.graph_objects as go
import streamlit as st

from frontend import api_client
from frontend.components import AMBER, BRICK, INK, TEAL

COLORS = {"Low": TEAL, "Medium": AMBER, "High": BRICK}


def render() -> None:
    st.title("Job Scam Detector")
    st.caption("Checks the text of a posting for risk indicators. It never opens links and never labels a company fraudulent.")
    with st.form("scam_form"):
        desc = st.text_area("Job or internship description *", height=220, placeholder="Paste the full posting or message here")
        c1, c2 = st.columns(2)
        company = c1.text_input("Company name")
        contact = c2.text_input("Recruiter email or contact details")
        url = st.text_input("Application URL (optional, will not be opened)")
        use_ai = st.checkbox("Add a plain-language AI summary (does not change the score)", value=True)
        go_btn = st.form_submit_button("Assess risk", type="primary")
    if go_btn:
        if len(desc.strip()) < 20:
            st.warning("Paste at least a couple of sentences of the job description.")
        else:
            with st.spinner("Analysing..."):
                try:
                    st.session_state["scam_report"] = api_client.analyze_scam({
                        "job_description": desc, "company_name": company, "recruiter_contact": contact,
                        "application_url": url, "use_ai_summary": use_ai})
                except api_client.ApiError as exc:
                    st.session_state.pop("scam_report", None)
                    st.error(str(exc))
    r = st.session_state.get("scam_report")
    if r:
        _show(r)


def _show(r: dict) -> None:
    color = COLORS[r["risk_category"]]
    left, right = st.columns([1, 2])
    with left:
        fig = go.Figure(go.Indicator(mode="gauge+number", value=r["risk_score"], number={"suffix": "/100"},
                                     gauge={"axis": {"range": [0, 100]}, "bar": {"color": color},
                                            "steps": [{"range": [0, 30], "color": "#e3f1ee"}, {"range": [30, 60], "color": "#f6ebcf"},
                                                      {"range": [60, 100], "color": "#f2d9d3"}]}))
        fig.update_layout(height=230, margin=dict(l=10, r=10, t=20, b=0), font=dict(color=INK))
        st.plotly_chart(fig, width="stretch")
        st.markdown(f"### {r['risk_category']} risk")
    with right:
        st.subheader("Final assessment")
        st.write(r["final_assessment"])
        st.warning(r["disclaimer"])
    if r.get("ai_summary"):
        st.info("**AI summary** (wording only, score unchanged): " + r["ai_summary"])
    st.caption("AI summary: " + r["ai_summary_status"])

    st.subheader("Suspicious signals detected")
    if not r["signals"]:
        st.success("No warning indicators were found in the text provided.")
    for s in r["signals"]:
        with st.expander(f"+{s['points']}  {s['title']}  ({s['category'].replace('_', ' ')})"):
            st.write(s["explanation"])
            st.markdown("**Evidence from your submission:**")
            for e in s["evidence"]:
                st.code(e, language=None)
    if r["signals"]:
        st.dataframe([{"Signal": s["title"], "Category": s["category"].replace("_", " "), "Points": s["points"]} for s in r["signals"]],
                     width="stretch", hide_index=True)
    b = r["scoring_breakdown"]
    st.caption(f"How the score is built: {b['method']} Raw points {b['raw_points']}, corroboration bonus {b['corroboration_bonus']}.")

    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Verified facts")
        st.write("None. No registry, domain or reputation lookup was performed.")
        if r["observed_details"]:
            st.markdown("**Details read from your input (not verified):**")
            for d in r["observed_details"]:
                st.markdown(f"- {d}")
        for n in r["unverified_notes"]:
            st.markdown(f"- {n}")
    with c2:
        st.subheader("Uncertainty")
        for u in r["uncertainty"]:
            st.markdown(f"- {u}")
    st.subheader("Recommended verification steps")
    for i, step in enumerate(r["verification_steps"], 1):
        st.markdown(f"{i}. {step}")
