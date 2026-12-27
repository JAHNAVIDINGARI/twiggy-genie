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
