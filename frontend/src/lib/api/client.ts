import { env } from "@/lib/env";
import type { ApiErrorBody } from "@/lib/api/types";

export interface FieldIssue {
  field: string;
  message: string;
}

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly code: string,
    message: string,
    /** Rule problems (string[]) or validation issues ({field, message}[]) from the backend. */
    public readonly details: unknown = undefined,
  ) {
    super(message);
    this.name = "ApiError";
  }

  get isAuthError() {
    return this.status === 401;
  }

  /** Human-readable problems from a publish checklist / rule violation. */
  get problems(): string[] {
    return Array.isArray(this.details) ? this.details.filter((d): d is string => typeof d === "string") : [];
  }

  /** Field-level validation errors keyed by field name (e.g. "title"). */
  get fieldErrors(): Record<string, string> {
    if (!Array.isArray(this.details)) return {};
    const out: Record<string, string> = {};
    for (const d of this.details) {
      if (d && typeof d === "object" && "field" in d && "message" in d) {
        const issue = d as FieldIssue;
        const name = issue.field.split(".").pop() || issue.field;
        out[name] ??= issue.message.replace(/^Value error, /, "");
      }
    }
    return out;
  }
}

interface ApiFetchOptions extends Omit<RequestInit, "headers"> {
  /** Supabase access token. Required for every protected endpoint. */
  token?: string | null;
  headers?: Record<string, string>;
}

/**
 * Typed fetch wrapper for the FastAPI backend.
 * - Attaches `Authorization: Bearer <token>`.
 * - Converts the backend's `{error: {code, message}}` envelope into ApiError.
 * - Converts network failures (backend down / CORS) into ApiError("network_error").
 */
export async function apiFetch<T>(path: string, options: ApiFetchOptions = {}): Promise<T> {
  const { token, headers, ...init } = options;

  let response: Response;
  try {
    response = await fetch(`${env.apiUrl}${path}`, {
      ...init,
      headers: {
        Accept: "application/json",
        // JSON bodies are strings; FormData sets its own multipart boundary header.
        ...(typeof init.body === "string" ? { "Content-Type": "application/json" } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...headers,
      },
      cache: "no-store",
    });
  } catch {
    throw new ApiError(0, "network_error", "Cannot reach the auction server. Is the backend running?");
  }

  if (response.ok) {
    return (response.status === 204 ? undefined : await response.json()) as T;
  }

  let code = "http_error";
  let message = `Request failed (${response.status})`;
  let details: unknown;
  try {
    const body = (await response.json()) as ApiErrorBody;
    code = body.error?.code ?? code;
    message = body.error?.message ?? message;
    details = body.error?.details;
  } catch {
    // Non-JSON error body (e.g. a proxy error page); keep the generic message.
  }
  throw new ApiError(response.status, code, message, details);
}
