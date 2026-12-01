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
python -m scripts.reindex
uvicorn app.main:app --reload --port 8001
```

Set `GROQ_API_KEY` in `backend/.env` to enable Groq. The MVP has a deterministic grounded fallback if no API key is configured.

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

## Render Python runtime

The repository pins Render to Python 3.12 in `.python-version`. This avoids building the pinned `pydantic-core` from source under Render's Python 3.14 default. If the Render service has a `PYTHON_VERSION` environment variable set, remove it or set a supported Python 3.12 patch version because that setting takes precedence over the file.

## Security model

Private retrieval is filtered with the authenticated JWT subject; user IDs are never accepted from chat text or tool parameters. Order, payment and spending tools query the user's database records directly. Purchase snapshots are indexed into a shared Qdrant collection with mandatory `user_id` metadata filtering.

## Notable MVP limitations

- Groq integration is optional; the fallback response engine is rule-grounded but not an external LLM.
- Payments are simulated.
- Streaming chat has loading/error states but responses are not websocket/SSE streamed.
- Alembic is included, but `create_all` is used for first-run simplicity.
- Reindexing is an explicit script rather than a worker-based queue.
