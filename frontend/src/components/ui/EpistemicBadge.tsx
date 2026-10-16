import React from "react";
import { Badge } from "./Badge";
import { AnswerStatus, ClaimStatus } from "../../lib/types";

export interface EpistemicBadgeProps {
  status: AnswerStatus | ClaimStatus | string;
  size?: "sm" | "md";
  className?: string;
}

export function EpistemicBadge({ status, size = "md", className = "" }: EpistemicBadgeProps) {
  switch (status) {
    case "FULLY_GROUNDED":
      return (
        <Badge variant="emerald" size={size} className={className}>
          <span style={{ marginRight: "0.3rem" }} aria-hidden="true">✓</span>
          Verified Grounded
        </Badge>
      );
    case "PARTIALLY_GROUNDED":
      return (
        <Badge variant="ochre" size={size} className={className}>
          <span style={{ marginRight: "0.3rem" }} aria-hidden="true">⚠</span>
          Partially Grounded
        </Badge>
      );
    case "ABSTAINED":
      return (
        <Badge variant="slate" size={size} className={className}>
          <span style={{ marginRight: "0.3rem" }} aria-hidden="true">ℹ</span>
          Archival Abstention
        </Badge>
      );
    case "ARTISAN_APPROVED":
      return (
        <Badge variant="emerald" size={size} className={className}>
          <span style={{ marginRight: "0.3rem" }} aria-hidden="true">✓</span>
          Artisan Approved
        </Badge>
      );
    case "CANDIDATE":
      return (
        <Badge variant="ochre" size={size} className={className}>
          Candidate Extraction
        </Badge>
      );
    case "CURATOR_VERIFIED":
      return (
        <Badge variant="terracotta" size={size} className={className}>
          Curator Verified
        </Badge>
      );
    case "REJECTED":
      return (
        <Badge variant="crimson" size={size} className={className}>
          Rejected
        </Badge>
      );
    case "SUPERSEDED":
      return (
        <Badge variant="slate" size={size} className={className}>
          Superseded
        </Badge>
      );
    default:
      return (
        <Badge variant="default" size={size} className={className}>
          {status}
        </Badge>
      );
  }
}
