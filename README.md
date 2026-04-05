# Storyboard Studio (Structured Setup)

This repository uses **two top-level folders only**: `frontend/` and `backend/`.

Single active stack for this project:
- Frontend: `frontend/` — React source under `frontend/src/` (`app/`, `pages/`, `components/`, `services/`, `contexts/`, `styles/`, `assets/`)
- Backend: `backend/` — API under `backend/src/app/` with layered layout:
  - `api/` — HTTP routes (`routes.py`)
  - `core/` — paths, security (JWT / passwords)
  - `db/` — MongoDB / memory fallback (`mongo.py`, `constants.py`)
  - `services/` — image generation, scene LLM helpers, pipelines, consistency checks
  - `prompts/` — cinematic / multi-scene prompt builders
  - `schemas/` — Pydantic request bodies  
  Run `uvicorn main:app` from `backend/` (root `main.py` loads the app package).

## Tech Stack

- Backend: FastAPI, MongoDB (via `pymongo`), JWT, OpenAI Python SDK
- Frontend: React + Vite, React Router, TailwindCSS, Axios

## Backend (required)

From `backend/` run:

```bash
python -m venv .venv
.venv\Scripts\activate  # on Windows

pip install -r requirements.txt
```

Create `backend/.env`:

- `OPENAI_API_KEY=...`
- `MONGODB_URI=mongodb://localhost:27017`
- `MONGODB_DB=<your_db_name>`

Run the server:

```bash
uvicorn main:app --host 127.0.0.1 --port 8765
```

Backend URL: `http://127.0.0.1:8765`

## Frontend (required)

From `frontend/` run:

```bash
npm install
npm run dev
```

Set `frontend/.env`:

```bash
VITE_API_URL=http://127.0.0.1:8765
```

Then start:

```bash
npm run dev -- --host 127.0.0.1 --port 5173
```

Frontend URL: `http://127.0.0.1:5173`

## Auth Flow

- Start at `/register` (default route).
- User must register with `username`, `email`, `password`.
- Password policy: uppercase + lowercase + number + special character (validated in backend and frontend).
- Duplicate `username` or `email` is rejected.
- On successful registration -> redirect to `/login`.
- On successful login -> redirect to `/home`.

## Main Feature Flow

1. Enter **story**, **character description**, **style**, and **number of scenes**.
2. Number of scenes is user-controlled (`1` to `10`).
3. Click **Generate scene images**.
4. Backend will:
   - Split story into requested scene count.
   - Keep character traits consistent across scene prompts.
   - Generate scene images for each scene.
5. Frontend displays generated scene images on the website.

