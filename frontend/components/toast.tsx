"use client";

import { createContext, useCallback, useContext, useRef, useState, type ReactNode } from "react";
import { Icon } from "./icons";

const SHOWN_FOR = 5000;
const Context = createContext<(message: string) => void>(() => undefined);

/** Shows a short message that something worked. Problems stay on the page, next to their cause. */
export const useToast = () => useContext(Context);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<{ id: number; message: string }[]>([]);
  const next = useRef(0);
  const close = useCallback((id: number) => setToasts((list) => list.filter((t) => t.id !== id)), []);
  const show = useCallback((message: string) => {
    const id = next.current++;
    // The same message again replaces the first, and only the newest three stay.
    setToasts((list) => [...list.filter((t) => t.message !== message), { id, message }].slice(-3));
    setTimeout(() => close(id), SHOWN_FOR);
  }, [close]);

  return (
    <Context.Provider value={show}>
      {children}
      {/* Always on the page, so screen readers announce what is added to it. */}
      <div aria-live="polite" className="pointer-events-none fixed inset-x-4 top-16 z-50 flex flex-col items-center gap-2 sm:right-6 sm:left-auto sm:items-end">
        {toasts.map((t) => (
          <div key={t.id} className="toast pointer-events-auto flex w-full max-w-sm items-center gap-3 rounded-xl bg-leaf-dark py-2 pr-2 pl-4 text-sm text-white shadow-lg">
            <span className="grid size-6 shrink-0 place-items-center rounded-full bg-white text-leaf"><Icon name="check" className="size-4" /></span>
            <p className="min-w-0 flex-1 py-1">{t.message}</p>
            <button type="button" aria-label="Close message" onClick={() => close(t.id)}
              className="grid size-9 shrink-0 place-items-center rounded-lg hover:bg-white/15 focus-visible:outline-white">
              <Icon name="close" className="size-4" />
            </button>
          </div>
        ))}
      </div>
    </Context.Provider>
  );
}
