"use client";

import { useEffect, useState } from "react";
import { OrderCard } from "@/components/cards";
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
      {orders?.length === 0 && <p className="text-soft">You have not ordered anything yet.</p>}
      {orders?.map((o) => <OrderCard key={o.order_id} initial={o} />)}
    </div>
  );
}
