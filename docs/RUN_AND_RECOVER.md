# VERITAS AI — Startup & Recovery Instructions (Windows PowerShell)

**Ports:**
- **Backend (FastAPI):** `http://127.0.0.1:8010` (note: port `8010` is used intentionally to avoid conflicts with port `8000`)
- **Frontend (Vite + React):** `http://localhost:5173`

> **Security reminder:** Never print, share, screenshot, or commit `.env`, `GEMINI_API_KEY`, or `TAVILY_API_KEY`.

---

## 1. Starting the Backend (Terminal 1)
```powershell
cd "C:\Users\ADMIN\OneDrive\Desktop\AI PROJECTS\VERITAS-AI\backend"
.\venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8010
```
Expected output:
```text
Uvicorn running on http://127.0.0.1:8010 (Press CTRL+C to quit)
```
SQLite (`backend/data/veritas_ai.db`) initializes and migrates automatically on startup.

## 2. Starting the Frontend (Terminal 2)
```powershell
cd "C:\Users\ADMIN\OneDrive\Desktop\AI PROJECTS\VERITAS-AI\frontend"
npm run dev
```
Expected output:
```text
VITE ... ready in ...
Local: http://localhost:5173/
```

## 3. Opening the Application
- **App UI:** `http://localhost:5173`
- **Command Center (History):** `http://localhost:5173/#/dashboard`
- **API Docs (Swagger UI):** `http://127.0.0.1:8010/docs`

## 4. Checking Backend Health (Safe — Never Prints Secrets)
```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:8010/health"
```
Verify:
- `status`: `"healthy"`
- `gemini_configured`: `true`
- `gemini_model`: `"gemini-3.5-flash-lite"`
- `tavily_configured`: `true` (if using web retrieval)

Check saved debate history count safely:
```powershell
(Invoke-RestMethod -Uri "http://127.0.0.1:8010/api/v1/debates?limit=5").total
```

## 5. Restarting Either Service
In the corresponding terminal:
1. Press `Ctrl + C`.
2. Re-run the start command from Section 1 or Section 2.
3. Saved debates remain intact inside `backend/data/veritas_ai.db`.

## 6. Recovering from Startup Failures

### A. Port `8010` or `5173` already in use
Find which process owns the port:
```powershell
Get-NetTCPConnection -LocalPort 8010 -State Listen -ErrorAction SilentlyContinue | Select-Object LocalPort, OwningProcess
Get-NetTCPConnection -LocalPort 5173 -State Listen -ErrorAction SilentlyContinue | Select-Object LocalPort, OwningProcess
```
Stop the stale PID (replace `<PID>` with the reported number):
```powershell
Stop-Process -Id <PID>
```
*(Do not kill unrelated services on port `8000`.)*

### B. Frontend says "FastAPI Backend Unreachable"
1. Confirm Terminal 1 is still running on `127.0.0.1:8010`.
2. Open `http://127.0.0.1:8010/health`.
3. Open the app via `http://localhost:5173` (matches default CORS allowlist).
4. Click **Refresh Status** inside the Command Center.

### C. `GEMINI_API_KEY` or `TAVILY_API_KEY` shows `false` on `/health`
1. Confirm a `.env` file exists at the project root (or `backend/.env`).
2. Confirm variable names match `.env.example` (no quotes or placeholder text).
3. Restart the backend terminal after editing `.env`.

### D. Missing Python or Node dependencies
```powershell
# Backend
cd "C:\Users\ADMIN\OneDrive\Desktop\AI PROJECTS\VERITAS-AI\backend"
.\venv\Scripts\python.exe -m pip install -r requirements.txt

# Frontend
cd "C:\Users\ADMIN\OneDrive\Desktop\AI PROJECTS\VERITAS-AI\frontend"
npm install
```

### E. Running Automated Tests Safely (Zero API Credits)
```powershell
# Backend (uses isolated temporary SQLite databases)
cd "C:\Users\ADMIN\OneDrive\Desktop\AI PROJECTS\VERITAS-AI\backend"
.\venv\Scripts\python.exe -m pytest -v

# Frontend
cd "C:\Users\ADMIN\OneDrive\Desktop\AI PROJECTS\VERITAS-AI\frontend"
npm test
npm run build
```
