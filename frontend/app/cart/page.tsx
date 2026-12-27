"use client";

import Link from "next/link";
import { useState } from "react";
import { CartCard, OrderCard } from "@/components/cards";
import { Icon } from "@/components/icons";
import { useSession } from "@/components/session";
import { useToast } from "@/components/toast";
import { api, messageOf, money, type Cart, type Order, type Preview } from "@/lib/api";

type Placed = (Order & { status: string }) | { status: "SECOND_CONFIRMATION_REQUIRED"; confirmation_id: string; total: number };

export default function CartPage() {
  const { cart, setCart, refreshCart } = useSession();
  const toast = useToast();
  const [preview, setPreview] = useState<Preview | null>(null);
  const [confirmation, setConfirmation] = useState<{ id: string; second: boolean } | null>(null);
  const [order, setOrder] = useState<Order | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (e) {
      setError(messageOf(e));
      setPreview(null);
      setConfirmation(null);
      await refreshCart().catch(() => undefined);
    }
    setBusy(false);
  }
  const change = (dish: string, quantity: number) =>
    run(async () => {
      setPreview(null);
      setConfirmation(null);
      setCart(await api<Cart>("PUT", `/api/cart/items/${dish}`, { quantity }));
    });
  const review = () =>
    run(async () => {
      const data = await api<Preview>("POST", "/api/orders/preview");
      setPreview(data);
      setConfirmation({ id: data.confirmation_id!, second: false });
    });
  const place = () =>
    run(async () => {
      const data = await api<Placed>("POST", "/api/orders", { confirmation_id: confirmation!.id });
      if ("confirmation_id" in data) return setConfirmation({ id: data.confirmation_id, second: true });
      setOrder(data as Order);
      toast("Your order is placed.");
      setPreview(null);
      setConfirmation(null);
      await refreshCart();
    });

  return (
    <div className="mx-auto max-w-2xl space-y-4 px-4 py-6">
      <h1 className="text-2xl font-bold">Cart</h1>
      {error && <p role="alert" className="rounded-lg bg-blush p-3 text-sm text-chilli">{error}</p>}
      {order && (
        <OrderCard key={order.order_id} initial={order} />
      )}
      {!cart?.items.length ? (
        !order && (
          <div className="card flex flex-col items-center gap-4 px-4 py-12 text-center">
            <span className="grid size-14 place-items-center rounded-full bg-mint text-leaf"><Icon name="bag" className="size-7" /></span>
            <p className="font-medium">Your cart is empty.</p>
            <p className="flex flex-wrap justify-center gap-2">
              <Link className="btn-main" href="/">Ask Genie</Link>
              <Link className="btn-plain" href="/search">Search dishes</Link>
            </p>
          </div>
        )
      ) : (
        <>
          <ul className="card divide-y divide-line px-4">
            {cart.items.map((item) => (
              <li key={item.dish_id} className="flex items-center justify-between gap-3 py-3">
                <span>
                  <span className="font-medium">{item.name}</span>
                  <span className="block text-sm text-soft">{money(item.unit_price)} each</span>
                </span>
                <span className="flex items-center gap-2">
                  <button className="btn-plain w-10 px-0" disabled={busy} aria-label={`One less ${item.name}`}
                    onClick={() => change(item.dish_id, item.quantity - 1)}>−</button>
                  <span className="w-6 text-center tabular-nums">{item.quantity}</span>
                  <button className="btn-plain w-10 px-0" disabled={busy} aria-label={`One more ${item.name}`}
                    onClick={() => change(item.dish_id, item.quantity + 1)}>+</button>
                </span>
              </li>
            ))}
          </ul>
          <CartCard cart={preview ?? cart} title={preview ? "Order preview" : "Summary"} />
          {confirmation ? (
            <div className={`space-y-3 rounded-xl p-4 ${confirmation.second ? "bg-haldi" : "bg-mint"}`}>
              <p className="text-sm">
                {confirmation.second
                  ? `This is a large order of ${money(cart.total)}. Please confirm once more.`
                  : "Check the details above. Nothing is ordered until you confirm."}
              </p>
              <button className="btn-main" disabled={busy} onClick={place}>
                {confirmation.second ? `Yes, order for ${money(cart.total)}` : `Place order · ${money(cart.total)}`}
              </button>
            </div>
          ) : (
            <button className="btn-main" disabled={busy} onClick={review}>Review order</button>
          )}
          <button className="btn-plain ml-2" disabled={busy}
            onClick={() => run(async () => { await api("DELETE", "/api/cart"); setPreview(null); setConfirmation(null); await refreshCart(); toast("Cart emptied."); })}>
            Empty cart
          </button>
        </>
      )}
    </div>
  );
}
