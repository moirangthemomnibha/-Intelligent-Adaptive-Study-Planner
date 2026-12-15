import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import { Timetable } from "./Timetable";
import { StudyAvailability } from "./StudyAvailability";
import { Quiz, Flashcards } from "./StudyActivity";
import { pickVoice, recognitionSupport, startDictation } from "../voice";

const AgentMarkdown = lazy(() => import("./AgentMarkdown"));

const EXAMPLES = [
  "What should I study next?",
  "Make me a 5-day plan with 90 minutes a day",
  "How is my progress?",
  "Am I at risk for any exam?",
];

const FILE_ACTIONS = [
  { action: "quiz", label: "✎ Quiz me" },
  { action: "flashcards", label: "▤ Flashcards" },
  { action: "summary", label: "≡ Summary" },
];

const ACTION_LABELS = {
  quiz: "Quiz me on this file",
  flashcards: "Make flashcards from this file",
  summary: "Summarise this file",
  timetable: "Generate a timetable using my saved availability.",
};

const AUTO_SPEAK_KEY = "agent_auto_speak";
const AI_TIMEOUT = 70000;
const REQUEST_TIMEOUT = 20000;
const UPLOAD_TIMEOUT = 120000;

function storedDocumentId(studentId, documents) {
  try {
    const stored = sessionStorage.getItem(`agent_document_${studentId}`);
    if (stored !== null) {
      return documents.find((item) => item.id === Number(stored))?.id ?? null;
    }
  } catch {
    // The session can still use attachments when browser storage is unavailable.
  }
  return documents[0]?.id ?? null;
}

const CAN_SPEAK =
  typeof window !== "undefined" && "speechSynthesis" in window;

/** Strip markdown, emoji and code so the answer reads well out loud. */
function toSpeakableText(text) {
  return (text || "")
    .replace(/```[\s\S]*?```/g, " ")
    .replace(/`([^`]+)`/g, "$1")
    .replace(/!\[[^\]]*\]\([^)]*\)/g, " ")
    .replace(/\[([^\]]+)\]\([^)]*\)/g, "$1")
    .replace(/^[ \t]*[-*+•]\s+/gm, "")
    .replace(/^[ \t]*#{1,6}\s*/gm, "")
    .replace(/\*\*([^*]+)\*\*/g, "$1")
    .replace(/[*_]{1,2}([^*_]+)[*_]{1,2}/g, "$1")
    .replace(/\|/g, " ")
    .replace(/[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}\u{FE0F}]/gu, " ")
    .replace(/\s+/g, " ")
    .trim();
}

/** Browsers cut off long utterances, so speak it in sentence-sized chunks. */
function chunkForSpeech(text, size = 180) {
  const chunks = [];
  let current = "";

  for (const word of text.split(/\s+/)) {
    const candidate = current ? `${current} ${word}` : word;

    if (candidate.length > size && current) {
      chunks.push(current);
      current = word;
    } else {
      current = candidate;
    }
  }

  if (current) chunks.push(current);

  return chunks;
}

export function AIAgentPanel() {
  const [accountVersion, setAccountVersion] = useState(0);

  useEffect(() => {
    function onStorage(event) {
      if (event.storageArea === localStorage && (event.key === "access_token" || event.key === null)) {
        setAccountVersion((version) => version + 1);
      }
    }
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, []);

  return <AIAgentChat key={accountVersion} />;
}

function AIAgentChat() {
  const [messages, setMessages] = useState([]);
  const [conversations, setConversations] = useState([]);
  const [conversationId, setConversationId] = useState(null);
  const [renameDraft, setRenameDraft] = useState(null);
  const [lastAttempt, setLastAttempt] = useState(null);
  const [feedback, setFeedback] = useState("");
  const [markPending, setMarkPending] = useState(false);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [savingMessageId, setSavingMessageId] = useState(null);
  const [pendingMessage, setPendingMessage] = useState(null);
  const [initializing, setInitializing] = useState(true);
  const [loadAttempt, setLoadAttempt] = useState(0);
  const [error, setError] = useState("");
  const [documents, setDocuments] = useState([]);
  const [activeDocumentId, setActiveDocumentId] = useState(null);
  const [studentId, setStudentId] = useState(null);
  const [availability, setAvailability] = useState(null);
  const [composerAction, setComposerAction] = useState("ask");
  const [voiceState, setVoiceState] = useState("idle");
  const [voiceLanguage, setVoiceLanguage] = useState(() => globalThis.navigator?.language || "en-US");
  const [voices, setVoices] = useState([]);
  const [voiceId, setVoiceId] = useState("");
  const [paused, setPaused] = useState(false);
  const speakingRun = useRef(0);
  const voiceActive = voiceState !== "idle";
  const support = recognitionSupport(globalThis.window);
  const [speakingIndex, setSpeakingIndex] = useState(null);
  const [autoSpeak, setAutoSpeak] = useState(() => {
    try {
      return localStorage.getItem(AUTO_SPEAK_KEY) === "true";
    } catch {
      return false;
    }
  });

  const fileInputRef = useRef(null);
  const composerRef = useRef(null);
  const bottomRef = useRef(null);
  const recognitionRef = useRef(null);
  const conversationRef = useRef(null);
  const operationRef = useRef(null);
  const retryRef = useRef(null);
  const autoSpeakRef = useRef(autoSpeak);

  const activeDocument =
    documents.find((item) => item.id === activeDocumentId) || null;
  const busy = initializing || loading || uploading || savingMessageId !== null || markPending;

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    let disposed = false;
    const timeout = setTimeout(() => controller.abort(), REQUEST_TIMEOUT);

    setInitializing(true);
    setError("");

    async function loadConversation() {
      try {
        const profile = await api.getStudentProfile(signal);
        if (!profile?.id) throw new Error("Student profile not found.");
        const [files, conversations, timetableSettings] = await Promise.all([
          api.getAgentDocuments(profile.id, signal),
          api.getAgentConversations(profile.id, signal),
          api.getTimetableSettings(profile.id, signal).catch(() => null),
        ]);
        setAvailability(timetableSettings?.availability ?? null);
        let previous;
        try { previous = Number(sessionStorage.getItem("agent_conversation_" + profile.id)); } catch { /* Optional preference. */ }
        const conversationId = conversations.find((item) => item.id === previous)?.id ?? conversations[0]?.id ?? null;
        const history = conversationId
          ? await api.getAgentMessages(profile.id, conversationId, signal)
          : [];
        signal.throwIfAborted();

        conversationRef.current = conversationId;
        setConversationId(conversationId);
        setConversations(conversations);
        setStudentId(profile.id);
        setDocuments(files);
        const previousDocument = history.findLast((item) => item.role === "user" && "document_id" in item);
        setActiveDocumentId(previousDocument
          ? files.find((item) => item.id === previousDocument.document_id)?.id ?? null
          : storedDocumentId(profile.id, files));
        setMessages(history);
      } catch {
        if (!disposed) setError("Could not load your AI chat. Please try again.");
      } finally {
        clearTimeout(timeout);
        if (!disposed) setInitializing(false);
      }
    }

    loadConversation();

    return () => {
      disposed = true;
      clearTimeout(timeout);
      controller.abort();
    };
  }, [loadAttempt]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: "nearest" });
  }, [messages, pendingMessage, loading]);

  useEffect(() => {
    autoSpeakRef.current = autoSpeak;

    try {
      localStorage.setItem(AUTO_SPEAK_KEY, String(autoSpeak));
    } catch {
      // Private browsing may block storage; the toggle still works in memory.
    }
  }, [autoSpeak]);

  useEffect(
    () => () => {
      const operation = operationRef.current;
      operationRef.current = null;
      operation?.abort();
      recognitionRef.current?.cancel(false);

      if (CAN_SPEAK) window.speechSynthesis.cancel();
    },
    []
  );

  useEffect(() => {
    if (!CAN_SPEAK) return;
    const synth = window.speechSynthesis;
    const update = () => setVoices(synth.getVoices());
    update();
    synth.addEventListener?.("voiceschanged", update);
    return () => synth.removeEventListener?.("voiceschanged", update);
  }, []);

  function stopSpeaking() {
    if (!CAN_SPEAK) return;
    speakingRun.current += 1;
    window.speechSynthesis.cancel();
    setSpeakingIndex(null);
    setPaused(false);
  }

  function speak(text, id) {
    if (!CAN_SPEAK || !window.SpeechSynthesisUtterance) {
      setError("Read Aloud is unavailable on this browser or device.");
      return;
    }
    const clean = toSpeakableText(text);
    if (!clean) return;
    stopSpeaking();
    const run = speakingRun.current;
    const language = /[\u0900-\u097f]/.test(clean) ? "hi-IN" : voiceLanguage;
    const synth = window.speechSynthesis;
    const voice = pickVoice(synth.getVoices(), voiceId, language);
    const chunks = chunkForSpeech(clean);
    setSpeakingIndex(id);
    try {
      chunks.forEach((chunk, index) => {
        const utterance = new window.SpeechSynthesisUtterance(chunk);
        utterance.lang = voice?.lang ?? language;
        if (voice) utterance.voice = voice;
        if (index === chunks.length - 1) {
          utterance.onend = () => { if (speakingRun.current === run) setSpeakingIndex(null); };
        }
        utterance.onerror = () => {
          if (speakingRun.current !== run) return;
          stopSpeaking();
          setError("Playback could not start. Choose another installed voice or check your device audio.");
        };
        synth.speak(utterance);
      });
    } catch {
      stopSpeaking();
      setError("Playback could not start. Choose another installed voice or check your device audio.");
    }
  }

  function togglePlayback() {
    if (paused) window.speechSynthesis.resume();
    else window.speechSynthesis.pause();
    setPaused(!paused);
  }

  function startListening() {
    if (support.reason) {
      setError(support.reason);
      return;
    }
    if (voiceActive || loading || uploading) return;
    stopSpeaking();
    setError("");
    try {
      const control = startDictation(support.Recognition, {
        draft: input,
        language: voiceLanguage.trim() || navigator.language || "en-US",
        onText: setInput,
        onError: setError,
        onState: (state) => {
          if (state === "idle") recognitionRef.current = null;
          setVoiceState(state);
        },
      });
      recognitionRef.current = control;
      control.start();
    } catch {
      setError("The browser could not start speech recognition. Check microphone access or type your question.");
    }
  }

  async function runOperation(work, timeoutMessage, timeoutMs = REQUEST_TIMEOUT) {
    if (operationRef.current || initializing || !studentId) return;
    const controller = new AbortController();
    operationRef.current = controller;
    setError("");
    const timeout = setTimeout(() => controller.abort(), timeoutMs);

    try {
      await work(controller.signal);
    } catch (err) {
      if (operationRef.current === controller) {
        setError(controller.signal.aborted
          ? (controller.signal.reason === "student-stopped" ? "Request stopped. You can retry it." : timeoutMessage)
          : (err.message || "The operation could not finish."));
      }
    } finally {
      clearTimeout(timeout);
      if (operationRef.current === controller) {
        operationRef.current = null;
        setLoading(false);
        setUploading(false);
        setSavingMessageId(null);
        setPendingMessage(null);
        setMarkPending(false);
      }
    }
  }

  function selectDocument(documentId) {
    setActiveDocumentId(documentId);
    try {
      sessionStorage.setItem(`agent_document_${studentId}`, String(documentId ?? ""));
    } catch {
      // The current selection still works when browser storage is unavailable.
    }
  }

  function send(text, action = "ask", options = {}) {
    const message = (text ?? input).trim();
    const documentId = options.documentId === undefined ? activeDocumentId : options.documentId;
    const regenerateId = options.regenerateId;
    if (busy || operationRef.current || !studentId || voiceActive) return;
    if (action === "ask" && !message && !regenerateId) {
      setError("Type a question first.");
      return;
    }
    if (!documentId && (action === "summary" || (!message && ["quiz", "flashcards"].includes(action)))) {
      setError("Enter a topic or attach a notes file first.");
      return;
    }

    const label = message || ACTION_LABELS[action];
    const retryKey = JSON.stringify([message, action, documentId, regenerateId]);
    setLastAttempt({ message, action, documentId, regenerateId });
    setFeedback("");
    return runOperation(async (signal) => {
      if (!regenerateId) {
        setInput("");
        setPendingMessage({ role: "user", content: label });
      }
      setLoading(true);

      try {
        if (!conversationRef.current) {
          const conversation = await api.createAgentConversation(studentId, signal);
          signal.throwIfAborted();
          activateConversation(conversation.id, []);
          setConversations((previous) => [conversation, ...previous]);
        }

        const requestId = retryRef.current?.key === retryKey
          ? retryRef.current.id
          : Array.from(crypto.getRandomValues(new Uint8Array(16)),
              (value) => value.toString(16).padStart(2, "0")).join("");
        retryRef.current = { key: retryKey, id: requestId };
        const data = await api.askAgent({
          student_id: studentId,
          conversation_id: conversationRef.current,
          request_id: requestId,
          message,
          action,
          document_id: documentId,
          regenerate_message_id: regenerateId,
        }, signal);
        signal.throwIfAborted();

        if (!data.success) {
          retryRef.current = null;
          throw new Error(data.response || "The assistant could not answer that.");
        }

        retryRef.current = null;
        setLastAttempt(null);
        setComposerAction("ask");
        setMessages((previous) => {
          const existingIds = new Set(previous.map((item) => item.id));
          const updates = new Map(data.messages.map((item) => [item.id, item]));
          const replacedId = data.actions?.find((item) => item.type === "study_plan")?.replaces_message_id;
          return [...previous.map((item) => {
            const updated = updates.get(item.id) ?? item;
            return updated.id === replacedId && !Number.isInteger(updated.saved_sessions)
              ? { ...updated, plan_dismissal: "superseded" } : updated;
          }), ...data.messages.filter((item) => !existingIds.has(item.id))];
        });
        if (!regenerateId && message) {
          setConversations((previous) => previous.map((item) =>
            item.id === conversationRef.current && item.title === "New Conversation"
              ? { ...item, title: message.slice(0, 50) } : item));
        }
        const assistant = data.messages.at(-1);
        if (assistant && autoSpeakRef.current) speak(assistant.content, assistant.id);
      } catch (err) {
        if (operationRef.current?.signal === signal && message) {
          setInput((previous) => previous || message);
        }
        throw err;
      }
    }, "The AI service took too long to respond. Please try again.", AI_TIMEOUT);
  }

  function activateConversation(id, history) {
    conversationRef.current = id;
    setConversationId(id);
    setMessages(history);
    setRenameDraft(null);
    try { sessionStorage.setItem("agent_conversation_" + studentId, String(id ?? "")); } catch { /* Optional preference. */ }
  }

  function switchConversation(id) {
    if (busy || voiceActive || id === conversationId) return;
    return runOperation(async (signal) => {
      setLoading(true);
      const history = await api.getAgentMessages(studentId, id, signal);
      signal.throwIfAborted();
      setInput("");
      setLastAttempt(null);
      setFeedback("");
      retryRef.current = null;
      stopSpeaking();
      const last = history.findLast((item) => item.role === "user" && "document_id" in item);
      selectDocument(documents.find((item) => item.id === last?.document_id)?.id ?? null);
      activateConversation(id, history);
    }, "Loading the conversation took too long.");
  }

  function newConversation() {
    if (busy || voiceActive) return;
    return runOperation(async (signal) => {
      setLoading(true);
      const conversation = await api.createAgentConversation(studentId, signal);
      signal.throwIfAborted();
      setConversations((previous) => [conversation, ...previous]);
      setInput("");
      setLastAttempt(null);
      setFeedback("");
      retryRef.current = null;
      stopSpeaking();
      selectDocument(null);
      activateConversation(conversation.id, []);
    }, "Creating the conversation took too long.");
  }

  function renameConversation(event) {
    event.preventDefault();
    if (busy || !renameDraft?.trim()) return;
    return runOperation(async (signal) => {
      const result = await api.renameAgentConversation(studentId, conversationId, renameDraft.trim(), signal);
      setConversations((previous) => previous.map((item) => item.id === conversationId ? { ...item, title: result.title } : item));
      setRenameDraft(null);
    }, "Renaming took too long.");
  }

  function deleteConversation() {
    if (busy || !conversationId || !window.confirm("Delete this conversation and its messages? Saved study sessions will remain in the Planner.")) return;
    return runOperation(async (signal) => {
      await api.deleteAgentConversation(studentId, conversationId, signal);
      setConversations((previous) => previous.filter((item) => item.id !== conversationId));
      setInput("");
      setLastAttempt(null);
      stopSpeaking();
      activateConversation(null, []);
    }, "Deleting took too long. Reload the conversation list before retrying.");
  }

  function markCard(messageId, index, status) {
    return runOperation(async (signal) => {
      setMarkPending(true);
      try {
        const result = await api.markFlashcard(conversationId, messageId, { student_id: studentId, index, status }, signal);
        setMessages((previous) => previous.map((item) => item.id === messageId ? { ...item, ...result } : item));
      } finally {
        if (!signal.aborted) setMarkPending(false);
      }
    }, "Saving revision progress took too long.");
  }

  async function copyReply(content) {
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(content);
      } else {
        const field = document.createElement("textarea");
        field.value = content;
        field.style.position = "fixed";
        field.style.opacity = 0;
        document.body.append(field);
        field.select();
        try {
          if (!document.execCommand("copy")) throw new Error();
        } finally {
          field.remove();
        }
      }
      setFeedback("Reply copied.");
    } catch {
      setFeedback("Clipboard access is unavailable. Select the reply text and copy it manually.");
    }
  }

  function handleFile(event) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file || busy) return;

    return runOperation(async (signal) => {
      setUploading(true);
      const form = new FormData();
      form.append("file", file);
      const data = await api.uploadAgentDocument(studentId, form, signal);
      signal.throwIfAborted();

      setDocuments((previous) => [data, ...previous]);
      selectDocument(data.id);
      setMessages((previous) => [
        ...previous,
        {
          role: "assistant",
          system: true,
          content:
            `Attached ${data.filename} ` +
            `(${Number(data.characters).toLocaleString()} characters read). ` +
            "Ask a question about it, or use Quiz me, Flashcards or Summary.",
        },
      ]);
    }, "Reading the file took too long. Please try again.", UPLOAD_TIMEOUT);
  }

  function removeDocument(documentId) {
    if (busy) return;
    return runOperation(async (signal) => {
      await api.deleteAgentDocument(studentId, documentId, signal);
      signal.throwIfAborted();
      setDocuments((previous) => previous.filter((item) => item.id !== documentId));
      if (activeDocumentId === documentId) selectDocument(null);
    }, "Removing the file took too long. Please try again.");
  }

  function dismissPlan(messageId) {
    if (busy) return;
    return runOperation(async (signal) => {
      setSavingMessageId(messageId);
      const result = await api.dismissAgentPlan({
        student_id: studentId, proposal_message_id: messageId,
      }, signal);
      setMessages((previous) => previous.map((item) => item.id === messageId ? result : item));
    }, "Dismissing the preview took too long.");
  }

  function chooseActivity(action) {
    if (input.trim() || activeDocument) {
      send(input, action);
    } else {
      setComposerAction(action);
      composerRef.current?.focus();
    }
  }

  function approvePlan(messageId) {
    if (busy) return;
    return runOperation(async (signal) => {
      setSavingMessageId(messageId);
      const data = await api.approveAgentPlan({
        student_id: studentId,
        proposal_message_id: messageId,
      }, signal);
      signal.throwIfAborted();
      setMessages((previous) => [
        ...previous.map((item) =>
          item.id === messageId ? { ...item, saved_sessions: data.saved_sessions } : item
        ),
        {
          role: "assistant",
          system: true,
          content: `Saved ${data.saved_sessions} session(s) to your planner. ` +
            "Open the Planner page to see them.",
        },
      ]);
    }, "Saving the plan took too long. You can safely try again.");
  }

  function handleKeyDown(event) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      send(input, composerAction);
    }
  }

  return (
    <section className="panel ai-agent-panel">
      <h2>✧ AI Study Agent</h2>

      <p>
        Ask anything — a concept, your progress, an exam deadline or a new
        plan. Attach text-based notes for questions, quizzes, flashcards
        and summaries. Tap 🎙 to speak your question and 🔊 to hear the answer.
      </p>

      <StudyAvailability availability={availability} />
      <div className="timetable-actions agent-conversations">
        <label>Conversation <select value={conversationId ?? ""} onChange={(event) => switchConversation(Number(event.target.value))}
          disabled={busy || voiceActive || !studentId}>
          <option value="" disabled>Choose a conversation</option>
          {conversations.map((item) => <option key={item.id} value={item.id}>{item.title}</option>)}
        </select></label>
        <button type="button" disabled={busy || voiceActive || !studentId} onClick={newConversation}>New Chat</button>
        <button type="button" disabled={busy || voiceActive || !conversationId}
          onClick={() => setRenameDraft(conversations.find((item) => item.id === conversationId)?.title ?? "")}>Rename</button>
        <button type="button" disabled={busy || voiceActive || !conversationId} onClick={deleteConversation}>Delete chat</button>
      </div>
      {renameDraft !== null && <form className="timetable-actions" onSubmit={renameConversation}>
        <label>Conversation name <input value={renameDraft} maxLength={100} required onChange={(event) => setRenameDraft(event.target.value)} /></label>
        <button type="submit">Save name</button>
        <button type="button" onClick={() => setRenameDraft(null)}>Cancel</button>
      </form>}

      <div className="agent-attach-row">
        <button
          type="button"
          onClick={() => fileInputRef.current?.click()}
          disabled={busy || !studentId}
        >
          {uploading ? "Reading file..." : "📎 Attach notes"}
        </button>

        <input
          ref={fileInputRef}
          type="file"
          onChange={handleFile}
          className="agent-file-input"
        />

        {documents.map((document) => {
          const selected = document.id === activeDocumentId;

          return (
            <span
              key={document.id}
              className={`agent-doc-chip ${selected ? "active" : ""}`}
            >
              <button
                type="button"
                className={selected ? "active" : ""}
                onClick={() => {
                  if (!operationRef.current) selectDocument(selected ? null : document.id);
                }}
                disabled={busy}
                aria-pressed={selected}
                title={`${selected ? "Detach" : "Use"} ${document.filename}`}
              >
                {document.filename}
              </button>

              <button
                type="button"
                className="agent-chip-remove"
                onClick={() => removeDocument(document.id)}
                disabled={busy}
                title="Remove file"
                aria-label={`Remove ${document.filename}`}
              >
                ✕
              </button>
            </span>
          );
        })}
      </div>

      {!initializing && studentId && messages.length === 0 && !pendingMessage && (
        <div className="agent-examples">
          {EXAMPLES.map((example) => (
            <button
              key={example}
              type="button"
              className="agent-example"
              onClick={() => send(example)}
              disabled={busy}
            >
              {example}
            </button>
          ))}
        </div>
      )}

      <div className="agent-thread">
        {[...messages, ...(pendingMessage ? [pendingMessage] : [])].map((message, index) => {
          if (message.system) {
            return (
              <p key={index} className="agent-system">
                {message.content}
              </p>
            );
          }

          const isUser = message.role === "user";
          const plan = message.actions?.find((action) => action.type === "study_plan");
          const activity = message.actions?.find((action) => ["quiz", "flashcards"].includes(action.type));

          return (
            <div
              key={message.id ?? `local-${index}`}
              className={`agent-bubble ${isUser ? "user" : "assistant"}${activity || plan ? " agent-wide-reply" : ""}`}
            >
              {isUser ? (
                <p>{message.content}</p>
              ) : activity ? (
                <>
                  {activity.type === "quiz" ? <Quiz key={message.content} questions={activity.questions} />
                    : <Flashcards key={message.content} cards={activity.cards} progress={message.card_progress ?? {}}
                      onMark={(index, status) => markCard(message.id, index, status)} busy={busy || markPending} />}
                  <details><summary>Text version</summary><Suspense fallback={<p>{message.content}</p>}>
                    <AgentMarkdown content={message.content} />
                  </Suspense></details>
                </>
              ) : (
                <Suspense fallback={<p>{message.content}</p>}>
                  <AgentMarkdown content={message.content} />
                </Suspense>
              )}

              {!isUser && (
                <button
                  type="button"
                  className="agent-speak"
                  onClick={() =>
                    speakingIndex === message.id
                      ? stopSpeaking()
                      : speak(message.content, message.id)
                  }
                  aria-label={
                    speakingIndex === message.id
                      ? "Stop reading this answer"
                      : "Read this answer aloud"
                  }
                  title={
                    speakingIndex === message.id
                      ? "Stop reading"
                      : "Read this answer aloud"
                  }
                >
                  {speakingIndex === message.id ? "⏹ Stop" : "🔊 Read aloud"}
                </button>
              )}

              {!isUser && <button type="button" className="agent-speak" onClick={() => copyReply(message.content)}>Copy response</button>}
              {!isUser && message.id === messages.findLast((item) => !item.system)?.id && !Number.isInteger(message.saved_sessions) && !message.plan_dismissal && (
                <button type="button" className="agent-speak" disabled={busy || voiceActive}
                  onClick={() => send("", "ask", { regenerateId: message.id, documentId: null })}>Regenerate</button>
              )}
              {message.notice && (
                <p className="agent-notice">{message.notice}</p>
              )}

              {plan && (
                <div className="agent-plan">
                  <strong>
                    Proposed schedule — {plan.horizon_days} day(s),{" "}
                    {plan.available_minutes_per_day} min study/day
                    {Number.isInteger(plan.break_minutes) ? " / " + plan.break_minutes + " min between sessions" : ""}
                  </strong>

                  {plan.notice && plan.notice !== message.content && <p>{plan.notice}</p>}
                  <Timetable sessions={plan.sessions} preview />

                  {Number.isInteger(message.saved_sessions) ? (
                    <p className="agent-saved">Saved to your Planner</p>
                  ) : message.plan_dismissal ? (
                    <p role="status">{message.plan_dismissal === "superseded" ? "Replaced by a newer preview." : "Preview dismissed."}</p>
                  ) : plan.sessions.length > 0 ? (
                    <div className="timetable-actions">
                      <button type="button" onClick={() => approvePlan(message.id)} disabled={busy}>
                        {savingMessageId === message.id ? "Working..." : "Approve and save timetable"}
                      </button>
                      <button type="button" onClick={() => dismissPlan(message.id)} disabled={busy}>Dismiss preview</button>
                    </div>
                  ) : null}
                </div>
              )}
            </div>
          );
        })}

        {initializing && <p className="agent-thinking" role="status">Loading your chat...</p>}
        {loading && <p className="agent-thinking" role="status">Agent is thinking...</p>}

        <div ref={bottomRef} />
      </div>

      {error && <p className="agent-error" role="alert">{error}</p>}
      {!initializing && !studentId && (
        <button type="button" onClick={() => setLoadAttempt((attempt) => attempt + 1)}>Retry</button>
      )}

      <div className="agent-file-actions" aria-label="Study actions">
        {FILE_ACTIONS.filter((item) => item.action !== "summary" || activeDocument).map((item) => (
          <button key={item.action} type="button" className="agent-file-action"
            aria-pressed={composerAction === item.action}
            onClick={() => chooseActivity(item.action)} disabled={busy || voiceActive || !studentId}>
            {item.label}
          </button>
        ))}
        <button type="button" className="agent-file-action" disabled={busy || voiceActive || !studentId}
          onClick={() => send(input, "timetable")}>Generate Timetable</button>
        {composerAction !== "ask" && (
          <>
            <span role="status">Enter a topic and any preferences, then send.</span>
            <button type="button" className="agent-file-action" onClick={() => setComposerAction("ask")}>Cancel activity</button>
          </>
        )}
      </div>

      {feedback && <p role="status">{feedback}</p>}
      {loading && lastAttempt && <button type="button" onClick={() => operationRef.current?.abort("student-stopped")}>Stop response</button>}
      {!loading && error && lastAttempt && <button type="button" disabled={busy || voiceActive}
        onClick={() => send(lastAttempt.message, lastAttempt.action, lastAttempt)}>Retry response</button>}
      <div className="agent-composer">
        <button type="button" className="agent-mic" onClick={startListening}
          disabled={busy || !studentId || voiceActive || Boolean(support.reason)}>Speak</button>
        {voiceActive && (
          <div className="timetable-actions">
            <button type="button" disabled={voiceState === "processing"} onClick={() => recognitionRef.current?.stop()}>Stop</button>
            <button type="button" onClick={() => recognitionRef.current?.cancel()}>Cancel voice</button>
          </div>
        )}

        <textarea
          ref={composerRef}
          aria-label={composerAction === "ask" ? "Ask the study agent" : "Activity topic"}
          value={input}
          onChange={(event) => {
            recognitionRef.current?.cancel(false);
            setInput(event.target.value);
          }}
          onKeyDown={handleKeyDown}
          placeholder="Ask anything — e.g. “explain subnets”, “am I ready for my exam?”, “make me a plan for 5 days”"
          rows={3}
          className="agent-input"
        />

        <button
          type="button"
          className="agent-send"
          onClick={() => send(input, composerAction)}
          disabled={busy || !studentId || voiceActive}
        >
          {loading ? "..." : "Send"}
        </button>
      </div>

      <div className="agent-voice-row">
        <label className="agent-voice-toggle">
          <input
            type="checkbox"
            checked={autoSpeak}
            onChange={(event) => {
              const next = event.target.checked;

              setAutoSpeak(next);

              if (!next) stopSpeaking();
            }}
          />
          Read replies aloud
        </label>

        <label>Dictation language <input value={voiceLanguage} onChange={(event) => setVoiceLanguage(event.target.value)}
          placeholder="en-US" disabled={voiceActive} /></label>
        {CAN_SPEAK && <label>Read Aloud voice <select value={voiceId} onChange={(event) => setVoiceId(event.target.value)}>
          <option value="">Automatic</option>
          {voices.map((voice) => <option key={voice.voiceURI} value={voice.voiceURI}>{voice.name} ({voice.lang})</option>)}
        </select></label>}
        {speakingIndex !== null && (
          <>
            <button type="button" className="agent-speak" onClick={togglePlayback}>{paused ? "Resume reading" : "Pause reading"}</button>
            <button type="button" className="agent-speak" onClick={stopSpeaking}>Stop reading</button>
          </>
        )}
        {voiceActive && <span role="status">{{ starting: "Connecting to microphone...", listening: "Listening...", processing: "Processing speech..." }[voiceState]}</span>}
        {support.reason && <span>{support.reason}</span>}
        {!CAN_SPEAK && <span>Read Aloud is unavailable on this browser.</span>}
      </div>

      <p className="agent-hint">
        Enter sends, Shift+Enter adds a line. The mic turns your speech into
        text and 🔊 reads answers out loud, using your browser — no API key
        required. Plans are proposals — nothing is saved until you approve it.
      </p>
    </section>
  );
}
