export function studyClock(timeZone, now = new Date()) {
  const options = {
    year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit", hourCycle: "h23",
  };
  let formatter;
  try {
    formatter = new Intl.DateTimeFormat("en-CA", { ...options, timeZone });
  } catch {
    formatter = new Intl.DateTimeFormat("en-CA", options);
  }
  const parts = Object.fromEntries(formatter.formatToParts(now).map(({ type, value }) => [type, value]));
  return { day: [parts.year, parts.month, parts.day].join("-"), minute: Number(parts.hour) * 60 + Number(parts.minute) };
}

export function addDays(day, days) {
  const date = new Date(day + "T00:00:00Z");
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

export function firstDayOfWeek(day) {
  return addDays(day, -((new Date(day + "T00:00:00Z").getUTCDay() + 6) % 7));
}

export function clockTime(minute) {
  return [Math.floor(minute / 60), minute % 60].map((n) => String(n).padStart(2, "0")).join(":");
}

export function timetableRows(sessions, topics = [], subjects = []) {
  const topicLookup = new Map(topics.map((topic) => [topic.id, topic]));
  const subjectLookup = new Map(subjects.map((subject) => [subject.id, subject]));
  return sessions.map((session) => {
    const topic = topicLookup.get(session.topic_id);
    const subject = subjectLookup.get(session.subject_id ?? topic?.subject_id);
    return {
      ...session,
      day: session.day ?? session.planned_date,
      duration: session.duration_minutes ?? session.planned_minutes,
      topic: session.topic_name ?? topic?.name ?? "Study session",
      subject: session.subject_name ?? subject?.name ?? "Subject unavailable",
      subjectId: session.subject_id ?? subject?.id,
      status: session.status ?? "planned",
    };
  }).sort((a, b) => a.day.localeCompare(b.day) || (a.start_minute ?? 1440) - (b.start_minute ?? 1440));
}

function icsText(value) {
  return String(value).replace(/\\/g, "\\\\").replace(/\r?\n|\r/g, "\\n").replace(/[;,]/g, "\\$&");
}

function foldLine(line) {
  const encoder = new TextEncoder();
  let output = "";
  let length = 0;
  for (const char of line) {
    const bytes = encoder.encode(char).length;
    if (length + bytes > 75) {
      output += "\r\n ";
      length = 1;
    }
    output += char;
    length += bytes;
  }
  return output;
}

export function calendarFile(rows, now = new Date()) {
  const stamp = now.toISOString().replace(/[-:]/g, "").replace(/\.\d+Z$/, "Z");
  const moment = (day, minute) => day.replaceAll("-", "") + "T" + clockTime(minute).replace(":", "") + "00";
  const lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Intelligent Study Planner//Timetable//EN", "CALSCALE:GREGORIAN"];
  for (const row of rows) {
    if (row.start_minute == null) continue;
    const end = row.start_minute + row.duration;
    lines.push("BEGIN:VEVENT", "UID:study-session-" + row.id + "@study-planner.local", "DTSTAMP:" + stamp,
      "DTSTART:" + moment(row.day, row.start_minute),
      "DTEND:" + moment(end === 1440 ? addDays(row.day, 1) : row.day, end % 1440),
      "SUMMARY:" + icsText(row.subject + " - " + row.topic),
      "DESCRIPTION:" + icsText("Study session (" + row.status + ")"), "END:VEVENT");
  }
  return [...lines, "END:VCALENDAR", ""].map(foldLine).join("\r\n");
}
