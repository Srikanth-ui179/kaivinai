import React from "react";

export interface BadgeProps extends React.HTMLAttributes<HTMLSpanElement> {
  variant?: "default" | "terracotta" | "ochre" | "emerald" | "slate" | "crimson";
  size?: "sm" | "md";
}

export function Badge({
  children,
  variant = "default",
  size = "md",
  style,
  className = "",
  ...props
}: BadgeProps) {
  const baseStyle: React.CSSProperties = {
    display: "inline-flex",
    alignItems: "center",
    fontWeight: 600,
    borderRadius: "var(--radius-full)",
    lineHeight: 1,
    letterSpacing: "0.02em",
    ...style,
  };

  const sizeStyles: Record<string, React.CSSProperties> = {
    sm: { padding: "0.25rem 0.5rem", fontSize: "0.75rem" },
    md: { padding: "0.35rem 0.75rem", fontSize: "0.85rem" },
  };

  const variantStyles: Record<string, React.CSSProperties> = {
    default: {
      backgroundColor: "var(--bg-surface-subtle)",
      color: "var(--text-secondary)",
      border: "1px solid var(--border-subtle)",
    },
    terracotta: {
      backgroundColor: "var(--color-terracotta-light)",
      color: "var(--color-terracotta)",
      border: "1px solid var(--color-terracotta)",
    },
    ochre: {
      backgroundColor: "var(--color-ochre-light)",
      color: "var(--color-ochre)",
      border: "1px solid var(--color-ochre)",
    },
    emerald: {
      backgroundColor: "var(--color-emerald-light)",
      color: "var(--color-emerald-grounded)",
      border: "1px solid var(--color-emerald-grounded)",
    },
    slate: {
      backgroundColor: "var(--color-slate-light)",
      color: "var(--color-slate-abstained)",
      border: "1px solid var(--color-slate-abstained)",
    },
    crimson: {
      backgroundColor: "var(--color-crimson-light)",
      color: "var(--color-crimson)",
      border: "1px solid var(--color-crimson)",
    },
  };

  return (
    <span
      style={{
        ...baseStyle,
        ...sizeStyles[size],
        ...variantStyles[variant],
      }}
      className={`ui-badge ui-badge-${variant} ${className}`}
      {...props}
    >
      {children}
    </span>
  );
}
