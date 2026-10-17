import React from "react";

export interface InputProps extends React.InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  helperText?: string;
  error?: string;
}

export const Input = React.forwardRef<HTMLInputElement, InputProps>(
  ({ label, helperText, error, id, style, className = "", ...props }, ref) => {
    const inputId = id || (label ? `input-${label.toLowerCase().replace(/\s+/g, "-")}` : undefined);
    const hasError = Boolean(error);

    return (
      <div style={{ display: "flex", flexDirection: "column", gap: "0.35rem" }}>
        {label && (
          <label
            htmlFor={inputId}
            style={{
              fontSize: "0.875rem",
              fontWeight: 600,
              color: "var(--text-primary)",
            }}
          >
            {label}
          </label>
        )}
        <input
          ref={ref}
          id={inputId}
          aria-invalid={hasError}
          aria-describedby={hasError && inputId ? `${inputId}-error` : undefined}
          style={{
            padding: "0.6rem 0.85rem",
            fontSize: "0.95rem",
            fontFamily: "inherit",
            borderRadius: "var(--radius-sm)",
            border: `1px solid ${hasError ? "var(--color-crimson)" : "var(--input-border, var(--border-strong))"}`,
            backgroundColor: "var(--input-bg, #FFFFFF)",
            color: "var(--input-text, var(--text-primary))",
            outline: "none",
            transition: "border-color 0.15s ease, box-shadow 0.15s ease, background-color 0.15s ease",
            ...style,
          }}
          className={`ui-input ${className}`}
          {...props}
        />
        {error ? (
          <p
            id={inputId ? `${inputId}-error` : undefined}
            style={{ fontSize: "0.8rem", color: "var(--color-crimson)", margin: 0 }}
          >
            {error}
          </p>
        ) : helperText ? (
          <p style={{ fontSize: "0.8rem", color: "var(--text-muted)", margin: 0 }}>
            {helperText}
          </p>
        ) : null}
      </div>
    );
  }
);

Input.displayName = "Input";
