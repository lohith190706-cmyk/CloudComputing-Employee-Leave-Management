import os
import tempfile
import unittest
from app import init_db, apply_leave_logic, decide_leave_logic, get_connection


class TestEmployeeLeaveManagement(unittest.TestCase):
    def setUp(self):
        self.fd, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(self.fd)
        init_db(self.db_path)

    def tearDown(self):
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

    def test_submit_approve_and_reject_workflow(self):
        r1 = apply_leave_logic(self.db_path, 1, "Casual Leave", "2026-12-15", "2026-12-16", "Family function")
        r2 = apply_leave_logic(self.db_path, 2, "Sick Leave", "2026-12-18", "2026-12-18", "Medical checkup")
        self.assertEqual(r1["status"], "Pending")
        self.assertEqual(r2["status"], "Pending")

        d1 = decide_leave_logic(self.db_path, r1["id"], "Approved", "Approved by Manager")
        d2 = decide_leave_logic(self.db_path, r2["id"], "Rejected", "Sprint release day")
        self.assertEqual(d1["status"], "Approved")
        self.assertEqual(d2["status"], "Rejected")

        conn = get_connection(self.db_path)
        emp1 = conn.execute("SELECT leave_balance FROM employees WHERE id = 1").fetchone()
        emp2 = conn.execute("SELECT leave_balance FROM employees WHERE id = 2").fetchone()
        conn.close()
        self.assertEqual(emp1["leave_balance"], 13)
        self.assertEqual(emp2["leave_balance"], 15)

    def test_invalid_date_range_raises_error(self):
        with self.assertRaises(ValueError):
            apply_leave_logic(self.db_path, 1, "Casual Leave", "2026-12-20", "2026-12-18", "Invalid dates")


if __name__ == "__main__":
    unittest.main(verbosity=2)
