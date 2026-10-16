import React from "react";

interface SkipToContentProps {
  targetId?: string;
  label?: string;
}

export function SkipToContent({
  targetId = "main-content",
  label = "Skip to main content",
}: SkipToContentProps) {
  return (
    <a href={`#${targetId}`} className="skip-to-content-link">
      {label}
    </a>
  );
}
