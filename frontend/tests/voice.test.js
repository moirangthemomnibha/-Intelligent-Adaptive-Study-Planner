import assert from "node:assert/strict";
import { test } from "node:test";
import { pickVoice, recognitionSupport, startDictation } from "../src/voice.js";

class FakeRecognition {
  constructor() { FakeRecognition.current = this; }
  start() { this.onstart(); }
  stop() { this.onaudioend(); }
  abort() { this.onerror({ error: "aborted" }); }
}

const phrase = (transcript, isFinal) => Object.assign([{ transcript }], { isFinal });

test("voice detects prefixed, insecure, and unsupported environments", () => {
  assert.equal(recognitionSupport({ webkitSpeechRecognition: FakeRecognition }).Recognition, FakeRecognition);
  assert.match(recognitionSupport({ SpeechRecognition: FakeRecognition, isSecureContext: false }).reason, /HTTPS/);
  assert.match(recognitionSupport({}).reason, /type/);
});

test("dictation assembles result fragments, waits for final, and can cancel", () => {
  const states = [];
  const texts = [];
  const actions = { draft: "My question", language: "en-IN", onText: (value) => texts.push(value),
    onState: (state) => states.push(state), onError: (error) => assert.fail(error) };
  const control = startDictation(FakeRecognition, actions);
  control.start();
  const api = FakeRecognition.current;
  api.onresult({ resultIndex: 0, results: [phrase("first", true), phrase("second", false)] });
  control.stop();
  api.onresult({ resultIndex: 1, results: [phrase("first", true), phrase("second final", true)] });
  api.onend();
  assert.deepEqual(states, ["starting", "listening", "processing", "processing", "idle"]);
  assert.equal(texts.at(-1), "My question first second final");
  const cancelled = startDictation(FakeRecognition, actions);
  cancelled.start();
  cancelled.cancel();
  FakeRecognition.current.onresult({ results: [phrase("ignored", true)] });
  assert.equal(texts.at(-1), "My question");
});

test("permission failures give instructions and voice selection prefers the requested locale", () => {
  const errors = [];
  const states = [];
  const control = startDictation(FakeRecognition, { draft: "", language: "hi-IN",
    onText: () => {}, onState: (value) => states.push(value), onError: (value) => errors.push(value) });
  control.start();
  FakeRecognition.current.onerror({ error: "not-allowed" });
  assert.match(errors[0], /permission/);
  assert.equal(states.at(-1), "idle");
  const voices = [{ voiceURI: "english", lang: "en-GB" }, { voiceURI: "hindi", lang: "hi-IN" }];
  assert.equal(pickVoice(voices, "", "hi-IN").voiceURI, "hindi");
  assert.equal(pickVoice(voices, "", "en-US").voiceURI, "english");
});
