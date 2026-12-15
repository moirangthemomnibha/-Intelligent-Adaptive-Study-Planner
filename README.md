🎓 Intelligent Adaptive Study Planner

An intelligent study planning web application designed to help students organize their academic workload, manage priorities, and build personalized study schedules through adaptive scheduling and AI assistance.

The application transforms subjects, syllabus topics, examination dates, deadlines, and available study hours into a structured study timetable.

✨ Key Features

📊 1. Smart Dashboard

* Overview of academic progress and study activities.
* Subject-wise and overall syllabus progress tracking.
* Examination dates and upcoming deadlines.
* Daily study statistics and activity summaries.

📅 2. Adaptive Study Planner

* Generates personalized daily and weekly study schedules.
* Prioritizes topics based on difficulty, confidence, completion, and examination urgency.
* Detects scheduling conflicts and unscheduled tasks.
* Allows students to move study sessions and recover missed work.
* Supports calendar export and PDF printing.

🤖 3. AI Study Agent

* Interactive AI-powered study assistant.
* Answers questions about uploaded study documents.
* Maintains saved conversations.
* Provides study recommendations and activity assistance.
* Generates timetable proposals that require student approval.

Default AI Provider: Google Gemini 3.1 Flash Lite.

📚 4. Academic Management

* Subject and topic management.
* Task creation and deadline tracking.
* Examination and syllabus management.
* Study session tracking.
* Academic progress monitoring.

⏱️ 5. Productivity Tools

* Built-in Pomodoro timer.
* Study activity tracking.
* Voice interaction through browser speech recognition.
* Read Aloud functionality where supported.

🛠️ Technology Stack

Component	Technology
Frontend	React.js, Vite
Backend	Python, FastAPI
Database	SQLite
ORM	SQLModel
API Communication	Fetch API
Styling	CSS
AI Integration	Google Gemini
Version Control	Git & GitHub

🏗️ Project Architecture

The application follows a frontend-backend architecture.

* Frontend: Provides the interactive user interface and study management experience.
* Backend: Handles authentication, academic data, scheduling, AI integration, and application logic.
* Database: Stores user accounts, subjects, topics, study sessions, tasks, and planning information.
* AI Engine: Supports document-based questions, study assistance, recommendations, and timetable proposals.

For detailed implementation information, see Architecture Documentation.

🚀 Getting Started

To run the project locally, follow the installation instructions in:

RUN_LOCALLY.md

The guide includes:

* Windows setup
* macOS setup
* Linux setup
* Git Bash instructions
* Testing and troubleshooting

📂 Repository Structure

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

🧪 Testing

The project includes automated tests for important application components, including:

* AI agent functionality
* Study scheduling
* Priority calculations
* Timetable management
* Frontend interactions

🔮 Future Enhancements

* More advanced AI-driven study recommendations.
* Improved learning pattern analysis.
* Enhanced adaptive scheduling algorithms.
* Additional language support.
* Cloud-based deployment and synchronization.
* Advanced academic performance analytics.

👩‍💻 Developer

Omnibha Moirangthem

Computer Science and Engineering Student

GitHub: @moirangthemomnibha

⸻

⭐ If you find this project interesting, consider giving the repository a star!

Intelligent Adaptive Study Planner — Plan Smarter. Study Better. Achieve More.