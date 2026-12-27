"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { ReplyCards } from "@/components/cards";
import { Icon, Logo, type IconName } from "@/components/icons";
import { useSession } from "@/components/session";
import { useToast } from "@/components/toast";
import { Trace } from "@/components/trace";
import { ReadAloud, VoiceButton } from "@/components/voice";
import { api, messageOf, stream, type ChatMessage, type Pending, type Step } from "@/lib/api";

const KEY = "twiggy-conversation";
const IDEAS: [string, IconName][] = [
  ["Something spicy under 300 that arrives in 30 minutes", "flame"],
  ["Mujhe halka veg lunch chahiye", "leaf"],
  ["Chicken biryani for two", "people"],
  ["What is the status of my order?", "clock"],
];
type Conversation = { conversation_id: string; title: string; messages: ChatMessage[]; pending: Pending | null };

/** Models often mark words as **bold**. Everything else stays plain text. */
function Reply({ text }: { text: string }) {
  return (
    <p className="whitespace-pre-wrap">
      {text.split(/\*\*(.+?)\*\*/g).map((part, i) => (i % 2 ? <strong key={i}>{part}</strong> : part))}
    </p>
  );
}

export default function Genie() {
  const { profile, refreshCart } = useSession();
  const [conversation, setConversation] = useState<string | null>(null);
  const [past, setPast] = useState<{ conversation_id: string; title: string }[]>([]);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [pending, setPending] = useState<Pending | null>(null);
  const [text, setText] = useState("");
  const [progress, setProgress] = useState<string | null>(null);
  const [steps, setSteps] = useState<Step[]>([]);
  const [error, setError] = useState("");
  const toast = useToast();
  const [asking, setAsking] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const end = useRef<HTMLDivElement>(null);
  const question = useRef<HTMLParagraphElement>(null);
  const box = useRef<HTMLInputElement>(null);
  const busy = progress !== null;
  const lastQuestion = messages.findLastIndex((m) => m.role === "user");

  useEffect(() => {
    api<typeof past>("GET", "/api/conversations").then(setPast).catch(() => undefined);
    const saved = sessionStorage.getItem(KEY);
    if (saved) open(saved).catch(() => sessionStorage.removeItem(KEY));
  }, []);
  useEffect(() => {
    // Braces matter: newer browsers return a promise here, which React would treat as a cleanup.
    // A finished reply is read from its start. A question to confirm sits at the end.
    if (busy || pending || error) end.current?.scrollIntoView({ block: "end" });
    else question.current?.scrollIntoView({ block: "start" });
  }, [messages, steps, busy, progress, pending, error]);

  async function open(id: string) {
    setAsking(false);
    const data = await api<Conversation>("GET", `/api/conversations/${id}`);
    setConversation(id);
    setMessages(data.messages);
    setPending(data.pending);
    sessionStorage.setItem(KEY, id);
  }

  function startNew() {
    sessionStorage.removeItem(KEY);
    setConversation(null);
    setMessages([]);
    setPending(null);
    setError("");
    setAsking(false);
  }

  async function remove() {
    setDeleting(true);
    try {
      await api("DELETE", `/api/conversations/${conversation}`);
      setPast((list) => list.filter((c) => c.conversation_id !== conversation));
      startNew();
      toast("Chat deleted.");
    } catch (e) {
      setAsking(false);
      setError(messageOf(e));
    }
    setDeleting(false);
  }

  async function send(message: string, action?: Pending) {
    if (busy || deleting || (!message.trim() && !action)) return;
    const before = pending;
    setMessages((m) => [...m, { role: "user", content: action ? "Yes, confirm." : message }]);
    setPending(null);
    setText("");
    setError("");
    setSteps([]);
    setAsking(false);
    setProgress("Starting");
    let finished = false;
    let started = false;
    try {
      await stream(
        "POST", "/api/chat",
        { message: action ? "" : message, conversation_id: conversation, action_id: action?.id },
        undefined,
        (event, data) => {
          if (event === "started") {
            started = true;
            setConversation(data.conversation_id);
            sessionStorage.setItem(KEY, data.conversation_id);
          }
          if (event === "progress") setProgress(data.label);
          if (event === "step") setSteps((s) => [...s, data]);
          if (event === "error") throw new Error(data.message);
          if (event === "done") {
            finished = true;
            setMessages((m) => [...m, { role: "assistant", content: data.message, ...data }]);
            setPending(data.pending);
          }
        },
      );
      if (!finished) throw new Error("The connection was lost. Reload to see the answer.");
      refreshCart().catch(() => undefined);
      if (!conversation) api<typeof past>("GET", "/api/conversations").then(setPast).catch(() => undefined);
    } catch (e) {
      setError(messageOf(e));
      if (!started) {
        // Nothing was sent, so give the user back what they had.
        setMessages((m) => m.slice(0, -1));
        setText(action ? "" : message);
        setPending(before);
      }
    } finally {
      setProgress(null);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    send(text);
  }

  function hear(words: string) {
    setText(words);
    box.current?.focus(); // Otherwise Enter would press the microphone button instead of sending.
  }

  return (
    <div className="mx-auto flex h-full max-w-3xl flex-col px-4">
      <div className="flex items-center justify-between gap-3 py-3 text-sm">
        <div className="flex min-w-0 items-center gap-2">
          <label className="min-w-0">
            <span className="sr-only">Conversation</span>
            <select
              className="field max-w-60 truncate" value={conversation ?? ""} disabled={busy || deleting}
              onChange={(e) => (e.target.value ? open(e.target.value).catch((x) => setError(messageOf(x))) : startNew())}
            >
              <option value="">New conversation</option>
              {past.map((c) => <option key={c.conversation_id} value={c.conversation_id}>{c.title}</option>)}
            </select>
          </label>
          {conversation && (
            <button className="btn-plain w-11 shrink-0 px-0 text-soft hover:text-chilli" aria-label="Delete chat" title="Delete chat"
              aria-expanded={asking} disabled={busy || deleting} onClick={() => setAsking(!asking)}>
              <Icon name="trash" />
            </button>
          )}
        </div>
        <p className="text-right text-soft">
          {profile?.diet === "nonveg" ? "Any food" : profile?.diet}
          {!!profile?.allergens.length && `, no ${profile.allergens.join(", ").replaceAll("_", " ")}`}
          {profile?.city && ` · ${profile.city}`}
        </p>
      </div>

      {asking && (
        <div role="group" aria-label="Delete this chat?" className="mb-3 flex flex-wrap items-center gap-2 rounded-xl bg-blush p-3 text-sm">
          <p className="mr-auto">Delete this chat for good? Your orders and cart stay.</p>
          <button className="btn-plain text-chilli" disabled={deleting} onClick={remove}>{deleting ? "Deleting…" : "Yes, delete"}</button>
          <button className="btn-plain" disabled={deleting} onClick={() => setAsking(false)}>Keep it</button>
        </div>
      )}

      <div className="min-h-0 flex-1 space-y-5 overflow-y-auto pb-4">
        {!messages.length && (
          <div className="pt-4 sm:pt-10">
            <span className="grid size-14 place-items-center rounded-2xl bg-leaf text-white"><Logo className="size-8" /></span>
            <h1 className="mt-5 text-3xl font-bold text-balance">What would you like to eat?</h1>
            <p className="mt-1 text-soft">Write in English, Hindi or Hinglish.</p>
            <ul className="mt-6 grid gap-3 sm:grid-cols-2">
              {IDEAS.map(([idea, icon]) => (
                <li key={idea}>
                  <button className="card flex h-full w-full items-center gap-3 p-4 text-left text-sm transition-colors hover:border-leaf hover:bg-mint" onClick={() => send(idea)}>
                    <span className="grid size-9 shrink-0 place-items-center rounded-full bg-mint text-leaf"><Icon name={icon} /></span>
                    {idea}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
        {messages.map((m, i) =>
          m.role === "user" ? (
            <p key={i} ref={i === lastQuestion ? question : undefined} className="ml-auto w-fit max-w-[85%] rounded-2xl rounded-br-sm bg-leaf px-4 py-2 whitespace-pre-wrap text-white">
              {m.content}
            </p>
          ) : (
            <div key={i} className="space-y-3">
              <Reply text={m.content} />
              {m.content && <ReadAloud text={m.content} />}
              {m.cards && <ReplyCards cards={m.cards} />}
              {m.trace && <Trace steps={m.trace} usage={m.usage} />}
            </div>
          ),
        )}
        {busy && (
          <div className="text-sm text-soft">
            <ol>{steps.map((s, i) => <li key={i}>{s.status === "ok" ? "✓" : "!"} {s.label}</li>)}</ol>
            <p role="status" className="animate-pulse font-medium text-ink motion-reduce:animate-none">{progress}…</p>
          </div>
        )}
        {pending && !busy && (
          <div className={`flex flex-wrap items-center gap-3 rounded-xl p-4 ${pending.second ? "bg-haldi" : "bg-mint"}`}>
            <button className="btn-main" onClick={() => send("", pending)}>{pending.prompt}</button>
            <button className="btn-plain" onClick={() => send("No, not now")}>Not now</button>
          </div>
        )}
        {error && <p role="alert" className="rounded-lg bg-blush p-3 text-sm text-chilli">{error}</p>}
        <div ref={end} />
      </div>

      <form onSubmit={submit} className="space-y-2 border-t border-line py-3">
        <div className="flex gap-2">
          <label className="flex-1">
            <span className="sr-only">Message to Genie</span>
            <input
              ref={box} className="field min-h-12 text-base" value={text} maxLength={1000}
              onChange={(e) => setText(e.target.value)} placeholder="Paneer biryani under 300, no nuts"
            />
          </label>
          <button className="btn-main min-h-12" disabled={busy || !text.trim()}>Send <Icon name="arrow" className="size-4" /></button>
        </div>
        <VoiceButton onText={hear} disabled={busy} />
      </form>
    </div>
  );
}
