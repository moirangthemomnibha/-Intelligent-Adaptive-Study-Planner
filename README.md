Intelligent Adaptive Study Planner

An intelligent study planning web application that transforms syllabus priorities, examination dates, and available study time into a personalised daily and weekly timetable.

The application features a clean pink-themed interface with subject and topic management, task tracking, a Pomodoro timer, progress monitoring, and an AI-powered Study Agent.

Key Features

1. Adaptive Study Planner

* Generates personalised daily and weekly study timetables.
* Prioritises topics based on difficulty, confidence, completion, and examination dates.
* Previews and approves scheduled study sessions.
* Identifies scheduling conflicts and unscheduled tasks.
* Supports rescheduling sessions and recovering missed study activities.
* Allows timetable export to calendars and PDF.

2. Dashboard

* Displays overall academic progress.
* Tracks completed and pending study sessions.
* Monitors coursework, examination dates, and task deadlines.
* Provides an overview of recorded study activities.

3. AI Study Agent

* AI-powered academic assistance.
* Supports saved conversations.
* Answers questions from uploaded study documents.
* Provides study recommendations and activity support.
* Generates timetable proposals that require user approval.
* Uses Google Gemini 3.1 Flash Lite as the default AI model.

4. Task Management

* Create and manage academic tasks.
* Set deadlines and priorities.
* Track task completion.

5. Voice Assistance

* Browser-based speech recognition.
* Read Aloud functionality where supported by the browser.

6. User Authentication

* User registration and login.
* Email verification using OTP.
* Password hashing and authentication.
* Forgot password and reset password functionality.
* Google Sign-In support.

Technology Stack

Component	Technology
Frontend	React.js, Vite
Backend	Python, FastAPI
Database	SQLite
ORM	SQLModel
AI Integration	Google Gemini API
Authentication	JWT
API Communication	Fetch API
Styling	CSS
Development Environment	Visual Studio Code

##Project Structure

```text
Intelligent-Adaptive-Study-Planner/
│
├── backend/
│   ├── app/
│   │   ├── core/
│   │   ├── database/
│   │   ├── modules/
│   │   │   ├── agent/
│   │   │   ├── ai/
│   │   │   ├── analytics/
│   │   │   ├── auth/
│   │   │   ├── planning/
│   │   │   ├── reminders/
│   │   │   ├── reports/
│   │   │   ├── sessions/
│   │   │   ├── settings/
│   │   │   ├── students/
│   │   │   ├── subjects/
│   │   │   ├── tasks/
│   │   │   └── topics/
│   │   ├── planning/
│   │   ├── workers/
│   │   └── main.py
│   │
│   ├── tests/
│   ├── requirements.txt
│   └── .env.example
│
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── api/
│   │   ├── components/
│   │   ├── context/
│   │   ├── pages/
│   │   └── styles/
│   ├── tests/
│   └── package.json
│
├── docs/
│   ├── ARCHITECTURE.md
│   ├── DEVELOPMENT_GUIDE.md
│   ├── PROJECT_OVERVIEW.md
│   └── TESTING_AND_EVALUATION.md
│
├── weekly_work/
│   ├── week_01/
│   ├── week_02/
│   ├── week_03/
│   ├── week_04/
│   ├── week_05/
│   ├── week_06/
│   ├── week_07/
│   ├── week_08/
│   ├── week_09/
│   ├── week_10/
│   ├── week_11/
│   └── week_12/
│
├── .gitignore
├── README.md
└── RUN_LOCALLY.md
```

Installation and Setup

Prerequisites

* Python 3.10+
* Node.js and npm
* Git

1. Clone the Repository

git clone https://github.com/moirangtheomnibha/-Intelligent-Adaptive-Study-Planner.git
cd -Intelligent-Adaptive-Study-Planner

2. Backend Setup

cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

Create your environment configuration using .env.example as a reference.

Configure the required database, authentication, and optional AI API settings.

Start the backend:

uvicorn app.main:app --reload

Backend API documentation:

http://127.0.0.1:8000/docs

3. Frontend Setup

Open another terminal:

cd frontend
npm install
npm run dev

Open the application:

http://localhost:5173

AI Configuration

The application supports AI-powered assistance through external AI providers.

The default configuration uses:

* Provider: Google Gemini
* Model: Gemini 3.1 Flash Lite

An API key must be configured in the backend environment to enable external AI responses.

Documentation

Additional project documentation is available in the docs/ directory.

* RUN_LOCALLY.md: Installation, configuration, testing, and troubleshooting.
* ARCHITECTURE.md: Application architecture, scheduling, persistence, security, and AI behaviour.
* WEEK_TO_CODE_MAP.md: Documentation of the project’s development milestones.

Development Approach

The project was developed incrementally, with separate weekly milestones covering backend development, frontend implementation, authentication, scheduling, AI integration, and testing.

Future Improvements

* Advanced machine learning-based study recommendations.
* Improved adaptive scheduling algorithms.
* Enhanced academic performance analytics.
* More language support.
* Improved mobile responsiveness.
* Additional calendar integrations.

Author

Omnibha Moirangthem

Computer Science and Engineering

GitHub: moirangtheomnibha

⸻

Developed as an intelligent academic productivity solution to make study planning more organised, personalised, and adaptive.