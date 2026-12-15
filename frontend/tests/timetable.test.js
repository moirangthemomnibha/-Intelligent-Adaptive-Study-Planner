import assert from "node:assert/strict";
import { test } from "node:test";
import { addDays, calendarFile, clockTime, firstDayOfWeek, studyClock, timetableRows } from "../src/timetable.js";

test("timetable keeps local calendar dates, sorts timed sessions, and preserves missing times", () => {
  assert.deepEqual(studyClock("Asia/Kolkata", new Date("2026-12-01T21:30:00Z")), { day: "2026-12-02", minute: 180 });
  assert.equal(firstDayOfWeek("2026-12-06"), "2026-11-30");
  assert.equal(addDays("2026-12-31", 1), "2027-01-01");
  const rows = timetableRows([
    { topic_id: 1, planned_date: "2026-12-02", planned_minutes: 30 },
    { topic_id: 1, planned_date: "2026-12-02", planned_minutes: 45, start_minute: 600 },
  ], [{ id: 1, subject_id: 3, name: "Algebra" }], [{ id: 3, name: "Mathematics" }]);
  assert.equal(rows[0].subject, "Mathematics");
  assert.equal(clockTime(rows[0].start_minute + rows[0].duration), "10:45");
  assert.equal(rows[1].start_minute, undefined);
});

test("calendar export escapes names, keeps the intended start and end, and omits untimed rows", () => {
  const ics = calendarFile([
    { id: 1, day: "2026-12-02", start_minute: 1410, duration: 30, topic: "Topic, one\nExtra", subject: "Math;A", status: "planned" },
    { id: 2, day: "2026-12-02", duration: 30 },
  ], new Date("2026-12-01T21:30:00Z"));
  assert.match(ics, /DTSTART:20261202T233000\r\nDTEND:20261203T000000/);
  assert.match(ics, /SUMMARY:Math\\;A - Topic\\, one\\nExtra/);
  assert.equal((ics.match(/BEGIN:VEVENT/g) ?? []).length, 1);
  assert.match(ics, /END:VCALENDAR\r\n$/);
});
