import { clockTime } from "../timetable";

const weekdays = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

export function StudyAvailability({ availability }) {
  const windows = availability?.windows ?? [];
  const byDay = weekdays.map((_, day) => windows.filter((slot) => slot.day_of_week === day)
    .map(({ start_minute, end_minute }) => clockTime(start_minute) + " to " + clockTime(end_minute)).join(", "));
  const groups = new Map();
  byDay.forEach((times, day) => {
    if (times) groups.set(times, [...(groups.get(times) ?? []), weekdays[day]]);
  });
  const entries = [...groups].map(([times, days]) => (days.length === 7 ? "Every day" : days.join(", ")) + " " + times);
  const description = !availability ? "Unavailable."
    : !entries.length ? "No valid study windows saved."
    : entries.join(" / ") + (availability.source === "default" ? " (default until availability is saved)" : "");
  return <p className="study-availability"><strong>Preferred study hours</strong> {description}</p>;
}
