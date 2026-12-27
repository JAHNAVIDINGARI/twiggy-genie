"use client";

import { useState, type FormEvent } from "react";
import { API, messageOf } from "@/lib/api";

type Status = {
  switches: { name: string; description: string; enabled: boolean }[];
  llm: { model: string; status: string };
  last_24_hours: {
    chat: { mode: string; messages: number; average_ms: number; tokens: number; cost_usd: number }[];
    orders: Record<string, number>;
  };
  failed_delivery_steps: number;
};
const MODES: Record<string, string> = {
  ai: "Answered by AI", basic: "Basic search", confirmed: "Confirmations", error: "Failed",
};

// The names of a circuit breaker's states mean little to most people.
const CONNECTION: Record<string, string> = {
  closed: "no repeated failures", open: "paused after repeated failures", half_open: "trying again after failures",
};

/** For the operator. The key stays in this page's memory only and is lost on reload. */
export default function Admin() {
  const [key, setKey] = useState("");
  const [status, setStatus] = useState<Status | null>(null);
  const [error, setError] = useState("");

  async function call(method: string, path: string, body?: unknown) {
    setError("");
    try {
      const response = await fetch(`${API}/api/admin/${path}`, {
        method,
        headers: { Authorization: `Bearer ${key}`, "Content-Type": "application/json" },
        body: body ? JSON.stringify(body) : undefined,
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error?.message ?? "Something went wrong.");
      setStatus(data);
    } catch (e) {
      setError(messageOf(e));
    }
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6 px-4 py-6">
      <h1 className="text-2xl font-bold">Operations</h1>
      {error && <p role="alert" className="text-sm text-chilli">{error}</p>}
      {!status ? (
        <form className="flex items-end gap-2" onSubmit={(e: FormEvent) => { e.preventDefault(); call("GET", "status"); }}>
          <div className="flex-1">
            <label className="label" htmlFor="key">Admin key</label>
            <input className="field" id="key" type="password" autoComplete="off" value={key} onChange={(e) => setKey(e.target.value)} required />
          </div>
          <button className="btn-main">Open</button>
        </form>
      ) : (
        <>
          <section>
            <h2 className="font-semibold">Switches</h2>
            <p className="text-sm text-soft">Changes work at once for everyone. Switch off the AI model to show the fallback.</p>
            <ul className="mt-2 divide-y divide-line">
              {status.switches.map((s) => (
                <li key={s.name} className="flex items-center justify-between gap-4 py-3">
                  <span>{s.description}</span>
                  <button role="switch" aria-checked={s.enabled} aria-label={s.description}
                    className={s.enabled ? "btn-main w-16" : "btn-plain w-16 text-chilli"}
                    onClick={() => call("PUT", `switches/${s.name}`, { enabled: !s.enabled })}>
                    {s.enabled ? "On" : "Off"}
                  </button>
                </li>
              ))}
            </ul>
          </section>
          <section>
            <h2 className="font-semibold">Last 24 hours</h2>
            <p className="text-sm text-soft">Model {status.llm.model}, {CONNECTION[status.llm.status] ?? status.llm.status.replaceAll("_", " ")}</p>
            <div className="overflow-x-auto">
              <table className="mt-2 w-full text-sm">
                <thead><tr className="text-left text-soft">{["Chat", "Messages", "Average time", "Tokens", "Cost"].map((h) => <th key={h} className="py-1 pr-3 font-medium">{h}</th>)}</tr></thead>
                <tbody>
                  {status.last_24_hours.chat.map((r) => (
                    <tr key={r.mode} className="border-t border-line tabular-nums">
                      <td className="py-2 pr-3">{MODES[r.mode] ?? r.mode}</td>
                      <td>{r.messages}</td>
                      <td>{(r.average_ms / 1000).toFixed(1)} s</td>
                      <td>{r.tokens.toLocaleString("en-IN")}</td>
                      <td>${r.cost_usd}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="mt-3 text-sm">
              Orders: {Object.entries(status.last_24_hours.orders).map(([k, v]) => `${v} ${k.replaceAll("_", " ").toLowerCase()}`).join(", ") || "none"}.
              Failed delivery steps: {status.failed_delivery_steps}.
            </p>
          </section>
          <button className="btn-plain" onClick={() => call("GET", "status")}>Refresh</button>
        </>
      )}
    </div>
  );
}
