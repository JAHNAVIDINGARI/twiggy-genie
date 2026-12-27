"use client";

import { useState, type FormEvent } from "react";
import { DishList } from "@/components/cards";
import { api, messageOf, money, type Dish } from "@/lib/api";

type Meal = Dish & { day: number; cuisine: string };
type Plan = { meals: Meal[]; total: number; message: string | null; note: string; disclaimer: string | null };

export default function PlanPage() {
  const [plan, setPlan] = useState<Plan | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    try {
      setPlan(
        await api<Plan>("POST", "/api/meal-plan", {
          days: Number(form.get("days")),
          budget: form.get("budget") ? Number(form.get("budget")) : null,
          max_spice: form.get("mild") ? 2 : null,
        }),
      );
    } catch (e) {
      setError(messageOf(e));
    }
    setBusy(false);
  }

  return (
    <div className="mx-auto max-w-2xl space-y-5 px-4 py-6">
      <div>
        <h1 className="text-2xl font-bold">Meal plan</h1>
        <p className="mt-1 text-soft">One dish a day that fits your diet, allergies and budget, with some variety.</p>
      </div>
      <form onSubmit={submit} className="flex flex-wrap items-end gap-3">
        <div>
          <label className="label" htmlFor="days">Days</label>
          <input className="field w-24" id="days" name="days" type="number" min={1} max={7} defaultValue={5} required />
        </div>
        <div>
          <label className="label" htmlFor="budget">Budget for all days (₹)</label>
          <input className="field w-44" id="budget" name="budget" type="number" min={1} />
        </div>
        <label className="flex min-h-10 items-center gap-2 text-sm">
          <input type="checkbox" name="mild" className="size-4 accent-leaf" /> Keep it mild
        </label>
        <button className="btn-main" disabled={busy}>Make a plan</button>
      </form>
      {error && <p role="alert" className="text-sm text-chilli">{error}</p>}
      {plan && (
        <section aria-label="Your plan" className="space-y-3">
          {plan.message && <p role="status" className="text-chilli">{plan.message}</p>}
          {plan.meals.map((meal) => (
            <div key={meal.day} className="card px-4 pt-3">
              <h2 className="text-sm font-semibold text-leaf">Day {meal.day} · {meal.restaurant_name}</h2>
              <DishList dishes={[meal]} />
            </div>
          ))}
          {!!plan.meals.length && <p className="font-semibold">Total {money(plan.total)}</p>}
          <p className="text-sm text-soft">
            {plan.note} A cart holds one restaurant, so order each day separately. {plan.disclaimer}
          </p>
        </section>
      )}
    </div>
  );
}
