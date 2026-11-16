import * as d3 from "https://cdn.jsdelivr.net/npm/d3@7.9.0/+esm";
import { makeFrame, yGrid, decadeTicks, addOverlay } from "./frame.js";
import { barColor } from "../colors.js";
import { hover } from "../tooltip.js";
import * as fmt from "../format.js";

export function drawAnomaly(el, city, cityName, completeness) {
  const rows = city.annual;
  const narrow = el.clientWidth < 500;
  const margin = { top: 22, right: 8, bottom: 26, left: 40 };
  const f = makeFrame(el, {
    height: narrow ? 240 : 300,
    margin,
    label: `Bar chart of yearly mean temperature anomaly in ${cityName} compared with 1961-1990, with a 10-year average line.`,
  });

  const x = d3.scaleBand()
    .domain(rows.map((r) => r.year))
    .range([0, f.w])
    .paddingInner(narrow ? 0.1 : 0.2);

  const values = rows.flatMap((r) => [r.complete ? r.anomaly : null, r.rolling]).filter((v) => v != null);
  const lo = Math.min(-0.5, d3.min(values));
  const hi = Math.max(0.5, d3.max(values));
  const y = d3.scaleLinear().domain([lo, hi]).nice().range([f.h, 0]);

  yGrid(f.g, y, f.w, narrow ? 4 : 6, (v) => (v === 0 ? "0" : d3.format("+")(v)));

  f.g.append("text")
    .attr("class", "axis-label")
    .attr("x", -margin.left)
    .attr("y", -10)
    .text("°C vs 1961-1990");

  // a short hatched block on the zero line marks years left out as incomplete
  f.g.append("g")
    .selectAll("rect")
    .data(rows.filter((r) => !r.complete || r.anomaly == null))
    .join("rect")
    .attr("class", "gap-mark")
    .attr("x", (r) => x(r.year))
    .attr("width", x.bandwidth())
    .attr("y", y(0) - 4)
    .attr("height", 8);

  const color = barColor(2.5);
  const shown = rows.filter((r) => r.complete && r.anomaly != null);
  f.g.append("g")
    .selectAll("rect")
    .data(shown)
    .join("rect")
    .attr("x", (r) => x(r.year))
    .attr("width", x.bandwidth())
    .attr("y", (r) => y(Math.max(0, r.anomaly)))
    .attr("height", (r) => Math.max(1, Math.abs(y(r.anomaly) - y(0))))
    .attr("fill", (r) => color(r.anomaly));

  f.g.append("line")
    .attr("class", "zero-line")
    .attr("x1", 0).attr("x2", f.w)
    .attr("y1", y(0)).attr("y2", y(0));

  const line = d3.line()
    .defined((r) => r.rolling != null)
    .x((r) => x(r.year) + x.bandwidth() / 2)
    .y((r) => y(r.rolling));
  f.g.append("path").attr("class", "rolling-line").attr("d", line(rows));

  f.g.append("g")
    .attr("class", "axis x-axis")
    .attr("transform", `translate(0,${f.h})`)
    .call(d3.axisBottom(x).tickValues(decadeTicks(city.firstYear, city.lastYear, f.w)).tickSizeOuter(0));

  const highlight = f.g.append("rect").attr("class", "hover-outline").attr("visibility", "hidden");
  const share = completeness ? new Map(completeness.years.map((yr, i) => [yr, completeness.temp[i]])) : new Map();

  hover(addOverlay(f.g, f.w, f.h), d3, (px) => {
    const i = Math.max(0, Math.min(rows.length - 1, Math.floor(px / x.step())));
    const r = rows[i];
    highlight.attr("visibility", "visible")
      .attr("x", x(r.year) - 1).attr("width", x.bandwidth() + 2)
      .attr("y", 0).attr("height", f.h);
    if (!r.complete || r.anomaly == null) {
      const s = share.get(r.year);
      return `<strong>${r.year}</strong><br>Incomplete year${s != null ? ` (${fmt.pct(s)} of days recorded)` : ""}, left out` +
        (r.rolling != null ? `<br>10-year mean: ${fmt.anomaly(r.rolling)}` : "");
    }
    return `<strong>${r.year}</strong><br>Mean ${fmt.temp(r.tmean)}<br>Anomaly ${fmt.anomaly(r.anomaly)}` +
      `<br>10-year mean ${fmt.anomaly(r.rolling)}`;
  }, () => highlight.attr("visibility", "hidden"));
}
