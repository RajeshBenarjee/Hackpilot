import createClient from "openapi-fetch";
import type { components, paths } from "./schema";

/** Where the API lives: "/api" (Vite proxy in dev) or VITE_API_BASE for a deployed API. */
export const API_BASE: string = import.meta.env.VITE_API_BASE ?? "/api";

export const api = createClient<paths>({ baseUrl: API_BASE, credentials: "include" });

export type Schemas = components["schemas"];

export class ApiError extends Error {
  readonly status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

function detail(error: unknown, status: number): string {
  if (error && typeof error === "object" && "detail" in error) {
    const d = (error as { detail: unknown }).detail;
    if (typeof d === "string") return d;
    if (Array.isArray(d)) return d.map((x) => (x as { msg?: string }).msg ?? "").join("; ");
  }
  if (status === 0) return "The server did not answer. Is it running?";
  return `Request failed (${status})`;
}

/** Unwraps an openapi-fetch result: the data, or an ApiError with FastAPI's detail. */
export async function unwrap<T>(
  call: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  let result: { data?: T; error?: unknown; response: Response };
  try {
    result = await call;
  } catch {
    throw new ApiError(0, detail(undefined, 0));
  }
  if (result.error !== undefined || !result.response.ok) {
    throw new ApiError(result.response.status, detail(result.error, result.response.status));
  }
  return result.data as T;
}
