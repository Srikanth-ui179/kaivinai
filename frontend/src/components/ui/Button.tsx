import React from "react";

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "primary" | "secondary" | "outline" | "ghost" | "danger";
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
      fontWeight: 600,
      borderRadius: "var(--radius-md)",
      cursor: disabled || isLoading ? "not-allowed" : "pointer",
      opacity: disabled || isLoading ? 0.65 : 1,
      transition: "all 0.15s ease",
      fontFamily: "inherit",
      border: "1px solid transparent",
      textDecoration: "none",
      ...style,
    };

    const sizeStyles: Record<string, React.CSSProperties> = {
      sm: { padding: "0.4rem 0.8rem", fontSize: "0.85rem" },
      md: { padding: "0.6rem 1.2rem", fontSize: "0.95rem" },
      lg: { padding: "0.8rem 1.6rem", fontSize: "1.1rem" },
    };

    const variantStyles: Record<string, React.CSSProperties> = {
      primary: {
        backgroundColor: "var(--color-terracotta)",
        color: "var(--text-on-primary)",
        borderColor: "var(--color-terracotta)",
        boxShadow: "var(--shadow-sm)",
      },
      secondary: {
        backgroundColor: "var(--bg-surface-subtle)",
        color: "var(--text-primary)",
        borderColor: "var(--border-subtle)",
      },
      outline: {
        backgroundColor: "transparent",
        color: "var(--color-terracotta)",
        borderColor: "var(--color-terracotta)",
      },
      ghost: {
        backgroundColor: "transparent",
        color: "var(--text-secondary)",
        borderColor: "transparent",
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
