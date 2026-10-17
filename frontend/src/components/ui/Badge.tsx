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
    fontWeight: 500,
    borderRadius: "var(--radius-full)",
    lineHeight: 1.2,
    letterSpacing: "0.03em",
    ...style,
  };

  const sizeStyles: Record<string, React.CSSProperties> = {
    sm: { padding: "0.2rem 0.6rem", fontSize: "0.725rem" },
    md: { padding: "0.3rem 0.85rem", fontSize: "0.8rem" },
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
      border: "1px solid rgba(200, 90, 62, 0.25)",
    },
    ochre: {
      backgroundColor: "var(--color-ochre-light)",
      color: "var(--color-ochre)",
      border: "1px solid rgba(192, 146, 73, 0.25)",
    },
    emerald: {
      backgroundColor: "var(--color-emerald-light)",
      color: "var(--color-emerald-grounded)",
      border: "1px solid rgba(46, 125, 90, 0.25)",
    },
    slate: {
      backgroundColor: "var(--color-slate-light)",
      color: "var(--color-slate-abstained)",
      border: "1px solid rgba(120, 116, 110, 0.25)",
    },
    crimson: {
      backgroundColor: "var(--color-crimson-light)",
      color: "var(--color-crimson)",
      border: "1px solid rgba(190, 40, 40, 0.25)",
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
