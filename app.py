"""Run from this folder using python -m streamlit run app.py."""
import html
import re
from time import perf_counter
import pandas as pd
import streamlit as st
from sqlalchemy import select
from sqlalchemy.orm import Session
from directory import Department, Employee, format_inr, open_demo
from download_model import MODEL
from planner import Interpreter, answer_question

st.set_page_config(
    page_title="People · Local Analytics Chat",
    page_icon=":material/analytics:",
    layout="centered",
    initial_sidebar_state="collapsed",
)

CACHE_VERSION = 4
CURRENCY_COL = re.compile(r"(salary|payroll|budget|pay|earn)", re.I)
LABEL_COL = re.compile(r"^(name|department|city|office|title|role|status|code|employee)$", re.I)

CUSTOM_CSS = """
<style>
/* Tighter, cleaner layout rhythm */
.block-container {
    padding-top: 1.5rem !important;
    padding-bottom: 5rem !important;
    max-width: 820px !important;
}

/* Status pills */
.pill-row {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: center;
    margin-bottom: 0.25rem;
}
.pill {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 4px 11px;
    border-radius: 999px;
    font-size: 0.76rem;
    font-weight: 600;
    letter-spacing: 0.01em;
    border: 1px solid #d5e4dc;
    background: #eef5f1;
    color: #0b5d4c;
}
.pill.neutral {
    background: #f4f6f4;
    border-color: #dde3de;
    color: #36504b;
    font-weight: 500;
}
.pill.warn {
    background: #fff7e6;
    border-color: #f3d69b;
    color: #9a5b00;
}
.dot {
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: #0d9468;
    display: inline-block;
}

/* Hero header */
.hero-card {
    background: linear-gradient(135deg, #f2f8f4 0%, #fbfcfa 65%, #edf5f1 100%);
    border: 1px solid #d8e6de;
    border-radius: 18px;
    padding: 1.35rem 1.5rem 1.15rem 1.5rem;
    margin: 0.65rem 0 1.1rem 0;
}
.hero-title {
    font-size: 2.0rem;
    font-weight: 800;
    color: #132c29;
    line-height: 1.1;
    letter-spacing: -0.025em;
    margin: 0.15rem 0 0.4rem 0;
}
.hero-sub {
    font-size: 0.96rem;
    color: #46615c;
    margin: 0;
    line-height: 1.45;
}

/* Section eyebrow */
.eyebrow {
    font-size: 0.71rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: #4f6b65;
    margin: 0.9rem 0 0.45rem 0;
}

/* KPI metric card polish */
[data-testid="stMetric"] {
    background: #ffffff;
    border: 1px solid #dfeae4;
    border-radius: 14px;
    padding: 0.7rem 0.85rem;
    box-shadow: 0 1px 2px rgba(16, 42, 38, 0.03);
}
[data-testid="stMetricLabel"] p {
    font-size: 0.74rem !important;
    font-weight: 600 !important;
    color: #53706a !important;
    text-transform: uppercase;
    letter-spacing: 0.04em;
}
[data-testid="stMetricValue"] {
    font-size: 1.28rem !important;
    font-weight: 750 !important;
    color: #142f2c !important;
}

/* Employee profile card */
.emp-card {
    background: #ffffff;
    border: 1px solid #d7e5dd;
    border-radius: 16px;
    padding: 1.05rem 1.15rem;
    margin: 0.5rem 0 0.65rem 0;
    box-shadow: 0 2px 8px rgba(12, 48, 40, 0.04);
}
.emp-head {
    display: flex;
    align-items: center;
    gap: 12px;
    margin-bottom: 0.8rem;
}
.emp-avatar {
    width: 44px;
    height: 44px;
    border-radius: 12px;
    background: linear-gradient(135deg, #086653, #159475);
    color: #ffffff;
    display: flex;
    align-items: center;
    justify-content: center;
    font-weight: 700;
    font-size: 1rem;
    flex-shrink: 0;
}
.emp-name {
    font-size: 1.08rem;
    font-weight: 750;
    color: #142f2c;
    line-height: 1.2;
}
.emp-sub {
    font-size: 0.84rem;
    color: #526e68;
    margin-top: 2px;
}
.emp-badges {
    margin-left: auto;
    display: flex;
    gap: 6px;
    flex-wrap: wrap;
    justify-content: flex-end;
}
.emp-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
    gap: 8px 14px;
    border-top: 1px solid #ebf2ee;
    padding-top: 0.72rem;
}
.emp-field-label {
    font-size: 0.69rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: #6a847e;
}
.emp-field-val {
    font-size: 0.88rem;
    font-weight: 600;
    color: #183432;
    word-break: break-word;
}

/* Focus bar */
.focus-bar {
    background: #eef6f2;
    border: 1px solid #cfe3d8;
    border-radius: 10px;
    padding: 0.42rem 0.75rem;
    font-size: 0.82rem;
    color: #15453b;
}

/* Mode badge inside chat */
.mode-tag {
    display: inline-block;
    font-size: 0.69rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    padding: 2px 8px;
    border-radius: 6px;
    margin-bottom: 0.3rem;
}
.mode-sql { background: #e6f3ef; color: #086653; }
.mode-summary { background: #e8f0fe; color: #1b56a0; }
.mode-chat { background: #f2f4f3; color: #465d58; }
.mode-blocked { background: #fff0ed; color: #a53022; }

/* Chat message spacing */
[data-testid="stChatMessage"] {
    padding: 0.75rem 0.9rem;
    border-radius: 14px;
}

/* Cleaner starter buttons */
.stButton > button {
    border-radius: 12px !important;
    border: 1px solid #d7e5dd !important;
    font-weight: 550 !important;
    transition: border-color 0.15s ease, background 0.15s ease;
}
.stButton > button:hover {
    border-color: #086653 !important;
    background: #eff6f2 !important;
}
</style>
"""

st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


@st.cache_resource
def database(version=CACHE_VERSION):
    return open_demo()


@st.cache_resource
def interpreter(version=CACHE_VERSION):
    return Interpreter()


def _get_interpreter():
    model = interpreter(CACHE_VERSION)
    if not isinstance(model, Interpreter) or not hasattr(model, "route"):
        interpreter.clear()
        model = interpreter(CACHE_VERSION)
    return model


def _db_counts(engine):
    with Session(engine) as s:
        emp_count = len(s.scalars(select(Employee.code)).all())
        dept_count = len(s.scalars(select(Department.name)).all())
    return emp_count, dept_count


def _focus_label(engine, code):
    if not code:
        return None
    with Session(engine) as s:
        emp = s.get(Employee, code)
        if emp:
            return f"{emp.name} ({emp.code})"
    return code


def ask(question):
    start = perf_counter()
    try:
        result = answer_question(
            question,
            database(CACHE_VERSION),
            _get_interpreter(),
            focus=st.session_state.focus,
            history=st.session_state.turns,
        )
        st.session_state.focus = result.get("focus")
        result["seconds"] = perf_counter() - start
        return result
    except (ImportError, OSError, RuntimeError) as err:
        st.session_state.focus = None
        return dict(
            text=f"Could not run the local model ({err}). Check the installation steps in README.md.",
            rows=[],
            plan=None,
            stats=None,
            seconds=perf_counter() - start,
        )


def _format_df(rows):
    df = pd.DataFrame(rows)
    col_config = {}
    for col in df.columns:
        low = col.lower()
        if CURRENCY_COL.search(low) and pd.api.types.is_numeric_dtype(df[col]) and not re.search(r"pct|percent|%", low):
            col_config[col] = st.column_config.NumberColumn(format="₹%d")
        elif re.search(r"pct|percent", low) and pd.api.types.is_numeric_dtype(df[col]):
            col_config[col] = st.column_config.ProgressColumn(
                format="%.1f%%", min_value=0, max_value=100
            )
        elif re.search(r"rating", low) and pd.api.types.is_numeric_dtype(df[col]):
            col_config[col] = st.column_config.ProgressColumn(
                format="%.1f / 5", min_value=0, max_value=5
            )
    return df, col_config


def _maybe_chart(df):
    if not (2 <= len(df) <= 20):
        return
    cols = list(df.columns)
    label_col = next((c for c in cols if LABEL_COL.match(c) and df[c].dtype == "object"), None)
    if not label_col:
        label_col = next((c for c in cols if df[c].dtype == "object"), None)
    num_cols = [
        c for c in cols
        if pd.api.types.is_numeric_dtype(df[c]) and not re.search(r"^(code|id)$", c, re.I)
    ]
    if not label_col or not num_cols:
        return
    preferred = next(
        (c for c in num_cols if re.search(r"salary|payroll|count|headcount|budget_used|rating|experience", c, re.I)),
        num_cols[0],
    )
    chart_df = df[[label_col, preferred]].dropna().copy()
    if len(chart_df) < 2 or chart_df[label_col].nunique() < 2:
        return
    st.bar_chart(chart_df.set_index(label_col), color="#086653")


def _initials(name):
    parts = [p[0].upper() for p in name.split() if p]
    return "".join(parts[:2]) or "?"


def _render_employee_card(row):
    low = {k.lower(): v for k, v in row.items()}
    name = low.get("name") or low.get("employee_name")
    if not name:
        return False
    code = str(low.get("code") or low.get("id") or "")
    sub_bits = [str(low[k]) for k in ("title", "role", "department", "team", "city", "office") if low.get(k)]
    status = str(low.get("status") or "")
    status_cls = "warn" if status.lower() not in ("", "active") else ""

    fields = []
    if low.get("email") or low.get("work email"):
        fields.append(("Work Email", str(low.get("email") or low.get("work email"))))
    if low.get("salary") is not None:
        sal = low["salary"]
        fields.append(("Annual Salary", format_inr(sal) if isinstance(sal, (int, float)) else str(sal)))
    if low.get("experience_years") is not None:
        exp = low["experience_years"]
        fields.append(("Experience", f"{exp:g} yrs" if isinstance(exp, (int, float)) else str(exp)))
    if low.get("performance_rating") is not None:
        fields.append(("Rating", f"{low['performance_rating']} / 5"))
    if low.get("join_date"):
        fields.append(("Joined", str(low["join_date"])))
    if low.get("city") and len(fields) < 6:
        fields.append(("Office", str(low["city"])))

    badges_html = ""
    if code:
        badges_html += f'<span class="pill neutral">{html.escape(code)}</span>'
    if status:
        badges_html += f'<span class="pill {status_cls}">{html.escape(status)}</span>'

    grid_html = "".join(
        f'<div><div class="emp-field-label">{html.escape(label)}</div>'
        f'<div class="emp-field-val">{html.escape(val)}</div></div>'
        for label, val in fields
    )
    st.markdown(
        f"""
        <div class="emp-card">
          <div class="emp-head">
            <div class="emp-avatar">{html.escape(_initials(str(name)))}</div>
            <div>
              <div class="emp-name">{html.escape(str(name))}</div>
              <div class="emp-sub">{html.escape(' · '.join(sub_bits))}</div>
            </div>
            <div class="emp-badges">{badges_html}</div>
          </div>
          {f'<div class="emp-grid">{grid_html}</div>' if grid_html else ''}
        </div>
        """,
        unsafe_allow_html=True,
    )
    return True


def _render_summary(stats):
    st.markdown(f'<div class="eyebrow">Workforce Analytics · {html.escape(stats["scope"])}</div>', unsafe_allow_html=True)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Headcount", stats["headcount"], f"{stats['active']} active · {stats['on_leave']} leave")
    c2.metric("Total Payroll", format_inr(stats["total_payroll"]))
    c3.metric("Avg Salary", format_inr(stats["avg_salary"]))
    c4.metric("Median Salary", format_inr(stats["median_salary"]))

    c5, c6, c7, c8 = st.columns(4)
    c5.metric("Min Salary", format_inr(stats["min_salary"]))
    c6.metric("Max Salary", format_inr(stats["max_salary"]))
    c7.metric("Avg Experience", f"{stats['avg_experience']} yrs")
    c8.metric("Avg Rating", f"{stats['avg_rating']} / 5")

    tabs = st.tabs(["By Department", "By Office", "By Role", "Top Earners"])
    with tabs[0]:
        df, cfg = _format_df(stats["by_department"])
        st.dataframe(df, hide_index=True, width="stretch", column_config=cfg)
        budget_rows = [d for d in stats["by_department"] if d.get("Budget Used %") is not None]
        if budget_rows:
            st.markdown('<div class="eyebrow">Annual Budget Utilization</div>', unsafe_allow_html=True)
            for d in budget_rows:
                pct = min(100.0, max(0.0, float(d["Budget Used %"])))
                st.caption(
                    f"**{d['Department']}** — {format_inr(d['Total Payroll'])} of {format_inr(d['Budget'])} ({d['Budget Used %']}%)"
                )
                st.progress(pct / 100.0)
        if len(df) >= 2:
            st.bar_chart(df.set_index("Department")["Total Payroll"], color="#086653")
    with tabs[1]:
        df, cfg = _format_df(stats["by_city"])
        st.dataframe(df, hide_index=True, width="stretch", column_config=cfg)
        if len(df) >= 2:
            st.bar_chart(df.set_index("Office")["Avg Salary"], color="#086653")
    with tabs[2]:
        df, cfg = _format_df(stats["by_role"])
        st.dataframe(df, hide_index=True, width="stretch", column_config=cfg)
    with tabs[3]:
        df, cfg = _format_df(stats["top_earners"])
        st.dataframe(df, hide_index=True, width="stretch", column_config=cfg)


def _render_schema_popover(emp_count, dept_count):
    st.markdown(f'<div class="eyebrow" style="margin-top:0">Table: employees ({emp_count} rows)</div>', unsafe_allow_html=True)
    emp_schema = pd.DataFrame([
        ("code", "TEXT", f"Primary key (E101–E{100 + emp_count})"),
        ("name", "TEXT", "Full name"),
        ("department", "TEXT", "Engineering, Sales, Product, Operations, Finance, HR"),
        ("title", "TEXT", "Job role"),
        ("city", "TEXT", "Bengaluru, Pune, Hyderabad, Mumbai, Delhi NCR"),
        ("email", "TEXT", "Work email"),
        ("manager", "TEXT", "Manager's code (FK)"),
        ("salary", "INT", "Annual salary in INR"),
        ("join_date", "TEXT", "ISO date YYYY-MM-DD"),
        ("experience_years", "REAL", "Total years"),
        ("performance_rating", "REAL", "Score 1.0–5.0"),
        ("status", "TEXT", "Active / On Leave / Probation"),
    ], columns=["Column", "Type", "Notes"])
    st.dataframe(emp_schema, hide_index=True, width="stretch")
    st.markdown(f'<div class="eyebrow">Table: departments ({dept_count} rows)</div>', unsafe_allow_html=True)
    dept_schema = pd.DataFrame([
        ("name", "TEXT", "Primary key"),
        ("annual_budget", "INT", "Annual budget in INR"),
        ("target_headcount", "INT", "Planned team size"),
        ("hq_city", "TEXT", "Headquarters city"),
    ], columns=["Column", "Type", "Notes"])
    st.dataframe(dept_schema, hide_index=True, width="stretch")


def show_answer(answer):
    with st.chat_message("assistant", avatar=":material/analytics:"):
        plan = answer.get("plan") or {}
        mode = plan.get("mode", "")
        if mode in ("sql", "summary", "chat", "blocked"):
            labels = {
                "sql": ("SQL Query", "mode-sql"),
                "summary": ("Analytics Summary", "mode-summary"),
                "chat": ("Chat", "mode-chat"),
                "blocked": ("Read-only Guard", "mode-blocked"),
            }
            tag, cls = labels[mode]
            st.markdown(f'<span class="mode-tag {cls}">{tag}</span>', unsafe_allow_html=True)

        st.markdown(answer["text"])

        if answer.get("stats"):
            _render_summary(answer["stats"])
        elif answer.get("rows"):
            rows = answer["rows"]
            if len(rows) == 1 and _render_employee_card(rows[0]):
                pass
            else:
                df, cfg = _format_df(rows)
                st.dataframe(df, hide_index=True, width="stretch", column_config=cfg)
                _maybe_chart(df)

        if plan:
            secs = answer.get("seconds", 0.0)
            if mode == "sql":
                with st.expander(f"SQL & query details · {secs:.1f} s"):
                    if plan.get("sql"):
                        st.code(plan["sql"], language="sql")
                    meta = {k: v for k, v in plan.items() if k != "sql"}
                    st.json(meta)
            elif mode == "summary":
                with st.expander(f"Analytics details · {secs:.2f} s"):
                    st.json(plan)
            else:
                with st.expander(f"Reply details · {secs:.1f} s"):
                    st.json(plan)


# --- App Shell ---
state = st.session_state
state.setdefault("turns", [])
state.setdefault("focus", None)

engine = database(CACHE_VERSION)
emp_count, dept_count = _db_counts(engine)

top_l, top_m, top_r = st.columns([2.5, 0.95, 1.0], vertical_alignment="center")
top_l.markdown(
    f'<div class="pill-row">'
    f'<span class="pill"><span class="dot"></span>Local · Read-only</span>'
    f'<span class="pill neutral">{emp_count} employees · {dept_count} depts</span>'
    f'</div>',
    unsafe_allow_html=True,
)
with top_m.popover("Schema", icon=":material/database:", width="stretch"):
    _render_schema_popover(emp_count, dept_count)
if top_r.button("New chat", icon=":material/add:", width="stretch"):
    state.turns = []
    state.focus = None
    st.rerun()

st.markdown(
    """
    <div class="hero-card">
      <div class="hero-title">People</div>
      <p class="hero-sub">
        Ask anything about your local SQLite database — salaries, rankings, summaries,
        department budgets, reporting lines — or just chat naturally.
      </p>
    </div>
    """,
    unsafe_allow_html=True,
)

if not MODEL.exists():
    st.info("Download the local model once, then refresh this page.")
    st.code("python download_model.py", language="bash")
    st.stop()

if state.focus:
    fc_l, fc_r = st.columns([4.2, 0.9], vertical_alignment="center")
    fc_label = _focus_label(engine, state.focus)
    fc_l.markdown(
        f'<div class="focus-bar">Follow-up context: <b>{html.escape(fc_label)}</b> — ask e.g. <i>"What is their salary?"</i> or <i>"Who reports to them?"</i></div>',
        unsafe_allow_html=True,
    )
    if fc_r.button("Clear", key="clear_focus", width="stretch"):
        state.focus = None
        st.rerun()

sample = None
if not state.turns:
    st.markdown('<div class="eyebrow">Analytics & SQL</div>', unsafe_allow_html=True)
    a1, a2 = st.columns(2)
    analytics_prompts = [
        ("Get me top 10 employees by salary", "leaderboard"),
        ("Provide a full summary", "insights"),
        ("Average salary by department", "bar_chart"),
        ("Compare payroll with department budget", "account_balance"),
    ]
    for i, (label, icon) in enumerate(analytics_prompts):
        if (a1 if i % 2 == 0 else a2).button(label, icon=f":material/{icon}:", width="stretch"):
            sample = label

    st.markdown('<div class="eyebrow">Directory & Chat</div>', unsafe_allow_html=True)
    d1, d2 = st.columns(2)
    other_prompts = [
        ("Who manages Arjun Rao?", "account_tree"),
        ("List account executives in Bengaluru", "location_on"),
        ("What can you do?", "auto_awesome"),
        ("Hi! Tell me a fun fact", "chat"),
    ]
    for i, (label, icon) in enumerate(other_prompts):
        if (d1 if i % 2 == 0 else d2).button(label, icon=f":material/{icon}:", width="stretch"):
            sample = label
else:
    for question, answer in state.turns:
        with st.chat_message("user", avatar=":material/person:"):
            st.text(question)
        show_answer(answer)

question = st.chat_input("Ask any SQL question, request a summary, or say hi…", max_chars=400) or sample
if question:
    with st.chat_message("user", avatar=":material/person:"):
        st.text(question)
    with st.spinner("Thinking & querying locally…"):
        result = ask(question)
    state.turns = (state.turns + [(question, result)])[-20:]
    st.rerun()
