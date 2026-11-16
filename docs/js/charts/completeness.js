import * as d3 from "https://cdn.jsdelivr.net/npm/d3@7.9.0/+esm";
import { makeFrame, decadeTicks, addOverlay } from "./frame.js";
import { cssVar } from "../colors.js";
import { hover } from "../tooltip.js";
import * as fmt from "../format.js";

export function drawCompleteness(el, comp, cityName) {
  const years = comp.years;
  const margin = { top: 2, right: 8, bottom: 22, left: 8 };
  const f = makeFrame(el, {
    height: 44,
    margin,
    label: `Strip showing the share of days with a temperature reading in each year for ${cityName}.`,
  });

  const x = d3.scaleBand().domain(years).range([0, f.w]);
  const shade = d3.scaleLinear().domain([0, 1]).range([cssVar("--surface-2"), cssVar("--strip-full")]).interpolate(d3.interpolateLab);

  f.g.append("g").selectAll("rect").data(years).join("rect")
    .attr("x", (yr) => x(yr))
    .attr("width", Math.max(1, x.bandwidth() - (x.bandwidth() > 4 ? 1 : 0)))
    .attr("height", f.h)
    .attr("fill", (yr, i) => (comp.temp[i] > 0 ? shade(comp.temp[i]) : "url(#hatch)"));

  f.g.append("g").attr("class", "axis x-axis").attr("transform", `translate(0,${f.h})`)
    .call(d3.axisBottom(x).tickValues(decadeTicks(years[0], years[years.length - 1], f.w)).tickSizeOuter(0))
    .select(".domain").remove();

  hover(addOverlay(f.g, f.w, f.h), d3, (px) => {
    const i = Math.max(0, Math.min(years.length - 1, Math.floor(px / x.step())));
    return `<strong>${years[i]}</strong><br>Temperature on ${fmt.pct(comp.temp[i])} of days` +
      `<br>Precipitation on ${fmt.pct(comp.precip[i])} of days`;
  });
}

// Plain-language note about long stretches with almost no readings.
export function gapNote(comp, cityName) {
  const runs = [];
  let start = null;
  comp.years.forEach((yr, i) => {
    const empty = comp.temp[i] < 0.6;
    if (empty && start == null) start = yr;
    if (!empty && start != null) {
      runs.push([start, comp.years[i - 1]]);
      start = null;
    }
  });
  // a run still open at the end is just the current, unfinished year
  const long = runs.filter(([a, b]) => b - a >= 2);
  if (long.length === 0) {
    return `Every year for ${cityName} has readings on most days; the current year is still in progress.`;
  }
  const spans = long.map(([a, b]) => `${a} to ${b}`).join(" and ");
  return `The Environment Canada archive has few or no daily readings for ${cityName} from ${spans}, ` +
    "so those years are left blank in every chart rather than filled in.";
}
