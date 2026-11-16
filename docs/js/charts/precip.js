import * as d3 from "https://cdn.jsdelivr.net/npm/d3@7.9.0/+esm";
import { makeFrame, yGrid, decadeTicks, addOverlay } from "./frame.js";
import { hover } from "../tooltip.js";
import * as fmt from "../format.js";

// Rain is in mm of water and snowfall in cm of snow, so they can't share an axis.
// The top chart splits total precipitation (mm of water) into rain and the rest,
// which is mostly melted snow; snowfall depth gets its own chart below.
export function drawPrecipAnnual(el, city, cityName) {
  const rows = city.annual;
  const narrow = el.clientWidth < 500;
  const margin = { top: 22, right: 8, bottom: 26, left: 44 };
  const f = makeFrame(el, {
    height: narrow ? 220 : 260,
    margin,
    label: `Stacked bars of yearly precipitation in ${cityName}, split into rain and snow measured as water.`,
  });

  const x = d3.scaleBand().domain(rows.map((r) => r.year)).range([0, f.w]).paddingInner(narrow ? 0.1 : 0.2);
  const shown = rows.filter((r) => r.complete && r.precip != null);
  const y = d3.scaleLinear().domain([0, d3.max(shown, (r) => r.precip) || 1]).nice().range([f.h, 0]);

  yGrid(f.g, y, f.w, 4, d3.format(",.0f"));
  f.g.append("text").attr("class", "axis-label").attr("x", -margin.left).attr("y", -10).text("mm of water");

  // a few years report total precipitation but no rain/snow split
  const split = shown.filter((r) => r.rain != null);
  f.g.append("g").selectAll("rect").data(shown.filter((r) => r.rain == null)).join("rect")
    .attr("class", "total-bar")
    .attr("x", (r) => x(r.year)).attr("width", x.bandwidth())
    .attr("y", (r) => y(r.precip)).attr("height", (r) => f.h - y(r.precip));

  const rain = (r) => Math.min(r.rain, r.precip);
  f.g.append("g").selectAll("rect").data(split).join("rect")
    .attr("class", "rain-bar")
    .attr("x", (r) => x(r.year)).attr("width", x.bandwidth())
    .attr("y", (r) => y(rain(r))).attr("height", (r) => f.h - y(rain(r)));
  // 1px surface gap between the two segments
  f.g.append("g").selectAll("rect").data(split.filter((r) => r.precip - rain(r) > 0)).join("rect")
    .attr("class", "snow-bar")
    .attr("x", (r) => x(r.year)).attr("width", x.bandwidth())
    .attr("y", (r) => y(r.precip))
    .attr("height", (r) => Math.max(0, y(rain(r)) - y(r.precip) - 1));

  f.g.append("g").attr("class", "axis x-axis").attr("transform", `translate(0,${f.h})`)
    .call(d3.axisBottom(x).tickValues(decadeTicks(city.firstYear, city.lastYear, f.w)).tickSizeOuter(0));

  const outline = f.g.append("rect").attr("class", "hover-outline").attr("visibility", "hidden");
  hover(addOverlay(f.g, f.w, f.h), d3, (px) => {
    const r = rows[Math.max(0, Math.min(rows.length - 1, Math.floor(px / x.step())))];
    outline.attr("visibility", "visible").attr("x", x(r.year) - 1).attr("width", x.bandwidth() + 2)
      .attr("y", 0).attr("height", f.h);
    if (!r.complete || r.precip == null) return `<strong>${r.year}</strong><br>Incomplete year, left out`;
    if (r.rain == null) {
      return `<strong>${r.year}</strong><br>Total ${fmt.mm(r.precip)}<br><span class="tip-muted">Rain and snow not reported separately</span>`;
    }
    return `<strong>${r.year}</strong><br>Total ${fmt.mm(r.precip)}<br>Rain ${fmt.mm(r.rain)}` +
      `<br>Snow as water ${fmt.mm(r.precip - rain(r))}<br><span class="tip-muted">Snowfall ${fmt.cm(r.snow)}</span>`;
  }, () => outline.attr("visibility", "hidden"));
}

export function drawSnow(el, city, cityName) {
  const rows = city.annual;
  const margin = { top: 22, right: 8, bottom: 26, left: 44 };
  const f = makeFrame(el, {
    height: 150,
    margin,
    label: `Bar chart of yearly snowfall in ${cityName} in centimetres.`,
  });

  const x = d3.scaleBand().domain(rows.map((r) => r.year)).range([0, f.w]).paddingInner(f.w < 420 ? 0.1 : 0.2);
  const shown = rows.filter((r) => r.complete && r.snow != null);
  const y = d3.scaleLinear().domain([0, d3.max(shown, (r) => r.snow) || 1]).nice().range([f.h, 0]);

  yGrid(f.g, y, f.w, 3, d3.format(",.0f"));
  f.g.append("text").attr("class", "axis-label").attr("x", -margin.left).attr("y", -10).text("cm of snow");

  f.g.append("g").selectAll("rect").data(shown).join("rect")
    .attr("class", "snow-bar")
    .attr("x", (r) => x(r.year)).attr("width", x.bandwidth())
    .attr("y", (r) => y(r.snow)).attr("height", (r) => f.h - y(r.snow));

  f.g.append("g").attr("class", "axis x-axis").attr("transform", `translate(0,${f.h})`)
    .call(d3.axisBottom(x).tickValues(decadeTicks(city.firstYear, city.lastYear, f.w)).tickSizeOuter(0));

  const outline = f.g.append("rect").attr("class", "hover-outline").attr("visibility", "hidden");
  hover(addOverlay(f.g, f.w, f.h), d3, (px) => {
    const r = rows[Math.max(0, Math.min(rows.length - 1, Math.floor(px / x.step())))];
    outline.attr("visibility", "visible").attr("x", x(r.year) - 1).attr("width", x.bandwidth() + 2)
      .attr("y", 0).attr("height", f.h);
    if (!r.complete || r.snow == null) return `<strong>${r.year}</strong><br>Incomplete year, left out`;
    return `<strong>${r.year}</strong><br>Snowfall ${fmt.cm(r.snow)}`;
  }, () => outline.attr("visibility", "hidden"));
}

export function drawClimatology(el, city, cityName) {
  const periods = ["1961-1990", "1991-2020"].filter((p) => city.normals[p]);
  const margin = { top: 22, right: 8, bottom: 26, left: 44 };
  const f = makeFrame(el, {
    height: 220,
    margin,
    label: `Grouped bars of average monthly precipitation in ${cityName} for 1961-1990 and 1991-2020.`,
  });

  const months = d3.range(1, 13);
  const x = d3.scaleBand().domain(months).range([0, f.w]).paddingInner(0.25);
  const inner = d3.scaleBand().domain(periods).range([0, x.bandwidth()]).paddingInner(0.1);
  const all = periods.flatMap((p) => city.normals[p].precip).filter((v) => v != null);
  const y = d3.scaleLinear().domain([0, d3.max(all) || 1]).nice().range([f.h, 0]);

  yGrid(f.g, y, f.w, 4);
  f.g.append("text").attr("class", "axis-label").attr("x", -margin.left).attr("y", -10).text("mm per month");

  periods.forEach((p, k) => {
    const vals = city.normals[p].precip;
    f.g.append("g").selectAll("rect").data(months.filter((m) => vals[m - 1] != null)).join("rect")
      .attr("class", k === 0 ? "old-bar" : "new-bar")
      .attr("x", (m) => x(m) + inner(p)).attr("width", inner.bandwidth())
      .attr("y", (m) => y(vals[m - 1])).attr("height", (m) => f.h - y(vals[m - 1]));
  });

  const narrow = f.w < 420;
  f.g.append("g").attr("class", "axis x-axis").attr("transform", `translate(0,${f.h})`)
    .call(d3.axisBottom(x).tickFormat((m) => (narrow ? fmt.monthShort(m)[0] : fmt.monthShort(m))).tickSizeOuter(0));

  const outline = f.g.append("rect").attr("class", "hover-outline").attr("visibility", "hidden");
  hover(addOverlay(f.g, f.w, f.h), d3, (px) => {
    const m = Math.max(1, Math.min(12, Math.floor(px / x.step()) + 1));
    outline.attr("visibility", "visible").attr("x", x(m) - 2).attr("width", x.bandwidth() + 4)
      .attr("y", 0).attr("height", f.h);
    const lines = periods.map((p) => `${p}: ${fmt.mm(city.normals[p].precip[m - 1])}` +
      ` <span class="tip-muted">(snow ${fmt.cm(city.normals[p].snow[m - 1])})</span>`);
    return `<strong>${fmt.monthName(m)}</strong><br>${lines.join("<br>")}`;
  }, () => outline.attr("visibility", "hidden"));
}
