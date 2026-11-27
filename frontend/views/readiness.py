import streamlit as st

from frontend import api_client
from frontend.components import empty_state, gauge, role_input

STAGE_HELP = {"A": "Resume vs the role/internship requirements", "B": "Your answers in a technical assessment",
              "C": "Project descriptions and GitHub evidence", "D": "Practice interview answers"}


def render() -> None:
    st.title("Internship Readiness Simulator")
    st.caption("Simulates four screening stages from your saved data. Missing data is shown as unavailable and excluded; it is never guessed. "
               "This is an estimate of preparation, not a prediction of selection.")
    role = role_input("ready_role")
    try:
        postings = api_client.list_analyses("internship", 50)
    except api_client.ApiError as exc:
        st.error(str(exc))
        return
    labels = {None: "No specific internship (use the role profile)", **{p["id"]: f"{p['title']} (#{p['id']})" for p in postings}}
    iid = st.selectbox("Simulate against internship", list(labels), format_func=labels.get)
    if st.button("Run simulation", type="primary", disabled=not role):
        with st.spinner("Scoring each stage..."):
            try:
                st.session_state["ready_report"] = api_client.simulate_readiness({"target_role": role, "internship_id": iid})
                st.success("Simulation saved.")
            except api_client.ApiError as exc:
                st.error(str(exc))
    r = st.session_state.get("ready_report")
    if not r:
        empty_state("No simulation run yet.", "Click Run simulation. The more you have analysed (resume, interview practice, GitHub, LinkedIn), the more stages can be scored.")
        return
    _show(r)


def _show(r: dict) -> None:
    left, right = st.columns([1, 2])
    with left:
        if r["overall_score"] is None:
            st.metric("Overall readiness", "Unavailable")
        else:
            st.plotly_chart(gauge(r["overall_score"], "Overall readiness"), width="stretch")
        st.markdown(f"### {r['overall_band']}")
    with right:
        st.markdown("**How the overall score is calculated**")
        st.code(r["overall_calculation"], language=None)
        st.caption(f"Requirements used: {r['requirement_source']}")
        st.warning(r["disclaimer"])
    st.subheader("Stage scores")
    cols = st.columns(4)
    for col, s in zip(cols, r["stages"]):
        with col:
            st.metric(f"Stage {s['key']}: {s['name']}", "Unavailable" if s["score"] is None else f"{s['score']:g}/100", f"weight {s['weight']}" + (f", confidence {s['confidence']}" if s["available"] else ""), delta_color="off")
            st.caption(STAGE_HELP[s["key"]])
    for s in r["stages"]:
        with st.expander(f"Stage {s['key']} details: {s['name']}"):
            st.code(s["calculation"], language=None)
            if s["components"]:
                st.dataframe([{"Component": c["name"], "Weight": c["weight"], "Score": "unavailable" if c["score"] is None else f'{c["score"]:g}', "Why": c["explanation"]} for c in s["components"]],
                             width="stretch", hide_index=True)
            for n in s["notes"]:
                st.markdown(f"- {n}")
            if s["missing_evidence"]:
                st.markdown("**Missing evidence:** " + "; ".join(s["missing_evidence"]))
    a, b = st.columns(2)
    with a:
        st.subheader("Strong areas")
        for x in r["strong_areas"] or ["None scored 75 or above yet."]:
            st.markdown(f"- {x}")
    with b:
        st.subheader("Weak areas")
        for x in r["weak_areas"] or ["None below 50."]:
            st.markdown(f"- {x}")
    st.subheader("Critical skill gaps")
    if r["critical_gaps"]:
        st.dataframe([{"Skill": g["skill"], "Status": g["status"], "Importance": g["importance"]} for g in r["critical_gaps"]], width="stretch", hide_index=True)
    else:
        st.write("None identified (or no skill data available yet).")
    st.subheader("Recommended next steps")
    for i, x in enumerate(r["next_steps"] or ["No further steps; re-run after new work."], 1):
        st.markdown(f"{i}. {x}")
    st.subheader("Personalised improvement plan")
    for p in r["improvement_plan"]:
        with st.container(border=True):
            st.markdown(f"**{p['timeframe']}: {p['focus']}**")
            for x in p["actions"]:
                st.markdown(f"- {x}")
    st.subheader("Data used")
    st.dataframe([{"Source": d["source"], "Available": "yes" if d["available"] else "no"} for d in r["data_sources"]], width="stretch", hide_index=True)
