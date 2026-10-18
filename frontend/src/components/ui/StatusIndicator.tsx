"use client";

import React, { useEffect, useState } from "react";
import { apiClient, KaivinaiAPIError } from "../../lib/api";
import { HealthLiveResponse, HealthReadyResponse } from "../../lib/types";

export type HealthStatusState = "checking" | "waking" | "ready" | "degraded" | "offline";

export interface StatusIndicatorProps {
  /** Optional initial or injected health data for testing or SSR */
  initialData?: HealthReadyResponse | HealthLiveResponse | null;
}

/**
 * Safely format an individual component's connectivity state (database, redis).
 */
export function formatComponentHealth(val: unknown): string {
  if (val === true || val === "connected" || val === "ok" || val === "ready") {
    return "OK";
  }
  if (val === false || val === "disconnected" || val === "down" || val === "not_ready") {
    return "DOWN";
  }
  if (typeof val === "string" && val.trim()) {
    return val.toUpperCase();
  }
  return "UNKNOWN";
}

/**
 * Determine high-level indicator state from readiness or liveness response.
 */
export function resolveHealthStatus(
  data: HealthReadyResponse | HealthLiveResponse | null
): HealthStatusState {
  if (!data) return "offline";

  const s = typeof data.status === "string" ? data.status.toLowerCase() : "";

  // Extract component checks if present on readiness response or checks envelope
  const readyData = data as HealthReadyResponse;
  const db = readyData.database ?? readyData.checks?.database;
  const redis = readyData.redis ?? readyData.checks?.redis;

  const isDbDown = db === "disconnected" || db === false || db === "down";
  const isRedisDown = redis === "disconnected" || redis === false || redis === "down";

  if (isDbDown || isRedisDown || s === "not_ready" || s === "degraded") {
    return "degraded";
  }

  if (s === "ready" || s === "alive" || s === "live" || s === "ok") {
    return "ready";
  }

  return "degraded";
}

/**
 * Generate human-readable tooltip describing the service and backing components.
 * Safely handles missing checks, missing service names, and partial payloads without crashing.
 */
export function resolveHealthTooltip(
  data: HealthReadyResponse | HealthLiveResponse | null,
  fallbackLabel: string
): string {
  if (!data) return fallbackLabel;

  const serviceName = data.service || "Kaivinai Archive";
  const readyData = data as HealthReadyResponse;

  const db = readyData.database ?? readyData.checks?.database;
  const redis = readyData.redis ?? readyData.checks?.redis;

  if (db !== undefined || redis !== undefined) {
    const dbStr = db !== undefined ? formatComponentHealth(db) : "N/A";
    const redisStr = redis !== undefined ? formatComponentHealth(redis) : "N/A";
    return `Service: ${serviceName} (DB: ${dbStr}, Redis: ${redisStr})`;
  }

  if (data.status) {
    return `Service: ${serviceName} (Status: ${data.status})`;
  }

  return fallbackLabel;
}

export function StatusIndicator({ initialData }: StatusIndicatorProps = {}) {
  const [status, setStatus] = useState<HealthStatusState>(
    initialData !== undefined ? resolveHealthStatus(initialData) : "checking"
  );
  const [healthData, setHealthData] = useState<HealthReadyResponse | HealthLiveResponse | null>(
    initialData ?? null
  );
  const [probeCount, setProbeCount] = useState(0);

  useEffect(() => {
    if (initialData !== undefined) {
      return;
    }

    let isMounted = true;
    let wakingTimer: ReturnType<typeof setTimeout> | null = null;
    let pollTimer: ReturnType<typeof setTimeout> | null = null;

    // After 3.5 seconds of pending check, acknowledge the cold-start spin-up
    wakingTimer = setTimeout(() => {
      if (isMounted) {
        setStatus((prev) => (prev === "checking" ? "waking" : prev));
      }
    }, 3500);

    const probe = async () => {
      try {
        const res = await apiClient.health.getReady();
        if (!isMounted) return;
        if (wakingTimer) clearTimeout(wakingTimer);
        setHealthData(res);
        const resolved = resolveHealthStatus(res);
        setStatus(resolved);

        // Schedule periodic heartbeat when healthy (every 45s)
        pollTimer = setTimeout(() => {
          if (isMounted) setProbeCount((c) => c + 1);
        }, 45000);
      } catch (err) {
        if (!isMounted) return;

        // Structured readiness diagnostics on 503 Service Unavailable
        if (
          err instanceof KaivinaiAPIError &&
          err.details &&
          typeof err.details === "object" &&
          "status" in err.details
        ) {
          if (wakingTimer) clearTimeout(wakingTimer);
          const readyDetails = err.details as unknown as HealthReadyResponse;
          setHealthData(readyDetails);
          setStatus(resolveHealthStatus(readyDetails));
          pollTimer = setTimeout(() => {
            if (isMounted) setProbeCount((c) => c + 1);
          }, 15000);
          return;
        }

        // Fallback: Test basic process liveness
        try {
          const liveRes = await apiClient.health.getLive();
          if (!isMounted) return;
          if (wakingTimer) clearTimeout(wakingTimer);
          setHealthData(liveRes);
          setStatus(resolveHealthStatus(liveRes));
          pollTimer = setTimeout(() => {
            if (isMounted) setProbeCount((c) => c + 1);
          }, 30000);
        } catch {
          if (!isMounted) return;
          if (wakingTimer) clearTimeout(wakingTimer);
          setHealthData(null);
          setStatus("offline");
          // Progressive retry poll: re-check after 6 seconds while offline/waking
          pollTimer = setTimeout(() => {
            if (isMounted) setProbeCount((c) => c + 1);
          }, 6000);
        }
      }
    };

    probe();

    return () => {
      isMounted = false;
      if (wakingTimer) clearTimeout(wakingTimer);
      if (pollTimer) clearTimeout(pollTimer);
    };
  }, [initialData, probeCount]);

  const handleManualRecheck = () => {
    if (initialData !== undefined) return;
    setStatus("checking");
    setProbeCount((c) => c + 1);
  };

  const config = {
    checking: { color: "var(--text-muted)", label: "Checking archive...", dot: "#A0998E" },
    waking: { color: "var(--color-ochre)", label: "Waking archive...", dot: "var(--color-ochre)" },
    ready: { color: "var(--color-forest)", label: "Archive Online", dot: "var(--color-forest)" },
    degraded: { color: "var(--color-ochre)", label: "Archive Degraded", dot: "var(--color-ochre)" },
    offline: { color: "var(--color-slate-abstained)", label: "Archive Offline", dot: "var(--color-slate-abstained)" },
  }[status] || { color: "var(--color-slate-abstained)", label: "Archive Offline", dot: "var(--color-slate-abstained)" };

  const tooltip =
    status === "waking"
      ? "Free-tier archive backend is spinning up (takes ~30-50s)... Reconnecting automatically."
      : status === "offline"
      ? "Archive gateway unreachable. Retrying automatically in background (click to re-check)."
      : resolveHealthTooltip(healthData, config.label);

  return (
    <div
      role="status"
      aria-live="polite"
      onClick={handleManualRecheck}
      style={{
        display: "inline-flex",
        alignItems: "center",
        gap: "0.5rem",
        fontSize: "0.8rem",
        color: config.color,
        fontWeight: 500,
        cursor: initialData === undefined ? "pointer" : "default",
      }}
      title={tooltip}
    >
      <span
        style={{
          width: "8px",
          height: "8px",
          borderRadius: "50%",
          backgroundColor: config.dot,
          display: "inline-block",
        }}
        aria-hidden="true"
      />
      <span>{config.label}</span>
    </div>
  );
}
