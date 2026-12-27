"use client";

import { useEffect, useState, type FormEvent } from "react";
import { Icon } from "@/components/icons";
import { PasswordField } from "@/components/password";
import { useSession } from "@/components/session";
import { useToast } from "@/components/toast";
import { api, messageOf, saveToken, type Profile } from "@/lib/api";

const DIETS = [["veg", "Vegetarian"], ["jain", "Jain"], ["eggetarian", "Vegetarian and egg"], ["nonveg", "Everything"]];
const ALLERGENS = [
  ["peanut", "Peanut"], ["tree_nut", "Tree nuts"], ["dairy", "Dairy"], ["gluten", "Gluten"],
  ["egg", "Egg"], ["soy", "Soy"], ["shellfish", "Shellfish"],
];
const list = (value: FormDataEntryValue | null) => String(value ?? "").split(",").map((x) => x.trim()).filter(Boolean);

function ChangePassword() {
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    if (form.get("new") !== form.get("repeat")) return setError("The two new passwords are not the same.");
    setBusy(true);
    setError("");
    try {
      const body = { current_password: form.get("current"), new_password: form.get("new") };
      saveToken((await api<{ token: string }>("POST", "/api/auth/change-password", body)).token);
      setOpen(false);
      toast("Password changed. Your other devices are logged out.");
    } catch (e) {
      setError(messageOf(e));
    }
    setBusy(false);
  }

  if (!open)
    return (
      <button type="button" className="btn-plain" onClick={() => { setOpen(true); setError(""); }}>
        <Icon name="lock" className="size-4" /> Change password
      </button>
    );
  return (
    <form onSubmit={submit} className="space-y-4 border-t border-line pt-4">
      <PasswordField label="Current password" id="current" name="current" autoComplete="current-password" required />
      <PasswordField label="New password" id="new" name="new" autoComplete="new-password" minLength={8} maxLength={200}
        hint="At least 8 characters. This logs you out on your other devices." required />
      <PasswordField label="Repeat new password" id="repeat" name="repeat" autoComplete="new-password" required />
      {error && <p role="alert" className="notice-error">{error}</p>}
      <div className="flex flex-wrap gap-2">
        <button className="btn-main" disabled={busy}>{busy ? "Saving…" : "Save new password"}</button>
        <button type="button" className="btn-plain" disabled={busy} onClick={() => setOpen(false)}>Cancel</button>
      </div>
    </form>
  );
}

export default function ProfilePage() {
  const { profile, setProfile, refreshCart, signOut } = useSession();
  const [cities, setCities] = useState<{ name: string }[] | null>(null);
  const toast = useToast();
  const [error, setError] = useState("");
  useEffect(() => {
    api<{ name: string }[]>("GET", "/api/cities").then(setCities).catch((e) => setError(messageOf(e)));
  }, []);
  // Wait for the cities: filling the form in later could undo choices the user already made.
  if (!profile || !cities)
    return <p role={error ? "alert" : "status"} className="p-6 text-soft">{error || "Loading…"}</p>;
  const others = profile.allergens.filter((a) => !ALLERGENS.some(([code]) => code === a));

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setError("");
    try {
      setProfile(
        await api<Profile>("PATCH", "/api/me", {
          name: form.get("name") || "",
          diet: form.get("diet"),
          allergens: [...form.getAll("allergens"), ...list(form.get("other"))],
          city: form.get("city") || null,
          address: form.get("address") || null,
          budget: form.get("budget") ? Number(form.get("budget")) : null,
          preferred_cuisines: list(form.get("cuisines")),
          preferred_spice: form.get("spice") ? Number(form.get("spice")) : null,
        }),
      );
      await refreshCart();
      toast("Saved. Genie will use this from now on.");
    } catch (e) {
      setError(messageOf(e));
    }
  }

  return (
    <div className="mx-auto max-w-2xl px-4 py-6">
      <h1 className="text-2xl font-bold">Profile</h1>
      <p className="mt-1 text-sm text-soft">Diet and allergies are always enforced. Genie cannot override them.</p>
      <section aria-label="Account" className="card mt-5 space-y-4 p-4 sm:p-6">
        <div className="flex items-center gap-3">
          <span className="grid size-11 shrink-0 place-items-center rounded-full bg-mint text-leaf"><Icon name="person" /></span>
          <div className="min-w-0">
            <p className="text-sm text-soft">{profile.is_evaluation ? "Guest" : "Email"}</p>
            <p className="font-medium break-all">{profile.is_evaluation ? "You are trying Twiggy without an account" : profile.email}</p>
          </div>
        </div>
        {!profile.is_evaluation && <ChangePassword />}
      </section>
      <form onSubmit={save} className="card mt-5 space-y-6 p-4 sm:p-6">
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="label" htmlFor="name">Name</label>
            <input className="field" id="name" name="name" defaultValue={profile.name ?? ""} maxLength={100} />
          </div>
          <div>
            <label className="label" htmlFor="diet">Diet</label>
            <select className="field" id="diet" name="diet" defaultValue={profile.diet ?? "nonveg"}>
              {DIETS.map(([v, n]) => <option key={v} value={v}>{n}</option>)}
            </select>
          </div>
        </div>
        <fieldset>
          <legend className="label">Allergies</legend>
          <div className="flex flex-wrap gap-2">
            {ALLERGENS.map(([v, n]) => (
              <label key={v} className="flex min-h-10 cursor-pointer items-center gap-2 rounded-full border border-line px-3 text-sm transition-colors hover:border-leaf has-checked:border-leaf has-checked:bg-mint has-checked:font-medium">
                <input type="checkbox" name="allergens" value={v} defaultChecked={profile.allergens.includes(v)}
                  className="size-4 accent-leaf" />
                {n}
              </label>
            ))}
          </div>
          <label className="label mt-3" htmlFor="other">Other allergies</label>
          <input className="field" id="other" name="other" defaultValue={others.join(", ")} />
          <p className="mt-1 text-sm text-soft">
            Restaurants do not list other allergens, so adding one blocks every dish we cannot check.
          </p>
        </fieldset>
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="label" htmlFor="city">City</label>
            <select className="field" id="city" name="city" defaultValue={profile.city ?? ""}>
              <option value="">Choose a city</option>
              {cities.map((c) => <option key={c.name}>{c.name}</option>)}
            </select>
          </div>
          <div>
            <label className="label" htmlFor="budget">Budget per order (₹)</label>
            <input className="field" id="budget" name="budget" type="number" min={1} defaultValue={profile.budget ?? ""} />
          </div>
          <div className="sm:col-span-2">
            <label className="label" htmlFor="address">Address</label>
            <input className="field" id="address" name="address" defaultValue={profile.address ?? ""} maxLength={300} />
          </div>
          <div>
            <label className="label" htmlFor="cuisines">Favourite cuisines</label>
            <input className="field" id="cuisines" name="cuisines" defaultValue={profile.preferred_cuisines.join(", ")}
              placeholder="South Indian, Chinese" />
          </div>
          <div>
            <label className="label" htmlFor="spice">Spice you like (1 to 5)</label>
            <input className="field" id="spice" name="spice" type="number" min={1} max={5} defaultValue={profile.preferred_spice ?? ""} />
          </div>
        </div>
        {error && <p role="alert" className="text-sm text-chilli">{error}</p>}
        <button className="btn-main">Save profile</button>
        <button type="button" className="btn-plain ml-2" onClick={signOut}>Log out</button>
      </form>
    </div>
  );
}
