import { useEffect, useState } from "react";
import { StatCard } from "../components/StatCard";
import { api } from "../api/client";
import { TimetableRows } from "../components/Timetable";
import { StudyAvailability } from "../components/StudyAvailability";
import { addDays, firstDayOfWeek, studyClock, timetableRows } from "../timetable";

export function DashboardPage() {
  const [student, setStudent] = useState(null);
  const [subjects, setSubjects] = useState([]);
  const [topics, setTopics] = useState([]);
  const [sessions, setSessions] = useState([]);
  const [availability, setAvailability] = useState(null);
  const [tasks, setTasks] = useState([]);
  const [recommendation, setRecommendation] = useState(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  async function loadDashboard() {
    try {
      setLoading(true);
      setError("");

      setSubjects([]);
      setTopics([]);
      setSessions([]);
      setTasks([]);
      setRecommendation(null);

      const profile = await api.getStudentProfile();

      if (!profile || !profile.id) {
        throw new Error("Student profile not found.");
      }

      const studentId = profile.id;

      setStudent({
        ...profile,
        name: profile.full_name || "Student",
        id: studentId,
      });

      const [subjectData, sessionData, taskData, aiData, timetableSettings] =
        await Promise.all([
          api.getSubjects(studentId),
          api.getSessions(studentId),
          api.getTasks(studentId),
          api.getRecommendation(studentId).catch(() => null),
          api.getTimetableSettings(studentId).catch(() => null),
        ]);

      setSubjects(subjectData);
      setSessions(sessionData);
      setAvailability(timetableSettings?.availability ?? null);
      setTasks(taskData);
      setRecommendation(aiData);

      const topicResults = await Promise.all(
        subjectData.map((subject) => api.getTopics(subject.id))
      );

      setTopics(topicResults.flat());

    } catch (err) {
      console.error("Dashboard loading error:", err);
      setError(err.message || "Unable to load dashboard.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadDashboard();
  }, []);

  // ==========================================
  // DASHBOARD STATISTICS
  // ==========================================

  const totalSubjects = subjects.length;
  const totalTopics = topics.length;

  const completedTopics = topics.filter(
    (topic) => Number(topic.completion_percent) >= 100
  ).length;

  const inProgressTopics = topics.filter(
    (topic) =>
      Number(topic.completion_percent) > 0 &&
      Number(topic.completion_percent) < 100
  ).length;

  const notStartedTopics = topics.filter(
    (topic) => Number(topic.completion_percent || 0) === 0
  ).length;

  const overallProgress =
    totalTopics > 0
      ? Math.round(
          topics.reduce(
            (total, topic) =>
              total + Number(topic.completion_percent || 0),
            0
          ) / totalTopics
        )
      : 0;

  const completedSessions = sessions.filter(
    (session) =>
      String(session.status).trim().toLowerCase() === "completed"
  ).length;

  // ==========================================
  // TASK STATISTICS
  // ==========================================

  const totalTasks = tasks.length;

  const completedTasks = tasks.filter(
    (task) => task.status === "Completed"
  ).length;

  const pendingTasks = tasks.filter(
    (task) => task.status !== "Completed"
  ).length;

  const todayDate = new Date();
  todayDate.setHours(0, 0, 0, 0);

  const upcomingTasks = tasks
    .filter((task) => {
      if (!task.deadline || task.status === "Completed") return false;

      const deadline = new Date(`${task.deadline}T00:00:00`);

      const daysRemaining = Math.ceil(
        (deadline - todayDate) / (1000 * 60 * 60 * 24)
      );

      return daysRemaining >= 0 && daysRemaining <= 7;
    })
    .sort((a, b) => a.deadline.localeCompare(b.deadline));

  const overdueTasks = tasks
    .filter((task) => {
      if (!task.deadline || task.status === "Completed") return false;

      return new Date(`${task.deadline}T00:00:00`) < todayDate;
    })
    .sort((a, b) => a.deadline.localeCompare(b.deadline));

  // ==========================================
  // TODAY'S STUDY PLAN
  // ==========================================

  const { day: today, minute: nowMinute } = studyClock(student?.timezone);
  const timetable = timetableRows(sessions, topics, subjects);
  const todaySessions = timetable.filter((row) => row.day === today);
  const upcomingSessions = timetable.filter((row) => row.status === "planned" &&
    (row.day > today || (row.day === today && row.start_minute != null && row.start_minute >= nowMinute))).slice(0, 5);
  const weekStart = firstDayOfWeek(today);
  const weekEnd = addDays(weekStart, 6);
  const week = timetable.filter((row) => row.day >= weekStart && row.day <= weekEnd);
  const plannedThisWeek = week.reduce((sum, row) => sum + row.duration, 0);
  const actualThisWeek = week.reduce((sum, row) => sum + (row.actual_minutes ?? 0), 0);
  const missedSessions = sessions.filter((row) => row.status === "missed").length;
  const activeDays = new Set(sessions.flatMap((row) => {
    let stamp = row.completed_at ?? (row.actual_minutes > 0 ? row.updated_at : null);
    if (!stamp) return [];
    if (!/(?:Z|[+-]\d\d:\d\d)$/i.test(stamp)) stamp += "Z";
    const time = new Date(stamp);
    return Number.isNaN(time.valueOf()) ? [] : [studyClock(student?.timezone, time).day];
  }));
  let streak = 0;
  for (let cursor = activeDays.has(today) ? today : addDays(today, -1); activeDays.has(cursor); cursor = addDays(cursor, -1)) {
    streak++;
  }
  const exams = subjects.filter((subject) => subject.exam_date >= today)
    .sort((a, b) => a.exam_date.localeCompare(b.exam_date));

  // ==========================================
  // TOPIC LOOKUP
  // ==========================================

  const getTaskSubject = (subjectId) => {
    const subject = subjects.find((item) => item.id === subjectId);
    return subject ? subject.name : "General task";
  };

  // ==========================================
  // LOADING STATE
  // ==========================================

  if (loading) {
    return (
      <div className="dashboard">
        <section className="panel">
          <h2>Loading your dashboard...</h2>
          <p>Please wait while we retrieve your study data.</p>
        </section>
      </div>
    );
  }

  // ==========================================
  // ERROR STATE
  // ==========================================

  if (error) {
    return (
      <div className="dashboard">
        <section className="panel">
          <h2>Unable to load dashboard</h2>
          <p>{error}</p>
          <button onClick={loadDashboard}>Try Again</button>
        </section>
      </div>
    );
  }

  // ==========================================
  // DASHBOARD
  // ==========================================

  return (
    <div className="dashboard">

      {/* WELCOME BANNER */}

      <div className="welcome-banner">
        <div>
          <h2>
            Welcome back, {student?.name || "Student"} ♡
          </h2>
          <p>Stay consistent. Every study session counts.</p>
        </div>

        <div className="date-card">
          <h3>
            {new Date().toLocaleDateString("en-IN", {
              weekday: "long",
              day: "numeric",
              month: "long",
              year: "numeric",
            })}
          </h3>
          <p>Your study dashboard</p>
        </div>

        <div className="goal-card">
          <h3>Overall Study Progress</h3>
          <p>
            {completedTopics} of {totalTopics} topics completed
          </p>

          <div className="progress-track">
            <div style={{ width: `${overallProgress}%` }} />
          </div>

          <span>{overallProgress}%</span>
        </div>
      </div>

      {/* STATISTICS */}

      <div className="grid stats-grid">
        <StatCard
          label="Subjects"
          value={totalSubjects}
          helper="Active subjects"
        />

        <StatCard
          label="Topics"
          value={totalTopics}
          helper="Total topics"
        />

        <StatCard
          label="Completed Sessions"
          value={completedSessions}
          helper="Study history"
        />

        <StatCard
          label="Overall Progress"
          value={`${overallProgress}%`}
          helper="Topic completion"
        />

        <StatCard
          label="Total Tasks"
          value={totalTasks}
          helper="All your tasks"
        />

        <StatCard
          label="Pending Tasks"
          value={pendingTasks}
          helper="Tasks remaining"
        />

        <StatCard
          label="Completed Tasks"
          value={completedTasks}
          helper="Tasks finished"
        />

        <StatCard
          label="Overdue Tasks"
          value={overdueTasks.length}
          helper="Past deadline"
        />
      </div>

      {/* MAIN DASHBOARD GRID */}

      <div className="dashboard-grid">

        {/* TODAY'S STUDY PLAN */}

        <section className="panel study-plan">
          <h3>▤ Today's Study Plan</h3>

          <StudyAvailability availability={availability} />
          <p className="muted">{todaySessions.reduce((sum, row) => sum + row.duration, 0)} scheduled minutes</p>
          {todaySessions.length ? <TimetableRows rows={todaySessions} /> : <p>No sessions scheduled for today.</p>}
        </section>

        {/* STUDY PROGRESS */}

        <section className="panel study-progress">
          <h3>Study Progress</h3>

          <div
            className="progress-circle"
            style={{
              background: `conic-gradient(
                #D98FA5 ${overallProgress}%,
                #F8DCE5 ${overallProgress}%
              )`,
            }}
          >
            <strong>{overallProgress}%</strong>
            <span>Completed</span>
          </div>

          <div className="progress-legend">
            <p>🟢 Completed: {completedTopics}</p>
            <p>🟣 In Progress: {inProgressTopics}</p>
            <p>⚪ Not Started: {notStartedTopics}</p>
          </div>
        </section>

        {/* SUBJECT PROGRESS */}

        <section className="panel subject-progress">
          <h3>Subject Progress</h3>

          {subjects.length === 0 ? (
            <p>No subjects added yet.</p>
          ) : (
            subjects.map((subject) => {
              const subjectTopics = topics.filter(
                (topic) => topic.subject_id === subject.id
              );

              const progress =
                subjectTopics.length > 0
                  ? Math.round(
                      subjectTopics.reduce(
                        (total, topic) =>
                          total +
                          Number(topic.completion_percent || 0),
                        0
                      ) / subjectTopics.length
                    )
                  : 0;

              return (
                <div className="subject-row" key={subject.id}>
                  <span>{subject.name}</span>

                  <div className="progress-track">
                    <div style={{ width: `${progress}%` }} />
                  </div>

                  <strong>{progress}%</strong>
                </div>
              );
            })
          )}
        </section>

        {/* NEXT PRIORITIES */}

        <section className="panel priorities">
          <h3>Next Priorities</h3>

          {recommendation ? (
            <>
              <p>{recommendation.recommendation}</p>
              <ul>
                {(recommendation.reasons || []).map(
                  (reason, index) => (
                    <li key={index}>{reason}</li>
                  )
                )}
              </ul>
            </>
          ) : (
            <p>No recommendations available.</p>
          )}
        </section>

        {/* TASK OVERVIEW */}

        <section className="panel">
          <h3>My Task Overview</h3>

          <div className="task-dashboard-stats">
            <p>Total: <strong>{totalTasks}</strong></p>
            <p>Pending: <strong>{pendingTasks}</strong></p>
            <p>Completed: <strong>{completedTasks}</strong></p>
          </div>

          <h4>Upcoming Deadlines</h4>

          {upcomingTasks.length === 0 ? (
            <p>No upcoming deadlines in the next 7 days.</p>
          ) : (
            upcomingTasks.slice(0, 5).map((task) => (
              <div className="schedule-row" key={task.id}>
                <span>{task.title}</span>
                <span>{task.deadline}</span>
                <span>{task.priority}</span>
              </div>
            ))
          )}

          <h4 style={{ color: "#C0395B", marginTop: "20px" }}>
            Overdue Tasks
          </h4>

          {overdueTasks.length === 0 ? (
            <p>No overdue tasks. Great work!</p>
          ) : (
            overdueTasks.slice(0, 5).map((task) => (
              <div className="schedule-row" key={task.id}>
                <span>{task.title}</span>
                <span>{task.deadline}</span>
                <span style={{ color: "#C0395B" }}>Overdue</span>
              </div>
            ))
          )}
        </section>

        <section className="panel">
          <h3>Upcoming sessions</h3>
          {upcomingSessions.length ? upcomingSessions.map((row) => <div key={row.id}>
            <p>{row.day}</p><TimetableRows rows={[row]} />
          </div>) : <p>No upcoming timed sessions.</p>}
        </section>

        <section className="panel">
          <h3>Upcoming exams</h3>
          {exams.length ? <ul>{exams.map((subject) => {
            const days = (Date.parse(subject.exam_date) - Date.parse(today)) / 86400000;
            return <li key={subject.id}>{subject.name} - {subject.exam_date} ({days === 0 ? "today" : days + " days"})</li>;
          })}</ul> : <p>No upcoming exams.</p>}
        </section>

        <section className="panel">
          <h3>Subject progress</h3>
          {subjects.length ? subjects.map((subject) => {
            const syllabus = topics.filter((topic) => topic.subject_id === subject.id);
            const completion = syllabus.length ? Math.round(syllabus.reduce((sum, item) => sum + Number(item.completion_percent || 0), 0) / syllabus.length) : null;
            return <p key={subject.id}>{subject.name} - {completion === null ? "No topics" : completion + "% complete"}</p>;
          }) : <p>Add a subject to track progress.</p>}
        </section>

        <section className="panel">
          <h3>Study activity</h3>
          <p>This week ({weekStart} to {weekEnd})</p>
          <p>{plannedThisWeek} min planned / {actualThisWeek} min recorded</p>
          <p>{completedSessions} completed / {missedSessions} marked missed</p>
          <p>{streak} day{streak === 1 ? "" : "s"} in your current study streak</p>
        </section>

        {/* QUICK ACTIONS */}

        <section className="panel quick-actions">
          <h3>Quick Actions</h3>

          <button onClick={loadDashboard}>
            Refresh Dashboard
          </button>

          <button onClick={() => window.location.reload()}>
            Reload Application
          </button>
        </section>

      </div>
    </div>
  );
}