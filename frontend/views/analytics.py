import plotly.graph_objects as go
import streamlit as st

from frontend import api_client
from frontend.components import AMBER, BRICK, INK, STATUS_ICON, TEAL, gauge, score_color


def _chart(fig, h=300):
    fig.update_layout(height=h, margin=dict(l=0, r=10, t=30, b=0), font=dict(color=INK), plot_bgcolor="rgba(0,0,0,0)")
    st.plotly_chart(fig, width="stretch")


def _none(msg: str) -> None:
    st.info(f"**No data yet.** {msg}")


def render() -> None:
    st.title("Career Analytics")
    st.caption("Every number comes from your saved analyses. Sections without data show an empty state, never placeholder values.")
    try:
        o = api_client.analytics_overview()
    except api_client.ApiError as exc:
        st.error(str(exc))
        return
    c = st.columns(4)
    c[0].metric("Modules with data", f"{o['modules_with_data']} of {o['modules_total']}")
    c[1].metric("Resume score", "-" if not o["resume"]["available"] else o["resume"]["score"])
    c[2].metric("Interview average", "-" if not o["interview"]["available"] else f"{o['interview']['average']:g}")
    c[3].metric("Roadmap complete", "-" if not o["roadmap"]["available"] else f"{o['roadmap']['percent']}%")
    tabs = st.tabs(["Resume & skills", "Internships & scams", "GitHub & LinkedIn", "Interview", "Readiness", "Roadmap"])
    with tabs[0]:
        _resume_skills(o)
    with tabs[1]:
        _internship_scam(o)
    with tabs[2]:
        _github_linkedin(o)
    with tabs[3]:
        _interview(o)
    with tabs[4]:
        _readiness(o)
    with tabs[5]:
        _roadmap(o)


def _resume_skills(o):
    r, s = o["resume"], o["skills"]
    st.subheader("Resume Intelligence")
    if not r["available"]:
        _none("Analyse a resume in Resume Intelligence.")
    else:
        a, b = st.columns([1, 2])
        a.plotly_chart(gauge(r["score"], "Resume score"), width="stretch")
        with b:
            fig = go.Figure(go.Bar(x=[x["points"] / x["max_points"] * 100 for x in r["criteria"]], y=[x["section"] for x in r["criteria"]], orientation="h",
                                   marker_color=[score_color(x["points"] / x["max_points"] * 100) for x in r["criteria"]]))
            fig.update_layout(xaxis=dict(range=[0, 100], title="% of section points"), yaxis=dict(autorange="reversed"))
            _chart(fig, 300)
        st.write("**Identified skills:** " + (", ".join(r["skills"]) or "none"))
        st.write("**Missing resume sections:** " + (", ".join(r["missing_sections"]) or "none"))
    st.subheader("Skill Verification")
    if not s["available"]:
        _none("Run Skill Verification.")
        return
    st.caption(f"Target role: {s['target_role']}  ·  requirement coverage: {s['coverage_percent']}%")
    cols = st.columns(4)
    for col, k in zip(cols, ("demonstrated", "partial", "claimed", "missing")):
        col.metric(f"{STATUS_ICON[k]} {k.title()}", s["counts"][k])
        col.caption(", ".join(s["groups"][k][:12]) or "-")


def _internship_scam(o):
    i, sc = o["internship"], o["scam"]
    st.subheader("Internship Intelligence")
    if not i["available"]:
        _none("Analyse internship descriptions in Internship Intelligence.")
    else:
        st.metric("Internship descriptions analysed", i["count"], f"avg match {i['average_match']}%" if i["average_match"] is not None else None, delta_color="off")
        top = i["top_skills"][::-1]
        fig = go.Figure(go.Bar(x=[t["count"] for t in top], y=[t["skill"] for t in top], orientation="h", marker_color=TEAL))
        fig.update_layout(xaxis_title="Postings requiring the skill")
        _chart(fig, max(220, 26 * len(top)))
        st.dataframe([{"Internship": p["title"], "Company": p["company"], "Match %": p["match_percent"], "Missing required": ", ".join(p["missing"]) or "-"} for p in i["postings"]],
                     width="stretch", hide_index=True)
    st.subheader("Job Scam Detection")
    if not sc["available"]:
        _none("Check a job posting in the Job Scam Detector.")
        return
    cats = sc["by_category"]
    fig = go.Figure(go.Bar(x=list(cats), y=list(cats.values()), marker_color=[TEAL, AMBER, BRICK]))
    fig.update_layout(yaxis_title="Job descriptions")
    a, b = st.columns([1, 2])
    a.metric("Job descriptions analysed", sc["count"])
    with b:
        _chart(fig, 240)
    st.dataframe([{"ID": r["id"], "Report": r["title"], "Risk score": r["score"], "Category": r["category"], "Date": r["created_at"]} for r in sc["reports"]], width="stretch", hide_index=True)


def _github_linkedin(o):
    g, l = o["github"], o["linkedin"]
    st.subheader("GitHub Intelligence")
    if not g["available"]:
        _none("Analyse a profile in the GitHub Analyzer.")
    else:
        st.write(f"Profile: **@{g['username']}**")
        sc = {k: v for k, v in g["indicator_scores"].items() if v is not None}
        if sc:
            _chart(go.Figure(go.Bar(x=list(sc), y=list(sc.values()), marker_color=TEAL)), 240)
        st.write(g["documentation_assessment"])
        a, b = st.columns(2)
        a.markdown("**Weaknesses / observations**\n" + "\n".join(f"- {x}" for x in g["weaknesses"][:5]))
        b.markdown("**Improvement recommendations**\n" + "\n".join(f"- {x}" for x in g["recommendations"][:5]))
    st.subheader("LinkedIn Intelligence")
    if not l["available"]:
        _none("Analyse a profile in the LinkedIn Analyzer.")
        return
    a, b = st.columns([1, 2])
    a.plotly_chart(gauge(l["score"], "Profile quality"), width="stretch")
    with b:
        st.write("**Missing sections:** " + (", ".join(l["missing_sections"]) or "none"))
        if len(l["history"]) >= 2:
            fig = go.Figure(go.Scatter(x=[h["created_at"] for h in l["history"]], y=[h["score"] for h in l["history"]], mode="lines+markers", line_color=TEAL))
            fig.update_layout(yaxis=dict(range=[0, 100], title="Quality score"))
            _chart(fig, 220)
            st.caption(f"Improvement since first analysis: {l['change']:+g} points")
        else:
            st.caption("Analyse your profile again after improving it to see progress over time.")


def _interview(o):
    i = o["interview"]
    if not i["available"]:
        _none("Answer questions in the Adaptive Interviewer.")
        return
    a, b, c = st.columns(3)
    a.metric("Average evaluation score", f"{i['average']:g}/100")
    b.metric("Answers evaluated", i["answers"])
    c.metric("Change (2nd half vs 1st)", "-" if i["change"] is None else f"{i['change']:+g}")
    fig = go.Figure(go.Scatter(x=[s["n"] for s in i["series"]], y=[s["score"] for s in i["series"]], mode="lines+markers", line_color=TEAL,
                               text=[s["topic"] for s in i["series"]]))
    fig.update_layout(xaxis_title="Answer number", yaxis=dict(range=[0, 100], title="Score"), title="Improvement over time")
    _chart(fig)
    fig = go.Figure(go.Bar(x=[t["average"] for t in i["topics"]], y=[t["topic"] for t in i["topics"]], orientation="h", marker_color=[score_color(t["average"]) for t in i["topics"]]))
    fig.update_layout(xaxis=dict(range=[0, 100], title="Average score"), title="Topic-wise performance")
    _chart(fig, max(200, 40 * len(i["topics"])))


def _readiness(o):
    r = o["readiness"]
    if not r["available"]:
        _none("Run the Readiness Simulator.")
        return
    a, b = st.columns([1, 2])
    if r["overall"] is None:
        a.metric("Overall readiness", "Unavailable")
        a.caption(r["band"])
    else:
        a.plotly_chart(gauge(r["overall"], "Overall readiness"), width="stretch")
    with b:
        st.dataframe([{"Stage": f"{s['key']}: {s['name']}", "Score": "unavailable" if s["score"] is None else f'{s["score"]:g}', "Confidence": s["confidence"]} for s in r["stages"]],
                     width="stretch", hide_index=True)
    st.markdown("**Most important improvement areas**\n" + "\n".join(f"- {x}" for x in r["improvement_areas"]))
    if len(r["history"]) >= 2:
        fig = go.Figure(go.Scatter(x=[h["created_at"] for h in r["history"]], y=[h["score"] for h in r["history"]], mode="lines+markers", line_color=TEAL))
        fig.update_layout(yaxis=dict(range=[0, 100]), title="Readiness over time")
        _chart(fig, 240)


def _roadmap(o):
    r = o["roadmap"]
    if not r["available"]:
        _none("Generate a roadmap in Career Roadmap.")
        return
    a, b, c = st.columns(3)
    a.metric("Completed tasks", r["done"])
    b.metric("Pending tasks", r["pending"] + r["in_progress"])
    c.metric("Overall completion", f"{r['percent']}%")
    st.progress(r["percent"] / 100)
    fig = go.Figure(go.Bar(x=[f"Week {w['week']}" for w in r["weekly"]], y=[w["percent"] for w in r["weekly"]], marker_color=TEAL))
    fig.update_layout(yaxis=dict(range=[0, 100], title="% complete"), title="Weekly progress")
    _chart(fig, 260)
    with st.expander("Pending tasks"):
        st.dataframe(r["pending_tasks"], width="stretch", hide_index=True)
