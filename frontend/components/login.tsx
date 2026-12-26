"use client";

import { useState, type FormEvent } from "react";
import { api, messageOf } from "@/lib/api";
import { useSession } from "./session";

export function Login() {
  const { signIn } = useSession();
  const [isNew, setIsNew] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function enter(path: string, body: unknown) {
    setBusy(true);
    setError("");
    try {
      await signIn((await api<{ token: string }>("POST", path, body)).token);
    } catch (e) {
      setError(messageOf(e));
      setBusy(false);
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    enter(isNew ? "/api/auth/register" : "/api/auth/login", {
      email: form.get("email"),
      password: form.get("password"),
    });
  }

  return (
    <main className="mx-auto grid min-h-dvh max-w-5xl items-center gap-10 px-6 py-10 md:grid-cols-2">
      <div>
        <p className="font-bold text-leaf">Twiggy Genie</p>
        <h1 className="mt-3 text-4xl leading-tight font-bold text-balance">
          Say what you feel like eating.
        </h1>
        <p className="mt-4 max-w-prose text-soft">
          Genie finds dishes that fit your diet, allergies and budget, fills your cart, and orders only after you say
          yes.
        </p>
        <p className="mt-6 text-sm text-soft">This is a demo. Restaurants, payments and deliveries are simulated.</p>
      </div>
      <div className="card p-6">
        <form onSubmit={submit} className="space-y-4">
          <h2 className="text-lg font-semibold">{isNew ? "Create an account" : "Log in"}</h2>
          <div>
            <label className="label" htmlFor="email">Email</label>
            <input className="field" id="email" name="email" type="email" autoComplete="email" required />
          </div>
          <div>
            <label className="label" htmlFor="password">Password</label>
            <input
              className="field" id="password" name="password" type="password" required
              minLength={isNew ? 8 : undefined}
              autoComplete={isNew ? "new-password" : "current-password"}
            />
          </div>
          {error && <p role="alert" className="text-sm text-chilli">{error}</p>}
          <button className="btn-main w-full" disabled={busy}>{isNew ? "Create account" : "Log in"}</button>
        </form>
        <button className="mt-3 text-sm text-leaf underline" onClick={() => setIsNew(!isNew)}>
          {isNew ? "I already have an account" : "Create an account"}
        </button>
        <div className="mt-5 border-t border-line pt-5">
          <button
            className="btn-plain w-full" disabled={busy}
            onClick={() => enter("/api/eval/token", { city: "Bengaluru" })}
          >
            Try it without an account
          </button>
        </div>
      </div>
    </main>
  );
}
