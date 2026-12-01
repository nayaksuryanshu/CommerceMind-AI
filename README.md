# CommerceMind AI

A locally runnable, full-stack personalized e-commerce MVP with FastAPI, React, PostgreSQL, Qdrant and JWT authentication.

## Features

- User registration/login and profile
- Product search, category filters and product details
- Persistent cart, simulated checkout and order/payment history
- User-specific conversation sessions and persistent chat
- Authorized PostgreSQL retrieval plus user-filtered Qdrant purchase indexing
- Optional idempotent demo catalog seed (categories and products only)

## Quick start

### 1. Start PostgreSQL and Qdrant

```powershell
docker compose up -d
```

PostgreSQL and Qdrant use host ports `5433` and `6334` to avoid conflicts with other local projects.

### 2. Backend

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item ..\.env.example .env
python -m scripts.init_db
python -m scripts.seed
# Set GEMINI_API_KEY in backend/.env before indexing
python -m scripts.reindex
python -m uvicorn app.main:app --reload --port 8001
```

`GEMINI_API_KEY` is required for vector embedding and semantic retrieval. Reindexing uses Gemini's `gemini-embedding-001` model with 768-dimensional vectors and creates versioned collections without deleting existing collections. If Gemini or Qdrant is temporarily unavailable, the API still starts and purchase search falls back to authorized PostgreSQL text search.

### 3. Frontend

Open a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. The frontend connects to the API on port `8001`.

The seed command adds missing demo categories and products only. It does not create demo users, orders, or payments, and never deletes existing records.

## Example chatbot queries

- "What products did I purchase recently?"
- "How much money have I spent this year?"
- "Where is my latest order?"
- "How much did I pay for my previous order?"
- "Which payments failed?"
- "Show me shoes I purchased"
- "What is the return policy?"
- "What did we discuss in our previous conversation?"

## Tests

```powershell
cd backend
python -m pytest -q
```

## API

- Swagger UI: `http://localhost:8001/docs`
- Health: `http://localhost:8001/health`
- Qdrant: `http://localhost:6334/dashboard`

## Render deployment

- Runtime version: `.python-version` pins Python 3.12.
- Root directory: `backend`
- Build command: `python -m pip install -r requirements.txt`
- Start command: `python -m alembic upgrade head && python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1`
- Health check path: `/health`

Set these Render environment variables:

- `DATABASE_URL`: Render PostgreSQL connection string using the `postgresql+psycopg://` scheme.
- `JWT_SECRET`: a newly generated, private value.
- `QDRANT_URL` and `QDRANT_API_KEY`: Qdrant Cloud endpoint and key.
- `GEMINI_API_KEY`: Google AI Studio Gemini API key for embeddings.
- `GROQ_API_KEY`: Groq API key for natural-language response generation (optional; database-backed answers still work without it).
- `GROQ_MODEL`: optional Groq chat model; default is `llama-3.1-8b-instant`.
- `CORS_ORIGINS`: exact comma-separated origins; for this deployment use `https://commercemind-ai-1.onrender.com,http://localhost:5173,http://127.0.0.1:5173` (no trailing slash).
- Optional: `GEMINI_BASE_URL`, `EMBEDDING_MODEL`, `EMBEDDING_DIMENSIONS`, and `QDRANT_COLLECTION_PREFIX`.

The backend runs `alembic upgrade head` before Uvicorn starts, using the same normalized `DATABASE_URL` as FastAPI. Migrations preserve existing records and are repeatable. The checkout-integrity revision refuses to proceed if historical duplicate payments exist for an order; investigate those rows rather than deleting them. `python -m scripts.init_db` runs the migration and verifies required tables. Keep Render's health check on lightweight `/health`; `/health/ready` checks PostgreSQL and tables. From the backend service shell, run `python -m scripts.seed` to add the optional demo catalog or `python -m scripts.reindex` to index products, policies, and historical purchases. Reindexing writes to model/dimension-versioned Qdrant collections and leaves previous collections untouched.

Checkout creates one order and one successful simulated payment in a single database transaction, locks inventory rows, and uses the `Idempotency-Key` request header to prevent duplicate orders on retries. The frontend creates and reuses a key until checkout succeeds. Simulated payments do not charge a card.

If the Render service has a `PYTHON_VERSION` environment variable set, remove it or set it to a Python 3.12 patch version because it takes precedence over `.python-version`.

### Frontend static site

- Root directory: `frontend`
- Build command: `npm ci && npm run build`
- Publish directory: `dist`
- Environment variable: `VITE_API_URL=https://<your-backend-service>.onrender.com`
- Rewrite rule: source `/*`, destination `/index.html`, action `Rewrite` (supports refreshing nested React routes).

Set `CORS_ORIGINS` on the backend to the frontend's public URL. Vite embeds `VITE_API_URL` at build time, so redeploy the static site after changing it.

## Assistant and security model

LangGraph retrieves exact order, payment, spending, and purchase facts from PostgreSQL, then optionally uses Groq for grounded natural-language phrasing. Gemini embeddings and Qdrant provide semantic purchase and public catalog retrieval; every private Qdrant query is filtered by the authenticated user and its result IDs are re-authorized against PostgreSQL. User IDs are not accepted from chat text or tool parameters. If Groq, Gemini, or Qdrant is unavailable, the application logs the failure and uses verified PostgreSQL/policy data where possible; commerce requests do not depend on these external services.

## Notable MVP limitations

- Groq/Gemini/Qdrant connectivity requires valid service credentials and was not live-tested as part of local integration tests.
- Payments are simulated.
- Streaming chat has loading/error states but responses are not websocket/SSE streamed.
- Reindexing is an explicit, batched script rather than a worker-based queue.
- Render's actual peak memory usage and production PostgreSQL locking behavior must be confirmed after deployment; local tests do not establish the hosted 512 MB memory profile.
