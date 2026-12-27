"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { OrderCard } from "@/components/cards";
import { Icon } from "@/components/icons";
import { api, messageOf, type Order } from "@/lib/api";

export default function Orders() {
  const [orders, setOrders] = useState<Order[] | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    api<Order[]>("GET", "/api/orders").then(setOrders).catch((e) => setError(messageOf(e)));
  }, []);
  return (
    <div className="mx-auto max-w-2xl space-y-4 px-4 py-6">
      <h1 className="text-2xl font-bold">Orders</h1>
      {error && <p role="alert" className="text-chilli">{error}</p>}
      {!orders && !error && <p role="status" className="text-soft">Loading…</p>}
      {orders?.length === 0 && (
        <div className="card flex flex-col items-center gap-4 px-4 py-12 text-center">
          <span className="grid size-14 place-items-center rounded-full bg-mint text-leaf"><Icon name="receipt" className="size-7" /></span>
          <p className="font-medium">You have not ordered anything yet.</p>
          <Link className="btn-main" href="/">Ask Genie</Link>
        </div>
      )}
      {orders?.map((o) => <OrderCard key={o.order_id} initial={o} />)}
    </div>
  );
}
