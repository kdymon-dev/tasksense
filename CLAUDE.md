# TaskSense — guidelines for AI agents

Task management REST API. Python 3.13, FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2, PostgreSQL
(psycopg 3), pytest, uv.

## Commands

| Task | Command |
|---|---|
| Install / sync deps | `uv sync` |
| PostgreSQL + Redis | `docker compose up -d --wait` — PostgreSQL is needed by the app and the tests; Redis (rate limits) only by the app |
| Add a dependency | `uv add <pkg>` (dev: `uv add --dev <pkg>`) — never `pip install` |
| Run the API | `uv run fastapi dev app/main.py` |
| Shell (like tinker) | `uv run python -m app.shell` — or one-off: `uv run python -c "..."` |
| Tests | `uv run pytest -q` (one test: `-k name`) |
| Coverage (as in CI) | `uv run pytest -q --cov --cov-report=term-missing` — fails below 80% |
| Types | `uv run mypy app tests` (strict) |
| Vulnerabilities (as in CI) | `uv audit` — fix with `uv lock --upgrade-package <pkg>` |
| Lint / format | `uv run ruff check --fix . && uv run ruff format .` |
| New migration | `uv run alembic revision --autogenerate -m "..."` |
| Migrate | `uv run alembic upgrade head` / `alembic check` (models vs migrations) |

Hooks in `.claude/settings.json` run ruff after every edit and mypy + pytest before you finish.
Fix what they report; never silence a rule with `# noqa` / `# type: ignore` without a stated reason.

## Layout

```
app/
  main.py          FastAPI app, router registration
  models.py        model registry (imported by Alembic and the shell)
  shell.py         interactive shell
  core/            shared infrastructure
    config.py      Settings (pydantic-settings, env / .env)
    database.py    engine, Base (naming convention), get_session, SessionDep
    rate_limit.py  slowapi limiter (Redis, in-memory fallback), 429 handler
  <domain>/        one package per domain: auth/, projects/, tasks/
    models.py      SQLAlchemy models
    schemas.py     Pydantic request/response models
    service.py     business logic (when there is any beyond CRUD)
    router.py      HTTP layer: parse input → call service → return
migrations/        Alembic
tests/             pytest; conftest.py holds the session/client fixtures
```

Package-by-feature, as in Netflix Dispatch. Keep routers thin; logic beyond plain CRUD goes
to the domain's `service.py`.

- **New model:** add it to `app/models.py`, otherwise Alembic won't see it (autogenerate would
  even propose dropping its table).
- **Cross-domain relationships:** import the other domain's model under `if TYPE_CHECKING:`
  and quote the annotation (`Mapped["Project | None"]`) to avoid circular imports.
- **Private data:** projects and tasks belong to a user (`owner_id`). Every endpoint on user data
  takes `CurrentUserDep` (`app/auth/dependencies.py`) and filters by `owner_id`; another user's
  record is a 404, never a 403.
- **Imports:** from the owning domain (`from app.tasks.models import Task`); the registry is
  for Alembic and the shell only.

## Conventions

- **Use current APIs, not legacy ones.** SQLAlchemy 2.0 style only: `Mapped[...]`,
  `mapped_column`, `select()` + `session.scalars()`/`session.get()` — never `session.query()`.
  Pydantic v2 only: `model_dump`, `model_validate`, `ConfigDict` — never `.dict()`, `orm_mode`,
  `class Config`. Unsure about an API? Check the docs via the `context7` MCP server first.
- **FastAPI:** dependencies and parameter constraints via `Annotated[...]` (`SessionDep`,
  `Annotated[int, Query(ge=1)]`). Separate schemas for create / update / read. PATCH uses
  `model_dump(exclude_unset=True)`. Raise `HTTPException` with `status.HTTP_*` constants.
- **Sync vs async:** endpoints are sync `def` while the DB layer is sync. Never call blocking code
  inside `async def`. Switching to async is a project-wide decision (AsyncSession + asyncpg).
- **Types everywhere** (mypy strict). Return types on every function. `X | None`, not `Optional[X]`.
- **Datetimes:** timezone-aware UTC (`datetime.now(UTC)`), columns `DateTime(timezone=True)`.
- **Validation at the boundary** (Pydantic); trust data inside the domain.
- **Queries:** no N+1 — eager-load relationships (`selectinload` for 1:N, `joinedload` for N:1).
  Add an index for every new filter/sort column.
- No speculative abstractions: no repository/interface layer with a single implementation.

## Migrations

- Change models first, then autogenerate. **Always read the generated file** — autogenerate misses
  renames, some type changes and server defaults.
- One logical change per migration; data migrations separate from schema changes.
- Never edit a migration that is already on `develop`; add a new one.

## Tests

- Feature tests through `client` (HTTP, logged in as the `user` fixture; `anonymous_client` has no
  token, `other_user` owns data the client must not see) against PostgreSQL (`tasksense_test`); each test runs in a
  transaction rolled back afterwards (`conftest.py`). Sequences don't roll back — never assert ids.
  Unit tests for services without HTTP.
- One test per behaviour, not per field. Arrange / act / assert separated by blank lines.
- Test data in English. For validation errors assert the field (`detail[0]["loc"]`), not the message.

## Git (Git Flow)

- Branch from `develop`: `feature/<name>`, `fix/<name>`; releases `release/x.y.z`, hotfixes from `main`.
- Conventional commits in English: `feat: ...`, `fix: ...`, `refactor: ...`, `test: ...`,
  `docs: ...`, `chore: ...`.
- Never push or open a PR without the owner's explicit approval.
