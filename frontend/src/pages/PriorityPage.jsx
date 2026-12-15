import { useEffect, useState } from "react";

import { StatCard } from "../components/StatCard";
import { api } from "../api/client";

function examLabel(days) {
  if (days === null || days === undefined) {
    return "No exam date";
  }

  if (days < 0) {
    return `Exam passed ${Math.abs(days)}d ago`;
  }

  if (days === 0) {
    return "Exam today";
  }

  return `Exam in ${days}d`;
}

function hours(minutes) {
  const value = Number(minutes || 0) / 60;

  return `${value.toFixed(1)}h`;
}

export default function PriorityPage() {
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  async function loadReport() {
    try {
      setLoading(true);
      setError("");

      const profile = await api.getStudentProfile();

      if (!profile || !profile.id) {
        throw new Error("Student profile not found.");
      }

      setReport(await api.getPriorityReport(profile.id));
    } catch (err) {
      console.error("Priority report error:", err);
      setError(err.message || "Unable to build your priority list.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadReport();
  }, []);

  if (loading) {
    return (
      <div className="dashboard">
        <section className="panel">
          <h2>Building your priority list...</h2>
          <p>Reading your subjects, topics, sessions and tasks.</p>
        </section>
      </div>
    );
  }

  if (error) {
    return (
      <div className="dashboard">
        <section className="panel">
          <h2>Unable to load priorities</h2>
          <p>{error}</p>
          <button onClick={loadReport}>Try Again</button>
        </section>
      </div>
    );
  }

  const summary = report?.summary || {};
  const priorities = report?.priorities || [];
  const subjects = report?.subjects || [];

  return (
    <div className="dashboard priority-page">

      <section className="panel priority-header">
        <div>
          <h2>Study Priority List</h2>
          <p className="priority-headline">{report?.headline}</p>
          <p className="muted priority-meta">
            Built from {summary.topics || 0} topics,{" "}
            {summary.subjects || 0} subjects,{" "}
            {summary.sessions_completed || 0} completed sessions and{" "}
            {summary.open_tasks || 0} open tasks.
          </p>
        </div>

        <button onClick={loadReport}>Rebuild List</button>
      </section>

      <div className="grid stats-grid">
        <StatCard
          label="Ranked Topics"
          value={summary.ranked_topics || 0}
          helper="Worth studying now"
        />
        <StatCard
          label="Average Progress"
          value={`${summary.average_completion || 0}%`}
          helper="Across all topics"
        />
        <StatCard
          label="Missed Sessions"
          value={summary.sessions_missed || 0}
          helper="Overdue or missed"
        />
        <StatCard
          label="Top Priority"
          value={priorities[0] ? `#1` : "-"}
          helper={
            priorities[0]
              ? `${priorities[0].topic} - ${examLabel(priorities[0].days_to_exam)}`
              : "Add subjects and topics"
          }
        />
      </div>

      {priorities.length === 0 ? (
        <section className="panel">
          <h3>Nothing to prioritise yet</h3>
          <p>
            Add a subject with an exam date and a few topics, then rebuild this
            list.
          </p>
        </section>
      ) : (
        <div className="priority-list">
          {priorities.map((item) => (
            <section className="panel priority-card" key={item.topic_id}>
              <div className="priority-rank">{item.rank}</div>

              <div className="priority-body">
                <div className="priority-title-row">
                  <div>
                    <h3>{item.topic}</h3>
                    <p className="muted">
                      {item.subject} · {examLabel(item.days_to_exam)} ·{" "}
                      {item.exam_date}
                    </p>
                  </div>

                  <div className="priority-tags">
                    <span className={`priority-band ${item.band.toLowerCase()}`}>
                      {item.band}
                    </span>
                    <span className="priority-score">
                      score {item.score}
                    </span>
                    {item.mode === "revision" ? (
                      <span className="priority-mode">revision</span>
                    ) : null}
                  </div>
                </div>

                <div className="priority-bar-row">
                  <div className="progress-track">
                    <div
                      style={{
                        width: `${Math.min(
                          100,
                          Math.max(0, item.completion_percent)
                        )}%`,
                      }}
                    />
                  </div>
                  <span>{item.completion_percent}%</span>
                </div>

                <div className="priority-facts">
                  <span>Confidence {item.confidence}/5</span>
                  <span>Difficulty {item.difficulty}/5</span>
                  <span>~{item.estimated_minutes} min</span>
                  <span>{hours(item.study_minutes_logged)} logged</span>
                  <span>
                    {item.sessions_completed} done / {item.sessions_missed} missed
                  </span>
                  {item.open_tasks > 0 ? (
                    <span>{item.open_tasks} open task(s)</span>
                  ) : null}
                </div>

                <ul className="priority-reasons">
                  {item.reasons.map((reason, index) => (
                    <li key={index}>{reason}</li>
                  ))}
                </ul>

                <p className="priority-next">{item.next_action}</p>
              </div>
            </section>
          ))}
        </div>
      )}

      <section className="panel">
        <h3>Subject Overview</h3>

        {subjects.length === 0 ? (
          <p>No subjects added yet.</p>
        ) : (
          subjects.map((subject) => (
            <div className="priority-subject-row" key={subject.subject_id}>
              <div>
                <strong>{subject.subject}</strong>
                <p className="muted">
                  {examLabel(subject.days_to_exam)} · {subject.completed_topics}{" "}
                  of {subject.topics} topics done
                </p>
              </div>

              <div className="priority-bar-row">
                <div className="progress-track">
                  <div style={{ width: `${subject.average_completion}%` }} />
                </div>
                <span>{subject.average_completion}%</span>
              </div>

              <div className="priority-facts">
                <span>Confidence {subject.average_confidence}/5</span>
                <span>{subject.missed_sessions} missed</span>
                <span>{subject.open_tasks} task(s)</span>
              </div>
            </div>
          ))
        )}
      </section>
    </div>
  );
}
