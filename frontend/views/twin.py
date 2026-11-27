import plotly.graph_objects as go
import streamlit as st

from frontend import api_client
from frontend.components import (AMBER, BORDER, BRICK, GOOD, INK, MUTED, TEAL, api_error, card, empty_state, esc, hero, role_input, tags)

STATUS_COLOR = {"demonstrated": GOOD, "partial": AMBER, "claimed": "#f97316", "missing": BRICK}


def _layout(fig, height=300):
    fig.update_layout(height=height, margin=dict(l=0, r=10, t=30, b=0), font=dict(color=INK), plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
                      legend=dict(orientation="h", y=1.12))
    fig.update_xaxes(gridcolor=BORDER)
    fig.update_yaxes(gridcolor=BORDER)
    return fig


def _need_data(ctx) -> bool:
    if not ctx["has_skill_data"]:
        empty_state("Your Career Twin needs evidence first.", "Analyse your resume in **Resume Intelligence** (and ideally run **Skill Verification**). Nothing here is simulated from demo data.")
        return False
    return True


def _delta(v) -> str:
    return "n/a" if v is None else f'<span class="delta-up">{v:+g}</span>' if v > 0 else f"{v:+g}"


# ------------------------------------------------------------------ A
def _whatif_tab(ctx, role):
    st.write("Pick what you could do next and see the effect on your readiness for this role. This is a **scenario under stated rules**, not a prediction.")
    labels = {a["key"]: a["label"] for a in ctx["actions"]}
    n = st.session_state.setdefault("tw_n", 1)
    actions = []
    for i in range(n):
        c1, c2 = st.columns([2, 3])
        a = c1.selectbox(f"Action {i + 1}", list(labels), format_func=labels.get, key=f"tw_a{i}")
        s = c2.text_input("Skill(s), comma separated", key=f"tw_s{i}", placeholder="e.g. rag, embeddings", help="Use skill names from the platform vocabulary: python, fastapi, docker, sql, rag...")
        actions.append({"action": a, "skills": [x.strip() for x in s.split(",") if x.strip()]})
    b1, b2, _ = st.columns([1, 1, 4])
    if b1.button("Add action", disabled=n >= 6):
        st.session_state["tw_n"] = n + 1
        st.rerun()
    if b2.button("Remove last", disabled=n <= 1):
        st.session_state["tw_n"] = n - 1
        st.rerun()
    if st.button("Simulate", type="primary", disabled=not role or any(not a["skills"] for a in actions)):
        with st.spinner("Simulating..."):
            try:
                st.session_state["tw_whatif"] = api_client.twin_what_if({"target_role": role, "actions": actions})
            except api_client.ApiError as exc:
                api_error(exc)
    r = st.session_state.get("tw_whatif")
    if not r:
        return
    cv = r["coverage"]
    m1, m2, m3 = st.columns(3)
    m1.metric("Role coverage: before", "n/a" if cv["before"] is None else f'{cv["before"]:g}%')
    m2.metric("After", "n/a" if cv["after"] is None else f'{cv["after"]:g}%', None if cv["gain"] is None else f'{cv["gain"]:+g} pts')
    m3.metric("Critical gaps", f'{r["gaps"]["critical_after"]}', f'{r["gaps"]["critical_after"] - r["gaps"]["critical_before"]:+d} vs {r["gaps"]["critical_before"]} now', delta_color="inverse")
    left, right = st.columns(2)
    with left:
        fig = go.Figure()
        xs = ["Now"] + [f"After step {i + 1}" for i in range(len(r["steps"]))]
        ys = [cv["before"] or 0] + [s["coverage_after"] or 0 for s in r["steps"]]
        fig.add_bar(x=xs, y=ys, marker_color=[BORDER if i == 0 else TEAL for i in range(len(xs))], text=[f"{y:g}%" for y in ys], textposition="outside")
        fig.update_yaxes(range=[0, 110], title="Coverage %")
        st.plotly_chart(_layout(fig).update_layout(title=dict(text="Coverage step by step", font=dict(size=14))), width="stretch")
    with right:
        rows = [i for i in r["internships"] if i["before"] is not None]
        if rows:
            fig = go.Figure()
            fig.add_bar(name="Now", y=[i["title"] for i in rows], x=[i["before"] for i in rows], orientation="h", marker_color=BORDER)
            fig.add_bar(name="After", y=[i["title"] for i in rows], x=[i["after"] for i in rows], orientation="h", marker_color=TEAL)
            fig.update_layout(barmode="group")
            st.plotly_chart(_layout(fig).update_layout(title=dict(text="Match with your saved internships (%)", font=dict(size=14))), width="stretch")
        else:
            st.info("Analyse an internship posting to see how this changes your match with it.")
    if r["skill_changes"]:
        st.markdown("**Skills that change**")
        for c in r["skill_changes"]:
            st.markdown(f"- `{c['skill']}`: {c['before']} → **{c['after']}**" + ("" if c["required"] else "  _(not required for this role or your saved internships, so no coverage effect)_"))
    else:
        st.info("These actions do not change any skill status, so coverage is unchanged (for example the skill is already demonstrated).")
    with st.expander("Rules and assumptions used"):
        for a in r["assumptions"]:
            st.markdown(f"- {a}")
        st.caption(r["disclaimer"])


# ------------------------------------------------------------------ B
def _priorities_tab(role):
    st.write("Which skills would raise your readiness the most? Ranked by the coverage points one applied project on each skill would add.")
    limit = st.slider("How many skills", 3, 15, 8, key="tw_plimit")
    if st.button("Predict priorities", type="primary", disabled=not role):
        with st.spinner("Ranking skills..."):
            try:
                st.session_state["tw_prio"] = api_client.twin_priorities({"target_role": role, "limit": limit})
            except api_client.ApiError as exc:
                api_error(exc)
    r = st.session_state.get("tw_prio")
    if not r:
        return
    st.caption(f"Current coverage {r['coverage']:g}% · {r['total_gaps']} gap(s) · evidence source: {r['status_source']}")
    top = r["skills"][::-1]
    fig = go.Figure(go.Bar(x=[s["coverage_gain_if_project"] for s in top], y=[s["skill"] for s in top], orientation="h",
                           marker_color=[STATUS_COLOR[s["status"]] for s in top], text=[f'+{s["coverage_gain_if_project"]:g}' for s in top], textposition="outside"))
    fig.update_xaxes(title="Coverage points gained by one applied project")
    st.plotly_chart(_layout(fig, max(260, 34 * len(top))), width="stretch")
    st.caption("Bar colour = your current evidence level: green demonstrated, amber partial, orange claimed, red missing.")
    for i, s in enumerate(r["skills"], 1):
        with st.expander(f"{i}. {s['skill']}  ·  {s['priority']}  ·  +{s['coverage_gain_if_project']:g} pts"):
            for e in s["evidence"]:
                st.markdown(f"- {e}")
            st.caption(f"Reaching fully demonstrated would add up to +{s['coverage_gain_if_demonstrated']:g} pts.")
    with st.expander("How is this ranked?"):
        st.write(r["method"])


# ------------------------------------------------------------------ C
def _match_tab(ctx):
    if not ctx["internships"]:
        empty_state("No internship postings saved.", "Paste a posting in **Internship Intelligence**; it will appear here.")
        return
    opts = {f"{i['title']}" + (f" @ {i['company']}" if i["company"] else "") + f"  (#{i['id']})": i["id"] for i in ctx["internships"]}
    pick = st.selectbox("Internship", list(opts))
    use_ai = st.checkbox("Also write a plain-language summary with AI", value=False, help="The AI only rewords the evidence below; it cannot change any score.")
    if st.button("Explain my match", type="primary"):
        with st.spinner("Collecting evidence..."):
            try:
                st.session_state["tw_match"] = api_client.twin_match({"internship_id": opts[pick], "use_ai": use_ai})
            except api_client.ApiError as exc:
                api_error(exc)
    r = st.session_state.get("tw_match")
    if not r:
        return
    pct = r["match_percent"]
    c1, c2 = st.columns([1, 3])
    c1.metric("Match", "n/a" if pct is None else f"{pct:g}%")
    c2.markdown(f"### {r['verdict']}")
    c2.write(r["summary"])
    if r["summary_source"] == "ai":
        st.caption("Summary written by AI from the evidence below. Scores are rule-based and unchanged.")
    if r.get("ai_note") and r["summary_source"] != "ai":
        st.caption(r["ai_note"])
    if r.get("match_note"):
        st.info(r["match_note"])
    for group, title in (("required", "Required skills"), ("preferred", "Preferred skills (not scored)")):
        if r[group]:
            st.markdown(f"**{title}**")
            for row in r[group]:
                icon = {"demonstrated": "🟢", "partial": "🟡", "claimed": "🟠", "missing": "🔴"}[row["status"]]
                with st.expander(f"{icon} {row['skill']}: {row['status']}"):
                    for e in row["evidence"]:
                        st.markdown(f"- {e}")
    for n in r["posting_notes"]:
        st.caption(f"Posting note: {n}")
    with st.expander("Method and limitations"):
        st.write(r["method"])
        for lim in r["limitations"]:
            st.markdown(f"- {lim}")


# ------------------------------------------------------------------ D
def _ideas_tab(role):
    st.write("Project ideas chosen from your **actual** gaps, so each one adds evidence you are missing.")
    c1, c2 = st.columns([1, 2])
    count = c1.slider("Ideas", 1, 5, 3, key="tw_icount")
    use_ai = c2.checkbox("Ask the AI for fresh ideas too", value=False, help="AI ideas are restricted to your gap skills; template ideas fill the rest or are used if AI is unavailable.")
    if st.button("Generate ideas", type="primary", disabled=not role):
        with st.spinner("Thinking up projects..." if use_ai else "Matching projects to your gaps..."):
            try:
                st.session_state["tw_ideas"] = api_client.twin_ideas({"target_role": role, "count": count, "use_ai": use_ai})
            except api_client.ApiError as exc:
                api_error(exc)
    r = st.session_state.get("tw_ideas")
    if not r:
        return
    if r.get("message"):
        st.success(r["message"])
        return
    if r.get("ai_note"):
        st.caption(r["ai_note"])
    for idea in r["ideas"]:
        hrs = f"~{idea['estimated_hours']} h" if idea.get("estimated_hours") else "effort not estimated"
        body = (f"<p>{esc(idea['pitch'])}</p><p><b>Closes gaps:</b> {tags(idea['skills'])}"
                + (f" &nbsp;<b>Also uses:</b> {tags(idea['also_uses'])}" if idea.get("also_uses") else "") + "</p>"
                f"<p style='color:{MUTED}'>{esc(idea['difficulty'].title())} · {esc(hrs)} · source: {'AI' if idea['source'] == 'ai' else 'template'}</p>")
        card(esc(idea["title"]), body)
        with st.expander("Deliverables and the evidence to show"):
            for d in idea["deliverables"]:
                st.markdown(f"- {d}")
            if idea.get("builds_on"):
                st.caption(f"Could extend your existing project: {idea['builds_on']}")
            st.markdown("**Make it count as evidence:**")
            for e in idea["evidence_to_show"]:
                st.markdown(f"- {e}")


# ------------------------------------------------------------------ E
def _toggle(mid: int, key: str):
    try:
        api_client.twin_set_mission(mid, "done" if st.session_state[key] else "todo")
    except api_client.ApiError as exc:
        st.session_state["tw_err"] = str(exc)


def _missions_tab(role):
    st.write("A realistic set of tasks for this week, taken from your top gaps and sized to your available hours.")
    err = st.session_state.pop("tw_err", None)
    if err:
        api_error(err)
    try:
        d = api_client.twin_missions()
    except api_client.ApiError as exc:
        api_error(exc)
        return
    hours = st.slider("Hours available this week", 2, 40, 8, key="tw_hours")
    if d["total"] == 0:
        if st.button("Generate this week's missions", type="primary", disabled=not role):
            try:
                api_client.twin_generate_missions({"target_role": role, "hours_per_week": hours})
                st.rerun()
            except api_client.ApiError as exc:
                api_error(exc)
        empty_state("No missions this week.", f"Week starting {d['week_start']}. Generate a set to start tracking.")
        return
    m1, m2, m3 = st.columns(3)
    m1.metric("Completed", f"{d['done']} of {d['total']}")
    m2.metric("Hours done", f"{d['hours_done']:g} of {d['hours_total']:g}")
    m3.metric("Week of", d["week_start"])
    st.progress(d["percent"] / 100, text=f"{d['percent']}% of this week's missions complete")
    kind_label = {"learn": "Learn", "build": "Build", "verify": "Verify", "evidence": "Evidence"}
    for m in d["missions"]:
        key = f"tw_m{m['id']}"
        st.session_state.setdefault(key, m["status"] == "done")
        with st.container(border=True):
            st.checkbox(f"**{m['title']}**  ·  {kind_label.get(m['kind'], m['kind'])}  ·  {m['estimated_hours']:g} h", key=key, on_change=_toggle, args=(m["id"], key))
            st.write(m["description"])
            st.caption(f"Why: {m['reason']}")
    if st.button("Regenerate unfinished missions"):
        try:
            api_client.twin_generate_missions({"target_role": role, "hours_per_week": hours, "replace_open": True})
            for m in d["missions"]:
                st.session_state.pop(f"tw_m{m['id']}", None)
            st.rerun()
        except api_client.ApiError as exc:
            api_error(exc)
    st.caption("Ticking a mission records it as done. Your verified skill statuses change only when the work shows up in your resume or GitHub and Skill Verification is re-run.")


# ------------------------------------------------------------------ F
def _forecast_tab(role):
    st.write("Your progress from **completed activity only**, with the assumptions stated. No score is invented.")
    try:
        f = api_client.twin_forecast(role)
    except api_client.ApiError as exc:
        api_error(exc)
        return
    if not f["available"]:
        empty_state("Nothing to chart yet.", "Complete weekly missions or roadmap tasks, or run the Readiness Simulator, and your progress will appear here.")
        return
    t, o = f["totals"], f["open_items"]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Missions done", t["missions_done"])
    c2.metric("Roadmap tasks done", t["roadmap_tasks_done"])
    c3.metric("Hours completed", f"{t['hours_done']:g}")
    c4.metric("Open items", o["missions"] + o["roadmap_tasks"])
    w = f["weekly_activity"]
    fig = go.Figure()
    fig.add_bar(name="Missions", x=[x["week_start"] for x in w], y=[x["missions_done"] for x in w], marker_color=TEAL)
    fig.add_bar(name="Roadmap tasks", x=[x["week_start"] for x in w], y=[x["roadmap_done"] for x in w], marker_color="#a5b4fc")
    fig.update_layout(barmode="stack")
    fig.update_yaxes(title="Completed items", dtick=1)
    st.plotly_chart(_layout(fig).update_layout(title=dict(text="Completed per week (last 8 weeks)", font=dict(size=14))), width="stretch")
    if f["pace_per_week"] is not None:
        eta = f["eta_weeks_to_finish_open_items"]
        st.success(f"Observed pace: **{f['pace_per_week']:g} items/week** over {f['activity_span_weeks']} weeks. "
                   + ("Nothing is left open." if eta == 0 else f"At this pace the {o['missions'] + o['roadmap_tasks']} open item(s) would take about **{eta} week(s)**."))
    else:
        st.info(f["pace_note"])
    if f["history"]:
        fig = go.Figure(go.Scatter(x=[h["created_at"] for h in f["history"]], y=[h["score"] for h in f["history"]], mode="lines+markers", line=dict(color=TEAL, width=3)))
        fig.update_yaxes(range=[0, 100], title="Readiness score")
        st.plotly_chart(_layout(fig).update_layout(title=dict(text="Your saved readiness scores over time", font=dict(size=14))), width="stretch")
        st.caption("These are the scores from your own Readiness Simulator runs, not projections.")
    s = f.get("scenario")
    if s:
        st.markdown("**If your completed work is verified**")
        a, b = st.columns(2)
        a.metric("Coverage now", f"{s['coverage_now']:g}%")
        b.metric("Scenario", f"{s['coverage_if_completed_work_is_verified']:g}%", f"{s['coverage_if_completed_work_is_verified'] - s['coverage_now']:+.1f} pts")
        st.caption(s["note"])
    with st.expander("Assumptions"):
        for a in f["assumptions"]:
            st.markdown(f"- {a}")


def render() -> None:
    hero("AI Career Twin", "A digital twin of your career evidence. Test what-if scenarios, find the skills that matter most, understand why you match a role, and turn it all into weekly missions.")
    try:
        ctx = api_client.twin_context()
    except api_client.ApiError as exc:
        api_error(exc)
        return
    role = role_input("twin_role")
    st.caption(f"Skill evidence source: **{ctx['status_source']}**")
    tabs = st.tabs(["What-if", "Skill priorities", "Match explained", "Project ideas", "Weekly missions", "Progress forecast"])
    with tabs[5]:
        _forecast_tab(role)
    if not ctx["has_skill_data"]:
        for t in tabs[:5]:
            with t:
                _need_data(ctx)
        return
    with tabs[0]:
        _whatif_tab(ctx, role)
    with tabs[1]:
        _priorities_tab(role)
    with tabs[2]:
        _match_tab(ctx)
    with tabs[3]:
        _ideas_tab(role)
    with tabs[4]:
        _missions_tab(role)
