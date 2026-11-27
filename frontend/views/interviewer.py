import streamlit as st

from frontend import api_client


def _opts():
    if "iv_opts" not in st.session_state:
        st.session_state["iv_opts"] = api_client.interview_options()
    return st.session_state["iv_opts"]


def render() -> None:
    st.title("Adaptive AI Interviewer")
    st.caption("Practise one question at a time. Answers are judged by an AI against a fixed rubric (not keyword matching); difficulty adapts to your scores.")
    try:
        o = _opts()
    except api_client.ApiError as exc:
        st.error(str(exc))
        return
    if not o["ai_configured"]:
        st.warning("No AI key is configured. Questions come from the built-in bank, but answers cannot be evaluated until you set OPENROUTER_API_KEY in .env and restart the backend.")
    with st.expander("Evaluation criteria (how every answer is scored)"):
        st.dataframe([{"Criterion": c["label"], "Weight": f"{c['weight_percent']}%", "What is judged": c["description"]} for c in o["rubric"]], width="stretch", hide_index=True)
        st.caption("The AI scores each criterion 0-10 with a reason. The overall 0-100 score is computed in code as the weighted sum x 10. "
                   "Score >= 75 raises the difficulty one level, <= 40 lowers it.")
    tab_p, tab_a, tab_h = st.tabs(["Practice interview", "Technical assessment", "History"])
    with tab_p:
        _practice(o)
    with tab_a:
        _assessment(o)
    with tab_h:
        _history()


def _setup(o, key: str, assessment: bool = False):
    c1, c2, c3 = st.columns(3)
    role = c1.selectbox("Target role", o["roles"], key=f"{key}_role", index=o["roles"].index(st.session_state.get("target_role", o["roles"][0])) if st.session_state.get("target_role") in o["roles"] else 0)
    level = c2.selectbox("Experience level", o["experience_levels"], key=f"{key}_lvl")
    diff = c3.selectbox("Starting difficulty", o["levels"], index=1, key=f"{key}_diff")
    topics = st.multiselect("Topics to practise (leave empty for the role's top topics)", o["topics_by_role"][role], key=f"{key}_topics")
    extra = st.text_input("Add a custom topic (optional)", key=f"{key}_extra")
    pers = st.checkbox("Personalise using my saved resume and gap analysis", value=True, key=f"{key}_pers")
    body = {"role": role, "experience_level": level, "difficulty": diff, "topics": topics + ([extra] if extra.strip() else []), "personalise": pers}
    if assessment:
        body["num_questions"] = st.slider("Number of questions", 3, 8, 4, key=f"{key}_n")
    return body


def _practice(o) -> None:
    sid = st.session_state.get("iv_sid")
    if sid is None:
        body = _setup(o, "iv")
        if st.button("Start interview", type="primary"):
            with st.spinner("Preparing your first question..."):
                try:
                    d = api_client.start_session(body)
                    st.session_state["iv_sid"] = d["session"]["id"]
                    st.session_state.pop("iv_last", None)
                    st.rerun()
                except api_client.ApiError as exc:
                    st.error(str(exc))
        return
    try:
        d = api_client.get_session(sid)
    except api_client.ApiError as exc:
        st.error(str(exc))
        st.session_state.pop("iv_sid", None)
        return
    s, summ, pend = d["session"], d["summary"], d["pending_turn"]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Role", s["role"])
    c2.metric("Current difficulty", s["current_difficulty"].title())
    c3.metric("Answered", summ["answered"])
    c4.metric("Average score", "-" if summ["average"] is None else f"{summ['average']:g}/100")
    if s["personalised"]:
        st.caption("Questions are personalised using your saved resume/gap data.")
    last = st.session_state.get("iv_last")
    if last:
        _show_eval(last)
    if s["status"] != "active":
        st.success("Session finished.")
    elif pend:
        _question(sid, pend)
    else:
        st.info("The next question could not be generated automatically.")
        if st.button("Generate next question"):
            with st.spinner("Generating..."):
                try:
                    api_client.session_next(sid)
                    st.rerun()
                except api_client.ApiError as exc:
                    st.error(str(exc))
    b1, b2 = st.columns(2)
    if s["status"] == "active" and b1.button("Finish session"):
        try:
            api_client.session_finish(sid)
            st.session_state.pop("iv_last", None)
            st.rerun()
        except api_client.ApiError as exc:
            st.error(str(exc))
    if b2.button("Start a new session"):
        st.session_state.pop("iv_sid", None)
        st.session_state.pop("iv_last", None)
        st.rerun()
    if summ["answered"]:
        with st.expander("Session summary"):
            st.write(f"Best topic: **{summ['best_topic']}**, weakest topic: **{summ['weakest_topic']}**")
            st.dataframe([{"Topic": k, "Average": v} for k, v in summ["topic_averages"].items()], hide_index=True)


def _question(sid: int, t: dict) -> None:
    kind = {"follow_up": "Follow-up question", "new_topic": "Question", "assessment": "Question"}.get(t["kind"], "Question")
    st.subheader(f"{kind} {t['idx']}  ·  {t['topic']}  ·  {t['difficulty']}")
    st.markdown(f"> {t['question']}")
    if t["question_source"] != "ai":
        st.caption("This question came from the built-in question bank.")
    if t.get("hint"):
        st.info(f"Hint: {t['hint']}")
    ans = st.text_area("Your answer", height=180, key=f"ans_{t['id']}", placeholder="Explain your reasoning; say what you would try if unsure.")
    c1, c2 = st.columns([1, 1])
    if c1.button("Submit answer", type="primary", key=f"sub_{t['id']}"):
        if len(ans.strip()) < 3:
            st.warning("Write an answer first.")
        else:
            with st.spinner("Evaluating your answer against the rubric..."):
                try:
                    r = api_client.session_answer(sid, t["id"], ans)
                    st.session_state["iv_last"] = {"evaluation": r["evaluation"], "question": t, "answer": ans, "change": r["difficulty_change"],
                                                   "note": r["next_note"], "next": r["next_turn"]}
                    st.rerun()
                except api_client.ApiError as exc:
                    st.error(str(exc))
    if c2.button("Give me a hint", key=f"hint_{t['id']}"):
        with st.spinner("Thinking of a hint..."):
            try:
                api_client.session_hint(sid, t["id"])
                st.rerun()
            except api_client.ApiError as exc:
                st.error(str(exc))


def _show_eval(last: dict) -> None:
    ev = last["evaluation"]
    with st.container(border=True):
        st.markdown(f"**Previous question:** {last['question']['question']}")
        st.markdown(f"**Your answer:** {last['answer']}")
        c1, c2 = st.columns([1, 3])
        c1.metric("Evaluation score", f"{ev['score']:g}/100", ev["band"], delta_color="off")
        c2.write(ev["summary"])
        cols = st.columns(4)
        for col, c in zip(cols, ev["rubric"]):
            col.metric(c["label"], f"{ev['scores'][c['key']]:g}/10")
        for c in ev["rubric"]:
            if ev["rationale"].get(c["key"]):
                st.caption(f"{c['label']}: {ev['rationale'][c['key']]}")
        a, b, c = st.columns(3)
        a.markdown("**Strengths**\n" + "\n".join(f"- {x}" for x in ev["strengths"]))
        b.markdown("**Weaknesses**\n" + "\n".join(f"- {x}" for x in ev["weaknesses"]))
        c.markdown("**Suggested improvements**\n" + "\n".join(f"- {x}" for x in ev["improvements"]))
        with st.expander("Model answer"):
            st.write(ev["model_answer"])
        ch = last["change"]
        if ch["from"] != ch["to"]:
            st.info(f"Difficulty adjusted: {ch['from']} → {ch['to']}.")
        if last["next"]:
            st.success(f"Next recommended question ({last['next']['kind'].replace('_', ' ')}, {last['next']['topic']}): shown below.")
        if last["note"]:
            st.warning(last["note"])
        st.caption(ev["limitations"][0])


def _assessment(o) -> None:
    aid = st.session_state.get("as_sid")
    if aid is None:
        st.write("A short timed-style assessment: all questions at once, then evaluated together. It feeds Stage B of the Readiness Simulator.")
        body = _setup(o, "as", assessment=True)
        if st.button("Start assessment", type="primary"):
            with st.spinner("Preparing questions..."):
                try:
                    st.session_state["as_sid"] = api_client.start_assessment(body)["session"]["id"]
                    st.rerun()
                except api_client.ApiError as exc:
                    st.error(str(exc))
        return
    d = api_client.get_session(aid)
    turns = d["turns"]
    if all(t["answer"] is not None for t in turns):
        st.success(f"Assessment completed. Average score: {d['summary']['average']:g}/100.")
        for t in turns:
            with st.expander(f"{t['topic']} - {t['score']:g}/100"):
                st.markdown(f"**Question:** {t['question']}\n\n**Your answer:** {t['answer']}")
                ev = t["evaluation"]
                st.markdown("**Strengths:** " + "; ".join(ev["strengths"]) + "\n\n**Weaknesses:** " + "; ".join(ev["weaknesses"]) + "\n\n**Model answer:** " + ev["model_answer"])
        if st.button("Start another assessment"):
            st.session_state.pop("as_sid")
            st.rerun()
        return
    with st.form("as_form"):
        answers = {t["id"]: st.text_area(f"Q{t['idx']} ({t['topic']}): {t['question']}", key=f"as_{t['id']}", height=120) for t in turns if t["answer"] is None}
        go = st.form_submit_button("Submit assessment", type="primary")
    st.caption("Unanswered questions score 0 in the readiness simulation.")
    if go:
        payload = [{"turn_id": k, "answer": v} for k, v in answers.items() if len(v.strip()) >= 3]
        if not payload:
            st.warning("Answer at least one question.")
            return
        with st.spinner(f"Evaluating {len(payload)} answer(s)..."):
            try:
                api_client.submit_assessment(aid, payload)
                st.rerun()
            except api_client.ApiError as exc:
                st.error(str(exc))


def _history() -> None:
    try:
        sessions = api_client.list_sessions()
    except api_client.ApiError as exc:
        st.error(str(exc))
        return
    if not sessions:
        st.info("**No interviews yet.** Start a practice interview to build your history.")
        return
    st.dataframe([{"ID": s["id"], "Mode": s["mode"], "Role": s["role"], "Status": s["status"], "Answered": f"{s['answered_count']}/{s['turn_count']}",
                   "Avg score": s["score"], "Started": s["created_at"]} for s in sessions], width="stretch", hide_index=True)
    pick = st.selectbox("View a session", [s["id"] for s in sessions], format_func=lambda i: f"Session {i}")
    d = api_client.get_session(pick)
    for t in d["turns"]:
        if t["answer"] is None:
            continue
        with st.expander(f"Q{t['idx']} · {t['topic']} · {t['score']:g}/100"):
            st.markdown(f"**Question:** {t['question']}\n\n**Answer:** {t['answer']}")
            st.markdown("**Weaknesses:** " + "; ".join(t["evaluation"]["weaknesses"]))
