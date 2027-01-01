/**
 * Presentation-layer session and token state management for Kaivinai.
 *
 * Invariant (Phase 11 Section 1.3 & Phase 12):
 * - Presentation state is for UX flow only; it is NOT a security boundary.
 * - Authoritative authorization and consent verification are enforced server-side by FastAPI.
 * - Stores presentation tokens safely without exposing infrastructure or database credentials.
 */

import { apiClient, KaivinaiAPIError } from "./api";
import { TokenResponse, UserProfile, UserRole } from "./types";

const ACCESS_TOKEN_KEY = "kaivinai_access_token";
const REFRESH_TOKEN_KEY = "kaivinai_refresh_token";
const USER_PROFILE_KEY = "kaivinai_user_profile";

export interface SessionState {
  token: string | null;
  refreshToken: string | null;
  user: UserProfile | null;
  isAuthenticated: boolean;
}

type AuthListener = (session: SessionState) => void;

class SessionManager {
  private listeners: Set<AuthListener> = new Set();
  private session: SessionState = {
    token: null,
    refreshToken: null,
    user: null,
    isAuthenticated: false,
  };

  constructor() {
    this.hydrateFromStorage();
    // Connect token provider to API client
    apiClient.setTokenProvider(() => this.getAccessToken());
  }

  private isClient(): boolean {
    return typeof window !== "undefined" && typeof localStorage !== "undefined";
  }

  private hydrateFromStorage(): void {
    if (!this.isClient()) return;

    try {
      const token = localStorage.getItem(ACCESS_TOKEN_KEY);
      const refreshToken = localStorage.getItem(REFRESH_TOKEN_KEY);
      const rawUser = localStorage.getItem(USER_PROFILE_KEY);
      const user = rawUser ? (JSON.parse(rawUser) as UserProfile) : null;

      this.session = {
        token,
        refreshToken,
        user,
        isAuthenticated: !!token && !!user,
      };
    } catch {
      this.session = {
        token: null,
        refreshToken: null,
        user: null,
        isAuthenticated: false,
      };
    }
  }

  private persistToStorage(): void {
    if (!this.isClient()) return;

    try {
      if (this.session.token) {
        localStorage.setItem(ACCESS_TOKEN_KEY, this.session.token);
      } else {
        localStorage.removeItem(ACCESS_TOKEN_KEY);
      }

      if (this.session.refreshToken) {
        localStorage.setItem(REFRESH_TOKEN_KEY, this.session.refreshToken);
      } else {
        localStorage.removeItem(REFRESH_TOKEN_KEY);
      }

      if (this.session.user) {
        localStorage.setItem(USER_PROFILE_KEY, JSON.stringify(this.session.user));
      } else {
        localStorage.removeItem(USER_PROFILE_KEY);
      }
    } catch {
      // Storage unavailable / quota exceeded
    }
  }

  public getSession(): SessionState {
    return { ...this.session };
  }

  public getAccessToken(): string | null {
    return this.session.token;
  }

  public getUser(): UserProfile | null {
    return this.session.user;
  }

  public isAuthenticated(): boolean {
    return this.session.isAuthenticated;
  }

  public hasRole(role: UserRole): boolean {
    return this.session.user?.role === role;
  }

  public isLearner(): boolean {
    return this.session.user?.role === "LEARNER";
  }

  public isArtisan(): boolean {
    return this.session.user?.role === "ARTISAN";
  }

  public isCurator(): boolean {
    return this.session.user?.role === "CURATOR";
  }

  public isAdmin(): boolean {
    return this.session.user?.role === "ADMIN";
  }

  public setSession(tokenData: TokenResponse, user: UserProfile): void {
    this.session = {
      token: tokenData.access_token,
      refreshToken: tokenData.refresh_token,
      user,
      isAuthenticated: true,
    };
    this.persistToStorage();
    this.notifyListeners();
  }

  public async restoreSession(): Promise<SessionState> {
    if (!this.isClient()) return this.getSession();
    const token = this.getAccessToken();
    if (!token) {
      if (this.session.isAuthenticated) {
        this.clearSession();
      }
      return this.getSession();
    }
    try {
      const user = await apiClient.auth.getMe({ token });
      this.session.user = user;
      this.session.isAuthenticated = true;
      this.persistToStorage();
      this.notifyListeners();
    } catch (err) {
      const isAuthFailure =
        err instanceof KaivinaiAPIError && (err.status === 401 || err.status === 403);
      if (!isAuthFailure) {
        // Backend unreachable or transiently unavailable — preserve cached session
        return this.getSession();
      }
      const refreshToken = this.session.refreshToken;
      if (refreshToken) {
        try {
          const newTokens = await apiClient.auth.refresh({ refresh_token: refreshToken });
          const user = await apiClient.auth.getMe({ token: newTokens.access_token });
          this.setSession(newTokens, user);
        } catch (refreshErr) {
          const isRefreshRejected =
            refreshErr instanceof KaivinaiAPIError &&
            (refreshErr.status === 401 || refreshErr.status === 403);
          if (isRefreshRejected) {
            this.clearSession();
          }
        }
      } else {
        this.clearSession();
      }
    }
    return this.getSession();
  }

  public updateTokens(tokenData: TokenResponse): void {
    this.session = {
      ...this.session,
      token: tokenData.access_token,
      refreshToken: tokenData.refresh_token,
      isAuthenticated: true,
    };
    this.persistToStorage();
    this.notifyListeners();
  }

  public async logout(): Promise<void> {
    const refreshToken = this.session.refreshToken ?? undefined;
    const token = this.session.token ?? undefined;
    try {
      if (token) {
        await apiClient.auth.logout(
          refreshToken ? { refresh_token: refreshToken } : undefined,
          { token }
        );
      }
    } catch {
      // Best-effort token revocation on server; client state is still cleared
    } finally {
      this.clearSession();
    }
  }

  public clearSession(): void {
    this.session = {
      token: null,
      refreshToken: null,
      user: null,
      isAuthenticated: false,
    };
    this.persistToStorage();
    this.notifyListeners();
  }

  public subscribe(listener: AuthListener): () => void {
    this.listeners.add(listener);
    // Emit current state immediately
    listener(this.getSession());
    return () => {
      this.listeners.delete(listener);
    };
  }

  private notifyListeners(): void {
    const current = this.getSession();
    this.listeners.forEach((listener) => {
      try {
        listener(current);
      } catch {
        // Prevent listener error from disrupting loop
      }
    });
  }
}

export const sessionManager = new SessionManager();
