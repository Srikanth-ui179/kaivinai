"use client";

import React, { useEffect, useState } from "react";
import { apiClient, KaivinaiAPIError } from "../../lib/api";
import { HealthLiveResponse, HealthReadyResponse } from "../../lib/types";

export type HealthStatusState = "checking" | "ready" | "degraded" | "offline";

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

  useEffect(() => {
    if (initialData !== undefined) {
      return;
    }

    let isMounted = true;

    // Safety timeout: Ensure the indicator NEVER stays indefinitely on "Checking archive..."
    const safetyTimeout = setTimeout(() => {
      if (isMounted) {
        setStatus((prev) => (prev === "checking" ? "offline" : prev));
      }
    }, 4000);

    // Probe deep readiness first (validating DB + Redis connectivity)
    apiClient.health
      .getReady()
      .then((res) => {
        if (!isMounted) return;
        clearTimeout(safetyTimeout);
        setHealthData(res);
        setStatus(resolveHealthStatus(res));
      })
      .catch(async (err) => {
        if (!isMounted) return;

        // If the backend returns 503 Service Unavailable, the response payload
        // contains structured readiness diagnostics (e.g. {"status": "not_ready", "database": "disconnected"})
        if (
          err instanceof KaivinaiAPIError &&
          err.details &&
          typeof err.details === "object" &&
          "status" in err.details
        ) {
          clearTimeout(safetyTimeout);
          const readyDetails = err.details as unknown as HealthReadyResponse;
          setHealthData(readyDetails);
          setStatus(resolveHealthStatus(readyDetails));
          return;
        }

        // Fallback: If readiness probe fails or is blocked, test basic process liveness
        try {
          const liveRes = await apiClient.health.getLive();
          if (!isMounted) return;
          clearTimeout(safetyTimeout);
          setHealthData(liveRes);
          setStatus(resolveHealthStatus(liveRes));
        } catch {
          if (!isMounted) return;
          clearTimeout(safetyTimeout);
          setHealthData(null);
          setStatus("offline");
        }
      });

    return () => {
      isMounted = false;
      clearTimeout(safetyTimeout);
    };
  }, [initialData]);

  const config = {
    checking: { color: "var(--text-muted)", label: "Checking archive...", dot: "#A0998E" },
    ready: { color: "var(--color-forest)", label: "Archive Online", dot: "var(--color-forest)" },
    degraded: { color: "var(--color-ochre)", label: "Archive Degraded", dot: "var(--color-ochre)" },
    offline: { color: "var(--color-slate-abstained)", label: "Archive Offline", dot: "var(--color-slate-abstained)" },
  }[status] || { color: "var(--color-slate-abstained)", label: "Archive Offline", dot: "var(--color-slate-abstained)" };

  return (
    <div
      role="status"
      aria-live="polite"
      style={{
        display: "inline-flex",
        alignItems: "center",
        gap: "0.5rem",
        fontSize: "0.8rem",
        color: config.color,
        fontWeight: 500,
      }}
      title={resolveHealthTooltip(healthData, config.label)}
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
