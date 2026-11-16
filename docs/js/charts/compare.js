import * as d3 from "https://cdn.jsdelivr.net/npm/d3@7.9.0/+esm";
import { makeFrame, yGrid, decadeTicks, addOverlay } from "./frame.js";
import { hover } from "../tooltip.js";
import * as fmt from "../format.js";

// One small panel per city. Each panel draws its own city in ink and the
// other four in light grey so the shapes can be compared on a shared scale.
export function drawCompare(el, cities, selected) {
  const first = d3.min(cities, (c) => c.data.firstYear);
  const last = d3.max(cities, (c) => c.data.lastYear);
  const all = cities.flatMap((c) => c.data.annual.map((r) => r.rolling)).filter((v) => v != null);
  const yDomain = [Math.min(-0.5, d3.min(all)), Math.max(0.5, d3.max(all))];

  d3.select(el).select(".note").remove();
  d3.select(el).selectAll(".multiple")
    .data(cities, (c) => c.slug)
    .join((enter) => {
      const div = enter.append("div").attr("class", "multiple");
      div.append("h3");
      div.append("div").attr("class", "multiple-chart");
      return div;
    })
    .classed("is-selected", (c) => c.slug === selected)
    .each(function (c) {
      d3.select(this).select("h3").text(c.name);
      drawPanel(this.querySelector(".multiple-chart"), c, cities, first, last, yDomain);
    });
}

function drawPanel(el, city, cities, first, last, yDomain) {
  const margin = { top: 8, right: 44, bottom: 22, left: 30 };
  const f = makeFrame(el, {
    height: 150,
    margin,
    label: `Line chart of the 10-year mean temperature anomaly for ${city.name}, with the other four cities in grey.`,
  });

  const x = d3.scaleLinear().domain([first, last]).range([0, f.w]);
  const y = d3.scaleLinear().domain(yDomain).nice().range([f.h, 0]);

  yGrid(f.g, y, f.w, 4, (v) => (v === 0 ? "0" : d3.format("+")(v)));
  f.g.append("line").attr("class", "zero-line").attr("x1", 0).attr("x2", f.w).attr("y1", y(0)).attr("y2", y(0));

  const line = d3.line()
    .defined((r) => r.rolling != null)
    .x((r) => x(r.year))
    .y((r) => y(r.rolling));

  for (const other of cities) {
    if (other.slug === city.slug) continue;
    f.g.append("path").attr("class", "other-line").attr("d", line(other.data.annual));
  }
  f.g.append("path").attr("class", "city-line").attr("d", line(city.data.annual));

  const latest = [...city.data.annual].reverse().find((r) => r.rolling != null);
  if (latest) {
    f.g.append("circle").attr("class", "end-dot").attr("cx", x(latest.year)).attr("cy", y(latest.rolling)).attr("r", 3);
    f.g.append("text").attr("class", "end-label")
      .attr("x", x(latest.year) + 6).attr("y", y(latest.rolling)).attr("dy", "0.32em")
      .text(fmt.anomaly(latest.rolling).replace(" °C", "°"));
  }

  f.g.append("g").attr("class", "axis x-axis").attr("transform", `translate(0,${f.h})`)
    .call(d3.axisBottom(x).tickValues(decadeTicks(first, last, 300)).tickFormat(d3.format("d")).tickSizeOuter(0));

  const dot = f.g.append("circle").attr("class", "hover-dot").attr("r", 4).attr("visibility", "hidden");
  const byYear = new Map(city.data.annual.map((r) => [r.year, r]));
  hover(addOverlay(f.g, f.w, f.h), d3, (px) => {
    const year = Math.round(x.invert(px));
    const r = byYear.get(year);
    if (!r || r.rolling == null) {
      dot.attr("visibility", "hidden");
      return `<strong>${city.name}, ${year}</strong><br>No 10-year mean`;
    }
    dot.attr("visibility", "visible").attr("cx", x(year)).attr("cy", y(r.rolling));
    return `<strong>${city.name}, ${year}</strong><br>10-year mean ${fmt.anomaly(r.rolling)}`;
  }, () => dot.attr("visibility", "hidden"));
}
