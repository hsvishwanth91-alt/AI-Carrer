import streamlit as st

from frontend import api_client
from frontend.components import STATUS_ICON, empty_state, explain, role_input


def render() -> None:
    st.title("Skill Verification")
    st.caption("Classifies each skill by the evidence behind it: a skill on a list is only a claim until a project, repository or interview answer supports it.")
    role = role_input("skills_role")
    if st.button("Verify my skills", type="primary", disabled=not role):
        with st.spinner("Collecting evidence from your saved analyses..."):
            try:
                st.session_state["skills_report"] = api_client.verify_skills({"target_role": role})
                st.success("Skill verification saved.")
            except api_client.ApiError as exc:
                st.warning(str(exc))
    r = st.session_state.get("skills_report")
    if not r:
        empty_state("No skill verification yet.", "Analyse a resume first (and optionally GitHub, LinkedIn and interview practice), then click Verify.")
        return
    cols = st.columns(5)
    cols[0].metric("Coverage of required skills", "n/a" if r["coverage_percent"] is None else f"{r['coverage_percent']:g}%")
    for col, k in zip(cols[1:], ("demonstrated", "partial", "claimed", "missing")):
        col.metric(f"{STATUS_ICON[k]} {k.title()}", r["counts"][k])
    st.write("**Evidence sources used:** " + ", ".join(r["sources_used"]))
    if r["sources_missing"]:
        st.info("Not yet used (more evidence can upgrade statuses): " + ", ".join(r["sources_missing"]))
    explain("Status rules", r["method"])
    for k in ("demonstrated", "partial", "claimed", "missing"):
        items = [i for i in r["items"] if i["status"] == k]
        if not items:
            continue
        st.subheader(f"{STATUS_ICON[k]} {k.title()} ({len(items)})")
        for i in items:
            with st.expander(f"{i['skill']}" + ("  (required)" if i["required"] else "")):
                st.write(i["explanation"])
                for e in i["evidence"]:
                    st.markdown(f"- *{e['type']}* via {e['source']}: {e['detail']}")
    with st.expander("Limitations"):
        for l in r["limitations"]:
            st.markdown(f"- {l}")
