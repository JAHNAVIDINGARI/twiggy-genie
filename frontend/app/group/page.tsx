"use client";

import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { DishList, Lines } from "@/components/cards";
import { useSession } from "@/components/session";
import { useToast } from "@/components/toast";
import { api, messageOf, type Cart, type SearchResult } from "@/lib/api";

type Group = {
  code: string; is_host: boolean; host: string; members: string[]; diet: string; allergens: string[]; cart: Cart;
};

export default function GroupPage() {
  const { refreshCart } = useSession();
  const [group, setGroup] = useState<Group | null>(null);
  const [code, setCode] = useState("");
  const [found, setFound] = useState<SearchResult | null>(null);
  const [error, setError] = useState("");
  const toast = useToast();

  useEffect(() => {
    setCode(new URLSearchParams(location.search).get("code") ?? "");
    api<Group[]>("GET", "/api/groups").then((all) => setGroup(all[0] ?? null)).catch((e) => setError(messageOf(e)));
  }, []);

  const groupCode = group?.code;
  const refresh = useCallback(async () => {
    if (groupCode) setGroup(await api<Group>("GET", `/api/groups/${groupCode}`));
  }, [groupCode]);
  useEffect(() => {
    if (!groupCode) return;
    const timer = setInterval(() => refresh().catch(() => undefined), 5000);
    return () => clearInterval(timer);
  }, [groupCode, refresh]);

  async function run(action: () => Promise<void>) {
    setError("");
    try {
      await action();
    } catch (e) {
      setError(messageOf(e));
    }
  }
  const start = () => run(async () => setGroup(await api<Group>("POST", "/api/groups")));
  const join = (event: FormEvent) => {
    event.preventDefault();
    run(async () => setGroup(await api<Group>("POST", `/api/groups/${encodeURIComponent(code.trim())}/join`)));
  };
  const leave = () =>
    run(async () => {
      await api("POST", `/api/groups/${group!.code}/leave`);
      setGroup(null);
      setFound(null);
    });
  function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const query = new URLSearchParams({ query: String(new FormData(event.currentTarget).get("query")) });
    run(async () => setFound(await api<SearchResult>("GET", `/api/groups/${group!.code}/dishes?${query}`)));
  }

  const alert = error && <p role="alert" className="text-sm text-chilli">{error}</p>;
  if (!group)
    return (
      <div className="mx-auto max-w-2xl space-y-5 px-4 py-6">
        <div>
          <h1 className="text-2xl font-bold">Order together</h1>
          <p className="mt-1 text-soft">Everyone adds to one cart, and every dish must suit everyone&apos;s diet and allergies.</p>
        </div>
        {alert}
        <button className="btn-main" onClick={start}>Start a group</button>
        <form onSubmit={join} className="card space-y-3 p-4">
          <label className="label" htmlFor="code">Join with a code</label>
          <div className="flex gap-2">
            <input className="field uppercase" id="code" value={code} onChange={(e) => setCode(e.target.value)} required />
            <button className="btn-plain">Join</button>
          </div>
          <p className="text-sm text-soft">
            The group sees its combined diet and allergies, including yours, but not whose they are.
          </p>
        </form>
      </div>
    );

  return (
    <div className="mx-auto max-w-2xl space-y-5 px-4 py-6">
      <h1 className="text-2xl font-bold">{group.is_host ? "Your group" : `${group.host}'s group`}</h1>
      {alert}
      <section className="card space-y-2 p-4">
        <p>Code <strong className="font-mono text-lg tracking-wider">{group.code}</strong></p>
        <button className="btn-plain" onClick={() =>
          navigator.clipboard.writeText(`${location.origin}/group?code=${group.code}`).then(() => toast("Invitation link copied."))}>
          Copy invitation link
        </button>
        <p className="text-sm">With {group.members.length ? group.members.join(", ") : "nobody else yet"}</p>
        <p className="text-sm text-soft">
          Dishes must fit: {group.diet === "nonveg" ? "any diet" : `a ${group.diet} diet`}
          {!!group.allergens.length && `, no listed ${group.allergens.join(", ").replaceAll("_", " ")}`}
        </p>
      </section>
      <section className="card p-4">
        <h2 className="font-semibold">Shared cart</h2>
        {group.cart.items.length ? <Lines items={group.cart.items} total={group.cart.total} /> : <p className="text-sm text-soft">Nothing yet.</p>}
        {group.is_host ? (
          <Link className="btn-main mt-2" href="/cart" onClick={() => refreshCart()}>Review and order</Link>
        ) : (
          <p className="text-sm text-soft">{group.host} places the order.</p>
        )}
      </section>
      <form onSubmit={search} className="flex items-end gap-2">
        <div className="flex-1">
          <label className="label" htmlFor="query">Find a dish for everyone</label>
          <input className="field" id="query" name="query" maxLength={200} />
        </div>
        <button className="btn-main">Search</button>
      </form>
      {found?.message && <p role="status" className="text-sm text-soft">{found.message}</p>}
      {found?.restaurants.map((r) => (
        <section key={r.restaurant_id} className="card px-4 pt-3">
          <h2 className="font-semibold">{r.name}</h2>
          <DishList dishes={r.dishes} onAdd={async (dish) => {
            setGroup(await api<Group>("POST", `/api/groups/${group.code}/items`, { dish_id: dish.dish_id }));
            if (group.is_host) await refreshCart();
          }} />
        </section>
      ))}
      <button className="btn-plain" onClick={leave}>{group.is_host ? "End the group" : "Leave the group"}</button>
    </div>
  );
}
