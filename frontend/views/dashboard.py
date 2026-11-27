import plotly.graph_objects as go
import streamlit as st

from frontend import api_client
from frontend.components import INK, TEAL, api_error, gauge, hero

SCORE_LABEL = {"resume": "Resume score", "internship": "Latest internship match %", "skills": "Requirement coverage %", "gap": "Coverage %",
               "scam": "Latest job risk score", "github": "GitHub indicators (avg)", "linkedin": "LinkedIn quality score",
               "interview": "Latest session average", "readiness": "Readiness score", "roadmap": "Roadmap completion %", "twin": "Twin: latest result"}
NEXT_STEP = [("resume", "Analyse your resume (Resume Intelligence)"), ("internship", "Paste an internship description (Internship Intelligence)"),
             ("skills", "Verify your skills (Skill Verification)"), ("github", "Analyse your GitHub profile"), ("linkedin", "Analyse your LinkedIn profile"),
             ("interview", "Practise an interview (Adaptive Interviewer)"), ("readiness", "Run the Readiness Simulator"),
             ("roadmap", "Generate your Career Roadmap"), ("twin", "Try a what-if scenario in the AI Career Twin")]


def render() -> None:
    hero("Career dashboard", "Everything here comes from analyses you have run. Nothing is simulated or pre-filled. Open Career Analytics for charts and detail, or the AI Career Twin to plan your next move.")
    try:
        data = api_client.get_dashboard_summary()
    except api_client.ApiError as exc:
        api_error(exc)
        return
    modules = {m["key"]: m for m in data["modules"]}
    ai = data["ai"]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Records saved", data["total_analyses"])
    c2.metric("Modules used", f"{sum(1 for m in modules.values() if m['analyses_count'])} of {len(modules)}")
    c3.metric("Readiness score", "Not yet" if data["readiness_score"] is None else f'{data["readiness_score"]:.0f}')
    c4.metric("AI provider", ai["provider"].title(), (ai["model"] or "") if ai["configured"] else "Key missing", delta_color="normal" if ai["configured"] else "inverse")
    if not ai["configured"]:
        st.warning("No OpenRouter API key found. Add OPENROUTER_API_KEY to the .env file and restart the backend to enable interview evaluation and AI wording. "
                   "Rule-based analyses (resume, skills, scam, GitHub, LinkedIn, readiness, roadmap) work without it.")

    left, right = st.columns([3, 2])
    with left:
        st.subheader("Modules")
        ordered = sorted(modules.values(), key=lambda m: (m["stage"], m["label"]), reverse=True)
        fig = go.Figure(go.Bar(x=[m["analyses_count"] for m in ordered], y=[m["label"] for m in ordered], orientation="h",
                               marker_color=[TEAL if m["analyses_count"] else "#b9c5c3" for m in ordered]))
        fig.update_layout(height=380, margin=dict(l=0, r=10, t=10, b=0), xaxis_title="Saved records", font=dict(color=INK), plot_bgcolor="rgba(0,0,0,0)")
        st.plotly_chart(fig, width="stretch")
        st.caption("Grey = not used yet.")
    with right:
        st.subheader("Internship readiness")
        if data["readiness_score"] is None:
            st.info(data["readiness_note"])
        else:
            st.plotly_chart(gauge(data["readiness_score"], ""), width="stretch")
            st.caption("An explainable estimate, not a prediction of hiring outcomes.")
        todo = [txt for key, txt in NEXT_STEP if not modules[key]["analyses_count"]]
        if todo:
            st.subheader("Suggested next steps")
            for t in todo[:4]:
                st.markdown(f"- {t}")

    st.subheader("Latest scores")
    keys = list(SCORE_LABEL)
    for row in (keys[:4], keys[4:8], keys[8:]):
        for col, k in zip(st.columns(len(row)), row):
            m = modules[k]
            col.metric(SCORE_LABEL[k], "No analysis yet" if m["latest_score"] is None else f"{m['latest_score']:.0f}",
                       f"{m['analyses_count']} record(s)" if m["analyses_count"] else None, delta_color="off")
    st.subheader("Recent analyses")
    try:
        recent = api_client.list_analyses(limit=10)
    except api_client.ApiError as exc:
        st.error(str(exc))
        return
    if recent:
        st.dataframe(recent, width="stretch", hide_index=True)
    else:
        st.write("No analyses yet. Start with Resume Intelligence; results appear here as soon as you run them.")
