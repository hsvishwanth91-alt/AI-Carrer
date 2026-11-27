import streamlit as st

# Palette (kept under the original names so every module view picks it up): ink, indigo (primary), amber (caution), red (risk), mist (surface)
INK, TEAL, AMBER, BRICK, MIST = "#0f172a", "#4f46e5", "#d97706", "#dc2626", "#eef0fb"
MUTED, BORDER, GOOD = "#64748b", "#e2e8f0", "#059669"

CSS = f"""
<style>
  @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
  html, body, [class*="css"], .stMarkdown, button, input, textarea {{ font-family: 'Inter', -apple-system, 'Segoe UI', Roboto, sans-serif; }}
  .block-container {{ padding-top: 1.6rem; padding-bottom: 3rem; max-width: 1240px; }}
  h1 {{ font-weight: 700; letter-spacing: -0.02em; color: {INK}; font-size: 2rem; }}
  h2, h3 {{ font-weight: 600; letter-spacing: -0.01em; color: {INK}; }}
  [data-testid="stMetric"] {{ background: #fff; border: 1px solid {BORDER}; border-left: 4px solid {TEAL};
      padding: .85rem 1rem; border-radius: 12px; box-shadow: 0 1px 2px rgba(15,23,42,.04); }}
  [data-testid="stMetricLabel"] {{ color: {MUTED}; font-weight: 500; }}
  [data-testid="stMetricValue"] {{ font-weight: 700; }}
  [data-testid="stSidebar"] {{ background: #fff; border-right: 1px solid {BORDER}; }}
  [data-testid="stSidebarNav"] a {{ border-radius: 8px; }}
  .stButton > button, .stDownloadButton > button {{ border-radius: 10px; font-weight: 600; transition: transform .05s, box-shadow .15s; }}
  .stButton > button:hover {{ box-shadow: 0 4px 14px rgba(79,70,229,.25); }}
  .stButton > button:active {{ transform: translateY(1px); }}
  .stTabs [data-baseweb="tab-list"] {{ gap: 4px; border-bottom: 1px solid {BORDER}; flex-wrap: wrap; }}
  .stTabs [data-baseweb="tab"] {{ border-radius: 8px 8px 0 0; padding: .55rem .9rem; font-weight: 600; }}
  [data-testid="stExpander"] {{ border: 1px solid {BORDER}; border-radius: 12px; background: #fff; }}
  [data-testid="stAlert"] {{ border-radius: 12px; }}
  .hero {{ background: linear-gradient(135deg, #4f46e5 0%, #7c3aed 100%); color: #fff; border-radius: 18px; padding: 1.5rem 1.7rem; margin-bottom: 1.2rem;
      box-shadow: 0 10px 30px rgba(79,70,229,.25); }}
  .hero h1, .hero h2 {{ color: #fff; margin: 0 0 .25rem 0; }}
  .hero p {{ color: rgba(255,255,255,.88); margin: 0; max-width: 62ch; }}
  .card {{ background: #fff; border: 1px solid {BORDER}; border-radius: 14px; padding: 1rem 1.1rem; margin-bottom: .8rem; box-shadow: 0 1px 2px rgba(15,23,42,.04); }}
  .card h4 {{ margin: 0 0 .35rem 0; font-size: 1.02rem; color: {INK}; }}
  .card p {{ margin: .15rem 0; color: #334155; font-size: .93rem; }}
  .status-pill {{ display:inline-block; padding:2px 10px; border-radius:999px; font-size:.78rem; font-weight:600; }}
  .pill-ok {{ background:#d1fae5; color:#065f46; }}
  .pill-wait {{ background:#fef3c7; color:#92400e; }}
  .pill-bad {{ background:#fee2e2; color:#991b1b; }}
  .pill-info {{ background:#e0e7ff; color:#3730a3; }}
  .delta-up {{ color: {GOOD}; font-weight: 700; }}
  .tag {{ display:inline-block; background:{MIST}; color:{TEAL}; border-radius:6px; padding:1px 8px; margin:0 4px 4px 0; font-size:.8rem; font-weight:600; }}
  @media (max-width: 768px) {{
    .block-container {{ padding: 1rem .8rem 2rem; }}
    h1 {{ font-size: 1.55rem; }}
    .hero {{ padding: 1.1rem 1.1rem; border-radius: 14px; }}
    [data-testid="stHorizontalBlock"] {{ flex-wrap: wrap; gap: .6rem; }}
    [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {{ min-width: 46% !important; }}
  }}
  #MainMenu, footer {{ visibility: hidden; }}
</style>
"""


def inject_css() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def hero(title: str, subtitle: str) -> None:
    st.markdown(f'<div class="hero"><h2>{title}</h2><p>{subtitle}</p></div>', unsafe_allow_html=True)


def card(title: str, body_html: str = "") -> None:
    """Body is trusted markup built by the app (never user text); escape user text with `esc` first."""
    st.markdown(f'<div class="card"><h4>{title}</h4>{body_html}</div>', unsafe_allow_html=True)


def esc(text) -> str:
    import html
    return html.escape(str(text))


def tags(items) -> str:
    return "".join(f'<span class="tag">{esc(i)}</span>' for i in items)


def api_error(exc) -> None:
    """One consistent error treatment: actionable message, no stack trace."""
    st.error(f"**Something needs attention.** {exc}")


def pill(text: str, ok: bool) -> str:
    return f'<span class="status-pill {"pill-ok" if ok else "pill-wait"}">{text}</span>'


STATUS_ICON = {"demonstrated": "🟢", "partial": "🟡", "claimed": "🟠", "missing": "🔴"}
PRIORITY_ICON = {"Critical": "🔴", "High": "🟠", "Medium": "🟡"}
DEFAULT_ROLES = ["AI Engineer", "GenAI Engineer", "Machine Learning Engineer", "Python Developer", "Data Analyst",
                 "Backend Developer", "Full Stack Developer"]


def score_color(v: float | None) -> str:
    return "#cbd5e1" if v is None else GOOD if v >= 70 else AMBER if v >= 45 else BRICK


def empty_state(title: str, hint: str) -> None:
    st.info(f"**{title}**  \n{hint}")


def role_input(key: str, label: str = "Target role") -> str:
    """Role picker shared by all pages; remembers the choice across pages and allows a custom role."""
    options = DEFAULT_ROLES + ["Other..."]
    current = st.session_state.get("target_role", DEFAULT_ROLES[0])
    idx = options.index(current) if current in options else len(options) - 1
    choice = st.selectbox(label, options, index=idx, key=f"{key}_choice")
    role = st.text_input("Custom role", value=current if current not in DEFAULT_ROLES else "", key=f"{key}_custom") if choice == "Other..." else choice
    role = role.strip()
    if role:
        st.session_state["target_role"] = role
    return role


def gauge(value: float | None, title: str, height: int = 230):
    import plotly.graph_objects as go
    fig = go.Figure(go.Indicator(mode="gauge+number", value=value or 0, title={"text": title}, number={"suffix": "/100"},
                                 gauge={"axis": {"range": [0, 100]}, "bar": {"color": score_color(value)}}))
    fig.update_layout(height=height, margin=dict(l=10, r=10, t=40, b=0), font=dict(color=INK))
    return fig


def explain(title: str, text: str) -> None:
    with st.expander(f"How is this calculated? {title}"):
        st.write(text)
