const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8001";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

let accessToken: string | null = null;

export function setAccessToken(token: string | null): void {
  accessToken = token;
}

export function getAccessToken(): string | null {
  return accessToken;
}

type RequestOptions = Omit<RequestInit, "body"> & { body?: unknown; skipAuth?: boolean };

/**
 * Attaches the in-memory access token, sends the HttpOnly refresh cookie
 * (credentials: "include"), and retries once via /auth/refresh on a 401 -
 * mirrors the flow in AGENTIC_RAG_DESIGN.md §12.1.
 */
async function request<T>(path: string, options: RequestOptions = {}, isRetry = false): Promise<T> {
  const headers = new Headers(options.headers);
  headers.set("Content-Type", "application/json");
  if (accessToken && !options.skipAuth) {
    headers.set("Authorization", `Bearer ${accessToken}`);
  }

  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
    credentials: "include",
    body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
  });

  if (res.status === 401 && !isRetry && !options.skipAuth) {
    const refreshed = await tryRefresh();
    if (refreshed) {
      return request<T>(path, options, true);
    }
  }

  if (!res.ok) {
    const detail = await res.json().catch(() => ({ detail: res.statusText }));
    throw new ApiError(res.status, detail.detail ?? "Request failed");
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return res.json() as Promise<T>;
}

async function tryRefresh(): Promise<boolean> {
  try {
    const data = await request<{ access_token: string }>(
      "/api/v1/auth/refresh",
      { method: "POST", skipAuth: true },
      true
    );
    setAccessToken(data.access_token);
    return true;
  } catch {
    setAccessToken(null);
    return false;
  }
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  expires_in_minutes: number;
}

export const authApi = {
  login: (email: string, password: string) =>
    request<LoginResponse>("/api/v1/auth/login", {
      method: "POST",
      body: { email, password },
      skipAuth: true,
    }),
  refresh: () => tryRefresh(),
  logout: () => request<void>("/api/v1/auth/logout", { method: "POST" }),
};

// --- Sources (§12.2: POST/GET /sources, POST /sources/{id}/approve, DELETE /sources/{id}) ---

export type SourceStatus = "pending" | "processing" | "ready" | "failed" | "rejected";

export interface Source {
  id: string;
  owner: string;
  repo: string;
  ref: string;
  commit_sha: string | null;
  status: SourceStatus;
  allowed_roles: string[];
  error_message: string | null;
  files_indexed: number;
  chunks_indexed: number;
  created_at: string;
  updated_at: string;
}

export const sourcesApi = {
  list: () => request<Source[]>("/api/v1/sources"),
  create: (owner: string, repo: string, ref: string, allowedRoles: string[]) =>
    request<Source>("/api/v1/sources", {
      method: "POST",
      body: { owner, repo, ref, allowed_roles: allowedRoles },
    }),
  approve: (id: string) => request<Source>(`/api/v1/sources/${id}/approve`, { method: "POST" }),
  remove: (id: string) => request<void>(`/api/v1/sources/${id}`, { method: "DELETE" }),
};

// --- Chat (§12.2: POST /chat (SSE), POST /chat/{run_id}/decision) ---

export interface EvidenceItem {
  id: string;
  type: "KB" | "WEB";
  title: string;
  url: string | null;
  snippet: string;
  score: number;
}

export interface ChatResponse {
  answer: string;
  source_used: "KB" | "WEB" | "BOTH" | "NONE";
  confidence: number | null;
  groundedness: number | null;
  band: "high" | "medium" | "low" | null;
  evidence: EvidenceItem[];
  claims: Record<string, unknown>[];
  review_status: string;
  usage: { input_tokens: number; output_tokens: number; models: string[] } | null;
  trace_id: string;
}

export type ChatStreamEvent =
  | { event: "evidence"; data: { evidence: EvidenceItem[] } }
  | { event: "status"; data: { message: string } }
  | { event: "approval_required"; data: { run_id: string; proposed_query: string } }
  | { event: "pending_review"; data: { run_id: string; review_item_id: string } }
  | { event: "done"; data: ChatResponse }
  | { event: "error"; data: { detail: string } };

/**
 * The backend streams `text/event-stream` (event: name\ndata: json\n\n).
 * EventSource can't be used here (no custom Authorization header support,
 * and this is a POST) - this parses the same wire format manually over a
 * fetch() ReadableStream.
 */
async function streamSSE(
  path: string,
  body: unknown,
  onEvent: (e: ChatStreamEvent) => void
): Promise<void> {
  const send = () => {
    const headers = new Headers({ "Content-Type": "application/json" });
    if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);
    return fetch(`${API_BASE_URL}${path}`, {
      method: "POST",
      headers,
      credentials: "include",
      body: JSON.stringify(body),
    });
  };

  let res = await send();
  // The access token is short-lived: renew it once and retry, as request() does.
  if (res.status === 401 && (await tryRefresh())) {
    res = await send();
  }

  if (!res.ok || !res.body) {
    const detail = await res.json().catch(() => ({ detail: res.statusText }));
    throw new ApiError(res.status, detail.detail ?? "Request failed");
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    let boundary = buffer.indexOf("\n\n");
    while (boundary !== -1) {
      const chunk = buffer.slice(0, boundary);
      buffer = buffer.slice(boundary + 2);

      const eventLine = chunk.split("\n").find((l) => l.startsWith("event: "));
      const dataLine = chunk.split("\n").find((l) => l.startsWith("data: "));
      if (eventLine && dataLine) {
        const event = eventLine.slice("event: ".length).trim();
        const data = JSON.parse(dataLine.slice("data: ".length));
        onEvent({ event, data } as ChatStreamEvent);
      }
      boundary = buffer.indexOf("\n\n");
    }
  }
}

export const chatApi = {
  ask: (question: string, sourceIds: string[], onEvent: (e: ChatStreamEvent) => void) =>
    streamSSE("/api/v1/chat", { question, source_ids: sourceIds }, onEvent),
  decide: (runId: string, approved: boolean, onEvent: (e: ChatStreamEvent) => void) =>
    streamSSE(`/api/v1/chat/${runId}/decision`, { approved }, onEvent),
};

// --- Reviews (§12.2: GET /reviews, GET/POST /reviews/{id}) ---

export interface ReviewItem {
  id: string;
  thread_id: string;
  question: string;
  draft_answer: string;
  evidence: Record<string, unknown>[];
  confidence: number | null;
  groundedness: number | null;
  reason: string;
  status: "pending" | "approved" | "edited" | "rejected";
  final_answer: string | null;
  created_at: string;
}

export const reviewsApi = {
  list: () => request<ReviewItem[]>("/api/v1/reviews"),
  get: (id: string) => request<ReviewItem>(`/api/v1/reviews/${id}`),
  decide: (id: string, decision: "approved" | "edited" | "rejected", finalAnswer?: string) =>
    request<ReviewItem>(`/api/v1/reviews/${id}/decision`, {
      method: "POST",
      body: { decision, final_answer: finalAnswer ?? null },
    }),
};

// --- Usage (§12.2: GET /usage/me, GET /usage/summary) ---

export interface MyUsage {
  calls: number;
  input_tokens: number;
  output_tokens: number;
  cached_tokens: number;
  estimated_cost: number;
  period_days: number;
  budget_level: "ok" | "warn" | "blocked";
  daily_used: number;
  daily_limit: number;
  monthly_used: number;
  monthly_limit: number;
}

export interface UsageSummary {
  period_days: number;
  total_calls: number;
  cache_hit_rate: number;
  latency_p50_ms: number | null;
  latency_p95_ms: number | null;
  by_model: { model: string; calls: number; tokens: number }[];
  by_node: { node: string; calls: number; tokens: number }[];
  by_user: { user_id: string; calls: number; tokens: number }[];
}

export const usageApi = {
  me: () => request<MyUsage>("/api/v1/usage/me"),
  summary: () => request<UsageSummary>("/api/v1/usage/summary"),
};
