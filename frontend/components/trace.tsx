import type { Step, Usage } from "@/lib/api";

/** What Genie did, in order. Shows actions and results, not the model's private reasoning. */
export function Trace({ steps, usage }: { steps: Step[]; usage?: Usage | null }) {
  if (!steps.length) return null;
  return (
    <details className="text-sm">
      <summary className="cursor-pointer text-soft hover:text-ink">
        How Genie did this
        {usage && ` · ${(usage.duration_ms / 1000).toFixed(1)}s · ${usage.tool_calls} tool calls`}
        {usage?.cost_usd != null && ` · about $${usage.cost_usd.toFixed(4)}`}
      </summary>
      <ol className="mt-2 space-y-2 border-l-2 border-line pl-3">
        {steps.map((s, i) => (
          <li key={i}>
            <span className={s.status === "ok" ? "" : "text-chilli"}>{s.label}</span>
            <span className="text-soft">
              {s.duration_ms !== undefined && ` · ${s.duration_ms} ms`}
              {s.tokens ? ` · ${s.tokens} tokens` : ""}
            </span>
            {s.tool && (
              <code className="block text-xs break-all text-soft">{s.tool}({JSON.stringify(s.arguments ?? {})})</code>
            )}
            {s.note && <span className="block text-chilli">{s.note}</span>}
          </li>
        ))}
      </ol>
    </details>
  );
}
