/**
 * Authentication and session types mirroring Phase 10 Section 19.
 */

export type UserRole = "LEARNER" | "ARTISAN" | "CURATOR" | "ADMIN" | "SERVICE";

export interface RegisterRequest {
  email: string;
  username: string;
  password: string;
  role?: UserRole;
}

export interface LoginRequest {
  username_or_email: string;
  password: string;
}

export interface RefreshTokenRequest {
  refresh_token: string;
}

export interface LogoutRequest {
  refresh_token?: string | null;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  expires_at: number;
  scopes: string[];
}

export interface UserProfile {
  id: string;
  email: string;
  username: string;
  role: UserRole;
  is_active: boolean;
  created_at: string;
}

export interface LogoutResponse {
  status: string;
}

export interface GoogleAuthUrlResponse {
  url: string;
}

export interface GoogleAuthRequest {
  code?: string;
  credential?: string;
  redirect_uri?: string;
}
