import React from "react";
import { Badge } from "./Badge";
import { AnswerStatus } from "../../lib/types";

interface EpistemicBadgeProps {
  status: AnswerStatus;
  className?: string;
}

export function EpistemicBadge({ status, className = "" }: EpistemicBadgeProps) {
  switch (status) {
    case "FULLY_GROUNDED":
      return (
        <Badge variant="emerald" className={className}>
          <span style={{ marginRight: "0.4rem" }} aria-hidden="true">✓</span>
          Verified Grounded
        </Badge>
      );
    case "PARTIALLY_GROUNDED":
      return (
        <Badge variant="ochre" className={className}>
          <span style={{ marginRight: "0.4rem" }} aria-hidden="true">⚠</span>
          Partially Grounded
        </Badge>
      );
    case "ABSTAINED":
      return (
        <Badge variant="slate" className={className}>
          <span style={{ marginRight: "0.4rem" }} aria-hidden="true">ℹ</span>
          Archival Abstention
        </Badge>
      );
    default:
      return <Badge variant="default">{status}</Badge>;
  }
}
