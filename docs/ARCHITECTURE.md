# Application architecture

The React and Vite frontend uses a shared authenticated API client. FastAPI routers validate the current account and scope reads and writes to its student profile. SQLModel maps accounts, student records, preferred windows, timetable proposals, study sessions, and conversations to SQLite. The app startup runs additive migrations. The runtime keeps browser data and Python dependencies out of version control.

## Timetable

`backend/app/planning/scheduler.py` holds the deterministic interval allocator. Topic difficulty, confidence, completion, exam proximity, and subject weight determine priority. The allocator merges overlapping and adjacent availability windows, reserves existing timed sessions, applies a configurable break, and observes the proposed daily study limit and each exam date. Greedy allocation prioritizes higher-ranked topics and reports study minutes that cannot fit.

The same service builds Planner previews and AI proposals and validates timed sessions when saving. Planner proposals have a server-generated ID and a durable approval receipt. AI proposals use the existing conversation message receipt. Approval and session writes commit together. Changes to availability or bookings can invalidate a preview, in which case the student generates it again. Existing session records stay in place. A session stores a nullable `start_minute` and its planned duration. End time is derived. Legacy rows retain missing times and consume the relevant daily budget. Their historical times are unknown.

Manual changes and missed-session recovery use the availability and conflict rules. Recovery searches a bounded 30-day horizon and leaves sessions missed when no suitable window exists. Completed and partial sessions retain their times and progress. The study timezone determines local planning dates. Windows installs use `tzdata` for timezone data.

## AI, documents and voice

The agent uses the configured Gemini model through its OpenAI-compatible endpoint. It retains Gemini thought signatures within a tool chain. Replies and planner proposals are saved only after success. A regenerate operation uses the latest saved prompt and original attachment and preserves the original turn count. An approved proposal keeps its receipt. Provider operations have bounded retries and a deadline. The frontend can stop its pending request, and the backend checks for disconnects during generation.

Document extraction supports readable notes and applies file size limits. The standard chat attachment path sends extracted text. Interactive quizzes and flashcards validate a constrained response shape, with the ordinary text answer available if validation fails. Card revision marks live in the student's saved conversation. File and conversation reads are checked for ownership. Markdown uses the existing sanitized renderer.

Voice uses the standard or prefixed browser speech recognition interface. Dictation updates the input and has separate listening, processing, Stop, and Cancel states. The browser controls microphone permissions and availability. Read Aloud uses its speech synthesis voices. The app does not provision a speech provider.

## Authentication and analytics

Email verification and password reset use purpose-specific one-time codes with attempt limits. Local development can display codes only over a loopback request. Production can enforce an HTTPS frontend origin and a strong JWT signing secret with `APP_ENVIRONMENT=production`. Google sign-in verifies the credential server-side against the configured client ID. JWTs use PyJWT and require an expiration and subject. Previously issued HS256 tokens remain valid until expiry when the signing configuration is unchanged. Private environment settings remain outside source control.

The Dashboard derives exams, scheduled sessions, tasks, topic progress, and study activity from database records. Weekly recorded minutes use session records dated within the displayed week. Streaks use recorded session activity dates. Legacy completions with no timestamp cannot establish a historical streak.
