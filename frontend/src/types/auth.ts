export type Role = "DONOR" | "FUNDRAISER" | "VERIFIER" | "AUDITOR";

export interface User {
  id: string;
  fullName: string;
  email: string;
  phone: string | null;
  role: Role;
  verifiedAccount: boolean;
  createdAt: string;
}

export interface AuthResponse {
  accessToken: string;
  tokenType: string;
  expiresInMs: number;
  user: User;
}

export interface RegisterPayload {
  fullName: string;
  email: string;
  password: string;
  phone: string | null;
  role: "DONOR" | "FUNDRAISER";
}

export interface LoginPayload {
  email: string;
  password: string;
}

export interface ApiErrorBody {
  status?: number;
  error?: string;
  message?: string;
  fieldErrors?: Record<string, string> | null;
  timestamp?: string;
}

export interface VerifierCheckResponse {
  status: string;
  verifier: string;
  message: string;
}