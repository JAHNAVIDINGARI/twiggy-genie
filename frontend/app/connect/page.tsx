"use client";

import Link from "next/link";
import { useState } from "react";
import { useToast } from "@/components/toast";
import { API, messageOf, savedToken } from "@/lib/api";

const EXAMPLES: Record<string, string> = {
  search_restaurants: '{"query": "dosa", "max_price": 200}',
  get_menu: '{"restaurant_id": "R001"}',
  add_to_cart: '{"dish_id": "D0001", "quantity": 1}',
  view_cart: "{}",
  preview_order: "{}",
  place_order: '{"confirmation_id": "from preview_order"}',
  track_order: "{}",
  cancel_order: '{"order_id": "from place_order"}',
};

/** Try the MCP server exactly as an outside assistant would, with raw protocol messages. */
export default function Connect() {
  const [tool, setTool] = useState("search_restaurants");
  const [input, setInput] = useState(EXAMPLES.search_restaurants);
  const [output, setOutput] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const toast = useToast();

  async function call() {
    setBusy(true);
    setError("");
    try {
      const response = await fetch(`${API}/mcp`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: "application/json, text/event-stream",
          Authorization: `Bearer ${savedToken()}`,
        },
        body: JSON.stringify({
          jsonrpc: "2.0", id: 1, method: "tools/call", params: { name: tool, arguments: JSON.parse(input) },
        }),
      });
      const data = await response.json();
      // Refusals come as text only.
      const text = data.result?.content?.[0]?.text;
      let shown = data.result?.structuredContent ?? data.error ?? data;
      if (data.result?.isError && text) {
        try { shown = JSON.parse(text); } catch { shown = text; }
      }
      setOutput(typeof shown === "string" ? shown : JSON.stringify(shown, null, 2));
    } catch (e) {
      setError(e instanceof SyntaxError ? "The input is not valid JSON." : messageOf(e));
    }
    setBusy(false);
  }

  return (
    <div className="mx-auto max-w-3xl space-y-5 px-4 py-6">
      <h1 className="text-2xl font-bold">Connect another assistant</h1>
      <p className="text-soft">
        Any assistant that supports MCP over Streamable HTTP can order for you, with the same safety rules as Genie.
      </p>
      <dl className="card grid gap-x-4 gap-y-2 p-4 text-sm sm:grid-cols-[auto_1fr]">
        <dt className="font-medium">Address</dt>
        <dd><code className="break-all">{API}/mcp</code></dd>
        <dt className="font-medium">Header</dt>
        <dd><code>Authorization: Bearer YOUR_TOKEN</code></dd>
        <dt className="font-medium">Your token</dt>
        <dd>
          <button className="btn-plain" onClick={() => navigator.clipboard.writeText(savedToken() ?? "").then(() => toast("Token copied."))}>
            Copy token
          </button>
          <p className="mt-1 text-soft">Anyone with this token can order as you. It stops working when it expires.</p>
        </dd>
      </dl>
      <p className="text-sm"><Link className="text-leaf underline" href="/quality">See how Genie performs in tests</Link></p>
      <section className="card space-y-3 p-4">
        <h2 className="font-semibold">Playground</h2>
        <p className="text-sm text-soft">Calls run on your own cart and orders.</p>
        <label className="label" htmlFor="tool">Tool</label>
        <select className="field" id="tool" value={tool}
          onChange={(e) => { setTool(e.target.value); setInput(EXAMPLES[e.target.value]); }}>
          {Object.keys(EXAMPLES).map((t) => <option key={t}>{t}</option>)}
        </select>
        <label className="label" htmlFor="input">Input</label>
        <textarea className="field py-2 font-mono" id="input" rows={3} value={input} onChange={(e) => setInput(e.target.value)} />
        {error && <p role="alert" className="text-sm text-chilli">{error}</p>}
        <button className="btn-main" onClick={call} disabled={busy}>Call tool</button>
        {output && <pre aria-label="Result" className="max-h-96 overflow-auto rounded-lg bg-ink p-3 text-xs text-white">{output}</pre>}
      </section>
    </div>
  );
}
