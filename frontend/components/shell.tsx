"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { Icon, Logo } from "./icons";
import { Login } from "./login";
import { useSession } from "./session";

const LINKS = [
  ["/", "Genie", "chat"],
  ["/search", "Search", "search"],
  ["/plan", "Plan", "calendar"],
  ["/group", "Group", "people"],
  ["/cart", "Cart", "bag"],
  ["/orders", "Orders", "receipt"],
  ["/profile", "Profile", "person"],
  ["/connect", "Connect", "plug"],
] as const;

export function Shell({ children }: { children: ReactNode }) {
  const { ready, profile, cart, signOut } = useSession();
  const path = usePathname();
  if (path === "/quality" || path === "/admin") return <main>{children}</main>; // No account needed.
  if (path === "/reset") return children; // Opened from an email, whoever is logged in.
  if (!ready)
    return (
      <div className="grid min-h-dvh place-items-center text-leaf">
        <p role="status" className="flex animate-pulse items-center gap-2 font-semibold motion-reduce:animate-none"><Logo /> Loading…</p>
      </div>
    );
  if (!profile) return <Login />;
  const count = cart?.items.reduce((sum, item) => sum + item.quantity, 0) ?? 0;
  return (
    <div className="flex h-dvh flex-col">
      <header className="border-b border-line bg-card">
        <div className="mx-auto flex max-w-6xl items-center gap-x-6 sm:px-4">
          <span className="hidden items-center gap-2 text-lg font-bold whitespace-nowrap text-leaf lg:flex"><Logo /> Twiggy Genie</span>
          <nav aria-label="Main" className="flex flex-1 overflow-x-auto">
            {LINKS.map(([href, name, icon]) => (
              <Link
                key={href}
                href={href}
                aria-current={path === href ? "page" : undefined}
                className={`flex min-w-16 flex-1 flex-col items-center gap-1 border-b-2 px-2 py-2 text-xs font-medium whitespace-nowrap sm:min-w-0 sm:flex-none sm:flex-row sm:gap-1.5 sm:px-3 sm:py-4 sm:text-sm ${
                  path === href ? "border-leaf text-leaf" : "border-transparent text-soft hover:text-ink"
                }`}
              >
                <Icon name={icon} className="size-5 sm:size-4" />
                <span>{name}{href === "/cart" && count > 0 && ` (${count})`}</span>
              </Link>
            ))}
          </nav>
          <button className="hidden items-center gap-1.5 text-sm whitespace-nowrap text-soft hover:text-ink md:flex" onClick={signOut}>
            <Icon name="logout" className="size-4" /> Log out
          </button>
        </div>
      </header>
      <main className="min-h-0 flex-1 overflow-y-auto">{children}</main>
    </div>
  );
}
