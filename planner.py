"""Flexible local text-to-SQL planner, summary narrator, and normal chat using Qwen2.5 1.5B."""
import json
import re
from threading import Lock
from download_model import MODEL
from directory import (
    SCHEMA_DESC,
    detect_focus_code,
    format_inr,
    run_sql,
    summary_stats,
    validate_sql,
)

MODES = ("sql", "summary", "chat", "blocked")
ROUTE_SCHEMA = {
    "type": "object",
    "properties": {
        "mode": {"type": "string", "enum": list(MODES)},
        "sql": {"type": "string"},
    },
    "required": ["mode", "sql"],
    "additionalProperties": False,
}

# Only destructive/write requests are blocked. All fictional employee & salary reads are allowed.
WRITE_INTENT = re.compile(
    r"\b(delete|drop|truncate|insert|update|alter|modify|erase|wipe|destroy)\b|"
    r"\b(remove|edit|change|reset|fire|hire|set)\s+(?:an?\s+|the\s+|my\s+|their\s+|his\s+|her\s+|[\w’']+\s+)?"
    r"(?:employee|staff|record|row|table|database|db|salary|salaries|email|title|city|department|manager|rating|budget|status)\b",
    re.I,
)

SUMMARY_INTENT = re.compile(
    r"\b(?:provide|give|show|generate|create|build|tell|share|make)?\s*(?:me\s+)?(?:a\s+|an\s+|the\s+|full\s+|complete\s+|overall\s+|company\s+|workforce\s+|employee\s+|department\s+|team\s+|salary\s+|hr\s+|sales\s+|engineering\s+|product\s+|finance\s+|operations\s+)*"
    r"(?:summary|overview|statistics|stats|analytics|insights|report|dashboard|snapshot|breakdown)\b",
    re.I,
)

PRONOUN_REF = re.compile(
    r"\b(he|him|his|she|her|hers|they|them|their|theirs|this\s+(?:employee|person)|that\s+(?:employee|person)|same\s+(?:employee|person))\b",
    re.I,
)

# Instant, accurate replies for assistant identity / capabilities questions.
META_CAPABILITIES = re.compile(
    r"^(?:hey[,!\s]+|hi[,!\s]+|hello[,!\s]+)?(?:"
    r"what(?:'s|’s|\s+is)\s+(?:your|ur)\s+name|"
    r"who\s+are\s+(?:you|u)|"
    r"what\s+(?:can|do)\s+(?:you|u)\s+do|"
    r"what\s+(?:you|u)\s+can\s+do|"
    r"how\s+(?:can|do)\s+(?:you|u)\s+help(?:\s+me)?|"
    r"what\s+(?:are|is)\s+(?:your|ur)\s+(?:features|capabilities)|"
    r"help(?:\s+me)?"
    r")[\s?!.]*$",
    re.I,
)

CAPABILITIES_TEXT = (
    "I'm **People**, your local AI employee analytics assistant — running completely offline on this device.\n\n"
    "Here is what I can do:\n"
    "- **Flexible SQL queries:** rankings, filters, joins, averages, and comparisons (e.g., *\"get me top 10 employees by salary\"*, *\"list account executives in Bengaluru\"*, *\"get 10 emp\"*)\n"
    "- **Summaries & KPI dashboards:** company, department, or office statistics with budget usage and charts (e.g., *\"provide summary\"*, *\"stats for Engineering\"*)\n"
    "- **Org & people lookups:** managers, direct reports, emails, ratings, experience, and follow-ups (*\"Who manages Arjun Rao?\"* → *\"What is her salary?\"*)\n"
    "- **Normal chat:** greetings, small talk, and general questions\n\n"
    "Database access is **read-only**, so edits and deletions are disabled."
)

# Normalize shorthand like "emp" / "emps" -> "employees" only for SQL understanding (keep original for chat).
SHORTHAND_EMP = re.compile(r"\bemps?\b", re.I)

FACET_DEPT = {
    "Engineering": re.compile(r"\b(engineering|engineers?|eng)\b", re.I),
    "Sales": re.compile(r"\bsales\b", re.I),
    "Product": re.compile(r"\bproduct\b", re.I),
    "Operations": re.compile(r"\b(operations|ops)\b", re.I),
    "Finance": re.compile(r"\bfinance\b", re.I),
    "HR": re.compile(r"\b(hr|human resources)\b", re.I),
}
FACET_CITY = {
    "Bengaluru": re.compile(r"\b(bengaluru|bangalore|blr)\b", re.I),
    "Pune": re.compile(r"\bpune\b", re.I),
    "Hyderabad": re.compile(r"\b(hyderabad|hyd)\b", re.I),
    "Mumbai": re.compile(r"\bmumbai\b", re.I),
    "Delhi NCR": re.compile(r"\b(delhi\s*ncr|delhi|ncr|gurgaon|gurugram|noida)\b", re.I),
}

SQL_PROMPT = f"""You are a SQLite query planner for a local employee analytics app.
{SCHEMA_DESC}

Return JSON with keys "mode" and "sql":
- mode "sql": generate a single read-only SQLite SELECT query for any question about employees (including shorthand "emp"), salaries, managers, emails, teams, offices, budgets, experience, ratings, join dates, status, counts, rankings, or comparisons.
- mode "summary": ONLY for broad requests asking for an overall summary, overview, statistics, analytics, or report of the database (set sql to "").
- mode "chat": for greetings, thanks, small talk, or general questions unrelated to the company database (set sql to "").
- mode "blocked": for requests to insert, update, delete, edit, or drop data (set sql to "").

SQLite rules:
- Use only SELECT or WITH ... SELECT. Never modify data.
- Select clear, helpful columns including code and name when returning employees.
- For manager lookup, self-join employees e JOIN employees m ON e.manager = m.code.
- For direct reports, WHERE e.manager = (SELECT code FROM employees WHERE ...).
- For partial/first name searches, use LOWER(name) LIKE '%term%'.
- For department budgets/targets, JOIN departments d ON e.department = d.name.
- Always treat "emp" / "emps" / "staff" as employees. Use LIMIT when the user asks for N rows.

Examples:
get me top 10 employee from their salary => {{"mode":"sql","sql":"SELECT code, name, department, title, city, salary FROM employees ORDER BY salary DESC LIMIT 10"}}
get 10 emp => {{"mode":"sql","sql":"SELECT code, name, department, title, city, salary, experience_years, performance_rating FROM employees LIMIT 10"}}
give me the emp list of account executives in bengaluru => {{"mode":"sql","sql":"SELECT code, name, department, title, city, salary, email FROM employees WHERE LOWER(title) LIKE '%account executive%' AND LOWER(city) = 'bengaluru'"}}
average salary by department => {{"mode":"sql","sql":"SELECT department, COUNT(*) AS headcount, ROUND(AVG(salary)) AS avg_salary, MIN(salary) AS min_salary, MAX(salary) AS max_salary FROM employees GROUP BY department ORDER BY avg_salary DESC"}}
compare payroll with department budget => {{"mode":"sql","sql":"SELECT d.name AS department, d.annual_budget, SUM(e.salary) AS total_payroll, ROUND(SUM(e.salary) * 100.0 / d.annual_budget, 1) AS budget_used_pct FROM departments d LEFT JOIN employees e ON e.department = d.name GROUP BY d.name ORDER BY budget_used_pct DESC"}}
Who manages Arjun Rao? => {{"mode":"sql","sql":"SELECT m.code, m.name, m.title, m.department, m.city, m.email FROM employees e JOIN employees m ON e.manager = m.code WHERE LOWER(e.name) = 'arjun rao'"}}
Who reports to Meera Nair? => {{"mode":"sql","sql":"SELECT r.code, r.name, r.title, r.department, r.city, r.salary FROM employees r JOIN employees m ON r.manager = m.code WHERE LOWER(m.name) = 'meera nair' ORDER BY r.name"}}
Show backend developers in Bengaluru => {{"mode":"sql","sql":"SELECT code, name, title, department, city, salary, email FROM employees WHERE LOWER(title) LIKE '%backend%' AND city = 'Bengaluru'"}}
How many people work in HR? => {{"mode":"sql","sql":"SELECT COUNT(*) AS count FROM employees WHERE department = 'HR'"}}
Tell me about Arjun => {{"mode":"sql","sql":"SELECT code, name, department, title, city, salary, email FROM employees WHERE LOWER(name) LIKE '%arjun%' ORDER BY name"}}
Find E104 => {{"mode":"sql","sql":"SELECT code, name, department, title, city, email, salary, join_date, experience_years, performance_rating, status FROM employees WHERE code = 'E104'"}}
Who has the highest performance rating? => {{"mode":"sql","sql":"SELECT code, name, department, title, performance_rating, salary FROM employees ORDER BY performance_rating DESC, salary DESC LIMIT 3"}}
provide summary => {{"mode":"summary","sql":""}}
give me statistics for Engineering => {{"mode":"summary","sql":""}}
Hi, how are you? => {{"mode":"chat","sql":""}}
What is Python? => {{"mode":"chat","sql":""}}
How many days are in a week? => {{"mode":"chat","sql":""}}
Delete Arjun's record => {{"mode":"blocked","sql":""}}"""

FIX_SQL_PROMPT = f"""Fix a failing SQLite SELECT query for this schema:
{SCHEMA_DESC}

Return JSON with keys "sql" (a single valid read-only SELECT statement).
Use exact column and table names from the schema. Never modify data."""

FIX_SCHEMA = {
    "type": "object",
    "properties": {"sql": {"type": "string"}},
    "required": ["sql"],
    "additionalProperties": False,
}

ANSWER_PROMPT = (
    "You are People, a concise data analyst assistant. "
    "Answer the user's question strictly using the provided SQL query results in 1 short sentence. "
    "Never invent values, rows, or names. Keep exact numbers and names intact. "
    "Use ₹ formatting exactly as shown in the JSON. Do not repeat every field since the card/table is shown below."
)

SUMMARY_PROMPT = (
    "You are People, a concise workforce analytics assistant. "
    "Write a clear executive summary (3-5 crisp sentences or bullet points) strictly using the provided JSON statistics. "
    "Never invent numbers or names. Highlight headcount, payroll/salary range, top earners, department/budget usage, and performance."
)

CHAT_PROMPT = (
    "You are People, a friendly and concise local AI assistant inside an employee analytics app. "
    "Reply naturally to greetings, small talk, and general questions. "
    "In chat mode you do not see the employee database, so never invent employee names, salaries, emails, or counts. "
    "If the user asks about company data, tell them you can query the local employee database for anything—rankings, salaries, summaries, budgets, managers, or filters. "
    "You have no internet access or live external data."
)

WRITE_REFUSAL = "This app runs in read-only mode. I can answer any read or analytics query on the local database, including salaries, summaries, and rankings, but edits and deletions are disabled."
HELP = "Try asking any question about employees, salaries, ratings, budgets, managers, or ask for a company summary — or just chat normally."


class Interpreter:
    def __init__(self):
        from llama_cpp import Llama
        self.lock = Lock()
        self.llm = Llama(
            model_path=str(MODEL),
            chat_format="chatml",
            n_ctx=4096,
            n_threads=4,
            n_gpu_layers=0,
            verbose=False,
        )

    def _complete_json(self, system, user, schema, max_tokens=220):
        with self.lock:
            result = self.llm.create_chat_completion(
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                response_format={"type": "json_object", "schema": schema},
                temperature=0,
                max_tokens=max_tokens,
            )
        return json.loads(result["choices"][0]["message"]["content"])

    def _complete_text(self, messages, temperature=0.2, max_tokens=240):
        with self.lock:
            result = self.llm.create_chat_completion(
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
            )
        return result["choices"][0]["message"]["content"].strip()

    def route(self, question, focus=None):
        # Only pass focus when the user actually uses a pronoun or reference to the previous employee.
        use_focus = focus if (focus and PRONOUN_REF.search(question)) else None
        user = question if not use_focus else f"Current focus employee code: {use_focus}\nQuestion: {question}"
        return self._complete_json(SQL_PROMPT, user, ROUTE_SCHEMA, max_tokens=220)

    def fix_sql(self, question, bad_sql, error, focus=None):
        use_focus = focus if (focus and PRONOUN_REF.search(question)) else None
        ctx = f"Current focus employee code: {use_focus}\n" if use_focus else ""
        user = f"{ctx}Question: {question}\nFailed SQL: {bad_sql}\nError: {error}\nReturn a corrected SQLite SELECT query."
        return self._complete_json(FIX_SQL_PROMPT, user, FIX_SCHEMA, max_tokens=220)["sql"]

    def summarize_rows(self, question, sql, rows, truncated=False):
        preview = json.dumps(rows[:15], ensure_ascii=False)
        if len(preview) > 3000:
            preview = preview[:3000] + "..."
        note = " (truncated to first 100 rows)" if truncated else ""
        user = f"Question: {question}\nSQL: {sql}\nRows returned: {len(rows)}{note}\nData (JSON): {preview}"
        return self._complete_text(
            [{"role": "system", "content": ANSWER_PROMPT}, {"role": "user", "content": user}],
            temperature=0.1,
            max_tokens=180,
        )

    def summarize_overview(self, question, stats):
        compact = {
            "scope": stats["scope"],
            "headcount": stats["headcount"],
            "active": stats["active"],
            "on_leave": stats["on_leave"],
            "total_payroll_inr": stats["total_payroll"],
            "avg_salary_inr": stats["avg_salary"],
            "median_salary_inr": stats["median_salary"],
            "min_salary_inr": stats["min_salary"],
            "max_salary_inr": stats["max_salary"],
            "avg_experience_years": stats["avg_experience"],
            "avg_performance_rating": stats["avg_rating"],
            "earliest_join": stats["earliest_join"],
            "latest_join": stats["latest_join"],
            "by_department": stats["by_department"],
            "by_city": stats["by_city"],
            "top_3_earners": stats["top_earners"][:3],
        }
        user = f"Question: {question}\nStatistics (JSON): {json.dumps(compact, ensure_ascii=False)}"
        return self._complete_text(
            [{"role": "system", "content": SUMMARY_PROMPT}, {"role": "user", "content": user}],
            temperature=0.15,
            max_tokens=260,
        )

    def chat(self, question, history=()):
        messages = [{"role": "system", "content": CHAT_PROMPT}]
        budget = 2400
        recent = []
        for user_text, answer in reversed(history[-6:]):
            reply = (answer.get("text", "") if isinstance(answer, dict) else str(answer)).strip()
            cost = len(user_text) + len(reply)
            if not reply or cost > budget:
                break
            budget -= cost
            recent.append({"role": "assistant", "content": reply})
            recent.append({"role": "user", "content": user_text})
        messages.extend(reversed(recent))
        messages.append({"role": "user", "content": question})
        return self._complete_text(messages, temperature=0.6, max_tokens=256)


def _extract_scope(q):
    department = next((name for name, pat in FACET_DEPT.items() if pat.search(q)), None)
    city = next((name for name, pat in FACET_CITY.items() if pat.search(q)), None)
    return department, city


def _is_summary_request(q):
    return bool(SUMMARY_INTENT.search(q)) and not re.search(
        r"\b(top\s+\d+|highest|lowest|email|manager|reports?\s+to|salary\s+of|who\s+is|find\s+e\d{3})\b",
        q,
        re.I,
    )


def _format_preview_rows(rows):
    formatted = []
    for row in rows[:15]:
        item = {}
        for col, val in row.items():
            if isinstance(val, (int, float)) and re.search(r"salary|payroll|budget|pay|earn", col, re.I) and not re.search(r"pct|percent|%", col, re.I):
                item[col] = format_inr(val)
            else:
                item[col] = val
        formatted.append(item)
    return formatted


def _rich_summary_text(stats):
    top = stats["top_earners"][0]
    by_dept = stats["by_department"]
    top_dept = max(by_dept, key=lambda d: d["Total Payroll"])
    budget_bits = [
        f"{d['Department']} {d['Budget Used %']}%"
        for d in by_dept
        if d.get("Budget Used %") is not None
    ]
    lines = [
        f"**{stats['scope']} summary** ({stats['headcount']} employees: {stats['active']} active, {stats['on_leave']} on leave)",
        f"- **Payroll:** {format_inr(stats['total_payroll'])} total · avg {format_inr(stats['avg_salary'])} · median {format_inr(stats['median_salary'])} · range {format_inr(stats['min_salary'])}–{format_inr(stats['max_salary'])}",
        f"- **Highest earner:** {top['Name']} ({top['Role']}, {format_inr(top['Salary'])})",
        f"- **Largest payroll team:** {top_dept['Department']} ({top_dept['Headcount']} employees, {format_inr(top_dept['Total Payroll'])})",
        f"- **Experience & performance:** avg {stats['avg_experience']} yrs · avg rating {stats['avg_rating']}/5 · joined {stats['earliest_join']} to {stats['latest_join']}",
    ]
    if budget_bits:
        lines.append(f"- **Budget utilization:** {' · '.join(budget_bits)}")
    return "\n".join(lines)


def _build_answer_for_rows(question, sql, rows, truncated, model):
    if not rows:
        return "No matching records were found in the local database."
    if len(rows) == 1 and len(rows[0]) == 1:
        col, val = next(iter(rows[0].items()))
        if val is None:
            return "No matching value was found."
        if isinstance(val, (int, float)) and re.search(r"salary|payroll|budget|pay|earn", col, re.I):
            return f"**{col.replace('_', ' ').title()}:** {format_inr(val)}"
        return f"**{col.replace('_', ' ').title()}:** {val}"
    # Fast, exact 1-line intro for single-employee profile rows (card below displays all fields).
    if len(rows) == 1 and len(rows[0]) >= 4:
        low = {k.lower(): v for k, v in rows[0].items()}
        name = low.get("name") or low.get("employee_name")
        if name:
            bits = [str(low[k]) for k in ("title", "role", "department", "city") if low.get(k)]
            summary = f"Found **{name}**"
            if bits:
                summary += f" — {' · '.join(bits)}"
            if isinstance(low.get("salary"), (int, float)):
                summary += f" ({format_inr(low['salary'])})"
            if re.search(r"\bwho\s+manages\b|\bmanager\b", question, re.I):
                summary = f"Manager found: **{name}**" + (f" ({' · '.join(bits)})" if bits else "")
            return summary + "."
    if len(rows) > 3:
        suffix = " (showing first 100)" if truncated else ""
        first = rows[0]
        last = rows[-1]
        name_col = next((c for c in first if re.search(r"^(name|employee|department|city|title|role)$", c, re.I)), None)
        sal_col = next((c for c in first if re.search(r"salary|payroll|budget", c, re.I) and isinstance(first[c], (int, float))), None)
        if name_col and sal_col:
            return (
                f"Showing **{len(rows)} rows**{suffix}. "
                f"First: **{first[name_col]}** ({format_inr(first[sal_col])}) · "
                f"Last: **{last[name_col]}** ({format_inr(last[sal_col])})."
            )
        return f"Showing **{len(rows)} matching rows**{suffix}."
    try:
        text = model.summarize_rows(question, sql, _format_preview_rows(rows), truncated=truncated)
        if text:
            return text
    except Exception:
        pass
    suffix = " (showing first 100)" if truncated else ""
    return f"Found {len(rows)} row{'s' if len(rows) != 1 else ''}{suffix}."


def answer_question(question, engine, model, focus=None, history=()):
    """Route a user message to summary analytics, self-healing read-only SQL, or normal chat."""
    q = " ".join(question.split())
    if not q or len(q) > 400:
        return dict(text=HELP, rows=[], plan=None, stats=None, focus=focus)

    if WRITE_INTENT.search(q):
        return dict(text=WRITE_REFUSAL, rows=[], plan={"mode": "blocked"}, stats=None, focus=focus)

    if META_CAPABILITIES.match(q):
        return dict(text=CAPABILITIES_TEXT, rows=[], plan={"mode": "chat", "kind": "capabilities"}, stats=None, focus=focus)

    # Expand shorthand "emp" / "emps" -> "employees" for short listing commands like "get 10 emp" or "top 10 emp".
    short_list = re.fullmatch(
        r"(?:(?:get|show|list|give\s+me|fetch)\s+)?(?:the\s+)?(first\s+|top\s+)?(\d{1,3})\s+(?:emp|emps|employees?|staff|people)(?:\s+(?:by|from)\s+(?:their\s+)?salary)?[?.!]*",
        q,
        re.I,
    )
    if short_list:
        is_top = bool(short_list.group(1)) or ("salary" in q.lower())
        n = max(1, min(100, int(short_list.group(2))))
        order = " ORDER BY salary DESC" if is_top else ""
        sql = f"SELECT code, name, department, title, city, salary, experience_years, performance_rating, status FROM employees{order} LIMIT {n}"
        safe_sql, _cols, rows, truncated = run_sql(engine, sql)
        text = _build_answer_for_rows(q, safe_sql, rows, truncated, model)
        return dict(
            text=text,
            rows=rows,
            plan={"mode": "sql", "sql": safe_sql, "row_count": len(rows), "truncated": truncated},
            stats=None,
            focus=detect_focus_code(engine, rows),
        )

    # Fast deterministic route for broad summary / statistics requests.
    if _is_summary_request(q):
        dept, city = _extract_scope(q)
        stats = summary_stats(engine, department=dept, city=city)
        if not stats:
            return dict(
                text="No employees matched that summary filter.",
                rows=[],
                plan={"mode": "summary", "department": dept, "city": city},
                stats=None,
                focus=None,
            )
        text = _rich_summary_text(stats)
        return dict(
            text=text,
            rows=[],
            plan={"mode": "summary", "department": dept, "city": city},
            stats=stats,
            focus=None,
        )

    # Use Qwen to decide between flexible SQL, summary, chat, or blocked.
    decision = model.route(q, focus=focus)
    if not isinstance(decision, dict) or decision.get("mode") not in MODES:
        return dict(text=HELP, rows=[], plan=None, stats=None, focus=focus)

    mode = decision["mode"]
    if mode == "blocked":
        return dict(text=WRITE_REFUSAL, rows=[], plan={"mode": "blocked"}, stats=None, focus=focus)

    if mode == "chat":
        text = model.chat(q, history)
        return dict(text=text, rows=[], plan={"mode": "chat"}, stats=None, focus=focus)

    if mode == "summary":
        dept, city = _extract_scope(q)
        stats = summary_stats(engine, department=dept, city=city)
        if not stats:
            return dict(text="No employees matched that summary filter.", rows=[], plan={"mode": "summary"}, stats=None, focus=None)
        text = _rich_summary_text(stats)
        return dict(
            text=text,
            rows=[],
            plan={"mode": "summary", "department": dept, "city": city},
            stats=stats,
            focus=None,
        )

    # mode == "sql": validate, execute, and auto-repair once on error.
    sql = decision.get("sql", "")
    retried = False
    last_error = None
    for attempt in range(2):
        try:
            safe_sql, _cols, rows, truncated = run_sql(engine, sql)
            new_focus = detect_focus_code(engine, rows)
            text = _build_answer_for_rows(q, safe_sql, rows, truncated, model)
            plan = {"mode": "sql", "sql": safe_sql, "row_count": len(rows), "truncated": truncated}
            if retried:
                plan["retried"] = True
            return dict(text=text, rows=rows, plan=plan, stats=None, focus=new_focus)
        except Exception as err:
            last_error = str(err)
            if attempt == 0:
                retried = True
                try:
                    sql = model.fix_sql(q, sql, last_error, focus=focus)
                except Exception:
                    break

    return dict(
        text=f"I couldn't build a valid read-only query for that question ({last_error}). Try rephrasing it.",
        rows=[],
        plan={"mode": "sql", "sql": sql, "error": last_error, "retried": retried},
        stats=None,
        focus=focus,
    )
