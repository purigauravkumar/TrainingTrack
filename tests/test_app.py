"""Regression tests for TrainingTrack's Flask API."""

import os
import tempfile
import unittest
from pathlib import Path

_TEST_DIR = tempfile.TemporaryDirectory()
os.environ["TRAININGTRACK_DB"] = str(Path(_TEST_DIR.name) / "test_trainingtrack.db")
os.environ["SECRET_KEY"] = "test-only-secret-key"
# Keep functional tests deterministic; rate limiting is configured separately in deployment.
os.environ["RATELIMIT_ENABLED"] = "0"

from app import app, get_db  # noqa: E402


class TrainingTrackTests(unittest.TestCase):
    def setUp(self):
        app.config.update(TESTING=True, SECRET_KEY="test-only-secret-key")
        self.client = app.test_client()
        with self.client.session_transaction() as session:
            session["csrf_token"] = "test-csrf-token"
        with app.app_context():
            db = get_db()
            db.execute("DELETE FROM tasks")
            db.execute("DELETE FROM users")
            db.commit()
        response = self.client.post(
            "/register",
            data={"name": "Test User", "email": "test@example.com", "password": "correct-horse"},
            follow_redirects=False,
            headers={"X-CSRF-Token": "test-csrf-token"},
        )
        self.assertEqual(response.status_code, 302)
        # Registration clears the session; restore the test CSRF token afterwards.
        with self.client.session_transaction() as session:
            session["csrf_token"] = "test-csrf-token"

    def test_health_endpoint(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["status"], "ok")

    def test_api_requires_authentication(self):
        response = app.test_client().get("/api/tasks")
        self.assertEqual(response.status_code, 401)

    def test_create_task_with_other_category(self):
        response = self.client.post(
            "/api/tasks",
            json={
                "title": "Regression test",
                "category": "Other",
                "priority": "Medium",
                "status": "Pending",
                "notes": "Created by automated test",
            },
            headers={"X-CSRF-Token": "test-csrf-token"},
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json()["category"], "Other")

    def test_unknown_category_is_rejected(self):
        response = self.client.post(
            "/api/tasks",
            json={"title": "Unsupported category", "category": "Performance"},
            headers={"X-CSRF-Token": "test-csrf-token"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("category must be one of", response.get_json()["error"])

    def test_user_cannot_access_another_users_task(self):
        first_task = self.client.get("/api/tasks").get_json()[0]
        second_client = app.test_client()
        with second_client.session_transaction() as session:
            session["csrf_token"] = "test-csrf-token"
        response = second_client.post(
            "/register",
            data={"name": "Second User", "email": "second@example.com", "password": "correct-horse"},
            headers={"X-CSRF-Token": "test-csrf-token"},
        )
        self.assertEqual(response.status_code, 302)
        response = second_client.get(f"/api/tasks/{first_task['id']}")
        self.assertEqual(response.status_code, 404)

    def test_state_change_requires_csrf_token(self):
        response = self.client.post(
            "/api/tasks",
            json={"title": "No token", "category": "Other"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("CSRF", response.get_json()["error"])

    def test_non_string_status_and_priority_are_rejected(self):
        for field in ("status", "priority"):
            response = self.client.post(
                "/api/tasks",
                json={"title": "Bad field", "category": "Other", field: ["invalid"]},
                headers={"X-CSRF-Token": "test-csrf-token"},
            )
            self.assertEqual(response.status_code, 400)

    def test_invalid_due_date_type_and_value_are_rejected(self):
        for value in (["2026-01-01"], "not-a-date"):
            response = self.client.post(
                "/api/tasks",
                json={"title": "Bad date", "category": "Other", "due_date": value},
                headers={"X-CSRF-Token": "test-csrf-token"},
            )
            self.assertEqual(response.status_code, 400)

    def test_update_and_delete_task(self):
        task_id = self.client.get("/api/tasks").get_json()[0]["id"]
        updated = self.client.put(
            f"/api/tasks/{task_id}",
            json={"status": "Completed", "priority": "High"},
            headers={"X-CSRF-Token": "test-csrf-token"},
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.get_json()["status"], "Completed")
        deleted = self.client.delete(
            f"/api/tasks/{task_id}",
            headers={"X-CSRF-Token": "test-csrf-token"},
        )
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(self.client.get(f"/api/tasks/{task_id}").status_code, 404)

    def test_stats_match_task_counts(self):
        response = self.client.get("/api/stats")
        self.assertEqual(response.status_code, 200)
        stats = response.get_json()
        self.assertEqual(stats["total"], 4)
        self.assertEqual(stats["completed"] + stats["in_progress"] + stats["pending"], stats["total"])


if __name__ == "__main__":
    unittest.main()
