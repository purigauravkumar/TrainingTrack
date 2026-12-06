# TrainingTrack

**A focused task-management workspace for students, interns, and small project teams.**

TrainingTrack helps users organize work in a Kanban board, manage deadlines, and review progress from a live statistics dashboard. It is built with Flask, SQLite, vanilla JavaScript, HTML, and CSS.

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB)
![Flask](https://img.shields.io/badge/Flask-3.x-black)
![Database](https://img.shields.io/badge/Database-SQLite-003B57)
![License](https://img.shields.io/badge/License-MIT-green)

## Features

- **Account management:** register, sign in, and sign out with password hashing.
- **Private task data:** task queries are scoped to the authenticated user.
- **Kanban workflow:** organize tasks as Pending, In Progress, or Completed.
- **Task management:** create, edit, and delete tasks with due dates, notes, categories, and priority.
- **Search and filters:** narrow tasks by text, status, priority, and category.
- **Sorting:** order tasks by creation, priority, or due date.
- **Progress dashboard:** review task counts, overdue work, and completion rate.
- **Responsive UI:** mobile-friendly layout with light and dark themes.
- **JSON API:** CRUD endpoints, statistics, and a health check.
- **Request protection:** session-bound CSRF tokens protect form and API state changes.
- **Authentication throttling:** login and registration attempts are rate limited.
- **Regression checks:** automated tests run through GitHub Actions.

## Technology

| Layer | Technology |
| --- | --- |
| Server | Python, Flask |
| Data | SQLite with parameterized SQL queries |
| Authentication | Flask sessions, Werkzeug password hashing, CSRF protection, Flask-Limiter |
| Frontend | HTML, CSS, vanilla JavaScript |
| Testing | Python `unittest`, Flask test client |
| CI | GitHub Actions (Python 3.11–3.13) |

## Run locally

### 1. Requirements

- Python 3.10 or newer
- Git

### 2. Clone and install

```bash
git clone https://github.com/purigauravkumar/TrainingTrack.git
cd TrainingTrack
python -m venv .venv
```

Activate the environment:

**Windows PowerShell**
```powershell
.\.venv\Scripts\Activate.ps1
```

**macOS / Linux**
```bash
source .venv/bin/activate
```

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

### 3. Configure the application

Set a unique secret key before running the app. The application will refuse to start without it. Keep it private and do not commit it to Git.

**Windows PowerShell**
```powershell
$env:SECRET_KEY = "replace-with-a-long-random-secret"
python app.py
```

**macOS / Linux**
```bash
export SECRET_KEY="$(python -c 'import secrets; print(secrets.token_hex(32))')"
python app.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000) and create an account. The SQLite database is created automatically on first start.

Optional configuration:

| Variable | Purpose | Default |
| --- | --- | --- |
| `SECRET_KEY` | Flask session signing key | Required; no built-in fallback |
| `PORT` | Local server port | `5000` |
| `FLASK_DEBUG` | Enable Flask debug mode | `0` |
| `COOKIE_SECURE` | Mark session cookie as HTTPS-only | `0` |
| `TRAININGTRACK_DB` | Database file path | `trainingtrack.db` in the project directory |
| `RATELIMIT_STORAGE_URI` | Flask-Limiter storage backend | `memory://` (single-process development only) |
| `RATELIMIT_ENABLED` | Enable authentication rate limits | `1` (enabled) |
| `TRUSTED_PROXY_HOPS` | Number of trusted reverse-proxy hops for client IP/protocol headers | `0` (trust no forwarded headers) |

## API reference

All task and statistics endpoints require an authenticated session. Responses are JSON.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/tasks` | List tasks; supports `q`, `status`, `priority`, and `category` query parameters |
| `POST` | `/api/tasks` | Create a task |
| `GET` | `/api/tasks/<id>` | Retrieve one task |
| `PUT` | `/api/tasks/<id>` | Update supplied task fields |
| `DELETE` | `/api/tasks/<id>` | Delete a task |
| `GET` | `/api/stats` | Retrieve task counts and category totals |
| `GET` | `/health` | Check that the application and database respond |

Example create-task request:

```json
{
  "title": "Write project documentation",
  "category": "Documentation",
  "status": "In Progress",
  "priority": "Medium",
  "due_date": "2026-11-15",
  "notes": "Document setup and API usage."
}
```

Supported categories: `Frontend`, `Backend`, `JavaScript`, `Testing`, `Documentation`, and `Other`.

## Run tests

```bash
python -m unittest discover -s tests -v
```

The test suite covers health checks, authentication requirements, CSRF rejection, task creation and validation (including malformed field types and dates), update/delete operations, per-user task isolation, and dashboard statistics. GitHub Actions runs the regression suite for pushes to main and pull requests.

## Project structure

```text
TrainingTrack/
├── app.py                 # Flask routes, validation, and SQLite access
├── reset_db.py            # Local database reset utility
├── requirements.txt       # Python dependencies
├── templates/
│   ├── index.html         # Task board and task modal
│   ├── login.html         # Sign-in page
│   └── register.html      # Registration page
├── static/
│   ├── css/style.css      # Responsive themes and layout
│   └── js/app.js          # UI rendering and API calls
├── tests/
│   └── test_app.py        # API regression tests
└── .github/workflows/
    └── tests.yml          # Automated test workflow
```

## Docker deployment

Docker Compose runs the Flask application with Gunicorn, a persistent SQLite volume, and Redis-backed rate-limit storage.

1. Copy `.env.example` to `.env`.
2. Generate a private key with `python -c "import secrets; print(secrets.token_hex(32))"` and place it in `.env` as `SECRET_KEY`.
3. Start the stack with `docker compose up --build -d`.
4. Open `http://localhost:5000`. Stop it with `docker compose down`; the named database volume is retained. Use `docker compose down -v` only when you intentionally want to delete the database volume.

For a public HTTPS deployment, set `COOKIE_SECURE=1` and terminate TLS at a trusted reverse proxy. Keep `.env` private and never commit it.

## Security and deployment notes

- Passwords must be 8–128 characters and are stored as hashes, not plaintext.
- SQL queries use parameters, and task reads/updates/deletes are scoped to the signed-in user.
- A strong `SECRET_KEY` is mandatory; enable `COOKIE_SECURE=1` when serving over HTTPS.
- CSRF tokens are required for all state-changing form and JSON API requests.
- Login and registration are throttled (5 and 3 attempts per minute per client IP, respectively). Behind a reverse proxy, set `TRUSTED_PROXY_HOPS` to the exact number of trusted proxy hops; leave it at `0` if the app is directly exposed. Never trust forwarded headers from untrusted clients.
- The default `memory://` rate-limit store is suitable only for a single-process development run. Configure a shared backend such as Redis through `RATELIMIT_STORAGE_URI` for multi-worker deployments; the provided Compose stack configures Redis.
- Use a production WSGI server and HTTPS for deployment; Flask's built-in server is intended for local development.
- This is a learning project, not a production security certification. Review deployment settings, logging, backups, monitoring, and abuse controls before public production use.

## License

MIT — see [LICENSE](LICENSE).
