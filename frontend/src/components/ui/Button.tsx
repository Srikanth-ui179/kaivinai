import React from "react";

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "primary" | "secondary" | "outline" | "ghost" | "danger" | "forest";
  size?: "sm" | "md" | "lg";
  isLoading?: boolean;
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  (
    {
      children,
      variant = "primary",
      size = "md",
      isLoading = false,
      disabled,
      className = "",
      style,
      ...props
    },
    ref
  ) => {
    const baseStyle: React.CSSProperties = {
      display: "inline-flex",
      alignItems: "center",
      justifyContent: "center",
      fontWeight: 500,
      letterSpacing: "0.015em",
      borderRadius: "var(--radius-sm)",
      cursor: disabled || isLoading ? "not-allowed" : "pointer",
      opacity: disabled || isLoading ? 0.6 : 1,
      transition: "all 0.18s cubic-bezier(0.16, 1, 0.3, 1)",
      fontFamily: "inherit",
      border: "1px solid transparent",
      textDecoration: "none",
      whiteSpace: "nowrap",
      lineHeight: 1.4,
      ...style,
    };

    const sizeStyles: Record<string, React.CSSProperties> = {
      sm: { padding: "0.4rem 0.85rem", fontSize: "0.85rem" },
      md: { padding: "0.6rem 1.25rem", fontSize: "0.925rem" },
      lg: { padding: "0.8rem 1.75rem", fontSize: "1.05rem" },
    };

    const variantStyles: Record<string, React.CSSProperties> = {
      primary: {
        backgroundColor: "var(--color-terracotta)",
        color: "#ffffff",
        borderColor: "var(--color-terracotta)",
        boxShadow: "0 2px 4px rgba(185, 78, 53, 0.15)",
      },
      secondary: {
        backgroundColor: "var(--bg-parchment)",
        color: "var(--text-primary)",
        borderColor: "var(--border-strong)",
      },
      outline: {
        backgroundColor: "transparent",
        color: "var(--color-terracotta)",
        borderColor: "var(--color-terracotta)",
      },
      ghost: {
        backgroundColor: "transparent",
        color: "var(--text-primary)",
        borderColor: "transparent",
      },
      forest: {
        backgroundColor: "var(--color-forest)",
        color: "var(--text-on-forest)",
        borderColor: "var(--color-forest)",
      },
      danger: {
        backgroundColor: "var(--color-crimson)",
        color: "#ffffff",
        borderColor: "var(--color-crimson)",
      },
    };

    return (
      <button
        ref={ref}
        disabled={disabled || isLoading}
        style={{
          ...baseStyle,
          ...sizeStyles[size],
          ...variantStyles[variant],
        }}
        className={`ui-btn ui-btn-${variant} ${className}`}
        {...props}
      >
        {isLoading && (
          <span
            style={{
              display: "inline-block",
              width: "1rem",
              height: "1rem",
              marginRight: "0.5rem",
              border: "2px solid currentColor",
              borderTopColor: "transparent",
              borderRadius: "50%",
              animation: "spin 0.6s linear infinite",
            }}
            aria-hidden="true"
          />
        )}
        {children}
      </button>
    );
  }
);

Button.displayName = "Button";
