# CommerceMind AI

A locally runnable, full-stack personalized e-commerce MVP with FastAPI, React, PostgreSQL, Qdrant and JWT authentication.

## Features

- User registration/login and profile
- Product search, category filters and product details
- Persistent cart, simulated checkout and order/payment history
- User-specific conversation sessions and persistent chat
- Authorized PostgreSQL retrieval plus user-filtered Qdrant purchase indexing
- Seeded demo users, 50 products and 100 historical orders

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
uvicorn app.main:app --reload --port 8001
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

## Demo credentials

All demo users use password `password123`:

- `customer1@example.com`
- `customer2@example.com`
- `customer3@example.com`
- `customer4@example.com`
- `customer5@example.com`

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
pytest -q
```

## API

- Swagger UI: `http://localhost:8001/docs`
- Health: `http://localhost:8001/health`
- Qdrant: `http://localhost:6334/dashboard`

## Render deployment

- Runtime version: `.python-version` pins Python 3.12.
- Root directory: `backend`
- Build command: `pip install -r requirements.txt`
- Start command: `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- Health check path: `/health`

Set these Render environment variables:

- `DATABASE_URL`: Render PostgreSQL connection string using the `postgresql+psycopg://` scheme.
- `JWT_SECRET`: a newly generated, private value.
- `QDRANT_URL` and `QDRANT_API_KEY`: Qdrant Cloud endpoint and key.
- `GEMINI_API_KEY`: Google AI Studio Gemini API key for embeddings.
- `CORS_ORIGINS`: exact comma-separated origins; for this deployment use `https://commercemind-ai-1.onrender.com,http://localhost:5173,http://127.0.0.1:5173` (no trailing slash).
- Optional: `GEMINI_BASE_URL`, `EMBEDDING_MODEL`, `EMBEDDING_DIMENSIONS`, `QDRANT_COLLECTION_PREFIX`, `GROQ_API_KEY`, and `GROQ_MODEL`.

The backend runs `alembic upgrade head` before Uvicorn starts. The migration uses the same normalized `DATABASE_URL` engine as FastAPI and creates tables, foreign keys, unique constraints and indexes from a versioned initial schema. It does not drop existing tables or data; repeated upgrades are safe. The standalone command `python -m scripts.init_db` runs the same upgrade and verifies all required tables. Check PostgreSQL with `/health/ready`; keep Render's health check on lightweight `/health`. To add optional demo catalog data without deleting or duplicating categories/products, run `python -m scripts.seed` from the backend service shell. Do not use the seed script to populate production unless the demo catalog is wanted. Run `python -m scripts.reindex` when product and purchase vectors need to be indexed. Reindexing is repeatable and writes to model/dimension-specific collections; old collections remain available.

If the Render service has a `PYTHON_VERSION` environment variable set, remove it or set it to a Python 3.12 patch version because it takes precedence over `.python-version`.

### Frontend static site

- Root directory: `frontend`
- Build command: `npm ci && npm run build`
- Publish directory: `dist`
- Environment variable: `VITE_API_URL=https://<your-backend-service>.onrender.com`

Set `CORS_ORIGINS` on the backend to the frontend's public URL. Vite embeds `VITE_API_URL` at build time, so redeploy the static site after changing it.

## Security model

Private retrieval is filtered with the authenticated JWT subject; user IDs are never accepted from chat text or tool parameters. Order, payment and spending tools query the user's database records directly. Purchase snapshots are indexed into a shared Qdrant collection with mandatory `user_id` metadata filtering.

## Notable MVP limitations

- Groq integration is optional; the fallback response engine is rule-grounded but not an external LLM.
- Payments are simulated.
- Streaming chat has loading/error states but responses are not websocket/SSE streamed.
- Alembic is included, but `create_all` is used for first-run simplicity.
- Reindexing is an explicit, batched script rather than a worker-based queue.
