import * as d3 from "https://cdn.jsdelivr.net/npm/d3@7.9.0/+esm";

// Clears the container and returns an svg plus an inner group offset by the margins.
export function makeFrame(container, { height, margin, label, width }) {
  const w = width || container.clientWidth;
  d3.select(container).selectAll("svg").remove();
  const svg = d3.select(container)
    .append("svg")
    .attr("width", w)
    .attr("height", height)
    .attr("viewBox", `0 0 ${w} ${height}`)
    .attr("role", "img")
    .attr("aria-label", label);
  const g = svg.append("g").attr("transform", `translate(${margin.left},${margin.top})`);
  return {
    svg,
    g,
    width: w,
    w: w - margin.left - margin.right,
    h: height - margin.top - margin.bottom,
  };
}

export function yGrid(g, y, w, ticks = 5, fmt = null) {
  const axis = d3.axisLeft(y).ticks(ticks).tickSize(-w).tickPadding(6);
  if (fmt) axis.tickFormat(fmt);
  const sel = g.append("g").attr("class", "axis y-axis").call(axis);
  sel.select(".domain").remove();
  sel.selectAll(".tick line").attr("class", "grid");
  return sel;
}

export function decadeTicks(first, last, width) {
  const step = width < 420 ? 20 : 10;
  const ticks = [];
  for (let y = Math.ceil(first / step) * step; y <= last; y += step) ticks.push(y);
  return ticks;
}

export function addOverlay(g, w, h) {
  return g.append("rect")
    .attr("class", "overlay")
    .attr("width", w)
    .attr("height", h);
}

export function emptyMessage(g, w, h, text) {
  g.append("text")
    .attr("class", "empty-note")
    .attr("x", w / 2)
    .attr("y", h / 2)
    .attr("text-anchor", "middle")
    .text(text);
}
