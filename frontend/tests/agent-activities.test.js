import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { createElement as h } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

let vite;
let Flashcards;
let Quiz;
let StudyAvailability;
let Timetable;

before(async () => {
  vite = await createServer({
    configFile: false,
    esbuild: { jsx: "automatic" },
    optimizeDeps: { noDiscovery: true, include: [] },
    server: { middlewareMode: true, hmr: false, ws: false, watch: null },
  });
  ({ Flashcards, Quiz } = await vite.ssrLoadModule("/src/components/StudyActivity.jsx"));
  ({ StudyAvailability } = await vite.ssrLoadModule("/src/components/StudyAvailability.jsx"));
  ({ Timetable } = await vite.ssrLoadModule("/src/components/Timetable.jsx"));
});

after(async () => {
  await vite?.close();
});

test("activities render quiz options and keep flashcard answers hidden initially", () => {
  const quiz = renderToStaticMarkup(h(Quiz, {
    questions: [{
      question: "What is the worst case for 16 sorted elements?",
      options: ["3", "4", "5", "6"],
      answer: 2,
      explanation: "Five comparisons.",
    }],
  }));
  assert.equal((quiz.match(/type="radio"/g) ?? []).length, 4);
  assert.match(quiz, /Check answers/);
  assert.doesNotMatch(quiz, /Five comparisons/);

  const flashcards = renderToStaticMarkup(h(Flashcards, {
    cards: [{ front: "Encapsulation", back: "Hidden answer" }],
    progress: { 0: "known" },
  }));
  assert.match(flashcards, /1 known/);
  assert.match(flashcards, /aria-expanded="false">Reveal answer/);
  assert.doesNotMatch(flashcards, /Hidden answer/);
});

test("shared availability and preview show the same evening slots and distinguish breaks", () => {
  const availability = renderToStaticMarkup(h(StudyAvailability, {
    availability: {
      source: "weekly",
      windows: Array.from({ length: 7 }, (_, day) => ({
        day_of_week: day, start_minute: 1080, end_minute: 1260,
      })),
    },
  }));
  assert.match(availability, /Every day 18:00 to 21:00/);

  const preview = renderToStaticMarkup(h(Timetable, {
    preview: true,
    timeZone: "Asia/Kolkata",
    sessions: [
      { day: "2026-12-08", start_minute: 1080, duration_minutes: 90, subject: "Computing", topic: "Binary search" },
      { day: "2026-12-08", start_minute: 1185, duration_minutes: 75, subject: "Computing", topic: "Heaps" },
    ],
    topics: [],
    subjects: [],
  }));
  assert.match(preview, /18:00 - 19:30/);
  assert.match(preview, /19:45 - 21:00/);
  assert.match(preview, /165 min study/);
  assert.match(preview, /180 min elapsed including any breaks or gaps/);
});
