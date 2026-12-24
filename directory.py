"""Fictional employee & department data, safe read-only SQL execution, and analytics."""
from pathlib import Path
import random
import re
import sqlite3
from statistics import median
from sqlalchemy import Float, Integer, String, create_engine, event, func, inspect, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

DB = Path(__file__).resolve().with_name("demo.db")
MAX_ROWS = 100
DEFAULT_DEMO_COUNT = 500
OLD_EMPLOYEE_COLS = {"code", "name", "department", "title", "city", "email", "manager"}


class Base(DeclarativeBase):
    pass


class Employee(Base):
    __tablename__ = "employees"
    code: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str]
    department: Mapped[str]
    title: Mapped[str]
    city: Mapped[str]
    email: Mapped[str] = mapped_column(unique=True)
    manager: Mapped[str | None]
    salary: Mapped[int] = mapped_column(Integer)
    join_date: Mapped[str] = mapped_column(String)
    experience_years: Mapped[float] = mapped_column(Float)
    performance_rating: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String, default="Active")


class Department(Base):
    __tablename__ = "departments"
    name: Mapped[str] = mapped_column(String, primary_key=True)
    annual_budget: Mapped[int] = mapped_column(Integer)
    target_headcount: Mapped[int] = mapped_column(Integer)
    hq_city: Mapped[str] = mapped_column(String)


# (code, name, department, title, city, manager, salary_inr, join_date, experience_years, performance_rating, status)
SAMPLE = [
    ("E101", "Meera Nair", "Engineering", "Engineering Manager", "Bengaluru", None, 3200000, "2019-03-15", 11.5, 4.7, "Active"),
    ("E102", "Arjun Rao", "Engineering", "Backend Developer", "Bengaluru", "E101", 1950000, "2021-07-01", 6.0, 4.5, "Active"),
    ("E103", "Asha Patel", "Engineering", "Frontend Developer", "Pune", "E101", 1750000, "2022-01-10", 5.0, 4.3, "Active"),
    ("E104", "Kiran Das", "Engineering", "Backend Developer", "Hyderabad", "E101", 1850000, "2021-11-18", 5.5, 4.1, "Active"),
    ("E105", "Neha Jain", "Engineering", "QA Engineer", "Bengaluru", "E101", 1350000, "2023-04-03", 3.5, 4.4, "Active"),
    ("E106", "Priya Shah", "HR", "HR Manager", "Pune", None, 2250000, "2020-02-12", 9.0, 4.6, "Active"),
    ("E107", "Rahul Kumar", "HR", "Recruiter", "Bengaluru", "E106", 1050000, "2022-09-05", 3.0, 3.9, "Active"),
    ("E108", "Ananya Roy", "HR", "Recruiter", "Pune", "E106", 1150000, "2023-06-20", 4.0, 4.2, "On Leave"),
    ("E109", "Vikram Iyer", "Sales", "Sales Manager", "Hyderabad", None, 2750000, "2018-10-08", 10.5, 4.8, "Active"),
    ("E110", "Arjun Sen", "Sales", "Account Executive", "Pune", "E109", 1500000, "2021-05-17", 4.5, 4.0, "Active"),
    ("E111", "Sana Ali", "Sales", "Account Executive", "Bengaluru", "E109", 1650000, "2022-08-22", 5.0, 4.5, "Active"),
    ("E112", "Dev Joshi", "Sales", "Account Executive", "Hyderabad", "E109", 1420000, "2024-01-15", 2.5, 3.8, "Active"),
]

SAMPLE_DEPARTMENTS = [
    ("Engineering", 12500000, 6, "Bengaluru"),
    ("HR", 5500000, 4, "Pune"),
    ("Sales", 9000000, 5, "Hyderabad"),
]

SCHEMA_DESC = """SQLite tables:
1. employees (
     code TEXT PRIMARY KEY,           -- e.g. 'E101'..'E600' (500 employees)
     name TEXT,                       -- full name, e.g. 'Arjun Rao'
     department TEXT,                 -- 'Engineering', 'Sales', 'Product', 'Operations', 'Finance', or 'HR'
     title TEXT,                      -- e.g. 'Backend Developer', 'Engineering Manager', 'HR Manager', 'Recruiter', 'Sales Manager', 'Account Executive', 'Product Manager', 'Finance Manager', 'Operations Manager', 'DevOps Engineer', 'QA Engineer'
     city TEXT,                       -- 'Bengaluru', 'Pune', 'Hyderabad', 'Mumbai', or 'Delhi NCR'
     email TEXT,                      -- work email
     manager TEXT NULL,               -- manager's employee code (self-references employees.code)
     salary INTEGER,                  -- annual salary in INR (e.g. 1950000)
     join_date TEXT,                  -- ISO date 'YYYY-MM-DD'
     experience_years REAL,           -- total years of experience
     performance_rating REAL,         -- rating from 1.0 to 5.0
     status TEXT                      -- 'Active', 'On Leave', or 'Probation'
   )
2. departments (
     name TEXT PRIMARY KEY,           -- matches employees.department
     annual_budget INTEGER,           -- annual salary budget in INR
     target_headcount INTEGER,        -- planned team size
     hq_city TEXT                     -- department HQ city
   )"""

_FIRST_NAMES = [
    "Aarav", "Aditi", "Akash", "Alok", "Amit", "Ananya", "Anil", "Anjali", "Ankita", "Arjun",
    "Arpita", "Aryan", "Asha", "Ashish", "Bhavna", "Chaitanya", "Deepak", "Deepika", "Dev", "Divya",
    "Farhan", "Gaurav", "Geeta", "Harsh", "Harshita", "Ishaan", "Isha", "Jay", "Jyoti", "Kabir",
    "Karan", "Kavita", "Kiran", "Kriti", "Lakshmi", "Madhav", "Manish", "Meera", "Mohit", "Nandini",
    "Naveen", "Neelam", "Neha", "Nikhil", "Nisha", "Omkar", "Pallavi", "Pankaj", "Pooja", "Pranav",
    "Pratik", "Priya", "Rahul", "Rajesh", "Rakesh", "Rashmi", "Ravi", "Rekha", "Rhea", "Rishabh",
    "Rohan", "Ruchi", "Sagar", "Sahil", "Sana", "Sanjay", "Shreya", "Siddharth", "Simran", "Sneha",
    "Sonal", "Suresh", "Swati", "Tanvi", "Tarun", "Tushar", "Varun", "Vedant", "Vidya", "Vikram",
    "Vishal", "Yash", "Zoya",
]
_LAST_NAMES = [
    "Agarwal", "Ali", "Bansal", "Bhat", "Bose", "Chaudhary", "Chauhan", "Das", "Desai", "Deshmukh",
    "Dutta", "Gandhi", "Ghosh", "Gill", "Gupta", "Iyer", "Jain", "Jha", "Joshi", "Kapoor",
    "Khan", "Khanna", "Kulkarni", "Kumar", "Malhotra", "Mehta", "Menon", "Mishra", "Nair", "Patel",
    "Pillai", "Prasad", "Rao", "Reddy", "Roy", "Saha", "Saxena", "Sen", "Sethi", "Shah",
    "Sharma", "Shetty", "Shukla", "Singh", "Sinha", "Srivastava", "Thakur", "Tiwari", "Verma", "Yadav",
]
_CITIES = ("Bengaluru", "Pune", "Hyderabad", "Mumbai", "Delhi NCR")
_CITY_WEIGHTS = (34, 20, 20, 14, 12)
_DEPT_PLAN = {
    "Engineering": {
        "hq": "Bengaluru",
        "lead": "E101",
        "weight": 34,
        "manager_title": "Engineering Manager",
        "roles": [
            ("Staff Engineer", 2600000, 3500000, 9.0, 14.0),
            ("Senior Backend Developer", 1900000, 2700000, 6.0, 10.5),
            ("Senior Frontend Developer", 1800000, 2600000, 6.0, 10.0),
            ("Backend Developer", 1200000, 2000000, 2.5, 6.5),
            ("Frontend Developer", 1150000, 1900000, 2.5, 6.0),
            ("Full Stack Developer", 1300000, 2100000, 3.0, 7.0),
            ("DevOps Engineer", 1450000, 2350000, 3.5, 8.5),
            ("QA Engineer", 850000, 1500000, 1.5, 5.5),
        ],
    },
    "Sales": {
        "hq": "Hyderabad",
        "lead": "E109",
        "weight": 22,
        "manager_title": "Sales Manager",
        "roles": [
            ("Enterprise Account Executive", 1700000, 2500000, 6.0, 11.0),
            ("Account Executive", 1050000, 1800000, 2.5, 6.5),
            ("Sales Development Rep", 620000, 1100000, 1.0, 3.5),
            ("Solutions Consultant", 1350000, 2100000, 4.0, 8.0),
        ],
    },
    "Product": {
        "hq": "Bengaluru",
        "lead": None,
        "weight": 12,
        "manager_title": "Product Director",
        "roles": [
            ("Senior Product Manager", 2300000, 3200000, 7.0, 12.0),
            ("Product Manager", 1700000, 2500000, 4.0, 8.0),
            ("Senior Product Designer", 1600000, 2350000, 5.0, 9.0),
            ("UX Designer", 950000, 1550000, 2.0, 5.5),
            ("Product Analyst", 1000000, 1650000, 2.0, 5.5),
        ],
    },
    "Operations": {
        "hq": "Mumbai",
        "lead": None,
        "weight": 14,
        "manager_title": "Operations Manager",
        "roles": [
            ("Operations Lead", 1500000, 2200000, 5.5, 10.0),
            ("Supply Chain Analyst", 950000, 1600000, 2.0, 6.0),
            ("Customer Support Lead", 1050000, 1700000, 3.5, 7.5),
            ("Operations Specialist", 650000, 1200000, 1.0, 4.5),
        ],
    },
    "Finance": {
        "hq": "Mumbai",
        "lead": None,
        "weight": 9,
        "manager_title": "Finance Manager",
        "roles": [
            ("Senior Financial Analyst", 1450000, 2150000, 5.0, 9.5),
            ("Financial Analyst", 900000, 1450000, 2.0, 5.5),
            ("Accountant", 700000, 1250000, 1.5, 5.0),
            ("Payroll Specialist", 720000, 1200000, 1.5, 5.0),
        ],
    },
    "HR": {
        "hq": "Pune",
        "lead": "E106",
        "weight": 9,
        "manager_title": "HR Manager",
        "roles": [
            ("HR Business Partner", 1350000, 2000000, 5.0, 9.5),
            ("Technical Recruiter", 950000, 1550000, 2.5, 6.0),
            ("Recruiter", 700000, 1300000, 1.5, 5.0),
            ("L&D Specialist", 900000, 1450000, 2.5, 6.0),
        ],
    },
}

FORBIDDEN_SQL_WORDS = {
    "INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "CREATE", "REPLACE", "TRUNCATE",
    "ATTACH", "DETACH", "PRAGMA", "VACUUM", "REINDEX", "ANALYZE", "BEGIN", "COMMIT",
    "ROLLBACK", "SAVEPOINT", "RELEASE", "LOAD_EXTENSION", "EXEC", "EXECUTE",
}


def format_inr(value):
    return f"₹{int(round(value)):,}"


def _unique_name_and_email(rng, used_names, used_emails):
    for _ in range(100):
        name = f"{rng.choice(_FIRST_NAMES)} {rng.choice(_LAST_NAMES)}"
        if name not in used_names:
            used_names.add(name)
            base = name.lower().replace(" ", ".")
            email = f"{base}@example.com"
            suffix = 2
            while email in used_emails:
                email = f"{base}{suffix}@example.com"
                suffix += 1
            used_emails.add(email)
            return name, email
    # Guaranteed fallback when combinations are exhausted.
    idx = len(used_names) + 1
    first, last = rng.choice(_FIRST_NAMES), rng.choice(_LAST_NAMES)
    name = f"{first} {last} {idx}"
    used_names.add(name)
    email = f"{first.lower()}.{last.lower()}.{idx}@example.com"
    used_emails.add(email)
    return name, email


def _random_join_date(rng, exp_years):
    # More experienced staff tend to have joined earlier, within 2017–2026.
    latest_year = 2026
    earliest_year = max(2017, latest_year - int(max(1, min(9, round(exp_years)))))
    year = rng.randint(earliest_year, latest_year)
    month = rng.randint(1, 10 if year == 2026 else 12)
    day = rng.randint(1, 28)
    return f"{year:04d}-{month:02d}-{day:02d}"


def _build_generated_rows(target_count=DEFAULT_DEMO_COUNT, seed=42):
    rng = random.Random(seed)
    employees = []
    used_names = set()
    used_emails = set()

    for row in SAMPLE:
        code, name, dep, title, city, manager, salary, join_date, exp, rating, status = row
        email = name.lower().replace(" ", ".") + "@example.com"
        used_names.add(name)
        used_emails.add(email)
        employees.append(
            Employee(
                code=code, name=name, department=dep, title=title, city=city,
                manager=manager, email=email, salary=salary, join_date=join_date,
                experience_years=exp, performance_rating=rating, status=status,
            )
        )

    remaining = max(0, target_count - len(employees))
    if remaining == 0:
        depts = [
            Department(name=n, annual_budget=b, target_headcount=t, hq_city=hq)
            for n, b, t, hq in SAMPLE_DEPARTMENTS
        ]
        return employees, depts

    next_num = 101 + len(employees)
    dept_names = list(_DEPT_PLAN.keys())
    dept_weights = [_DEPT_PLAN[d]["weight"] for d in dept_names]

    # Track managers per department so every employee gets a valid org manager.
    dept_managers = {d: ([_DEPT_PLAN[d]["lead"]] if _DEPT_PLAN[d]["lead"] else []) for d in dept_names}

    # Create department heads for newly added departments first.
    for dname in dept_names:
        if not dept_managers[dname] and remaining > 0:
            cfg = _DEPT_PLAN[dname]
            code = f"E{next_num}"
            next_num += 1
            remaining -= 1
            name, email = _unique_name_and_email(rng, used_names, used_emails)
            exp = round(rng.uniform(10.0, 15.5), 1)
            salary = int(round(rng.randint(2700000, 3800000), -4))
            rating = round(min(5.0, max(3.8, rng.gauss(4.45, 0.25))), 1)
            employees.append(
                Employee(
                    code=code, name=name, department=dname, title=cfg["manager_title"],
                    city=cfg["hq"], manager=None, email=email, salary=salary,
                    join_date=_random_join_date(rng, exp), experience_years=exp,
                    performance_rating=rating, status="Active",
                )
            )
            dept_managers[dname].append(code)

    # Add sub-managers (~1 manager per ~18 employees) for realistic span of control.
    num_sub_mgrs = min(remaining, max(0, target_count // 25))
    for _ in range(num_sub_mgrs):
        dname = rng.choices(dept_names, weights=dept_weights, k=1)[0]
        cfg = _DEPT_PLAN[dname]
        code = f"E{next_num}"
        next_num += 1
        remaining -= 1
        name, email = _unique_name_and_email(rng, used_names, used_emails)
        exp = round(rng.uniform(8.0, 13.5), 1)
        salary = int(round(rng.randint(2300000, 3250000), -4))
        rating = round(min(5.0, max(3.5, rng.gauss(4.3, 0.3))), 1)
        city = rng.choices(_CITIES, weights=_CITY_WEIGHTS, k=1)[0]
        status = rng.choices(("Active", "On Leave"), weights=(95, 5), k=1)[0]
        employees.append(
            Employee(
                code=code, name=name, department=dname, title=cfg["manager_title"],
                city=city, manager=dept_managers[dname][0], email=email, salary=salary,
                join_date=_random_join_date(rng, exp), experience_years=exp,
                performance_rating=rating, status=status,
            )
        )
        dept_managers[dname].append(code)

    # Populate remaining individual contributors across departments, roles, and cities.
    for _ in range(remaining):
        dname = rng.choices(dept_names, weights=dept_weights, k=1)[0]
        cfg = _DEPT_PLAN[dname]
        role_title, sal_lo, sal_hi, exp_lo, exp_hi = rng.choice(cfg["roles"])
        code = f"E{next_num}"
        next_num += 1
        name, email = _unique_name_and_email(rng, used_names, used_emails)
        exp = round(rng.uniform(exp_lo, exp_hi), 1)
        # Correlate salary gently with experience inside the role band.
        exp_frac = (exp - exp_lo) / max(0.1, exp_hi - exp_lo)
        base_sal = sal_lo + exp_frac * (sal_hi - sal_lo)
        salary = int(round(max(sal_lo * 0.92, min(sal_hi * 1.08, base_sal * rng.uniform(0.92, 1.08))), -4))
        rating = round(min(5.0, max(2.9, rng.gauss(4.1, 0.42))), 1)
        city = rng.choices(_CITIES, weights=_CITY_WEIGHTS, k=1)[0]
        status = rng.choices(("Active", "On Leave", "Probation"), weights=(92, 5, 3), k=1)[0]
        join_date = _random_join_date(rng, exp)
        if status == "Probation":
            join_date = f"2026-{rng.randint(8, 10):02d}-{rng.randint(1, 28):02d}"
        employees.append(
            Employee(
                code=code, name=name, department=dname, title=role_title,
                city=city, manager=rng.choice(dept_managers[dname]), email=email,
                salary=salary, join_date=join_date, experience_years=exp,
                performance_rating=rating, status=status,
            )
        )

    # Compute realistic department budgets (approx. 80–90% utilized) and target headcount.
    depts = []
    for dname in dept_names:
        members = [e for e in employees if e.department == dname]
        payroll = sum(e.salary for e in members)
        budget = int(round(payroll * rng.uniform(1.12, 1.24), -5))
        target_hc = len(members) + rng.randint(2, max(3, len(members) // 12))
        depts.append(
            Department(name=dname, annual_budget=budget, target_headcount=target_hc, hq_city=_DEPT_PLAN[dname]["hq"])
        )
    return employees, depts


def _seed(setup, target_count=len(SAMPLE)):
    Base.metadata.create_all(setup)
    with Session(setup) as session:
        existing_count = session.scalar(select(func.count()).select_from(Employee))
        if existing_count == 0 or (target_count > len(SAMPLE) and existing_count < target_count):
            if existing_count > 0:
                session.query(Employee).delete()
                session.query(Department).delete()
                session.commit()
            employees, depts = _build_generated_rows(target_count=target_count)
            session.add_all(employees)
            session.add_all(depts)
            session.commit()
        elif not session.scalar(select(func.count()).select_from(Department)):
            for name, budget, target, hq in SAMPLE_DEPARTMENTS:
                session.add(Department(
                    name=name, annual_budget=budget, target_headcount=target, hq_city=hq,
                ))
            session.commit()


def open_demo(path=DB, target_count=None):
    is_default = Path(path).resolve() == DB.resolve()
    if target_count is None:
        target_count = DEFAULT_DEMO_COUNT if is_default else len(SAMPLE)
    url = "sqlite:///" + str(path)
    setup = create_engine(url)
    insp = inspect(setup)
    if insp.has_table("employees"):
        cols = {c["name"] for c in insp.get_columns("employees")}
        if cols == OLD_EMPLOYEE_COLS:
            # Automatically upgrade older fictional demo DB to the enriched schema.
            Base.metadata.drop_all(setup)
    _seed(setup, target_count=target_count)
    setup.dispose()

    engine = create_engine(url)

    @event.listens_for(engine, "connect")
    def read_only(connection, _):
        connection.execute("PRAGMA query_only=ON")

    return engine


def validate_sql(sql):
    """Ensure SQL is a single read-only SELECT / WITH statement."""
    if not isinstance(sql, str):
        raise ValueError("Invalid SQL generated.")
    cleaned = sql.strip()
    # Strip optional markdown code fences.
    fence = re.fullmatch(r"```(?:sql|sqlite)?\s*(.*?)\s*```", cleaned, flags=re.I | re.S)
    if fence:
        cleaned = fence.group(1).strip()
    # Allow at most one trailing semicolon.
    if cleaned.endswith(";"):
        cleaned = cleaned[:-1].strip()
    if not cleaned:
        raise ValueError("Empty SQL query.")
    if "--" in cleaned or "/*" in cleaned or "*/" in cleaned:
        raise ValueError("SQL comments are not allowed.")
    # Strip single-quoted string literals before scanning for semicolons and keywords.
    no_strings = re.sub(r"'(?:''|[^'])*'", "''", cleaned)
    if ";" in no_strings:
        raise ValueError("Only a single SELECT query is allowed.")
    if not re.match(r"^(?:SELECT|WITH)\b", no_strings, flags=re.I):
        raise ValueError("Only read-only SELECT queries are allowed.")
    tokens = {tok.upper() for tok in re.findall(r"\b[A-Za-z_][A-Za-z0-9_]*\b", no_strings)}
    blocked = sorted(tokens & FORBIDDEN_SQL_WORDS)
    if blocked:
        raise ValueError(f"Disallowed SQL operation: {', '.join(blocked)}.")
    return cleaned


def run_sql(engine, sql, max_rows=MAX_ROWS):
    """Validate and execute a single read-only SQLite query."""
    safe_sql = validate_sql(sql)
    with engine.connect() as conn:
        raw = conn.connection.driver_connection
        # Abort runaway queries after ~1M VM steps.
        steps = [0]

        def progress():
            steps[0] += 10000
            return 1 if steps[0] > 1_000_000 else 0

        if isinstance(raw, sqlite3.Connection):
            raw.set_progress_handler(progress, 10000)
        try:
            result = conn.exec_driver_sql(safe_sql)
            columns = list(result.keys())
            fetched = result.fetchmany(max_rows + 1)
        finally:
            if isinstance(raw, sqlite3.Connection):
                raw.set_progress_handler(None, 0)

    truncated = len(fetched) > max_rows
    rows = [dict(zip(columns, r)) for r in fetched[:max_rows]]
    return safe_sql, columns, rows, truncated


def detect_focus_code(engine, rows):
    """Return an employee code if a result cleanly identifies one employee."""
    if len(rows) != 1:
        return None
    row = rows[0]
    lower_map = {k.lower(): v for k, v in row.items()}
    for key in ("code", "id", "employee_code", "emp_code"):
        val = lower_map.get(key)
        if isinstance(val, str) and re.fullmatch(r"E\d{3}", val, re.I):
            return val.upper()
    name_val = lower_map.get("name") or lower_map.get("employee_name") or lower_map.get("employee")
    if isinstance(name_val, str) and name_val.strip():
        with Session(engine) as s:
            matches = s.scalars(select(Employee).where(func.lower(Employee.name) == name_val.strip().lower())).all()
            if len(matches) == 1:
                return matches[0].code
    return None


def summary_stats(engine, department=None, city=None):
    """Compute exact, deterministic workforce & salary statistics from SQLite."""
    filters = []
    if department:
        filters.append(Employee.department == department)
    if city:
        filters.append(Employee.city == city)

    with Session(engine) as s:
        people = s.scalars(select(Employee).where(*filters).order_by(Employee.salary.desc())).all()
        if not people:
            return None
        salaries = [p.salary for p in people]
        exps = [p.experience_years for p in people]
        ratings = [p.performance_rating for p in people]
        total_payroll = sum(salaries)
        avg_salary = total_payroll / len(people)
        med_salary = median(salaries)
        active_count = sum(1 for p in people if p.status == "Active")
        on_leave_count = len(people) - active_count
        managers_set = {p.manager for p in people if p.manager}
        join_dates = sorted(p.join_date for p in people)

        depts = {d.name: d for d in s.scalars(select(Department)).all()}
        dept_rows = []
        dept_names = sorted({p.department for p in people})
        for dname in dept_names:
            group = [p for p in people if p.department == dname]
            d_sal = [p.salary for p in group]
            d_obj = depts.get(dname)
            payroll = sum(d_sal)
            budget = d_obj.annual_budget if d_obj and not city else None
            util = round((payroll / budget) * 100, 1) if budget else None
            dept_rows.append({
                "Department": dname,
                "Headcount": len(group),
                "Target": d_obj.target_headcount if d_obj and not city else None,
                "Total Payroll": payroll,
                "Avg Salary": round(payroll / len(group)),
                "Min Salary": min(d_sal),
                "Max Salary": max(d_sal),
                "Avg Rating": round(sum(p.performance_rating for p in group) / len(group), 2),
                "Budget": budget,
                "Budget Used %": util,
            })

        city_rows = []
        for cname in sorted({p.city for p in people}):
            group = [p for p in people if p.city == cname]
            c_sal = [p.salary for p in group]
            city_rows.append({
                "Office": cname,
                "Headcount": len(group),
                "Total Payroll": sum(c_sal),
                "Avg Salary": round(sum(c_sal) / len(group)),
                "Avg Experience (yrs)": round(sum(p.experience_years for p in group) / len(group), 1),
                "Avg Rating": round(sum(p.performance_rating for p in group) / len(group), 2),
            })

        role_rows = []
        for title in sorted({p.title for p in people}):
            group = [p for p in people if p.title == title]
            r_sal = [p.salary for p in group]
            role_rows.append({
                "Role": title,
                "Count": len(group),
                "Avg Salary": round(sum(r_sal) / len(group)),
                "Min Salary": min(r_sal),
                "Max Salary": max(r_sal),
            })
        role_rows.sort(key=lambda r: r["Avg Salary"], reverse=True)

        top_earners = [
            {
                "ID": p.code,
                "Name": p.name,
                "Role": p.title,
                "Department": p.department,
                "Office": p.city,
                "Salary": p.salary,
                "Rating": p.performance_rating,
            }
            for p in people[:5]
        ]

    scope_parts = []
    if department:
        scope_parts.append(department)
    if city:
        scope_parts.append(city)
    scope = " · ".join(scope_parts) if scope_parts else "Company-wide"

    return {
        "scope": scope,
        "headcount": len(people),
        "active": active_count,
        "on_leave": on_leave_count,
        "managers_count": len(managers_set),
        "total_payroll": total_payroll,
        "avg_salary": round(avg_salary),
        "median_salary": round(med_salary),
        "min_salary": min(salaries),
        "max_salary": max(salaries),
        "avg_experience": round(sum(exps) / len(people), 1),
        "avg_rating": round(sum(ratings) / len(people), 2),
        "earliest_join": join_dates[0],
        "latest_join": join_dates[-1],
        "by_department": dept_rows,
        "by_city": city_rows,
        "by_role": role_rows,
        "top_earners": top_earners,
    }


def card(e):
    return {
        "Name": e.name,
        "ID": e.code,
        "Role": e.title,
        "Team": e.department,
        "Office": e.city,
        "Work email": e.email,
        "Salary": format_inr(e.salary),
        "Joined": e.join_date,
        "Experience": f"{e.experience_years:g} yrs",
        "Rating": e.performance_rating,
        "Status": e.status,
    }


def lookup(engine, plan):
    """Structured directory lookup (kept for direct/legacy callers)."""
    action = plan["action"]
    filters = []
    if term := plan.get("person"):
        filters.append((Employee.code == term.upper()) |
                       Employee.name.icontains(term, autoescape=True))
    for key in ("department", "city"):
        if value := plan.get(key):
            filters.append(getattr(Employee, key) == value)
    if role := plan.get("role"):
        filters.append(Employee.title.icontains(role, autoescape=True))

    with Session(engine) as s:
        if action == "count":
            n = s.scalar(select(func.count()).select_from(Employee).where(*filters))
            return f"{n} employee{'s' if n != 1 else ''} match{'es' if n == 1 else ''} your filters.", [], None
        people = s.scalars(select(Employee).where(*filters).order_by(Employee.name).limit(21)).all()
        if not people:
            return "No match. Check the spelling or try an employee ID.", [], None
        if len(people) > 1 and (plan.get("person") or action in ("manager", "reports")):
            options = [{"Name": e.name, "ID": e.code, "Team": e.department} for e in people[:20]]
            return "Which person did you mean? Ask again with their full name or ID.", options, None
        first = people[0]
        focus = first.code if len(people) == 1 else None
        if action == "manager":
            boss = s.get(Employee, first.manager) if first.manager else None
            if not boss:
                return f"No manager is listed for {first.name}.", [], focus
            return f"{first.name} reports to {boss.name}.", [card(boss)], boss.code
        if action == "reports":
            reports = s.scalars(select(Employee).where(Employee.manager == first.code)
                                .order_by(Employee.name).limit(21)).all()
            msg = f"Direct reports of {first.name}" if reports else f"No direct reports listed for {first.name}."
            if len(reports) > 20:
                msg += " (first 20)"
            return msg, [card(e) for e in reports[:20]], None
        if action == "email":
            if focus:
                return f"{first.name}’s work email is {first.email}.", [], focus
            rows = [{"Name": e.name, "Work email": e.email} for e in people[:20]]
        else:
            rows = [card(e) for e in people[:20]]
        if focus:
            msg = f"{first.name} works as {first.title} in {first.city}."
        else:
            msg = "Showing the first 20 matches." if len(people) > 20 else f"Found {len(people)} employees."
        return msg, rows, focus
