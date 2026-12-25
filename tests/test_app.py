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

    def test_security_headers_are_present(self):
        response = self.client.get("/login")
        policy = response.headers.get("Content-Security-Policy", "")
        self.assertIn("default-src 'self'", policy)
        self.assertIn("script-src 'self'", policy)
        self.assertIn("frame-ancestors 'none'", policy)
        self.assertEqual(response.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(response.headers.get("X-Frame-Options"), "DENY")
        self.assertEqual(response.headers.get("Referrer-Policy"), "strict-origin-when-cross-origin")
        self.assertIn("geolocation=()", response.headers.get("Permissions-Policy", ""))

    def test_oversized_state_changing_request_is_rejected(self):
        response = self.client.post(
            "/api/tasks",
            data=("x" * (64 * 1024 + 1)),
            content_type="application/json",
            headers={"X-CSRF-Token": "test-csrf-token"},
        )
        self.assertEqual(response.status_code, 413)
        self.assertIn("too large", response.get_json()["error"])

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

    def test_login_requires_csrf_and_rejects_bad_credentials(self):
        anonymous = app.test_client()
        page = anonymous.get("/login")
        self.assertEqual(page.status_code, 200)
        missing_token = anonymous.post(
            "/login",
            data={"email": "nobody@example.com", "password": "incorrect-password"},
        )
        self.assertEqual(missing_token.status_code, 400)
        with anonymous.session_transaction() as session:
            token = session["csrf_token"]
        bad_login = anonymous.post(
            "/login",
            data={"email": "nobody@example.com", "password": "incorrect-password"},
            headers={"X-CSRF-Token": token},
        )
        self.assertEqual(bad_login.status_code, 401)

    def test_registration_rejects_short_password(self):
        anonymous = app.test_client()
        anonymous.get("/register")
        with anonymous.session_transaction() as session:
            token = session["csrf_token"]
        response = anonymous.post(
            "/register",
            data={"name": "New User", "email": "new@example.com", "password": "short"},
            headers={"X-CSRF-Token": token},
        )
        self.assertEqual(response.status_code, 400)

    def test_malformed_json_is_rejected(self):
        response = self.client.post(
            "/api/tasks",
            data="{not valid json",
            content_type="application/json",
            headers={"X-CSRF-Token": "test-csrf-token"},
        )
        self.assertEqual(response.status_code, 400)

    def test_date_must_use_iso_calendar_format(self):
        response = self.client.post(
            "/api/tasks",
            json={"title": "Date format", "category": "Other", "due_date": "20261206"},
            headers={"X-CSRF-Token": "test-csrf-token"},
        )
        self.assertEqual(response.status_code, 400)

    def test_empty_update_is_rejected(self):
        task_id = self.client.get("/api/tasks").get_json()[0]["id"]
        response = self.client.put(
            f"/api/tasks/{task_id}",
            json={},
            headers={"X-CSRF-Token": "test-csrf-token"},
        )
        self.assertEqual(response.status_code, 400)

    def test_task_not_found_for_unknown_id(self):
        response = self.client.get("/api/tasks/999999")
        self.assertEqual(response.status_code, 404)

    def test_another_user_cannot_update_or_delete_task(self):
        task_id = self.client.get("/api/tasks").get_json()[0]["id"]
        other = app.test_client()
        with other.session_transaction() as session:
            session["csrf_token"] = "other-csrf-token"
        registered = other.post(
            "/register",
            data={"name": "Other User", "email": "other@example.com", "password": "correct-horse"},
            headers={"X-CSRF-Token": "other-csrf-token"},
        )
        self.assertEqual(registered.status_code, 302)
        with other.session_transaction() as session:
            session["csrf_token"] = "other-csrf-token"
        update = other.put(
            f"/api/tasks/{task_id}",
            json={"title": "Unauthorized edit"},
            headers={"X-CSRF-Token": "other-csrf-token"},
        )
        delete = other.delete(
            f"/api/tasks/{task_id}",
            headers={"X-CSRF-Token": "other-csrf-token"},
        )
        self.assertEqual(update.status_code, 404)
        self.assertEqual(delete.status_code, 404)

    def test_stats_match_task_counts(self):
        response = self.client.get("/api/stats")
        self.assertEqual(response.status_code, 200)
        stats = response.get_json()
        self.assertEqual(stats["total"], 4)
        self.assertEqual(stats["completed"] + stats["in_progress"] + stats["pending"], stats["total"])


if __name__ == "__main__":
    unittest.main()
