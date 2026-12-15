export function recognitionSupport(browser) {
  if (!browser) return { reason: "Voice input requires a browser." };
  if (browser.isSecureContext === false) return { reason: "Open the app over HTTPS or on localhost to use the microphone. You can still type." };
  const Recognition = browser.SpeechRecognition || browser.webkitSpeechRecognition;
  return Recognition ? { Recognition } : { reason: "This browser or device does not provide speech recognition. You can still type." };
}

export function recognitionError(code) {
  switch (code) {
    case "not-allowed":
    case "service-not-allowed":
      return "Microphone access was blocked. Allow the microphone in this site's browser settings and check your device permissions.";
    case "audio-capture":
      return "No microphone is available. Connect a microphone or check the device's input settings.";
    case "no-speech":
    case "no-match":
      return "No speech was recognized. Try again or type your question.";
    case "network":
      return "The browser's speech service could not connect. Check the connection or type your question.";
    case "language-not-supported":
      return "The speech service does not support this language. Choose another voice language or type.";
    default:
      return "Voice input stopped. You can try again or type your question.";
  }
}

export function startDictation(Recognition, { draft, language, onText, onState, onError }) {
  const recognition = new Recognition();
  let active = true;
  let committed = draft;
  let timer;
  const done = () => {
    clearTimeout(timer);
    active = false;
    onState("idle");
  };
  const phase = (next, milliseconds) => {
    if (!active) return;
    clearTimeout(timer);
    onState(next);
    timer = setTimeout(() => {
      done();
      recognition.abort();
      onText(committed);
      onError("The speech service stopped responding. You can still type your question.");
    }, milliseconds);
  };
  recognition.lang = language;
  recognition.continuous = false;
  recognition.interimResults = true;
  recognition.onstart = () => phase("listening", 60000);
  recognition.onspeechend = () => phase("processing", 10000);
  recognition.onaudioend = () => phase("processing", 10000);
  recognition.onresult = (event) => {
    if (!active) return;
    const results = Array.from(event.results);
    const combine = (items) => [draft, ...items.map((item) => item[0]?.transcript?.trim())]
      .filter(Boolean).join(" ");
    committed = combine(results.filter((item) => item.isFinal));
    onText(combine(results));
  };
  recognition.onerror = (event) => {
    if (!active) return;
    onText(committed);
    if (event.error !== "aborted") onError(recognitionError(event.error));
    done();
  };
  recognition.onnomatch = () => active && onError(recognitionError("no-match"));
  recognition.onend = () => {
    if (!active) return;
    onText(committed);
    done();
  };
  return {
    start() {
      phase("starting", 15000);
      try {
        recognition.start();
      } catch (err) {
        onError(recognitionError(err.name === "NotAllowedError" ? "not-allowed" : ""));
        done();
      }
    },
    stop() {
      if (!active) return;
      phase("processing", 10000);
      try { recognition.stop(); } catch { recognition.abort(); done(); }
    },
    cancel(restore = true) {
      if (!active) return;
      if (restore) onText(draft);
      done();
      recognition.abort();
    },
  };
}

export function pickVoice(voices, preferred, language) {
  const base = language.toLowerCase().split("-")[0];
  return voices.find((voice) => voice.voiceURI === preferred)
    ?? voices.find((voice) => voice.lang.toLowerCase() === language.toLowerCase())
    ?? voices.find((voice) => voice.lang.toLowerCase().split("-")[0] === base);
}
