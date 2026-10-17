import React from "react";

export interface SelectOption {
  label: string;
  value: string;
}

export interface SelectProps extends React.SelectHTMLAttributes<HTMLSelectElement> {
  label?: string;
  options: SelectOption[];
  error?: string;
}

export const Select = React.forwardRef<HTMLSelectElement, SelectProps>(
  ({ label, options, error, id, style, className = "", ...props }, ref) => {
    const selectId = id || (label ? `select-${label.toLowerCase().replace(/\s+/g, "-")}` : undefined);
    const hasError = Boolean(error);

    return (
      <div style={{ display: "flex", flexDirection: "column", gap: "0.35rem" }}>
        {label && (
          <label
            htmlFor={selectId}
            style={{
              fontSize: "0.875rem",
              fontWeight: 600,
              color: "var(--text-primary)",
            }}
          >
            {label}
          </label>
        )}
        <select
          ref={ref}
          id={selectId}
          aria-invalid={hasError}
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
          className={`ui-select ${className}`}
          {...props}
        >
          {options.map((opt) => (
            <option
              key={opt.value}
              value={opt.value}
              style={{
                backgroundColor: "var(--input-option-bg, var(--input-bg, #FFFFFF))",
                color: "var(--input-option-text, var(--input-text, var(--text-primary)))",
              }}
            >
              {opt.label}
            </option>
          ))}
        </select>
        {error && (
          <p style={{ fontSize: "0.8rem", color: "var(--color-crimson)", margin: 0 }}>
            {error}
          </p>
        )}
      </div>
    );
  }
);

Select.displayName = "Select";
