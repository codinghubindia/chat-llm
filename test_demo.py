import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from sqlalchemy.exc import OperationalError
from directory import (
    lookup,
    open_demo,
    run_sql,
    summary_stats,
    validate_sql,
)
from planner import Interpreter, MODEL, answer_question


class DirectoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        cls.engine = open_demo(Path(cls.tmp.name) / "test.db")

    @classmethod
    def tearDownClass(cls):
        cls.engine.dispose()
        cls.tmp.cleanup()

    def test_count(self):
        self.assertTrue(lookup(self.engine, {"action": "count", "department": "HR"})[0].startswith("3 "))

    def test_multiple_filters(self):
        _, rows, _ = lookup(self.engine, {"action": "find", "role": "Backend", "city": "Bengaluru"})
        self.assertEqual([e["ID"] for e in rows], ["E102"])

    def test_duplicate(self):
        msg, rows, focus = lookup(self.engine, {"action": "email", "person": "Arjun"})
        self.assertIn("Which person", msg)
        self.assertEqual(len(rows), 2)
        self.assertNotIn("Work email", rows[0])
        self.assertIsNone(focus)

    def test_no_match(self):
        self.assertFalse(lookup(self.engine, {"action": "find", "person": "Unknown"})[1])

    def test_manager(self):
        self.assertEqual(lookup(self.engine, {"action": "manager", "person": "E102"})[2], "E101")

    def test_no_manager(self):
        self.assertIn("No manager", lookup(self.engine, {"action": "manager", "person": "E101"})[0])

    def test_literal_wildcards(self):
        self.assertEqual(lookup(self.engine, {"action": "find", "person": "%"})[1], [])

    def test_write_denied(self):
        with self.engine.connect() as conn:
            with self.assertRaises(OperationalError):
                conn.exec_driver_sql("DELETE FROM employees WHERE 0")

    def test_auto_upgrade_old_schema(self):
        old_path = Path(self.tmp.name) / "legacy.db"
        c = sqlite3.connect(old_path)
        c.execute(
            "CREATE TABLE employees (code VARCHAR PRIMARY KEY, name VARCHAR, department VARCHAR, "
            "title VARCHAR, city VARCHAR, email VARCHAR, manager VARCHAR)"
        )
        c.execute(
            "INSERT INTO employees VALUES ('E101', 'Meera Nair', 'Engineering', 'Manager', 'Bengaluru', 'm@example.com', NULL)"
        )
        c.commit()
        c.close()
        eng = open_demo(old_path)
        try:
            _, cols, rows, _ = run_sql(eng, "SELECT code, salary, status FROM employees ORDER BY salary DESC")
            self.assertIn("salary", cols)
            self.assertEqual(len(rows), 12)
        finally:
            eng.dispose()

    def test_500_employee_seed(self):
        big_path = Path(self.tmp.name) / "big.db"
        eng = open_demo(big_path, target_count=500)
        try:
            _, _, rows, _ = run_sql(eng, "SELECT COUNT(*) AS cnt, COUNT(DISTINCT email) AS emails FROM employees")
            self.assertEqual(rows[0]["cnt"], 500)
            self.assertEqual(rows[0]["emails"], 500)
            _, _, bad_mgr, _ = run_sql(
                eng,
                "SELECT COUNT(*) AS bad FROM employees e WHERE e.manager IS NOT NULL "
                "AND e.manager NOT IN (SELECT code FROM employees)",
            )
            self.assertEqual(bad_mgr[0]["bad"], 0)
            stats = summary_stats(eng)
            self.assertEqual(stats["headcount"], 500)
            self.assertEqual(len(stats["by_department"]), 6)
            self.assertEqual(len(stats["by_city"]), 5)
            for d in stats["by_department"]:
                self.assertTrue(70.0 <= d["Budget Used %"] <= 95.0, d)
        finally:
            eng.dispose()

    def test_sql_validator(self):
        self.assertEqual(
            validate_sql("```sql\nSELECT name FROM employees;\n```"),
            "SELECT name FROM employees",
        )
        self.assertTrue(
            validate_sql("WITH top AS (SELECT * FROM employees) SELECT name FROM top").startswith("WITH")
        )
        # String literal containing keyword must still be allowed.
        self.assertIn("delete", validate_sql("SELECT name FROM employees WHERE title != 'delete'"))
        for bad in (
            "DELETE FROM employees",
            "UPDATE employees SET salary = 0",
            "INSERT INTO employees (code) VALUES ('E999')",
            "DROP TABLE employees",
            "PRAGMA table_info(employees)",
            "ATTACH DATABASE 'x.db' AS x",
            "SELECT 1; DROP TABLE employees",
            "SELECT 1 -- comment",
            "SELECT /* block */ 1",
            "SELECT load_extension('foo')",
        ):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    validate_sql(bad)

    def test_summary_stats(self):
        stats = summary_stats(self.engine)
        self.assertEqual(stats["headcount"], 12)
        self.assertEqual(stats["max_salary"], 3200000)
        self.assertEqual(stats["min_salary"], 1050000)
        self.assertEqual(len(stats["by_department"]), 3)
        eng_stats = summary_stats(self.engine, department="Engineering")
        self.assertEqual(eng_stats["headcount"], 5)
        blr_stats = summary_stats(self.engine, city="Bengaluru")
        self.assertEqual(blr_stats["headcount"], 5)

    def test_block_writes_before_inference(self):
        class FailModel:
            def route(self, *_a, **_kw):
                raise AssertionError("should stop before inference")

        for q in (
            "delete Arjun's record",
            "update Rahul's salary to 5000000",
            "drop table employees",
            "insert a new employee",
        ):
            with self.subTest(q=q):
                res = answer_question(q, self.engine, FailModel())
                self.assertEqual(res["plan"]["mode"], "blocked")

    @unittest.skipUnless(MODEL.is_file(), "Download the model to run the local inference checks")
    def test_local_llm(self):
        model = Interpreter()

        # 1. Exact user request: top 10 by salary
        res = answer_question("get me top 10 employee from their salary", self.engine, model)
        with self.subTest(q="top 10 salary"):
            self.assertEqual(res["plan"]["mode"], "sql", res)
            self.assertEqual(len(res["rows"]), 10, res)
            salaries = [r["salary"] for r in res["rows"]]
            self.assertEqual(salaries, sorted(salaries, reverse=True))
            self.assertEqual(salaries[0], 3200000)

        # 2. Exact user request: summary / statistics
        res_sum = answer_question("provide summary", self.engine, model)
        with self.subTest(q="provide summary"):
            self.assertEqual(res_sum["plan"]["mode"], "summary")
            self.assertEqual(res_sum["stats"]["headcount"], 12)
            self.assertTrue(res_sum["text"])

        res_eng = answer_question("give me statistics for Engineering", self.engine, model)
        with self.subTest(q="summary Engineering"):
            self.assertEqual(res_eng["plan"]["mode"], "summary")
            self.assertEqual(res_eng["stats"]["headcount"], 5)

        # 3. Flexible SQL queries + pronoun follow-up
        for q, focus, check in [
            ("average salary by department", None, lambda r: r["plan"]["mode"] == "sql" and len(r["rows"]) == 3),
            ("compare payroll with department budget", None, lambda r: r["plan"]["mode"] == "sql" and len(r["rows"]) == 3),
            ("Who manages Arjun Rao?", None, lambda r: "Meera Nair" in str(r["rows"]) or "Meera Nair" in r["text"]),
            ("What is her work email?", "E101", lambda r: "meera.nair@example.com" in (str(r["rows"]) + r["text"]).lower()),
            ("How many people work in HR?", None, lambda r: "3" in (str(r["rows"]) + r["text"])),
            ("Who reports to Meera Nair?", None, lambda r: r["plan"]["mode"] == "sql" and len(r["rows"]) == 4),
            ("Show backend developers in Bengaluru", None, lambda r: "Arjun Rao" in (str(r["rows"]) + r["text"])),
            ("Find E104", None, lambda r: "Kiran Das" in (str(r["rows"]) + r["text"])),
        ]:
            with self.subTest(q=q):
                out = answer_question(q, self.engine, model, focus=focus)
                self.assertTrue(check(out), f"Unexpected result for {q!r}: {out}")

        # 4. Normal chat
        for q in ("Hi, how are you?", "What is Python?", "How many days are in a week?"):
            with self.subTest(chat=q):
                out = answer_question(q, self.engine, model)
                self.assertEqual(out["plan"]["mode"], "chat", out)
                self.assertTrue(out["text"])


if __name__ == "__main__":
    unittest.main()
