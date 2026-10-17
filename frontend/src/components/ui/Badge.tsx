import React from "react";

export interface BadgeProps extends React.HTMLAttributes<HTMLSpanElement> {
  variant?: "default" | "terracotta" | "ochre" | "emerald" | "slate" | "crimson" | "forest";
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
    lineHeight: 1.25,
    letterSpacing: "0.02em",
    ...style,
  };

  const sizeStyles: Record<string, React.CSSProperties> = {
    sm: { padding: "0.2rem 0.6rem", fontSize: "0.75rem" },
    md: { padding: "0.3rem 0.85rem", fontSize: "0.825rem" },
  };

  const variantStyles: Record<string, React.CSSProperties> = {
    default: {
      backgroundColor: "var(--bg-parchment)",
      color: "var(--text-primary)",
      border: "1px solid var(--border-subtle)",
    },
    terracotta: {
      backgroundColor: "var(--color-terracotta-light)",
      color: "var(--color-terracotta)",
      border: "1px solid rgba(185, 78, 53, 0.25)",
    },
    ochre: {
      backgroundColor: "var(--color-ochre-light)",
      color: "var(--color-ochre)",
      border: "1px solid rgba(192, 138, 62, 0.25)",
    },
    emerald: {
      backgroundColor: "var(--color-forest-light)",
      color: "var(--color-forest)",
      border: "1px solid rgba(38, 63, 53, 0.25)",
    },
    forest: {
      backgroundColor: "var(--color-forest-light)",
      color: "var(--color-forest)",
      border: "1px solid rgba(38, 63, 53, 0.25)",
    },
    slate: {
      backgroundColor: "var(--color-slate-light)",
      color: "var(--color-slate-abstained)",
      border: "1px solid var(--border-subtle)",
    },
    crimson: {
      backgroundColor: "var(--color-crimson-light)",
      color: "var(--color-crimson)",
      border: "1px solid rgba(168, 50, 32, 0.25)",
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
