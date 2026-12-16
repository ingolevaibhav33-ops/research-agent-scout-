<<<<<<< HEAD
# MIVRA Scout

MIVRA Scout is a single-topic autonomous research service. It schedules bounded research runs, uses real Tavily web search, validates model-generated findings against retrieved source text, persists reports/history in PostgreSQL, and exposes a small FastAPI interface.

## Requirements

- Python 3.11+
- PostgreSQL 16+ (or Docker Compose)
- A Tavily API key for real web search
- An API key for an OpenAI-compatible chat-completions endpoint

The service intentionally does not produce sample or fallback findings when credentials or providers are unavailable.

## Local setup

1. Create an environment and install packages: `uv sync --extra dev` (or `python -m pip install -e ".[dev]"`).
2. Copy `.env.example` to `.env` and set `LLM_API_KEY`, `TAVILY_API_KEY`, and (if needed) `DATABASE_URL`, `LLM_BASE_URL`, and `LLM_MODEL`.
3. Start PostgreSQL and create the configured database.
4. Start each process in a separate terminal:

   ```powershell
   uv run uvicorn app.api.main:app --reload
   uv run python -m app.scheduler.service
   uv run python -m app.worker
   ```

5. Configure the one Scout and request an initial run:

   ```powershell
   Invoke-RestMethod -Method Post -Uri http://localhost:8000/scout `
     -ContentType 'application/json' -Body '{"topic":"semiconductor manufacturing","interval_hours":24}'
   Invoke-RestMethod -Method Post -Uri http://localhost:8000/scout/run
   ```

The scheduler checks for due runs every 30 seconds. The first automatic run occurs after the configured interval; `/scout/run` queues an immediate run. Browse API docs at `http://localhost:8000/docs`.

## Docker Compose

Copy `.env.example` to `.env`, add provider credentials, then run:

```powershell
docker compose up --build
```

Configure the Scout through the API. Compose starts PostgreSQL, API, scheduler, and one worker.

## API

- `GET /health`
- `POST /scout` — create the single Scout (`topic`, optional `interval_hours`)
- `GET /scout`, `PUT /scout`, `POST /scout/pause`, `POST /scout/resume`, `DELETE /scout`
- `POST /scout/run` — enqueue immediate research
- `GET /runs`, `GET /runs/{id}`, `GET /runs/{id}/sources`

Research status (`queued`, `claimed`, `running`, `completed`, `partial`, `failed`, `skipped`) is separate from whether a report contains findings. Empty search results do not assert that no real-world developments occurred. Material statements cite stored source IDs and must contain evidence quotes verified against retrieved content.

## Configuration

See `.env.example`. Provider credentials are read from environment variables and are never stored in Scout or run records. `LLM_BASE_URL` and `LLM_MODEL` allow OpenAI-compatible providers. Tavily is the V1 search provider. Keep `.env` private; it is excluded by `.gitignore`.

## Tests

```powershell
uv run pytest
```

Unit tests cover planning contracts, deduplication helpers, citation validation, provider adapter behavior, API queueing, scheduler enqueueing, and worker claiming. Provider unit tests use an in-process HTTP transport and never surface fixture output as actual research.

## Reliability and production notes

- PostgreSQL is the durable queue and research history. APScheduler is intended to run as one scheduler process. The worker claims queue rows transactionally.
- Tavily/LLM retries are bounded; missing credentials and invalid credentials fail the run rather than fabricate a response.
- The API currently has no authentication layer and is suitable only for a trusted local/private network. Add deployment authentication and tenant authorization before exposing it publicly.
- `create_all` supports initial local bootstrap, not schema evolution. Add Alembic migrations, backups, retention/deletion enforcement, API authentication, and operational alerting before a production rollout.
- Search content retention and provider terms must be reviewed before production use.
=======
# research-agent-scout-
>>>>>>> ba599ac2d16ad36d11d88b645c9588b563fca808
