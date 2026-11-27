import plotly.graph_objects as go
import streamlit as st

from frontend import api_client
from frontend.components import INK, TEAL


def render() -> None:
    st.title("GitHub Profile Analyzer")
    st.caption("Uses the official GitHub API on public data only. No token is needed for basic analysis.")
    with st.form("gh_form"):
        user = st.text_input("GitHub username or profile URL *", placeholder="octocat or https://github.com/octocat")
        repo = st.text_input("Repository URL for a detailed review (optional)", placeholder="https://github.com/octocat/hello-world")
        use_ai = st.checkbox("Add a short AI summary", value=True)
        go_btn = st.form_submit_button("Analyze profile", type="primary")
    if go_btn:
        if not user.strip() and not repo.strip():
            st.warning("Enter a username or profile URL.")
        else:
            with st.spinner("Fetching public data from GitHub..."):
                try:
                    st.session_state["gh_report"] = api_client.analyze_github(
                        {"username": user, "repo_url": repo, "use_ai_summary": use_ai})
                except api_client.ApiError as exc:
                    st.session_state.pop("gh_report", None)
                    st.error(str(exc))
    r = st.session_state.get("gh_report")
    if r:
        _show(r)


def _show(r: dict) -> None:
    p, s = r["profile"], r["summary"]
    st.subheader(f"@{r['username']}" + (f" ({p['name']})" if p.get("name") else ""))
    st.write(p.get("bio") or "_No bio on the profile._")
    c = st.columns(4)
    c[0].metric("Public repos", p.get("public_repos", 0))
    c[1].metric("Original / forked", f"{s['original_repos']} / {s['forked_repos']}")
    c[2].metric("Followers", p.get("followers", 0))
    c[3].metric("Languages", len(s["languages"]))
    st.caption("Counts are context only. They are not a measure of ability.")
    if r.get("ai_summary"):
        st.info(r["ai_summary"])

    left, right = st.columns(2)
    with left:
        st.subheader("Profile indicators")
        sc = {k.title(): v for k, v in r["indicator_scores"].items() if v is not None}
        if sc:
            fig = go.Figure(go.Bar(x=list(sc.values()), y=list(sc.keys()), orientation="h", marker_color=TEAL))
            fig.update_layout(height=250, margin=dict(l=0, r=10, t=10, b=0), xaxis=dict(range=[0, 100]), font=dict(color=INK))
            st.plotly_chart(fig, width="stretch")
        st.caption(r["indicator_notes"])
    with right:
        st.subheader("Languages (repos per language)")
        if s["languages"]:
            fig = go.Figure(go.Pie(labels=list(s["languages"]), values=list(s["languages"].values()), hole=0.5))
            fig.update_layout(height=250, margin=dict(l=0, r=0, t=10, b=0))
            st.plotly_chart(fig, width="stretch")
        else:
            st.write("No languages detected.")
        st.write(r["diversity_analysis"])

    st.subheader("Strongest repositories")
    st.dataframe([{"Repository": c["name"], "Language": c["language"], "README": c["readme_level"] or "not checked",
                   "Maintenance": c["maintenance"], "Strength score": c["strength_score"],
                   "Why": ", ".join(c["strengths"]) or "-"} for c in r["strongest_repositories"]],
                 width="stretch", hide_index=True)
    st.write(r["documentation_assessment"])

    a, b = st.columns(2)
    with a:
        st.subheader("Strengths")
        for x in r["strengths"] or ["None identified from the retrieved data."]:
            st.markdown(f"- {x}")
        st.subheader("Skill observations")
        for x in r["skill_observations"]:
            st.markdown(f"- {x}")
    with b:
        st.subheader("Weaknesses")
        for x in r["weaknesses"] or ["None identified from the retrieved data."]:
            st.markdown(f"- {x}")
        st.subheader("Recommendations")
        for x in r["recommendations"]:
            st.markdown(f"- {x}")
    st.subheader("Internship-readiness observations")
    for x in r["internship_readiness"]:
        st.markdown(f"- {x}")

    if r.get("repo_detail"):
        d = r["repo_detail"]
        st.subheader(f"Repository detail: {d['name']}")
        if not d.get("available"):
            st.warning(d.get("reason", "Not available."))
        else:
            st.write(d.get("description") or "_No description._")
            m = d["maintenance"]
            st.markdown(f"**Maintenance:** {m['status']}  |  **README:** {d['readme']['level']} ({d['readme']['score']}/100)  |  "
                        f"**Stars/forks:** {d['stars']}/{d['forks']}  |  **Open issues:** {d['open_issues']}")
            st_ = d["structure"]
            if st_["retrieved"]:
                st.markdown("**Found:** " + (", ".join(st_["found"]) or "none"))
                st.markdown("**Not found at top level:** " + (", ".join(st_["missing"]) or "none"))
            cm = d["commits"]
            if cm.get("weekly_series"):
                fig = go.Figure(go.Bar(y=cm["weekly_series"], marker_color=TEAL))
                fig.update_layout(height=200, margin=dict(l=0, r=0, t=10, b=0), xaxis_title="Week (oldest to newest)", yaxis_title="Commits")
                st.plotly_chart(fig, width="stretch")
            if cm.get("sample_messages"):
                st.markdown("**Recent commit messages:**")
                for msg in cm["sample_messages"]:
                    st.markdown(f"- {msg}")
            st.caption(d["commit_caveat"])

    st.subheader("What was retrieved and what was not")
    da = r["data_access"]
    x, y = st.columns(2)
    with x:
        st.markdown("**Retrieved**")
        for i in da["retrieved"]:
            st.markdown(f"- {i}")
    with y:
        st.markdown("**Not retrieved**")
        for i in da["not_retrieved"] or ["Nothing else was requested or missing."]:
            st.markdown(f"- {i}")
    st.caption(f"API calls: {da['api_calls']} | Rate limit remaining: {da['rate_limit_remaining']} | "
               f"{'Authenticated' if da['authenticated'] else 'Unauthenticated (60 requests/hour)'}")
    with st.expander("Limitations"):
        for l in r["limitations"]:
            st.markdown(f"- {l}")
