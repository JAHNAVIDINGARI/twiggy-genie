"use client";

import { useEffect, useState } from "react";
import {
  api, messageOf, money, stream,
  type Cards, type Cart, type Check, type Dish, type Line, type Order,
} from "@/lib/api";
import { Icon } from "./icons";
import { useSession } from "./session";
import { useToast } from "./toast";

/** The square-and-dot mark used on Indian food packaging. */
export function VegMark({ type }: { type: Dish["veg_type"] }) {
  const [color, name] = {
    veg: ["border-green-700 bg-green-700", "Vegetarian"],
    egg: ["border-amber-600 bg-amber-600", "Contains egg"],
    nonveg: ["border-red-800 bg-red-800", "Non-vegetarian"],
  }[type];
  return (
    <span role="img" aria-label={name} title={name}
      className={`inline-grid size-4 shrink-0 place-items-center rounded-[3px] border-2 bg-transparent! ${color}`}>
      <span className={`size-1.5 rounded-full ${color}`} />
    </span>
  );
}

const words = (code: string) => code.replaceAll("_", " ").toLowerCase();

/** onAdd replaces adding to the user's own cart, for example in a group. */
export function DishRow({ dish, onAdd }: { dish: Dish; onAdd?: (dish: Dish) => Promise<void> }) {
  const { setCart } = useSession();
  const toast = useToast();
  const [state, setState] = useState("");
  const [error, setError] = useState("");

  async function add() {
    setState("Adding…");
    setError("");
    try {
      if (onAdd) await onAdd(dish);
      else setCart(await api<Cart>("POST", "/api/cart/items", { dish_id: dish.dish_id }));
      setState("Added");
      toast(`${dish.name} added to ${onAdd ? "the group cart" : "your cart"}.`);
    } catch (e) {
      setError(messageOf(e));
      setState("");
    }
  }

  return (
    <li className="py-3">
      <div className="flex items-start gap-3">
        <span className="mt-0.5"><VegMark type={dish.veg_type} /></span>
        <div className="min-w-0 flex-1">
          <p className="font-medium">{dish.name}</p>
          <p className="font-semibold text-leaf tabular-nums">{money(dish.price)}</p>
          <p className="mt-1 flex flex-wrap gap-1.5">
            {dish.eta_minutes !== undefined && (
              <span className="tag"><Icon name="clock" className="size-3.5" />about {dish.eta_minutes} min</span>
            )}
            {dish.rating !== null && <span className="tag">{dish.rating} ★</span>}
            <span className="tag"><Icon name="flame" className="size-3.5" />spice {dish.spice_level}/5</span>
          </p>
          <p className="mt-1 text-sm text-soft">
            {dish.allergens.length ? `Lists ${dish.allergens.map(words).join(", ")}` : "No listed allergens"}
          </p>
          {!!dish.reasons?.length && (
            <details className="text-sm">
              <summary className="cursor-pointer text-leaf">Why this dish</summary>
              <ul className="mt-1 list-disc pl-5 text-soft">{dish.reasons.map((r) => <li key={r}>{r}</li>)}</ul>
            </details>
          )}
          {error && <p role="alert" className="text-sm text-chilli">{error}</p>}
        </div>
        <button className="btn-plain" onClick={add} disabled={state === "Adding…"} aria-label={`Add ${dish.name}`}>
          <span aria-live="polite">{state || "Add"}</span>
        </button>
      </div>
    </li>
  );
}

const RULES: Record<string, string> = {
  diet: "Diet", allergens: "Allergies", availability: "Available now", budget: "Budget",
};

export function SafetyPassport({ checks, note }: { checks?: Check[]; note?: string | null }) {
  if (!checks?.length) return null;
  return (
    <section aria-label="Safety passport" className="rounded-lg bg-mint p-3 text-sm">
      <h3 className="font-semibold text-leaf-dark">Safety passport</h3>
      <ul className="mt-1 space-y-1">
        {checks.map((c) => (
          <li key={c.rule} className={c.status === "passed" ? "" : "font-medium text-chilli"}>
            <span aria-hidden>{c.status === "passed" ? "✓" : "!"}</span>{" "}
            <span className="font-medium">{RULES[c.rule] ?? c.rule}:</span> {c.message}
          </li>
        ))}
      </ul>
      {note && <p className="mt-2 text-soft">{note}</p>}
    </section>
  );
}

export function Lines({ items, total }: { items: Line[]; total: number }) {
  return (
    <table className="w-full text-sm">
      <tbody>
        {items.map((item) => (
          <tr key={item.dish_id}>
            <td className="py-1 pr-2">{item.quantity} × {item.name}</td>
            <td className="text-right tabular-nums">{money(item.unit_price * item.quantity)}</td>
          </tr>
        ))}
        <tr className="border-t border-line font-semibold">
          <td className="py-2">Total</td>
          <td className="text-right tabular-nums">{money(total)}</td>
        </tr>
      </tbody>
    </table>
  );
}

export function CartCard({ cart, title }: { cart: Cart; title: string }) {
  if (!cart.items.length) return <p className="card p-4 text-sm text-soft">Your cart is empty.</p>;
  return (
    <section className="card space-y-3 p-4">
      <div>
        <h2 className="font-semibold">{title}</h2>
        <p className="text-sm text-soft">
          {cart.restaurant?.name} · about {cart.eta_minutes} min · to {cart.delivery_address}
        </p>
      </div>
      <Lines items={cart.items} total={cart.total} />
      <SafetyPassport checks={cart.safety_checks} note={cart.disclaimer} />
    </section>
  );
}

const STAGES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"];
const STAGE_NAMES: Record<string, string> = {
  PLACED: "Placed", ACCEPTED: "Accepted", PREPARING: "Preparing", OUT_FOR_DELIVERY: "On the way",
  DELIVERED: "Delivered", CANCELLED: "Cancelled",
};
const isFinal = (status: string) => status === "DELIVERED" || status === "CANCELLED";

/** An order that keeps itself up to date while it is on its way. */
export function OrderCard({ initial }: { initial: Order }) {
  const toast = useToast();
  const [order, setOrder] = useState(initial);
  const [error, setError] = useState("");
  const [asking, setAsking] = useState(false);
  const active = !isFinal(order.status);

  useEffect(() => {
    if (!active) return;
    const controller = new AbortController();
    (async () => {
      while (!controller.signal.aborted) {
        try {
          await stream("GET", `/api/orders/${initial.order_id}/events`, undefined, controller.signal, (_, data) =>
            setOrder(data),
          );
        } catch {
          // Reconnect below. The first event always holds the current status.
        }
        await new Promise((resolve) => setTimeout(resolve, 3000));
      }
    })();
    return () => controller.abort();
  }, [initial.order_id, active]);

  async function cancel() {
    setAsking(false);
    try {
      setOrder(await api<Order>("POST", `/api/orders/${order.order_id}/cancel`));
      toast("Order cancelled.");
    } catch (e) {
      setError(messageOf(e));
    }
  }

  const reached = STAGES.indexOf(order.status);
  return (
    <article className="card space-y-3 p-4">
      <div className="flex justify-between gap-4">
        <div>
          <h2 className="font-semibold">{order.restaurant_name}</h2>
          <p className="text-sm text-soft">
            {new Date(order.placed_at).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" })} · estimated{" "}
            {order.eta_minutes} min · to {order.delivery_address}
          </p>
        </div>
        <p role="status" className="font-semibold whitespace-nowrap text-leaf">{STAGE_NAMES[order.status]}</p>
      </div>
      {order.status !== "CANCELLED" && (
        <ol className="grid grid-cols-5 gap-1 text-xs" aria-label="Progress">
          {STAGES.map((stage, i) => (
            <li key={stage} aria-current={i === reached ? "step" : undefined}
              className={`border-t-4 pt-1 ${i <= reached ? "border-leaf" : "border-line text-soft"}`}>
              {STAGE_NAMES[stage]}
            </li>
          ))}
        </ol>
      )}
      <Lines items={order.items} total={order.total} />
      <details className="text-sm">
        <summary className="cursor-pointer text-leaf">Trust record</summary>
        <div className="mt-2 space-y-2">
          <SafetyPassport checks={order.safety_checks} />
          <ul className="text-soft">
            {order.history.map((h) => (
              <li key={h.status + h.at}>{new Date(h.at).toLocaleTimeString("en-IN")}: {STAGE_NAMES[h.status]}</li>
            ))}
          </ul>
          <p className="break-all text-soft">Order {order.order_id}. Delivery is simulated.</p>
        </div>
      </details>
      {error && <p role="alert" className="text-sm text-chilli">{error}</p>}
      {order.can_cancel &&
        (asking ? (
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span>Cancel this order?</span>
            <button className="btn-plain" onClick={cancel}>Yes, cancel it</button>
            <button className="btn-plain" onClick={() => setAsking(false)}>Keep it</button>
          </div>
        ) : (
          <button className="btn-plain" onClick={() => setAsking(true)}>Cancel order</button>
        ))}
    </article>
  );
}

export function DishList({ dishes, onAdd }: { dishes: Dish[]; onAdd?: (dish: Dish) => Promise<void> }) {
  return <ul className="divide-y divide-line">{dishes.map((d) => <DishRow key={d.dish_id} dish={d} onAdd={onAdd} />)}</ul>;
}

/** The verified facts behind a reply: always tool results, never model text. */
export function ReplyCards({ cards }: { cards: Cards }) {
  if (cards.order) return <OrderCard initial={cards.order} />;
  if (cards.preview) return <CartCard cart={cards.preview} title="Order preview" />;
  if (cards.cart) return <CartCard cart={cards.cart} title="Your cart" />;
  if (cards.menu)
    return (
      <section className="card max-h-96 overflow-y-auto px-4 pt-3">
        <h2 className="font-semibold">{cards.menu.restaurant.name}</h2>
        <DishList dishes={cards.menu.dishes} />
      </section>
    );
  if (!cards.dishes?.restaurants.length) return null;
  return (
    <div className="space-y-3">
      {cards.dishes.restaurants.map((r) => (
        <section key={r.restaurant_id} className="card px-4 pt-3">
          <h2 className="font-semibold">{r.name} <span className="text-sm font-normal text-soft">{r.cuisine}</span></h2>
          <DishList dishes={r.dishes} />
        </section>
      ))}
      {cards.dishes.disclaimer && <p className="text-sm text-soft">{cards.dishes.disclaimer}</p>}
    </div>
  );
}
