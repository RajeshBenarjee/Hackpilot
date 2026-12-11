/** A tiny fake of the HackPilot API for component tests. */
export interface Call {
  method: string;
  path: string;
  query: URLSearchParams;
  body: unknown;
}

type Reply = { status?: number; json?: unknown } | unknown;
type Handler = (call: Call) => Reply | Promise<Reply>;

const routes = new Map<string, Handler>();
export const calls: Call[] = [];

/** Registers replies by "METHOD /path" (path without the /api prefix). */
export function mockApi(table: Record<string, Handler | Reply>): void {
  for (const [key, value] of Object.entries(table)) {
    routes.set(key, typeof value === "function" ? (value as Handler) : () => value);
  }
}

/** A reply with a status other than 200. */
export function status(code: number, detail = "Something went wrong"): { status: number; json: unknown } {
  return { status: code, json: { detail } };
}

export function resetApi(): void {
  routes.clear();
  calls.length = 0;
}

function isStatusReply(r: Reply): r is { status: number; json?: unknown } {
  return typeof r === "object" && r !== null && "status" in r && typeof (r as { status: unknown }).status === "number" && Object.keys(r).every((k) => k === "status" || k === "json");
}

export async function dispatch(input: RequestInfo | URL, init?: RequestInit): Promise<Response> {
  const request = input instanceof Request ? input : new Request(input, init);
  const url = new URL(request.url);
  const path = url.pathname.replace(/^\/api/, "");
  const text = request.method === "GET" ? "" : await request.text();
  const call: Call = { method: request.method, path, query: url.searchParams, body: parse(text, request.headers.get("content-type")) };
  calls.push(call);
  const handler = routes.get(`${request.method} ${path}`);
  if (!handler) return json(404, { detail: `No mock for ${request.method} ${path}` });
  const reply = await handler(call);
  return isStatusReply(reply) ? json(reply.status, reply.json ?? null) : json(200, reply);
}

function json(code: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status: code, headers: { "content-type": "application/json" } });
}

function parse(text: string, type: string | null): unknown {
  if (!text) return undefined;
  return type?.includes("json") ? JSON.parse(text) : text;
}
