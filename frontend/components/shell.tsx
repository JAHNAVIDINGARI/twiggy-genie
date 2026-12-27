"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { Login } from "./login";
import { useSession } from "./session";

const LINKS = [
  ["/", "Genie"],
  ["/search", "Search"],
  ["/plan", "Plan"],
  ["/group", "Group"],
  ["/cart", "Cart"],
  ["/orders", "Orders"],
  ["/profile", "Profile"],
  ["/connect", "Connect"],
] as const;

export function Shell({ children }: { children: ReactNode }) {
  const { ready, profile, cart, signOut } = useSession();
  const path = usePathname();
  if (path === "/quality" || path === "/admin") return <main>{children}</main>; // No account needed.
  if (!ready) return <p className="p-8 text-soft" role="status">Loading…</p>;
  if (!profile) return <Login />;
  const count = cart?.items.reduce((sum, item) => sum + item.quantity, 0) ?? 0;
  return (
    <div className="flex h-dvh flex-col">
      <header className="border-b border-line bg-card">
        <div className="mx-auto flex max-w-5xl items-center gap-x-6 px-4">
          <span className="hidden py-3 text-lg font-bold text-leaf sm:block">Twiggy Genie</span>
          <nav aria-label="Main" className="flex flex-1 overflow-x-auto">
            {LINKS.map(([href, name]) => (
              <Link
                key={href}
                href={href}
                aria-current={path === href ? "page" : undefined}
                className={`border-b-2 px-3 py-3 text-sm font-medium whitespace-nowrap ${
                  path === href ? "border-leaf text-leaf" : "border-transparent text-soft hover:text-ink"
                }`}
              >
                {name}
                {href === "/cart" && count > 0 && ` (${count})`}
              </Link>
            ))}
          </nav>
          <button className="hidden text-sm text-soft hover:text-ink sm:block" onClick={signOut}>
            Log out
          </button>
        </div>
      </header>
      <main className="min-h-0 flex-1 overflow-y-auto">{children}</main>
    </div>
  );
}
