import React from "react";

export interface AlertProps extends React.HTMLAttributes<HTMLDivElement> {
  variant?: "info" | "success" | "warning" | "error";
  title?: string;
  correlationId?: string;
}

export function Alert({
  variant = "info",
  title,
  correlationId,
  children,
  style,
  className = "",
  ...props
}: AlertProps) {
  const variantStyles: Record<string, { bg: string; border: string; text: string; icon: string }> = {
    info: {
      bg: "var(--color-slate-light)",
      border: "var(--color-slate-abstained)",
      text: "var(--color-slate-abstained)",
      icon: "ℹ",
    },
    success: {
      bg: "var(--color-emerald-light)",
      border: "var(--color-emerald-grounded)",
      text: "var(--color-emerald-grounded)",
      icon: "✓",
    },
    warning: {
      bg: "var(--color-ochre-light)",
      border: "var(--color-ochre)",
      text: "var(--color-ochre)",
      icon: "⚠",
    },
    error: {
      bg: "var(--color-crimson-light)",
      border: "var(--color-crimson)",
      text: "var(--color-crimson)",
      icon: "✕",
    },
  };

  const v = variantStyles[variant];

  return (
    <div
      role="alert"
      style={{
        padding: "1rem 1.25rem",
        borderRadius: "var(--radius-md)",
        backgroundColor: v.bg,
        border: `1px solid ${v.border}`,
        display: "flex",
        gap: "0.75rem",
        alignItems: "flex-start",
        ...style,
      }}
      className={`ui-alert ui-alert-${variant} ${className}`}
      {...props}
    >
      <span
        style={{
          fontWeight: "bold",
          color: v.text,
          fontSize: "1.1rem",
          lineHeight: 1,
        }}
        aria-hidden="true"
      >
        {v.icon}
      </span>
      <div style={{ flex: 1 }}>
        {title && (
          <h4
            style={{
              fontSize: "0.95rem",
              fontWeight: 600,
              color: v.text,
              margin: 0,
              marginBottom: "0.25rem",
            }}
          >
            {title}
          </h4>
        )}
        <div style={{ fontSize: "0.875rem", color: "var(--text-primary)" }}>{children}</div>
        {correlationId && (
          <div style={{ fontSize: "0.75rem", color: "var(--text-muted)", marginTop: "0.5rem" }}>
            Correlation ID: <code>{correlationId}</code>
          </div>
        )}
      </div>
    </div>
  );
}
