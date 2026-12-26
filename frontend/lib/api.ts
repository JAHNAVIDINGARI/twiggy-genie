export const API = (process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

export type Check = { rule: string; status: string; reason_code: string; message: string };
export type Dish = {
  dish_id: string;
  name: string;
  restaurant_id: string;
  restaurant_name: string;
  veg_type: "veg" | "egg" | "nonveg";
  spice_level: number;
  allergens: string[];
  price: number;
  rating: number | null;
  eta_minutes?: number;
  reasons?: string[];
};
export type Restaurant = {
  restaurant_id: string;
  name: string;
  cuisine: string;
  rating: number | null;
  is_open: boolean;
  dishes: Dish[];
};
export type SearchResult = {
  city: string;
  restaurants: Restaurant[];
  message: string | null;
  excluded_counts: Record<string, number>;
  disclaimer: string | null;
};
export type Menu = {
  restaurant: Restaurant;
  dishes: Dish[];
  unsuitable_dishes: { dish_id: string; name: string; price: number; reason: string }[];
  message: string | null;
  disclaimer: string | null;
};
export type Line = { dish_id: string; name: string; quantity: number; unit_price: number; line_total?: number };
export type Cart = {
  items: Line[];
  total: number;
  restaurant: { restaurant_id: string; name: string } | null;
  eta_minutes?: number;
  delivery_address?: string;
  safety_checks?: Check[];
  disclaimer?: string;
};
export type Preview = Cart & { confirmation_id?: string; expires_at: string; requires_second_confirmation: boolean };
export type Order = {
  order_id: string;
  status: string;
  restaurant_name: string;
  items: Line[];
  total: number;
  eta_minutes: number;
  delivery_address: string;
  placed_at: string;
  can_cancel: boolean;
  history: { status: string; at: string }[];
  safety_checks: Check[];
};
export type Profile = {
  user_id: string;
  email: string;
  is_evaluation: boolean;
  name: string | null;
  diet: string | null;
  allergens: string[];
  city: string | null;
  address: string | null;
  budget: number | null;
  preferred_cuisines: string[];
  preferred_spice: number | null;
};
export type Step = {
  kind: "model" | "tool" | "check";
  label: string;
  status: "ok" | "refused" | "error";
  tool?: string;
  arguments?: Record<string, unknown>;
  duration_ms?: number;
  tokens?: number;
  note?: string;
  checks?: Check[];
};
export type Cards = { dishes?: SearchResult; menu?: Menu; cart?: Cart; preview?: Preview; order?: Order };
export type Pending = { id: string; tool: string; prompt: string; expires_at: string | null; second: boolean | null };
export type Usage = { mode: string; model: string | null; tool_calls: number; duration_ms: number; cost_usd: number | null };
export type ChatMessage = { role: "user" | "assistant"; content: string; cards?: Cards; trace?: Step[]; usage?: Usage | null };

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string) {
    super(message);
  }
}

const KEY = "twiggy-token";
export const savedToken = () => (typeof window === "undefined" ? null : localStorage.getItem(KEY));
export const saveToken = (token: string | null) =>
  token ? localStorage.setItem(KEY, token) : localStorage.removeItem(KEY);

async function send(method: string, path: string, body?: unknown, signal?: AbortSignal): Promise<Response> {
  const headers: Record<string, string> = {};
  const token = savedToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  let response: Response;
  try {
    response = await fetch(API + path, {
      method, headers, signal, body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new ApiError(0, "OFFLINE", "Cannot reach Twiggy. Check your connection and try again.");
  }
  if (!response.ok) {
    const data = await response.json().catch(() => null);
    if (response.status === 401 && token) window.dispatchEvent(new Event("twiggy-logout"));
    throw new ApiError(response.status, data?.error?.code ?? "ERROR", data?.error?.message ?? "Something went wrong.");
  }
  return response;
}

export async function api<T>(method: string, path: string, body?: unknown): Promise<T> {
  const response = await send(method, path, body);
  return (response.status === 204 ? undefined : await response.json()) as T;
}

/** Read server-sent events. EventSource cannot send the login header, so this uses fetch. */
export async function stream(
  method: string, path: string, body: unknown, signal: AbortSignal | undefined,
  onEvent: (event: string, data: any) => void,
) {
  const response = await send(method, path, body, signal);
  const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) return;
    buffer += value;
    const parts = buffer.split("\n\n");
    buffer = parts.pop()!;
    for (const part of parts) {
      let event = "message";
      let data = "";
      for (const line of part.split("\n")) {
        if (line.startsWith("event: ")) event = line.slice(7);
        if (line.startsWith("data: ")) data += line.slice(6);
      }
      if (data) onEvent(event, JSON.parse(data));
    }
  }
}

export const money = (value: number) => `₹${value.toLocaleString("en-IN")}`;
export const messageOf = (error: unknown) => (error instanceof Error ? error.message : "Something went wrong.");
