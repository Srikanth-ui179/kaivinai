"use client";

import React, { useEffect, useState } from "react";
import { apiClient } from "../../lib/api";
import { HealthReadyResponse } from "../../lib/types";

export function StatusIndicator() {
  const [status, setStatus] = useState<"checking" | "ready" | "degraded" | "offline">("checking");
  const [healthData, setHealthData] = useState<HealthReadyResponse | null>(null);

  useEffect(() => {
    let isMounted = true;
    apiClient.health
      .getReady()
      .then((res) => {
        if (!isMounted) return;
        setHealthData(res);
        setStatus(res.status);
      })
      .catch(() => {
        if (!isMounted) return;
        setStatus("offline");
      });

    return () => {
      isMounted = false;
    };
  }, []);

  const config = {
    checking: { color: "var(--text-muted)", label: "Checking system...", dot: "#94a3b8" },
    ready: { color: "var(--color-emerald-grounded)", label: "Backend System Ready", dot: "var(--color-emerald-grounded)" },
    degraded: { color: "var(--color-ochre)", label: "System Degraded", dot: "var(--color-ochre)" },
    offline: { color: "var(--color-slate-abstained)", label: "Backend Disconnected", dot: "var(--color-slate-abstained)" },
  }[status];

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
      title={
        healthData
          ? `Service: ${healthData.service} (DB: ${healthData.checks.database ? "OK" : "DOWN"}, Redis: ${healthData.checks.redis ? "OK" : "DOWN"})`
          : config.label
      }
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
