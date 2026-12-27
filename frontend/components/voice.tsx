"use client";

import { useEffect, useRef, useState } from "react";
import { Icon } from "./icons";

/** Speech to text by the browser. Hidden where the browser does not support it. */
export function VoiceButton({ onText, disabled }: { onText: (text: string) => void; disabled: boolean }) {
  const [supported, setSupported] = useState(false);
  const [language, setLanguage] = useState("en-IN");
  const [listening, setListening] = useState(false);
  const [error, setError] = useState("");
  const recognizer = useRef<any>(null);

  useEffect(() => {
    setSupported("SpeechRecognition" in window || "webkitSpeechRecognition" in window);
    return () => recognizer.current?.abort();
  }, []);
  useEffect(() => {
    // Once a message is sent, late words must not fill the box again.
    if (disabled) recognizer.current?.abort();
  }, [disabled]);
  if (!supported) return null;

  function listen() {
    if (listening) return recognizer.current?.stop();
    const Recognition = (window as any).SpeechRecognition ?? (window as any).webkitSpeechRecognition;
    const recognition = new Recognition();
    recognizer.current = recognition;
    recognition.lang = language;
    recognition.onresult = (event: any) => onText(event.results[0][0].transcript);
    recognition.onerror = (event: any) => {
      if (event.error === "aborted") return;
      setError(event.error === "not-allowed" ? "Allow the microphone to use voice." : "I did not catch that.");
    };
    recognition.onend = () => setListening(false);
    setError("");
    setListening(true);
    window.speechSynthesis?.cancel(); // Or it would hear Genie.
    recognition.start();
  }

  return (
    <div className="flex items-center gap-2 text-sm">
      <button type="button" className="btn-plain" onClick={listen} disabled={disabled} aria-pressed={listening}>
        <Icon name="mic" className="size-4" /> {listening ? "Listening… stop" : "Speak"}
      </button>
      <label>
        <span className="sr-only">Voice language</span>
        <select className="field w-auto" value={language} onChange={(e) => setLanguage(e.target.value)}>
          <option value="en-IN">English</option>
          <option value="hi-IN">Hindi</option>
        </select>
      </label>
      {error && <span role="alert" className="text-chilli">{error}</span>}
    </div>
  );
}

/** Reads a reply aloud with the browser's own voice. Hidden where the browser has none. */
export function ReadAloud({ text }: { text: string }) {
  const [supported, setSupported] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const speech = useRef<SpeechSynthesisUtterance | null>(null);

  useEffect(() => {
    setSupported("speechSynthesis" in window);
    return () => {
      if (speech.current) window.speechSynthesis.cancel();
    };
  }, []);
  if (!supported) return null;

  function toggle() {
    window.speechSynthesis.cancel(); // Only one reply at a time.
    if (speaking) return setSpeaking(false);
    const utterance = new SpeechSynthesisUtterance(text.replaceAll("**", ""));
    utterance.lang = /[\u0900-\u097F]/.test(text) ? "hi-IN" : "en-IN";
    utterance.onend = utterance.onerror = () => {
      if (speech.current !== utterance) return; // An older one, already replaced.
      speech.current = null;
      setSpeaking(false);
    };
    speech.current = utterance;
    setSpeaking(true);
    window.speechSynthesis.speak(utterance);
  }

  return (
    <button type="button" className="btn-plain" onClick={toggle}>
      <Icon name={speaking ? "stop" : "speaker"} className="size-4" /> {speaking ? "Stop reading" : "Read aloud"}
    </button>
  );
}
