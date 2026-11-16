import * as d3 from "https://cdn.jsdelivr.net/npm/d3@7.9.0/+esm";
import { makeFrame, decadeTicks, addOverlay } from "./frame.js";
import { divergingScale } from "../colors.js";
import { hover } from "../tooltip.js";
import * as fmt from "../format.js";

export const HEAT_LIMIT = 6;

// Month labels go in their own element so they stay put while the cells scroll.
export function drawHeatmap(el, labelsEl, city, cityName) {
  const years = city.annual.map((r) => r.year);
  const margin = { top: 4, right: 8, bottom: 24, left: 2 };
  const available = el.clientWidth - margin.left - margin.right;
  const cellW = Math.max(8, Math.floor(available / years.length));
  const cellH = el.clientWidth < 500 ? 16 : 20;
  const width = margin.left + margin.right + cellW * years.length;

  const f = makeFrame(el, {
    width,
    height: margin.top + margin.bottom + cellH * 12,
    margin,
    label: `Heatmap of monthly temperature anomaly in ${cityName}, one row per month and one column per year.`,
  });

  const x = d3.scaleBand().domain(years).range([0, cellW * years.length]);
  const y = d3.scaleBand().domain(d3.range(1, 13)).range([0, cellH * 12]);
  const color = divergingScale(HEAT_LIMIT);
  const endYear = city.end.getUTCFullYear();
  const endMonth = city.end.getUTCMonth() + 1;

  const cells = [];
  for (const year of years) {
    for (let m = 1; m <= 12; m++) {
      if (year === endYear && m > endMonth) continue;
      cells.push(city.monthly.get(`${year}-${m}`) || { year, month: m, missing: true });
    }
  }

  const gap = cellW > 6 ? 1 : 0;
  f.g.append("g")
    .selectAll("rect")
    .data(cells)
    .join("rect")
    .attr("x", (c) => x(c.year))
    .attr("y", (c) => y(c.month))
    .attr("width", cellW - gap)
    .attr("height", cellH - 1)
    .attr("fill", (c) => (c.complete && c.anomaly != null ? color(c.anomaly) : "url(#hatch)"));

  const labels = makeFrame(labelsEl, {
    height: margin.top + margin.bottom + cellH * 12,
    margin: { top: margin.top, right: 0, bottom: margin.bottom, left: labelsEl.clientWidth },
    label: "Months",
  });
  labels.svg.attr("aria-hidden", "true").attr("role", null);
  labels.g.append("g")
    .attr("class", "axis")
    .call(d3.axisLeft(y).tickFormat((m) => fmt.monthShort(m)).tickSize(0).tickPadding(4))
    .select(".domain").remove();

  f.g.append("g")
    .attr("class", "axis x-axis")
    .attr("transform", `translate(0,${cellH * 12})`)
    .call(d3.axisBottom(x).tickValues(decadeTicks(years[0], years[years.length - 1], 1000)).tickSizeOuter(0))
    .select(".domain").remove();

  const outline = f.g.append("rect").attr("class", "hover-outline").attr("visibility", "hidden")
    .attr("width", cellW + 1).attr("height", cellH + 1);

  hover(addOverlay(f.g, cellW * years.length, cellH * 12), d3, (px, py) => {
    const year = years[Math.max(0, Math.min(years.length - 1, Math.floor(px / cellW)))];
    const month = Math.max(1, Math.min(12, Math.floor(py / cellH) + 1));
    if (year === endYear && month > endMonth) return null;
    outline.attr("x", x(year) - 1).attr("y", y(month) - 1).attr("visibility", "visible");
    const c = city.monthly.get(`${year}-${month}`);
    const title = `<strong>${fmt.monthName(month)} ${year}</strong>`;
    if (!c) return `${title}<br>No data`;
    if (!c.complete || c.anomaly == null) {
      return `${title}<br>Incomplete month${c.tmean != null ? `<br><span class="tip-muted">Partial mean ${fmt.temp(c.tmean)}</span>` : ""}`;
    }
    return `${title}<br>Anomaly ${fmt.anomaly(c.anomaly)}<br><span class="tip-muted">Mean ${fmt.temp(c.tmean)}</span>`;
  }, () => outline.attr("visibility", "hidden"));
}

export function drawHeatLegend(el) {
  const width = Math.min(320, el.clientWidth);
  const barW = width - 110;
  const svg = d3.select(el).selectAll("svg").data([0]).join("svg")
    .attr("width", width).attr("height", 36)
    .attr("role", "img")
    .attr("aria-label", `Colour legend from ${HEAT_LIMIT} degrees colder to ${HEAT_LIMIT} degrees warmer than normal, plus a hatched swatch for incomplete months.`);
  svg.selectAll("*").remove();

  const color = divergingScale(HEAT_LIMIT);
  const x = d3.scaleLinear().domain([-HEAT_LIMIT, HEAT_LIMIT]).range([0, barW]);
  const g = svg.append("g").attr("transform", "translate(4,4)");
  const steps = 48;
  g.selectAll("rect")
    .data(d3.range(steps))
    .join("rect")
    .attr("x", (i) => (i * barW) / steps)
    .attr("width", barW / steps + 0.5)
    .attr("height", 10)
    .attr("fill", (i) => color(-HEAT_LIMIT + ((i + 0.5) / steps) * 2 * HEAT_LIMIT));
  g.append("g")
    .attr("class", "axis")
    .attr("transform", "translate(0,10)")
    .call(d3.axisBottom(x).tickValues([-HEAT_LIMIT, -3, 0, 3, HEAT_LIMIT])
      .tickFormat((v) => (v === 0 ? "0 °C" : d3.format("+")(v))).tickSize(4))
    .select(".domain").remove();

  const k = g.append("g").attr("transform", `translate(${barW + 18},0)`);
  k.append("rect").attr("width", 14).attr("height", 10).attr("fill", "url(#hatch)");
  k.append("text").attr("class", "legend-text").attr("x", 20).attr("y", 9).text("incomplete");
}
