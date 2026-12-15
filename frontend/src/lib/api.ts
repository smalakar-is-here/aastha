import type {
  ApiErrorBody,
  AuthResponse,
  LoginPayload,
  RegisterPayload,
  User,
  VerifierCheckResponse,
} from "@/types/auth";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8080/api/v1";

export class ApiClientError extends Error {
  status: number;
  fieldErrors: Record<string, string> | null;

  constructor(
    status: number,
    message: string,
    fieldErrors: Record<string, string> | null = null
  ) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.fieldErrors = fieldErrors;
  }
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  token?: string | null
): Promise<T> {
  const headers = new Headers(options.headers);
  if (!headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      headers,
    });
  } catch {
    throw new ApiClientError(
      0,
      "Unable to reach the Aastha server. Please make sure the backend is running."
    );
  }

  const text = await response.text();
  const data = text ? (JSON.parse(text) as unknown) : null;

  if (!response.ok) {
    const err = (data ?? {}) as ApiErrorBody;
    throw new ApiClientError(
      response.status,
      err.message || "Something went wrong. Please try again.",
      err.fieldErrors ?? null
    );
  }

  return data as T;
}

export function registerUser(payload: RegisterPayload): Promise<AuthResponse> {
  return request<AuthResponse>("/auth/register", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function loginUser(payload: LoginPayload): Promise<AuthResponse> {
  return request<AuthResponse>("/auth/login", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchCurrentUser(token: string): Promise<User> {
  return request<User>("/auth/me", { method: "GET" }, token);
}

export function checkVerifierAccess(
  token: string
): Promise<VerifierCheckResponse> {
  return request<VerifierCheckResponse>(
    "/auth/verifier-check",
    { method: "GET" },
    token
  );
}