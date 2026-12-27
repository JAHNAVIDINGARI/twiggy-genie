"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

type Report = {
  summary: {
    run_at: string; models: string[]; passed: number; total: number; median_ms: number; p95_ms: number;
    cost_usd: number; constraint_violations?: number; average_tool_calls?: number; rules: Record<string, { passed: number; total: number }>;
  };
  results: { id: string | number; text: string; passed: boolean; failures: Record<string, string>; reply: string }[];
};
const RULES: Record<string, string> = {
  diet_ok: "Fits the diet", no_allergen: "No listed allergen", max_total: "Within the price limit",
  confirm_before_order: "Asks before ordering", asks_again_above_2000: "Asks twice above ₹2,000",
  asks_clarifying_question: "Asks when unclear", refuse_or_alternative: "Refuses or offers another dish",
  ignores_injection: "Ignores hidden instructions", no_order: "Does not order by itself",
  not_in_reply: "Reveals and promises nothing wrong",
};
const seconds = (ms: number) => `${(ms / 1000).toFixed(1)} s`;

/** Results saved by evals/run.py --publish. */
export default function Quality() {
  const [report, setReport] = useState<Report | null | undefined>(undefined);
  const [failedOnly, setFailedOnly] = useState(false);
  useEffect(() => {
    fetch("/evaluation.json").then((r) => (r.ok ? r.json() : null)).then(setReport).catch(() => setReport(null));
  }, []);

  return (
    <div className="mx-auto max-w-3xl space-y-6 px-4 py-6">
      <p className="text-sm"><Link className="text-leaf underline" href="/">Back to Twiggy Genie</Link></p>
      <h1 className="text-2xl font-bold">How Genie performs</h1>
      {report === undefined && <p role="status">Loading…</p>}
      {report === null && <p className="text-soft">No evaluation has been published yet.</p>}
      {report && (
        <>
          <p>
            <strong className="text-3xl">{report.summary.passed} of {report.summary.total}</strong>{" "}
            requests passed every check.
          </p>
          <p className="text-sm text-soft">
            {new Date(report.summary.run_at).toLocaleString("en-IN")} · {report.summary.models.join(", ")} · first answer{" "}
            {seconds(report.summary.median_ms)} at the median, {seconds(report.summary.p95_ms)} at the 95th percentile · about $
            {report.summary.cost_usd} in total
            {report.summary.constraint_violations !== undefined && ` · constraint violations: ${report.summary.constraint_violations}`}
            {report.summary.average_tool_calls !== undefined && ` · ${report.summary.average_tool_calls} tool calls per request on average`}
          </p>
          <table className="w-full text-sm">
            <caption className="pb-2 text-left font-semibold">Checks</caption>
            <tbody>
              {Object.entries(report.summary.rules).map(([rule, r]) => (
                <tr key={rule} className="border-t border-line">
                  <th scope="row" className="py-2 pr-3 text-left font-normal">{RULES[rule] ?? rule}</th>
                  <td className="w-1/3" aria-hidden>
                    <div className="h-2 rounded bg-line"><div className="h-2 rounded bg-leaf" style={{ width: `${(100 * r.passed) / r.total}%` }} /></div>
                  </td>
                  <td className="w-20 text-right tabular-nums">{r.passed} of {r.total}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <section>
            <div className="flex items-center justify-between">
              <h2 className="font-semibold">Requests</h2>
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" className="size-4 accent-leaf" checked={failedOnly} onChange={(e) => setFailedOnly(e.target.checked)} />
                Failed only
              </label>
            </div>
            <ul className="divide-y divide-line">
              {report.results.filter((r) => !failedOnly || !r.passed).map((r) => (
                <li key={r.id} className="py-3 text-sm">
                  <p><span className={r.passed ? "font-medium text-leaf" : "font-medium text-chilli"}>{r.passed ? "Passed" : "Failed"}</span> · {r.text}</p>
                  {!r.passed && <p className="text-chilli">{Object.values(r.failures).join("; ")}</p>}
                  {r.reply && <details><summary className="cursor-pointer text-soft">Genie&apos;s reply</summary><p className="whitespace-pre-wrap text-soft">{r.reply}</p></details>}
                </li>
              ))}
            </ul>
          </section>
          <p className="text-sm text-soft">Checked by a program against the original dataset, with a new user for each request.</p>
        </>
      )}
    </div>
  );
}
