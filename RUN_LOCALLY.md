# Run the Intelligent Adaptive Study Planner locally

Use Python 3.13 with `venv` and `pip`, and Node.js 22.12+ with npm. The backend uses port 8000 and Vite uses port 5173. Start each command block from the project folder in a separate terminal.

## Backend

**Windows PowerShell**

```powershell
Set-Location .\backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

**Git Bash on Windows**

```bash
cd backend
python -m venv .venv
.venv/Scripts/python.exe -m pip install --upgrade pip
.venv/Scripts/python.exe -m pip install -r requirements.txt
test -f .env || cp .env.example .env
```

**macOS or Linux**

```bash
cd backend
python3.13 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
test -f .env || cp .env.example .env
```

Use the virtual-environment Python to run `-c "import secrets; print(secrets.token_urlsafe(48))"` and put its output in the private backend `.env` as the `JWT_SECRET_KEY` when setting up a new installation. Keep your existing private configuration on an upgrade. Use the same environment Python to run `-m uvicorn app.main:app --host 127.0.0.1 --port 8000` from `backend`. Visit `http://127.0.0.1:8000/health` or `http://127.0.0.1:8000/docs`.

SQLite starts at `backend/study_planner.db` by default. Startup adds the timetable and verification fields to existing databases. Test databases are separate.

## Frontend

**Windows PowerShell**

```powershell
Set-Location .\frontend
npm.cmd ci
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
npm.cmd run dev -- --host 127.0.0.1 --port 5173
```

**Git Bash, macOS or Linux**

```bash
cd frontend
npm ci
test -f .env || cp .env.example .env
npm run dev -- --host 127.0.0.1 --port 5173
```

Open `http://127.0.0.1:5173`. Register and verify your email, then sign in. Loopback development can show a verification code in the app when `DEVELOPMENT_OTP_ENABLED=true` and SMTP is unconfigured. For a deployed instance use `APP_ENVIRONMENT=production`, a unique strong JWT secret, an HTTPS `FRONTEND_ORIGIN`, and SMTP for signup, verification, and password reset. Google sign-in needs `GOOGLE_CLIENT_ID` and a matching authorized JavaScript origin in Google Cloud. Restart the backend after changing configuration. Keep secrets in the backend environment.

## Gemini and documents

Set `GEMINI_API_KEY` for provider features. `GEMINI_MODEL` overrides `gemini-3.1-flash-lite`. With no provider configured, the agent can answer supported local planner and document questions. For an explicit OpenAI-compatible setup use `AI_PROVIDER=openai`, `OPENAI_API_KEY`, and the optional `OPENAI_BASE_URL` and `AI_MODEL`.

`GEMINI_FALLBACK_ENABLED` defaults to false. Enable it only with a compatible `GEMINI_FALLBACK_MODEL`. A 503 before the first tool round may trigger it, subject to the same overall deadline. The chat labels successful fallback replies. A 429 indicates a provider quota or rate condition. Check your provider project and quota. An authentication or model configuration error needs a configuration fix.

Attach text-based PDF, DOCX, PPTX, plain text, or readable code/data files to the AI Agent. The normal notes feature extracts existing text. Upload limits are 15 MiB for text documents and 10 MiB for images. Set a corresponding request-body limit at your deployment proxy to reject oversized multipart requests before they reach the app. Image-only scans need OCR before upload. A separate image endpoint requires a provider and model that accept image inputs.

## Timetable and voice verification

1. Set your study timezone in Profile. Add a subject and syllabus topic with an exam date and study estimate.
2. Set weekly windows under Preferred Study Time or a daily window under Settings. With neither configured, generation uses 09:00 to 21:00 in the study timezone.
3. In Planner, choose a start date, daily minutes, planning horizon, and break duration. Preview, review unallocated work, then approve. Switch between Daily and Weekly, try moving a session, and mark one missed before running recovery.
4. Export visible timed sessions with `.ics` or choose Print / Save PDF and select your browser's PDF destination. Calendar times are floating local times. Existing untimed sessions remain visible and can be assigned a time manually.
5. In AI Agent, type a request such as "Create an interactive quiz with 5 multiple-choice questions about binary search." Quiz and Flashcards also work as composer actions, with an optional attachment. A validated model reply gives you interactive controls. The chat labels replies that fall back to text.
6. Request a real timetable in chat or choose Generate Timetable. For example, ask for three days starting tomorrow with 15-minute breaks. Provide a calendar date, today, or tomorrow for an explicit start, and specify study minutes excluding breaks. The solver uses the same Preferred Study Time windows shown in Planner. Review the start and end times, study minutes and elapsed time. Ask for a revision, then choose Approve and save timetable or Dismiss.
7. On HTTPS or localhost, test Speak, Stop, and Cancel on a browser and device that expose speech recognition. The app assembles an editable draft. Keep text input available when microphone access, recognition, or the browser's online speech service is unavailable. Read Aloud uses installed browser voices and has Pause, Resume, and Stop controls. Device settings, browser versions, installed voices, and language support vary. Try a current Chrome, Edge, or Safari release that exposes the relevant Web Speech API. See [browser compatibility](https://developer.mozilla.org/en-US/docs/Web/API/SpeechRecognition#browser_compatibility).

## Tests and build

From `backend` run `-m pytest -q` using the virtual-environment Python. Tests create temporary SQLite databases and mock provider calls.

From `frontend` run `npm test` and `npm run build`. From PowerShell use `npm.cmd`. Build output is under `frontend/dist`. Set the frontend's `VITE_API_BASE_URL` before deploying a build and set the backend's `FRONTEND_ORIGIN` to the deployed frontend origin. If a restricted Windows shell blocks Vite's default config loader, retry with `npm run build -- --configLoader runner`.

For a second device, remember that its localhost points to that device. Use an HTTPS frontend and API address reachable by the device, configure CORS for the correct origin, and use SMTP for email verification.
