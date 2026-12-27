"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { Welcome } from "@/components/login";
import { PasswordField } from "@/components/password";
import { useSession } from "@/components/session";
import { useToast } from "@/components/toast";
import { api, messageOf } from "@/lib/api";

/** Opened from the link in a password reset email. */
export default function Reset() {
  const { signIn, signOut } = useSession();
  const router = useRouter();
  const toast = useToast();
  const [token, setToken] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  // The token is after the #, which only the browser can see.
  useEffect(() => setToken(new URLSearchParams(location.hash.slice(1)).get("token") ?? ""), []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    if (form.get("password") !== form.get("repeat")) return setError("The two passwords are not the same.");
    setBusy(true);
    setError("");
    try {
      const data = await api<{ token: string }>("POST", "/api/auth/reset-password", { token, password: form.get("password") });
      signOut(); // Someone else may have been logged in here.
      await signIn(data.token);
      router.replace("/");
      toast("Password changed. You are logged in.");
    } catch (e) {
      setError(messageOf(e));
      setBusy(false);
    }
  }

  if (token === null) return null;
  return (
    <Welcome>
      {token ? (
        <form onSubmit={submit} className="space-y-5">
          <div>
            <h2 className="text-2xl font-bold">Choose a new password</h2>
            <p className="mt-1 text-soft">This logs you out on your other devices.</p>
          </div>
          <PasswordField label="New password" id="password" name="password" autoComplete="new-password"
            minLength={8} maxLength={200} hint="At least 8 characters." required />
          <PasswordField label="Repeat password" id="repeat" name="repeat" autoComplete="new-password" required />
          {error && <p role="alert" className="notice-error">{error}</p>}
          <button className="btn-main w-full" disabled={busy}>{busy ? "Saving…" : "Save new password"}</button>
        </form>
      ) : (
        <>
          <h2 className="text-2xl font-bold">This link is not complete</h2>
          <p className="mt-1 text-soft">Open the link from the email again, or ask for a new one.</p>
        </>
      )}
      <Link className="btn-link mt-5" href="/">Go to log in</Link>
    </Welcome>
  );
}
