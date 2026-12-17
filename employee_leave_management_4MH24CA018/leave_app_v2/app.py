import json
import os
import sqlite3
from datetime import datetime
from http.server import HTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
DATABASE = os.path.join(BASE_DIR, "leave_management.db")
PORT = int(os.environ.get("PORT", "8080"))


def get_connection(db_path=DATABASE):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path=DATABASE):
    conn = get_connection(db_path)
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS employees (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            emp_code TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            department TEXT NOT NULL,
            designation TEXT NOT NULL,
            email TEXT NOT NULL,
            leave_balance INTEGER NOT NULL DEFAULT 15
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS leave_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id INTEGER NOT NULL,
            leave_type TEXT NOT NULL,
            start_date TEXT NOT NULL,
            end_date TEXT NOT NULL,
            days INTEGER NOT NULL,
            reason TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Pending',
            reviewer_remark TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (employee_id) REFERENCES employees (id)
        )
        """
    )
    cur.execute("SELECT COUNT(*) FROM employees")
    if cur.fetchone()[0] == 0:
        fictional_employees = [
            ("EMP001", "Aarav Sharma", "Engineering", "Software Engineer", "aarav.sharma@example.local", 15),
            ("EMP002", "Priya Nair", "Cloud Operations", "Systems Administrator", "priya.nair@example.local", 15),
            ("EMP003", "Rohan Kulkarni", "Human Resources", "HR Coordinator", "rohan.kulkarni@example.local", 12),
            ("EMP004", "Sneha Rao", "Finance", "Accounts Analyst", "sneha.rao@example.local", 14),
            ("EMP005", "Vikram Desai", "Quality Assurance", "QA Engineer", "vikram.desai@example.local", 15),
            ("EMP006", "Meera Iyer", "Data Science", "ML Analyst", "meera.iyer@example.local", 16),
        ]
        cur.executemany(
            """
            INSERT INTO employees (emp_code, name, department, designation, email, leave_balance)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            fictional_employees,
        )
    conn.commit()
    conn.close()


def apply_leave_logic(db_path, employee_id, leave_type, start_date_str, end_date_str, reason):
    if not all([employee_id, leave_type, start_date_str, end_date_str, reason]):
        raise ValueError("All leave request fields are required.")
    start_dt = datetime.strptime(start_date_str, "%Y-%m-%d").date()
    end_dt = datetime.strptime(end_date_str, "%Y-%m-%d").date()
    if end_dt < start_dt:
        raise ValueError("End date cannot be earlier than start date.")
    days = (end_dt - start_dt).days + 1

    conn = get_connection(db_path)
    emp = conn.execute("SELECT * FROM employees WHERE id = ?", (employee_id,)).fetchone()
    if emp is None:
        conn.close()
        raise ValueError("Selected employee not found.")
    if days > emp["leave_balance"]:
        conn.close()
        raise ValueError(f"Requested {days} day(s) exceeds available balance ({emp['leave_balance']} days).")

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cur = conn.execute(
        """
        INSERT INTO leave_requests
        (employee_id, leave_type, start_date, end_date, days, reason, status, reviewer_remark, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, 'Pending', '', ?, ?)
        """,
        (employee_id, leave_type, start_date_str, end_date_str, days, reason.strip(), now_str, now_str),
    )
    req_id = cur.lastrowid
    conn.commit()
    conn.close()
    return {"id": req_id, "employee_name": emp["name"], "days": days, "status": "Pending"}


def decide_leave_logic(db_path, request_id, action, remark=""):
    if action not in ("Approved", "Rejected"):
        raise ValueError("Action must be Approved or Rejected.")
    conn = get_connection(db_path)
    req = conn.execute("SELECT * FROM leave_requests WHERE id = ?", (request_id,)).fetchone()
    if req is None:
        conn.close()
        raise ValueError("Leave request not found.")
    if req["status"] != "Pending":
        conn.close()
        raise ValueError(f"Request #{request_id} is already {req['status']}.")

    emp = conn.execute("SELECT * FROM employees WHERE id = ?", (req["employee_id"],)).fetchone()
    if action == "Approved":
        if emp["leave_balance"] < req["days"]:
            conn.close()
            raise ValueError("Insufficient leave balance for approval.")
        conn.execute(
            "UPDATE employees SET leave_balance = leave_balance - ? WHERE id = ?",
            (req["days"], emp["id"]),
        )

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn.execute(
        "UPDATE leave_requests SET status = ?, reviewer_remark = ?, updated_at = ? WHERE id = ?",
        (action, remark.strip(), now_str, request_id),
    )
    conn.commit()
    conn.close()
    return {"id": request_id, "status": action, "employee_name": emp["name"]}


class LeaveAppHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=STATIC_DIR, **kwargs)

    def _send_json(self, status_code, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw) if raw else {}

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/state":
            conn = get_connection(DATABASE)
            employees = [dict(r) for r in conn.execute("SELECT * FROM employees ORDER BY emp_code ASC").fetchall()]
            requests_rows = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT lr.*, e.emp_code, e.name AS employee_name, e.department, e.designation
                    FROM leave_requests lr
                    JOIN employees e ON lr.employee_id = e.id
                    ORDER BY lr.id DESC
                    """
                ).fetchall()
            ]
            conn.close()
            return self._send_json(200, {"status": "ok", "employees": employees, "requests": requests_rows})
        if parsed.path == "/":
            self.path = "/index.html"
        return super().do_GET()

    def do_POST(self):
        parsed = urlparse(self.path)
        try:
            data = self._read_json()
            if parsed.path == "/api/employees":
                emp_code = str(data.get("emp_code", "")).strip().upper()
                name = str(data.get("name", "")).strip()
                dept = str(data.get("department", "")).strip()
                desig = str(data.get("designation", "")).strip()
                email = str(data.get("email", "")).strip()
                bal = int(data.get("leave_balance", 15))
                if not all([emp_code, name, dept, desig, email]) or bal < 0:
                    return self._send_json(400, {"status": "error", "message": "Invalid employee details."})
                conn = get_connection(DATABASE)
                try:
                    conn.execute(
                        "INSERT INTO employees (emp_code, name, department, designation, email, leave_balance) VALUES (?, ?, ?, ?, ?, ?)",
                        (emp_code, name, dept, desig, email, bal),
                    )
                    conn.commit()
                except sqlite3.IntegrityError:
                    conn.close()
                    return self._send_json(400, {"status": "error", "message": f"Employee code {emp_code} already exists."})
                conn.close()
                return self._send_json(200, {"status": "ok", "message": f"Employee {name} ({emp_code}) created."})

            if parsed.path == "/api/leave/apply":
                res = apply_leave_logic(
                    DATABASE,
                    int(data.get("employee_id", 0)),
                    str(data.get("leave_type", "")).strip(),
                    str(data.get("start_date", "")).strip(),
                    str(data.get("end_date", "")).strip(),
                    str(data.get("reason", "")).strip(),
                )
                return self._send_json(200, {"status": "ok", "request": res})

            if parsed.path == "/api/leave/decide":
                res = decide_leave_logic(
                    DATABASE,
                    int(data.get("request_id", 0)),
                    str(data.get("action", "")).strip(),
                    str(data.get("remark", "")).strip(),
                )
                return self._send_json(200, {"status": "ok", "decision": res})

            return self._send_json(404, {"status": "error", "message": "Endpoint not found."})
        except (ValueError, KeyError, json.JSONDecodeError) as exc:
            return self._send_json(400, {"status": "error", "message": str(exc)})


if __name__ == "__main__":
    init_db(DATABASE)
    server = HTTPServer(("0.0.0.0", PORT), LeaveAppHandler)
    print(f"Cloud-Based Employee Leave Management running at http://localhost:{PORT}", flush=True)
    server.serve_forever()
