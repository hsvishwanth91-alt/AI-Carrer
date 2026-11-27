import streamlit as st

from frontend import api_client
from frontend.components import empty_state, role_input

STATUS = ["todo", "in_progress", "done"]
LABEL = {"todo": "To do", "in_progress": "In progress", "done": "Done"}


def _set(task_id: int, key: str) -> None:
    try:
        api_client.roadmap_set_status(task_id, st.session_state[key])
    except api_client.ApiError as exc:
        st.session_state["rm_error"] = str(exc)


def render() -> None:
    st.title("Career Roadmap")
    st.caption("A weekly plan built from your skill gaps, difficulty matched to your assessment results. It adapts as you finish tasks.")
    try:
        d = api_client.roadmap_get()
    except api_client.ApiError as exc:
        st.error(str(exc))
        return
    err = st.session_state.pop("rm_error", None)
    if err:
        st.error(err)
    rm = d["roadmap"]
    if rm is None:
        empty_state("No roadmap yet.", "Generate one below. For the best plan, analyse your resume and run skill verification first.")
        _form()
        return
    p, tasks = d["progress"], d["tasks"]
    st.subheader(f"{rm['target_role']}  ·  {rm['weeks']} weeks  ·  {rm['hours_per_week']} h/week  ·  difficulty: {rm['difficulty']}")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Completed", f"{p['done']} of {p['total']}")
    c2.metric("In progress", p["in_progress"])
    c3.metric("Pending", p["pending"])
    c4.metric("Hours done", f"{p['hours_done']:g} of {p['hours_total']:g}")
    st.progress(p["percent"] / 100, text=f"Overall completion {p['percent']}%")
    b = rm["basis"]
    with st.expander("Why this plan?"):
        st.write(f"Skill data source: {b.get('status_source')}")
        st.write(f"Difficulty: {b.get('difficulty_reason')}")
        st.write(f"Top priorities: {', '.join(b.get('top_gaps', [])) or 'none'}")
        st.caption(b.get("ai_note", ""))
    a1, a2 = st.columns(2)
    if a1.button("Adapt remaining weeks to my latest data", type="primary"):
        with st.spinner("Re-planning unstarted weeks..."):
            try:
                res = api_client.roadmap_adapt(rm["id"])["adaptation"]
                (st.success if res["changed"] else st.info)(res["message"])
            except api_client.ApiError as exc:
                st.error(str(exc))
    if a2.button("Delete this roadmap"):
        api_client.roadmap_delete(rm["id"])
        st.rerun()
    weeks = {}
    for t in tasks:
        weeks.setdefault(t["week"], []).append(t)
    wk = {w["week"]: w for w in p["weekly"]}
    for w, ts in weeks.items():
        with st.expander(f"Week {w}: {ts[0]['skill']}  ·  {wk[w]['done']}/{wk[w]['total']} done", expanded=wk[w]["percent"] < 100 and w == min(x for x, y in wk.items() if y["percent"] < 100)):
            st.markdown(f"**Learning objective:** {ts[0]['objective']}")
            st.markdown(f"**Expected outcome:** {ts[0]['expected_outcome']}")
            for t in ts:
                st.markdown(f"**{'Practical coding task' if t['kind'] == 'coding' else 'Mini-project / portfolio task'}** · ~{t['estimated_hours']:g} h")
                st.write(t["description"])
                key = f"task_{t['id']}"
                st.selectbox("Status", STATUS, index=STATUS.index(t["status"]), format_func=LABEL.get, key=key, on_change=_set, args=(t["id"], key))
    with st.expander("Generate a new roadmap"):
        _form()


def _form() -> None:
    with st.form("rm_form"):
        role = role_input("rm_role")
        c1, c2 = st.columns(2)
        weeks = c1.slider("Weeks", 2, 12, 6)
        hours = c2.slider("Hours per week", 3, 40, 10)
        ai = st.checkbox("Personalise task wording with AI (skills and order stay rule-based)", value=True)
        go = st.form_submit_button("Generate roadmap", type="primary")
    if go:
        with st.spinner("Building your roadmap..."):
            try:
                api_client.roadmap_generate({"target_role": role, "weeks": weeks, "hours_per_week": hours, "use_ai": ai})
                st.rerun()
            except api_client.ApiError as exc:
                st.error(str(exc))
