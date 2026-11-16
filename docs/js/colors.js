import * as d3 from "https://cdn.jsdelivr.net/npm/d3@7.9.0/+esm";

// Diverging palette based on ColorBrewer RdBu, reversed so warm is red.
// The actual stops live in style.css so light and dark mode can differ.
const COLD = ["--cold-3", "--cold-2", "--cold-1"];
const WARM = ["--warm-1", "--warm-2", "--warm-3"];

export function cssVar(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

// continuous scale through a neutral midpoint, for heatmap cells
export function divergingScale(limit) {
  const stops = [...COLD, "--mid", ...WARM].map(cssVar);
  return d3.scaleDiverging([-limit, 0, limit], d3.piecewise(d3.interpolateLab, stops)).clamp(true);
}

// Same hues, but skips the neutral midpoint so small values still read as a sign.
// Used for bars, which sit on a plain background.
export function barColor(limit) {
  const cold = d3.piecewise(d3.interpolateLab, [...COLD].reverse().map(cssVar));
  const warm = d3.piecewise(d3.interpolateLab, WARM.map(cssVar));
  return (v) => {
    const t = 0.25 + 0.75 * Math.min(Math.abs(v) / limit, 1);
    return v < 0 ? cold(t) : warm(t);
  };
}
