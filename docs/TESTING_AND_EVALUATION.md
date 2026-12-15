# Testing and evaluation

Measure more than whether the app creates a timetable.

Suggested metrics:
- Schedule coverage: required topics scheduled before their deadlines.
- Session completion rate: completed / planned sessions.
- Recovery quality: how well the plan recovers after missed sessions.
- Deadline risk: number of high-risk topics detected early.
- Prediction error: predicted vs actual time needed per topic.
- Recommendation usefulness: student rating and acceptance rate.
- Agent safety: invalid actions blocked and high-impact actions confirmed.

Compare a fixed timetable with the adaptive planner using the same workload and available study hours.


## Regression checks

The Python tests create temporary SQLite databases. They cover registration, login, local verification limits, mocked Google sign-in, legacy token compatibility, student isolation, subject and topic updates, task progress, scheduling, adaptive recovery, repeat approvals, and migrations. Gemini requests use a mock transport. Tests cover errors and timeouts, model fallback, thought signatures, document context, cancellation, visual input request shape, and validated study activities.

The Node tests cover Markdown safety, calendar date math and export, and browser speech capability and event handling with a fake recognizer. Run the frontend production build as well as the tests.

## Browser verification

In a supported desktop browser, verify the Planner and AI Agent at the normal window size and again at a mobile viewport. Check the timetable date, time range, subject, topic, duration, and status. Review both timetable views, export the visible sessions, and test print preview. Verify that an untimed legacy row remains visible and that moving a session reports conflicts.

Use the real target device to verify microphone permission and Play, Pause, Resume, and Stop with its installed voices. Browser automation can exercise the controls with simulated speech, while the target device is needed to check the actual recognition service, microphone, and playback. Run the same account flows separately with SMTP and Google configured when validating a deployment.
