import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st  # noqa: E402

from frontend.components import inject_css  # noqa: E402
from frontend.views import (analytics, dashboard, gap, github, internship, interviewer, linkedin, readiness, resume,  # noqa: E402
                            roadmap, scam, settings, skills, twin)

st.set_page_config(page_title="AI Career Intelligence", page_icon="🧭", layout="wide", initial_sidebar_state="expanded")
inject_css()

nav = st.navigation({
    "Overview": [st.Page(dashboard.render, title="Dashboard", icon="🏠", url_path="dashboard", default=True),
                 st.Page(analytics.render, title="Career Analytics", icon="📊", url_path="analytics")],
    "Profile & skills": [st.Page(resume.render, title="Resume Intelligence", icon="📄", url_path="resume"),
                         st.Page(internship.render, title="Internship Intelligence", icon="🎯", url_path="internship"),
                         st.Page(skills.render, title="Skill Verification", icon="✅", url_path="skills"),
                         st.Page(gap.render, title="Career Gap Analysis", icon="🧩", url_path="gap")],
    "Trust & presence": [st.Page(scam.render, title="Job Scam Detector", icon="🛡️", url_path="scam"),
                         st.Page(github.render, title="GitHub Analyzer", icon="🐙", url_path="github"),
                         st.Page(linkedin.render, title="LinkedIn Analyzer", icon="💼", url_path="linkedin")],
    "AI Career Twin": [st.Page(twin.render, title="Career Twin", icon="🧬", url_path="twin")],
    "Prepare": [st.Page(interviewer.render, title="Adaptive Interviewer", icon="🎤", url_path="interviewer"),
                st.Page(readiness.render, title="Readiness Simulator", icon="🧪", url_path="readiness"),
                st.Page(roadmap.render, title="Career Roadmap", icon="🗺️", url_path="roadmap")],
    "System": [st.Page(settings.render, title="System status", icon="⚙️", url_path="status")],
})
with st.sidebar:
    st.markdown("### 🧭 Career Intelligence")
    st.caption("Evidence-based internship readiness")
nav.run()
