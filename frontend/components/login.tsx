"use client";

import { useState, type FormEvent, type ReactNode } from "react";
import { api, messageOf } from "@/lib/api";
import { Icon, Logo } from "./icons";
import { PasswordField } from "./password";
import { useSession } from "./session";

/** The page around every signed-out form. The conversation on the left is an example. */
export function Welcome({ children }: { children: ReactNode }) {
  return (
    <main className="grid min-h-dvh lg:grid-cols-2">
      <section className="flex flex-col justify-center gap-3 bg-leaf-dark px-6 py-5 text-white lg:gap-8 lg:px-14 lg:py-12">
        <p className="flex items-center gap-2 text-lg font-bold"><Logo /> Twiggy Genie</p>
        <div>
          <h1 className="text-2xl leading-tight font-bold text-balance lg:text-5xl">Say what you feel like eating.</h1>
          <p className="mt-2 max-w-prose text-sm text-white/80 lg:mt-5 lg:text-lg">
            Genie finds dishes that fit your diet, allergies and budget, fills your cart, and orders only after you say
            yes.
          </p>
        </div>
        <figure className="hidden max-w-md space-y-3 lg:block">
          <p className="ml-auto w-fit rounded-2xl rounded-br-sm bg-haldi px-4 py-2 text-ink">
            One masala dosa under 300, no peanuts
          </p>
          <div className="rounded-2xl rounded-bl-sm bg-card p-4 text-ink">
            <div className="flex justify-between gap-4 font-semibold"><p>Masala dosa</p><p>₹272</p></div>
            <ul className="mt-2 space-y-1 text-sm text-soft">
              {["Fits your diet", "No listed peanut", "Within your budget"].map((x) => (
                <li key={x} className="flex items-center gap-2"><Icon name="check" className="size-4 text-leaf" />{x}</li>
              ))}
            </ul>
          </div>
          <figcaption className="text-sm text-white/70">An example. You always confirm before anything is ordered.</figcaption>
        </figure>
        <p className="hidden text-sm text-white/70 lg:block">This is a demo. Restaurants, payments and deliveries are simulated.</p>
      </section>
      <section className="flex flex-col justify-center px-4 py-5 sm:px-6 lg:py-8">
        <div className="card mx-auto w-full max-w-md p-6 sm:p-8">{children}</div>
        <p className="mt-6 text-center text-sm text-soft lg:hidden">
          This is a demo. Restaurants, payments and deliveries are simulated.
        </p>
      </section>
    </main>
  );
}

function EmailField({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  return (
    <div>
      <label className="label" htmlFor="email">Email</label>
      <div className="relative">
        <Icon name="mail" className="field-icon" />
        <input className="field pl-11" id="email" name="email" type="email" autoComplete="email" required
          value={value} onChange={(e) => onChange(e.target.value)} />
      </div>
    </div>
  );
}

type Mode = "login" | "register" | "forgot" | "sent";

export function Login() {
  const { signIn } = useSession();
  const [mode, setMode] = useState<Mode>("login");
  const [email, setEmail] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const isNew = mode === "register";

  function show(next: Mode) {
    setMode(next);
    setError("");
  }

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (e) {
      setError(messageOf(e));
    }
    setBusy(false);
  }
  const enter = (path: string, body: unknown) =>
    run(async () => signIn((await api<{ token: string }>("POST", path, body)).token));

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const password = new FormData(event.currentTarget).get("password");
    enter(isNew ? "/api/auth/register" : "/api/auth/login", { email, password });
  }
  function sendLink(event: FormEvent) {
    event.preventDefault();
    run(async () => {
      await api("POST", "/api/auth/forgot-password", { email });
      setMode("sent");
    });
  }
  const alert = error && <p role="alert" className="notice-error">{error}</p>;
  const back = (
    <button type="button" className="btn-link mt-5" onClick={() => show("login")}>
      <Icon name="back" className="size-4" /> Back to log in
    </button>
  );

  if (mode === "sent")
    return (
      <Welcome>
        <div role="status">
          <span className="grid size-12 place-items-center rounded-full bg-mint text-leaf"><Icon name="mail" className="size-6" /></span>
          <h2 className="mt-4 text-2xl font-bold">Check your email</h2>
          <p className="mt-2 text-soft">
            If <strong className="break-all text-ink">{email}</strong> has an account, a link to choose a new password is on
            its way. It may land in spam.
          </p>
        </div>
        {back}
      </Welcome>
    );
  if (mode === "forgot")
    return (
      <Welcome>
        <form onSubmit={sendLink} className="space-y-5">
          <div>
            <h2 className="text-2xl font-bold">Forgot your password?</h2>
            <p className="mt-1 text-soft">Enter your email and we will send you a link to choose a new one.</p>
          </div>
          <EmailField value={email} onChange={setEmail} />
          {alert}
          <button className="btn-main w-full" disabled={busy}>{busy ? "Sending…" : "Send reset link"}</button>
        </form>
        {back}
      </Welcome>
    );
  return (
    <Welcome>
      <form onSubmit={submit} className="space-y-5">
        <div>
          <h2 className="text-2xl font-bold">{isNew ? "Create an account" : "Log in"}</h2>
          <p className="mt-1 text-soft">
            {isNew ? "Genie will remember your diet and allergies." : "Welcome back. What are you hungry for?"}
          </p>
        </div>
        <EmailField value={email} onChange={setEmail} />
        <div>
          <PasswordField key={mode} label="Password" id="password" name="password" required
            minLength={isNew ? 8 : undefined} hint={isNew ? "At least 8 characters." : undefined}
            autoComplete={isNew ? "new-password" : "current-password"} />
          {!isNew && (
            <button type="button" className="btn-link mt-2" onClick={() => show("forgot")}>Forgot password?</button>
          )}
        </div>
        {alert}
        <button className="btn-main w-full" disabled={busy}>
          {busy ? "One moment…" : isNew ? "Create account" : "Log in"}
        </button>
      </form>
      <p className="mt-4 text-center text-sm text-soft">
        {isNew ? "Been here before?" : "New here?"}{" "}
        <button className="btn-link" onClick={() => show(isNew ? "login" : "register")}>
          {isNew ? "I already have an account" : "Create an account"}
        </button>
      </p>
      <div className="mt-5 border-t border-line pt-5">
        <button className="btn-plain w-full" disabled={busy} onClick={() => enter("/api/eval/token", { city: "Bengaluru", budget: 500 })}>
          Try it without an account
        </button>
      </div>
    </Welcome>
  );
}
