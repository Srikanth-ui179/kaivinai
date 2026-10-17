import React from "react";

export interface WovenMarkProps extends React.SVGAttributes<SVGSVGElement> {
  size?: number;
  color?: string;
  underlayColor?: string;
}

/**
 * WovenMark: An original interlaced-thread emblem representing traditional craft
 * warp and weft, interlaced knowledge, and artisan continuity.
 * Designed with precise over-and-under thread geometry that remains crisp at 16x16.
 */
export function WovenMark({
  size = 32,
  color = "var(--color-terracotta, #c85a3e)",
  underlayColor = "var(--bg-canvas, #faf8f5)",
  className = "",
  style,
  ...props
}: WovenMarkProps) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 32 32"
      width={size}
      height={size}
      fill="none"
      stroke={color}
      strokeWidth="2.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={`woven-mark ${className}`}
      style={{ display: "inline-block", verticalAlign: "middle", flexShrink: 0, ...style }}
      aria-hidden="true"
      {...props}
    >
      {/* Horizontal Weft Thread (continuous loop) */}
      <path d="M4.5 16C4.5 13.5 6.5 11.5 9 11.5H23C25.5 11.5 27.5 13.5 27.5 16C27.5 18.5 25.5 20.5 23 20.5H9C6.5 20.5 4.5 18.5 4.5 16Z" />

      {/* Underlay cutouts for Vertical Warp passing OVER at Top-Left (11.5, 11.5) and Bottom-Right (20.5, 20.5) */}
      <path d="M11.5 8.5V14.5" stroke={underlayColor} strokeWidth="4.5" />
      <path d="M20.5 17.5V23.5" stroke={underlayColor} strokeWidth="4.5" />

      {/* Vertical Warp Thread (continuous loop) */}
      <path d="M16 4.5C18.5 4.5 20.5 6.5 20.5 9V23C20.5 25.5 18.5 27.5 16 27.5C13.5 27.5 11.5 25.5 11.5 23V9C11.5 6.5 13.5 4.5 16 4.5Z" />

      {/* Underlay cutouts for Horizontal Weft passing OVER at Top-Right (20.5, 11.5) and Bottom-Left (11.5, 20.5) */}
      <path d="M17.5 11.5H23.5" stroke={underlayColor} strokeWidth="4.5" />
      <path d="M8.5 20.5H14.5" stroke={underlayColor} strokeWidth="4.5" />

      {/* Top-Right and Bottom-Left over-passes */}
      <path d="M17.5 11.5H23.5" stroke={color} strokeWidth="2.5" />
      <path d="M8.5 20.5H14.5" stroke={color} strokeWidth="2.5" />
    </svg>
  );
}
