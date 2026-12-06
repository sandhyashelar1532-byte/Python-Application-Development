# Task Manager REST API

A documented REST API built with **FastAPI** and **SQLite** (plain SQL via `sqlite3`).

## Features
- Routing, path/query params, request bodies, proper HTTP status codes
- SQLite schema + full CRUD with parameterized SQL (no injection)
- Auth: register/login, PBKDF2-hashed passwords, bearer tokens (stored hashed)
- Pydantic schema validation (lengths, ranges, enums, regex)
- Per-user data isolation, filtering and pagination
- Auto-generated docs at `/docs` (Swagger) and `/redoc`
- Automated tests with pytest

## Setup
```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```
Open http://127.0.0.1:8000/docs. The database file `tasks.db` is created automatically.

## Endpoints
| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/` | no | Health check |
| POST | `/auth/register` | no | Create account (201, 409 if taken) |
| POST | `/auth/login` | no | Returns `access_token` |
| GET | `/auth/me` | yes | Current user |
| POST | `/tasks` | yes | Create task (201) |
| GET | `/tasks?status=&limit=&offset=` | yes | List own tasks |
| GET | `/tasks/{id}` | yes | Get one task (404 if not yours) |
| PUT | `/tasks/{id}` | yes | Replace all fields |
| PATCH | `/tasks/{id}` | yes | Partial update |
| DELETE | `/tasks/{id}` | yes | Delete (204) |

Task fields: `title` (1-200), `description` (optional), `status` (`todo`/`in_progress`/`done`), `priority` (1-5).

## Example (curl)
```bash
curl -X POST localhost:8000/auth/register -H "Content-Type: application/json" \
     -d '{"username":"alice","password":"password123"}'

TOKEN=$(curl -s -X POST localhost:8000/auth/login -H "Content-Type: application/json" \
     -d '{"username":"alice","password":"password123"}' | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")

curl -X POST localhost:8000/tasks -H "Authorization: Bearer $TOKEN" \
     -H "Content-Type: application/json" -d '{"title":"Write report","priority":4}'

curl localhost:8000/tasks -H "Authorization: Bearer $TOKEN"
```
In Swagger UI: log in via `/auth/login`, click **Authorize**, paste the token.

## Tests
```bash
pytest -v
```

## Structure
```
app/
  main.py       routes/endpoints
  database.py   SQLite schema + connection dependency
  schemas.py    Pydantic validation models
  auth.py       password hashing + bearer-token auth
tests/test_api.py
```
