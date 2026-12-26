"use client";

import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, saveToken, savedToken, type Cart, type Profile } from "@/lib/api";

type Session = {
  ready: boolean;
  profile: Profile | null;
  cart: Cart | null;
  setCart: (cart: Cart) => void;
  setProfile: (profile: Profile) => void;
  refreshCart: () => Promise<void>;
  signIn: (token: string) => Promise<void>;
  signOut: () => void;
};

const Context = createContext<Session | null>(null);
export const useSession = () => useContext(Context)!;

export function SessionProvider({ children }: { children: ReactNode }) {
  const [ready, setReady] = useState(false);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [cart, setCart] = useState<Cart | null>(null);

  const refreshCart = useCallback(async () => setCart(await api<Cart>("GET", "/api/cart")), []);

  const signOut = useCallback(() => {
    saveToken(null);
    sessionStorage.removeItem("twiggy-conversation");
    setProfile(null);
    setCart(null);
  }, []);

  const load = useCallback(async () => {
    setProfile(await api<Profile>("GET", "/api/me"));
    await refreshCart();
  }, [refreshCart]);

  const signIn = useCallback(async (token: string) => {
    saveToken(token);
    await load();
  }, [load]);

  useEffect(() => {
    window.addEventListener("twiggy-logout", signOut);
    if (savedToken()) load().catch(() => undefined).finally(() => setReady(true));
    else setReady(true);
    return () => window.removeEventListener("twiggy-logout", signOut);
  }, [load, signOut]);

  return (
    <Context.Provider value={{ ready, profile, cart, setCart, setProfile, refreshCart, signIn, signOut }}>
      {children}
    </Context.Provider>
  );
}
