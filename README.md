# TaskSense

Task management REST API built with FastAPI, SQLAlchemy 2.0, Alembic and Pydantic, tested with pytest.

## Run

```bash
uv sync
docker compose up -d --wait   # PostgreSQL 18 on localhost:5434
uv run alembic upgrade head
uv run fastapi dev app/main.py
```

API docs: http://127.0.0.1:8000/docs

The database is PostgreSQL (driver: psycopg 3). `compose.yaml` creates two databases: `tasksense`
(the app) and `tasksense_test` (the test suite). The test database is created only on the first start
of an empty volume; to recreate it, run `docker compose down -v`.

Configuration via environment variables or `.env` (defaults match `compose.yaml`):

```
DATABASE_URL=postgresql+psycopg://tasksense:tasksense@localhost:5434/tasksense
TEST_DATABASE_URL=postgresql+psycopg://tasksense:tasksense@localhost:5434/tasksense_test
```

Tests need the database running. The schema is created once per run from the models; each test runs
in a transaction that is rolled back afterwards.

## Checks

```bash
uv run pytest -q
uv run mypy app tests
uv run ruff check . && uv run ruff format --check .
uv run alembic check
uv run pytest -q --cov --cov-report=term-missing  # coverage, fails below 80%
uv audit                                          # known vulnerabilities in uv.lock
```

Ruff also limits function size and complexity (`C901`, `PLR0912/0913/0915`; thresholds in
`pyproject.toml`).

**CI** (`.github/workflows/ci.yml`) runs these checks on every pull request to `develop`/`main` and
every push to them, as separate jobs: `lint`, `types`, `migrations`, `tests` (with coverage), `audit`.
Dependencies are installed with `uv sync --locked`, so a `uv.lock` out of date with `pyproject.toml`
fails the build. `audit` is blocking: a newly published vulnerability means bumping `uv.lock`
(`uv lock --upgrade-package <pkg>`) before merging.

## Development

- **Pre-commit hooks:** `uv run pre-commit install` once. Ruff and mypy run on every commit,
  pytest on every push.
- **Shell:** `uv run python -m app.shell` opens a Python shell with a DB session and models loaded.
- **AI-assisted development:** `CLAUDE.md` holds the project conventions for coding agents.
  `.claude/settings.json` runs ruff after every edit and mypy + pytest before the agent finishes.
  `.mcp.json` connects the Context7 docs server for up-to-date library APIs.

### Branching (Git Flow)

- `main`: released code, tagged `vX.Y.Z`.
- `develop`: integration branch; pull requests target it.
- `feature/*` from `develop`; `release/*` from `develop` into `main`; `hotfix/*` from `main`.
