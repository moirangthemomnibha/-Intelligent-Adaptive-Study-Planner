export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ||
  "http://127.0.0.1:8000/api/v1";

async function request(path, options = {}) {
  const token = localStorage.getItem("access_token");
  const controller = options.signal ? null : new AbortController();
  const timeout = controller && setTimeout(() => controller.abort(), 30000);
  try {
    const response = await fetch(API_BASE_URL + path, {
      ...options,
      signal: options.signal ?? controller.signal,
      headers: {
        ...(options.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
        ...(token ? { Authorization: "Bearer " + token } : {}),
        ...options.headers,
      },
    });
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      const detail = Array.isArray(body.detail) ? body.detail[0]?.msg : body.detail;
      throw new Error(typeof detail === "string" ? detail : "Request failed (" + response.status + ")");
    }
    return await response.json();
  } catch (error) {
    if (controller?.signal.aborted) throw new Error("The request timed out. Please try again.");
    if (error instanceof TypeError) throw new Error("Could not connect to the Study Planner API.");
    throw error;
  } finally {
    if (timeout) clearTimeout(timeout);
  }
}

export const api = {
  health: () =>
    request("/health/"),

  register: (data) =>
    request("/auth/register", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  verifyEmail: (data) =>
    request("/auth/verify-email", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  resendOTP: (data) =>
    request("/auth/resend-otp", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  login: (data) =>
    request("/auth/login", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  getGoogleConfig: (signal) => request("/auth/google/config", { signal }),

  googleLogin: (credential) =>
    request("/auth/google", {
      method: "POST",
      body: JSON.stringify({ credential }),
    }),

  forgotPassword: (data) =>
    request("/auth/forgot-password", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  resetPassword: (data) =>
    request("/auth/reset-password", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  saveToken: (token) =>
    localStorage.setItem("access_token", token),

  getToken: () =>
    localStorage.getItem("access_token"),

  clearToken: () =>
    localStorage.removeItem("access_token"),

  createStudent: (data) =>
    request("/students/", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  getStudentProfile: (signal) =>
    request("/students/profile", { signal }),

  getAgentDocuments: (studentId, signal) =>
    request(`/agent/documents?student_id=${studentId}`, { signal }),

  uploadAgentDocument: (studentId, body, signal) =>
    request(`/agent/documents?student_id=${studentId}`, { method: "POST", body, signal }),

  deleteAgentDocument: (studentId, documentId, signal) =>
    request(`/agent/documents/${documentId}?student_id=${studentId}`, { method: "DELETE", signal }),

  getAgentConversations: (studentId, signal) =>
    request(`/agent/conversations?student_id=${studentId}`, { signal }),

  createAgentConversation: (studentId, signal) =>
    request(`/agent/conversations?student_id=${studentId}`, { method: "POST", signal }),

  renameAgentConversation: (studentId, id, title, signal) => request(
    `/agent/conversations/${id}?student_id=${studentId}&new_title=${encodeURIComponent(title)}`,
    { method: "PATCH", signal }
  ),
  deleteAgentConversation: (studentId, id, signal) => request(
    `/agent/conversations/${id}?student_id=${studentId}`, { method: "DELETE", signal }
  ),
  getAgentMessages: (studentId, conversationId, signal) =>
    request(`/agent/conversations/${conversationId}/messages?student_id=${studentId}&full_history=true`, { signal }),

  askAgent: (data, signal) =>
    request("/agent/ask", { method: "POST", body: JSON.stringify(data), signal }),

  markFlashcard: (conversation, message, data, signal) => request(
    `/agent/conversations/${conversation}/messages/${message}/flashcards`,
    { method: "PATCH", body: JSON.stringify(data), signal }
  ),
  dismissAgentPlan: (data, signal) => request("/agent/dismiss", {
    method: "POST", body: JSON.stringify(data), signal,
  }),
  approveAgentPlan: (data, signal) =>
    request("/agent/confirm", { method: "POST", body: JSON.stringify(data), signal }),

  updateStudentProfile: (data) =>
    request("/students/profile", {
      method: "PUT",
      body: JSON.stringify(data),
    }),

  removeProfilePicture: () =>
    request("/students/profile-picture", {
      method: "DELETE",
    }),

  createSubject: (data) =>
    request("/subjects/", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  getSubjects: (studentId) =>
    studentId
      ? request(`/subjects/?student_id=${studentId}`)
      : request("/subjects/"),

  getSubject: (subjectId) =>
    request(`/subjects/${subjectId}`),

  deleteSubject: (subjectId) =>
    request(`/subjects/${subjectId}`, {
      method: "DELETE",
    }),

  createTopic: (data) =>
    request("/topics/", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  getTopics: (subjectId) =>
    request(`/topics/?subject_id=${subjectId}`),

  getTopic: (topicId) =>
    request(`/topics/${topicId}`),

  updateTopic: (topicId, data) =>
    request(`/topics/${topicId}`, {
      method: "PUT",
      body: JSON.stringify(data),
    }),

  deleteTopic: (topicId) =>
    request(`/topics/${topicId}`, {
      method: "DELETE",
    }),

  updateSubject: (id, data) => request("/subjects/" + id, { method: "PUT", body: JSON.stringify(data) }),
  getSessions: (studentId) =>
    studentId
      ? request(`/sessions/?student_id=${studentId}`)
      : request("/sessions/"),

  getSession: (sessionId) =>
    request(`/sessions/${sessionId}`),

  getWeeklyReport: (studentId) =>
    request(`/sessions/weekly-report?student_id=${studentId}`),

  getPriorityReport: (studentId, limit = 20) =>
    request(`/reports/priority?student_id=${studentId}&limit=${limit}`),

  updateSessionStatus: (sessionId, status) =>
    request(
      `/sessions/${sessionId}/status?status=${encodeURIComponent(status)}`,
      { method: "PATCH" }
    ),

  updateSessionProgress: (sessionId, actualMinutes) =>
    request(
      `/sessions/${sessionId}/progress?actual_minutes=${actualMinutes}`,
      { method: "PATCH" }
    ),

  updateSessionReflection: (sessionId, reflection) =>
    request(
      `/sessions/${sessionId}/reflection?reflection=${encodeURIComponent(reflection)}`,
      { method: "PATCH" }
    ),

  previewTimetable: (data) => request("/planning/preview", { method: "POST", body: JSON.stringify(data) }),
  approveTimetable: (data) => request("/planning/approve", { method: "POST", body: JSON.stringify(data) }),
  moveStudySession: (id, data) => request(`/sessions/${id}/schedule`, { method: "PATCH", body: JSON.stringify(data) }),
  getTimetableSettings: (id, signal) => request(`/planning/timetable-settings?student_id=${id}`, { signal }),
  saveTimetableSettings: (data) => request("/planning/timetable-settings", { method: "PUT", body: JSON.stringify(data) }),
  replacePreferredTimes: (data) => request("/planning/preferred-times/", { method: "PUT", body: JSON.stringify(data) }),
  recoverMissedSessions: (studentId, minutes) => request(
    `/agent/recover-missed?student_id=${studentId}&available_minutes_per_day=${minutes}`, { method: "POST" }
  ),

  generatePlan: (data) =>
    request("/planning/generate", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  getRecommendation: (studentId, question = null) =>
    request("/ai/recommend", {
      method: "POST",
      body: JSON.stringify({
        ...(studentId ? { student_id: studentId } : {}),
        question,
      }),
    }),

    // ==========================================
// TASKS
// ==========================================

getTasks: (studentId) =>
  request(`/tasks/?student_id=${studentId}`),

getTask: (taskId, studentId) =>
  request(`/tasks/${taskId}?student_id=${studentId}`),

createTask: (taskData) =>
  request("/tasks/", {
    method: "POST",
    body: JSON.stringify(taskData),
  }),

updateTask: (taskId, studentId, taskData) =>
  request(`/tasks/${taskId}?student_id=${studentId}`, {
    method: "PUT",
    body: JSON.stringify(taskData),
  }),

deleteTask: (taskId, studentId) =>
  request(`/tasks/${taskId}?student_id=${studentId}`, {
    method: "DELETE",
  }),

getPreferredTimes: (studentId) =>
  request(`/planning/preferred-times/?student_id=${studentId}`),

createPreferredTime: (studentId, data) =>
  request(`/planning/preferred-times/?student_id=${studentId}`, {
    method: "POST",
    body: JSON.stringify(data),
  }),

deletePreferredTime: (studentId, timeId) =>
  request(
    `/planning/preferred-times/${timeId}?student_id=${studentId}`,
    { method: "DELETE" }
  ),
};
