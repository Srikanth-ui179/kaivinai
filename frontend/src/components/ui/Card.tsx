import React from "react";

export interface CardProps extends React.HTMLAttributes<HTMLDivElement> {
  hoverable?: boolean;
}

export function Card({
  children,
  hoverable = false,
  style,
  className = "",
  ...props
}: CardProps) {
  return (
    <div
      style={{
        backgroundColor: "var(--bg-surface)",
        borderRadius: "var(--radius-sm)",
        border: "1px solid var(--border-subtle)",
        boxShadow: "var(--shadow-sm)",
        overflow: "hidden",
        transition: hoverable ? "transform 0.25s cubic-bezier(0.16, 1, 0.3, 1), box-shadow 0.25s cubic-bezier(0.16, 1, 0.3, 1), border-color 0.2s ease" : undefined,
        ...style,
      }}
      className={`ui-card ${hoverable ? "ui-card-hoverable" : ""} ${className}`}
      {...props}
    >
      {children}
    </div>
  );
}

export function CardHeader({
  children,
  style,
  className = "",
  ...props
}: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      style={{
        padding: "1.25rem 1.5rem",
        borderBottom: "1px solid var(--border-subtle)",
        ...style,
      }}
      className={`ui-card-header ${className}`}
      {...props}
    >
      {children}
    </div>
  );
}

export function CardTitle({
  children,
  style,
  className = "",
  ...props
}: React.HTMLAttributes<HTMLHeadingElement>) {
  return (
    <h3
      style={{
        fontSize: "1.25rem",
        fontWeight: 600,
        color: "var(--text-primary)",
        margin: 0,
        fontFamily: "var(--font-serif)",
        ...style,
      }}
      className={`ui-card-title ${className}`}
      {...props}
    >
      {children}
    </h3>
  );
}

export function CardDescription({
  children,
  style,
  className = "",
  ...props
}: React.HTMLAttributes<HTMLParagraphElement>) {
  return (
    <p
      style={{
        fontSize: "0.9rem",
        color: "var(--text-secondary)",
        marginTop: "0.25rem",
        marginBottom: 0,
        lineHeight: 1.6,
        ...style,
      }}
      className={`ui-card-description ${className}`}
      {...props}
    >
      {children}
    </p>
  );
}

export function CardContent({
  children,
  style,
  className = "",
  ...props
}: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      style={{
        padding: "1.5rem",
        ...style,
      }}
      className={`ui-card-content ${className}`}
      {...props}
    >
      {children}
    </div>
  );
}

export function CardFooter({
  children,
  style,
  className = "",
  ...props
}: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      style={{
        padding: "1rem 1.5rem",
        backgroundColor: "var(--bg-parchment)",
        borderTop: "1px solid var(--border-subtle)",
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        ...style,
      }}
      className={`ui-card-footer ${className}`}
      {...props}
    >
      {children}
    </div>
  );
}
