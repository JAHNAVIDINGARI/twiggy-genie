"use client";

import { useEffect, useState, type FormEvent } from "react";
import { DishList } from "@/components/cards";
import { Icon } from "@/components/icons";
import { api, messageOf, type Menu, type SearchResult } from "@/lib/api";

const CUISINES = ["Biryani", "Chinese", "Desserts", "Healthy", "North Indian", "Seafood", "South Indian", "Street Food"];

export default function Search() {
  const [result, setResult] = useState<SearchResult | null>(null);
  const [menu, setMenu] = useState<Menu | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(true);

  async function search(params: URLSearchParams) {
    setBusy(true);
    setError("");
    setMenu(null);
    try {
      setResult(await api<SearchResult>("GET", `/api/restaurants?${params}`));
    } catch (e) {
      setError(messageOf(e));
    }
    setBusy(false);
  }
  useEffect(() => {
    search(new URLSearchParams());
  }, []);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const params = new URLSearchParams();
    new FormData(event.currentTarget).forEach((value, key) => value && params.set(key, String(value)));
    search(params);
  }

  async function openMenu(id: string) {
    setError("");
    try {
      setMenu(await api<Menu>("GET", `/api/restaurants/${id}/menu`));
    } catch (e) {
      setError(messageOf(e));
    }
  }

  return (
    <div className="mx-auto max-w-3xl space-y-5 px-4 py-6">
      <h1 className="text-2xl font-bold">Search</h1>
      <form onSubmit={submit} className="card grid grid-cols-2 gap-3 p-4 sm:grid-cols-6 sm:items-end">
        <div className="col-span-2 sm:col-span-4">
          <label className="label" htmlFor="query">Dish or restaurant</label>
          <input className="field" id="query" name="query" maxLength={200} />
        </div>
        <div className="col-span-2">
          <label className="label" htmlFor="cuisine">Cuisine</label>
          <select className="field" id="cuisine" name="cuisine">
            <option value="">Any cuisine</option>
            {CUISINES.map((c) => <option key={c}>{c}</option>)}
          </select>
        </div>
        <div className="sm:col-span-2">
          <label className="label" htmlFor="diet">Food type</label>
          <select className="field" id="diet" name="diet">
            <option value="">Any</option>
            <option value="veg">Vegetarian</option>
            <option value="jain">Jain</option>
          </select>
        </div>
        <div>
          <label className="label" htmlFor="min_rating">Rating</label>
          <select className="field" id="min_rating" name="min_rating">
            <option value="">Any</option>
            {["3.5", "4", "4.5"].map((r) => <option key={r} value={r}>{r}+ ★</option>)}
          </select>
        </div>
        <div>
          <label className="label" htmlFor="max_price">Max price (₹)</label>
          <input className="field" id="max_price" name="max_price" type="number" min={1} />
        </div>
        <div>
          <label className="label" htmlFor="max_eta_minutes">Within (min)</label>
          <input className="field" id="max_eta_minutes" name="max_eta_minutes" type="number" min={1} />
        </div>
        <button className="btn-main col-span-2 sm:col-span-1" disabled={busy}><Icon name="search" className="size-4" /> Search</button>
      </form>
      {error && <p role="alert" className="rounded-lg bg-blush p-3 text-sm text-chilli">{error}</p>}
      {menu ? (
        <section className="card p-4">
          <button className="text-sm text-leaf underline" onClick={() => setMenu(null)}>Back to results</button>
          <h2 className="mt-2 text-lg font-semibold">{menu.restaurant.name}</h2>
          {menu.message && <p className="text-sm text-chilli">{menu.message}</p>}
          <DishList dishes={menu.dishes} />
          {!!menu.unsuitable_dishes.length && (
            <details className="border-t border-line pt-3 text-sm">
              <summary className="cursor-pointer text-soft">
                {menu.unsuitable_dishes.length} dishes do not fit your profile
              </summary>
              <ul className="mt-2 space-y-1">
                {menu.unsuitable_dishes.map((d) => <li key={d.dish_id}>{d.name}: <span className="text-soft">{d.reason}</span></li>)}
              </ul>
            </details>
          )}
        </section>
      ) : (
        <>
          <p role="status" className="text-sm text-soft">{busy ? "Searching…" : result?.message}</p>
          {result?.restaurants.map((r) => (
            <section key={r.restaurant_id} className="card px-4 pt-3">
              <div className="flex items-baseline justify-between gap-3">
                <h2 className="font-semibold">{r.name} <span className="text-sm font-normal text-soft">{r.cuisine}</span></h2>
                <button className="text-sm text-leaf underline" onClick={() => openMenu(r.restaurant_id)}>Full menu</button>
              </div>
              <DishList dishes={r.dishes} />
            </section>
          ))}
          {result?.disclaimer && <p className="text-sm text-soft">{result.disclaimer}</p>}
        </>
      )}
    </div>
  );
}
