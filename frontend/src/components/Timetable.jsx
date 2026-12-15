import { useState } from "react";
import { addDays, calendarFile, clockTime, firstDayOfWeek, studyClock, timetableRows } from "../timetable";

const DATE_LABEL = new Intl.DateTimeFormat(undefined, {
  weekday: "short", month: "short", day: "numeric", year: "numeric", timeZone: "UTC",
});

export function TimetableRows({ rows, onMove, onStatus }) {
  const [editing, setEditing] = useState(null);
  const [day, setDay] = useState("");
  const [time, setTime] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");

  async function save(event) {
    event.preventDefault();
    if (pending) return;
    setPending(true);
    setError("");
    try {
      const [hour, minute] = time.split(":").map(Number);
      await onMove(editing, { day, start_minute: hour * 60 + minute });
      setEditing(null);
    } catch (err) {
      setError(err.message || "Could not move this session.");
    } finally {
      setPending(false);
    }
  }

  return <ul className="timetable-rows">
    {rows.map((row, index) => (
      <li key={row.id ?? index} className={"timetable-row subject-color-" + ((row.subjectId ?? 0) % 5)}>
        <div>
          <strong>{row.subject}</strong><br />{row.topic}
        </div>
        <div>
          {row.start_minute == null ? "Time not set" : clockTime(row.start_minute) + " - " + clockTime(row.start_minute + row.duration)}
          <br /><span>{row.duration} min</span>
        </div>
        <div className="timetable-status">{row.status}</div>
        {onMove && ["planned", "missed"].includes(row.status) && (
          <div className="timetable-actions">
            <button type="button" onClick={() => {
              setEditing(row.id);
              setDay(row.day);
              setTime(row.start_minute == null ? "" : clockTime(row.start_minute));
              setError("");
            }} disabled={pending}>Move</button>
            {row.status === "planned" && onStatus && (
              <>
                <button type="button" onClick={() => onStatus(row.id, "completed")}>Complete</button>
                <button type="button" onClick={() => onStatus(row.id, "missed")}>Mark missed</button>
              </>
            )}
          </div>
        )}
        {editing !== null && editing === row.id && (
          <form className="timetable-actions timetable-edit" onSubmit={save}>
            <label>Date <input type="date" required value={day} onChange={(event) => setDay(event.target.value)} /></label>
            <label>Start time <input type="time" required value={time} onChange={(event) => setTime(event.target.value)} /></label>
            <button type="submit" disabled={pending}>{pending ? "Saving..." : "Save time"}</button>
            <button type="button" disabled={pending} onClick={() => setEditing(null)}>Cancel</button>
            {error && <p role="alert">{error}</p>}
          </form>
        )}
      </li>
    ))}
  </ul>;
}

export function Timetable({ sessions, topics, subjects, timeZone, preview = false, onMove, onStatus }) {
  const today = studyClock(timeZone).day;
  const rows = timetableRows(sessions, topics, subjects);
  const [view, setView] = useState(preview ? "preview" : "week");
  const [activeDay, setActiveDay] = useState(today);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const week = firstDayOfWeek(activeDay);
  const days = view === "preview" ? [...new Set(rows.map((row) => row.day))]
    : view === "day" ? [activeDay] : Array.from({ length: 7 }, (_, index) => addDays(week, index));
  const visible = rows.filter((row) => days.includes(row.day)
    && (row.subject + " " + row.topic).toLowerCase().includes(search.trim().toLowerCase())
    && (!status || row.status === status));

  function downloadCalendar() {
    const url = URL.createObjectURL(new Blob([calendarFile(visible)], { type: "text/calendar;charset=utf-8" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = "study-timetable.ics";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function printTimetable(event) {
    const current = event.currentTarget.closest(".timetable");
    current.classList.add("timetable-print");
    document.body.classList.add("printing-timetable");
    const reset = () => {
      current.classList.remove("timetable-print");
      document.body.classList.remove("printing-timetable");
    };
    window.addEventListener("afterprint", reset, { once: true });
    window.print();
  }

  return (
    <div className="timetable">
      {!preview && (
        <div className="timetable-actions timetable-toolbar">
          <button type="button" aria-pressed={view === "day"} onClick={() => setView("day")}>Daily</button>
          <button type="button" aria-pressed={view === "week"} onClick={() => setView("week")}>Weekly</button>
          <button type="button" onClick={() => setActiveDay(addDays(activeDay, view === "day" ? -1 : -7))}>Previous</button>
          <button type="button" onClick={() => setActiveDay(today)}>Today</button>
          <button type="button" onClick={() => setActiveDay(addDays(activeDay, view === "day" ? 1 : 7))}>Next</button>
          <label>Date <input type="date" value={activeDay} onChange={(e) => e.target.value && setActiveDay(e.target.value)} /></label>
          <label>Search <input type="search" value={search} onChange={(e) => setSearch(e.target.value)} /></label>
          <label>Status <select value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">All</option>
            {["planned", "completed", "missed", "partial"].map((item) => <option key={item} value={item}>{item}</option>)}
          </select></label>
          <button type="button" disabled={!visible.some((row) => row.start_minute != null)} onClick={downloadCalendar}>Export calendar (.ics)</button>
          <button type="button" onClick={printTimetable}>Print / Save PDF</button>
        </div>
      )}
      {days.map((day) => {
        const items = visible.filter((row) => row.day === day);
        const total = items.reduce((sum, row) => sum + row.duration, 0);
        const timed = items.filter((row) => row.start_minute != null);
        const elapsed = timed.length ? Math.max(...timed.map((row) => row.start_minute + row.duration)) - timed[0].start_minute : null;
        return <section key={day} className="timetable-day">
          <h3>{DATE_LABEL.format(new Date(day + "T00:00:00Z"))} <span>{total} min study</span></h3>
          {elapsed != null && <p>{elapsed} min elapsed {timed.length === items.length ? "including any breaks or gaps" : "for sessions with times"}</p>}
          {items.length ? <TimetableRows rows={items} onMove={onMove} onStatus={onStatus} /> : <p>No sessions.</p>}
        </section>;
      })}
    </div>
  );
}
