import * as d3 from "https://cdn.jsdelivr.net/npm/d3@7.9.0/+esm";
import { makeFrame, yGrid, addOverlay, emptyMessage } from "./frame.js";
import { daysOfYear } from "../data.js";
import { barColor } from "../colors.js";
import { hover } from "../tooltip.js";
import * as fmt from "../format.js";

// Returns a short summary of the year so main.js can show it under the controls.
export function drawYear(el, city, year, cityName) {
  const doy = city.doy;
  const days = daysOfYear(city, year).map((d) => {
    const s = d.slot;
    const recHigh = doy.rec_high[s];
    const recLow = doy.rec_low[s];
    return {
      ...d,
      normHigh: doy.tmax_mean[s],
      normLow: doy.tmin_mean[s],
      recHigh,
      recHighYear: doy.rec_high_year[s],
      recLow,
      recLowYear: doy.rec_low_year[s],
      // the record table covers every year including this one, so >= means set or tied
      isRecHigh: d.tmax != null && recHigh != null && d.tmax >= recHigh,
      isRecLow: d.tmin != null && recLow != null && d.tmin <= recLow,
    };
  });

  const narrow = el.clientWidth < 500;
  const margin = { top: 22, right: 8, bottom: 26, left: 36 };
  const f = makeFrame(el, {
    height: narrow ? 280 : 340,
    margin,
    label: `Daily high and low temperatures in ${cityName} for ${year}, drawn over the 1961-1990 normal range and the all-time daily records.`,
  });

  const x = d3.scaleUtc()
    .domain([new Date(Date.UTC(year, 0, 1)), new Date(Date.UTC(year + 1, 0, 1))])
    .range([0, f.w]);
  const lows = days.flatMap((d) => [d.recLow, d.tmin]).filter((v) => v != null);
  const highs = days.flatMap((d) => [d.recHigh, d.tmax]).filter((v) => v != null);
  const y = d3.scaleLinear().domain([d3.min(lows), d3.max(highs)]).nice().range([f.h, 0]);

  yGrid(f.g, y, f.w, narrow ? 5 : 7);
  f.g.append("text").attr("class", "axis-label").attr("x", -margin.left).attr("y", -10).text("°C");

  const dayW = f.w / days.length;
  const cx = (d) => x(d.date) + dayW / 2;

  const band = d3.area()
    .defined((d) => d.normHigh != null && d.normLow != null)
    .x(cx)
    .y0((d) => y(d.normLow))
    .y1((d) => y(d.normHigh));
  f.g.append("path").attr("class", "normal-band").attr("d", band(days));

  const recLine = (key) => d3.line().defined((d) => d[key] != null).x(cx).y((d) => y(d[key]));
  f.g.append("path").attr("class", "record-line").attr("d", recLine("recHigh")(days));
  f.g.append("path").attr("class", "record-line").attr("d", recLine("recLow")(days));

  const withData = days.filter((d) => d.tmax != null && d.tmin != null);
  const color = barColor(8);
  const barW = Math.max(1, dayW - (dayW > 3 ? 1 : 0));
  f.g.append("g")
    .selectAll("rect")
    .data(withData)
    .join("rect")
    .attr("x", (d) => cx(d) - barW / 2)
    .attr("width", barW)
    .attr("y", (d) => y(d.tmax))
    .attr("height", (d) => Math.max(1, y(d.tmin) - y(d.tmax)))
    .attr("fill", (d) => {
      if (d.normHigh == null) return "var(--muted)";
      return color((d.tmax + d.tmin) / 2 - (d.normHigh + d.normLow) / 2);
    });

  const marks = f.g.append("g").attr("class", "record-marks");
  marks.selectAll("circle.high")
    .data(days.filter((d) => d.isRecHigh))
    .join("circle")
    .attr("class", "rec-dot high")
    .attr("cx", cx).attr("cy", (d) => y(d.tmax) - 5).attr("r", 3);
  marks.selectAll("circle.low")
    .data(days.filter((d) => d.isRecLow))
    .join("circle")
    .attr("class", "rec-dot low")
    .attr("cx", cx).attr("cy", (d) => y(d.tmin) + 5).attr("r", 3);

  const ticks = narrow ? d3.utcMonth.every(2) : d3.utcMonth.every(1);
  f.g.append("g")
    .attr("class", "axis x-axis")
    .attr("transform", `translate(0,${f.h})`)
    .call(d3.axisBottom(x).tickValues(ticks.range(x.domain()[0], x.domain()[1])).tickFormat(d3.utcFormat("%b")).tickSizeOuter(0))
    .selectAll("text").attr("text-anchor", "start").attr("dx", 2);

  if (withData.length === 0) {
    emptyMessage(f.g, f.w, f.h, `No daily readings for ${year}`);
  }

  const guide = f.g.append("line").attr("class", "hover-guide").attr("y1", 0).attr("y2", f.h).attr("visibility", "hidden");

  hover(addOverlay(f.g, f.w, f.h), d3, (px) => {
    const i = Math.max(0, Math.min(days.length - 1, Math.floor(px / dayW)));
    const d = days[i];
    guide.attr("x1", cx(d)).attr("x2", cx(d)).attr("visibility", "visible");
    const reading = d.tmax == null && d.tmin == null
      ? "No reading"
      : `High ${fmt.temp(d.tmax)}${d.isRecHigh ? " (record)" : ""}<br>Low ${fmt.temp(d.tmin)}${d.isRecLow ? " (record)" : ""}`;
    return `<strong>${fmt.date(d.date)}</strong><br>${reading}` +
      `<br><span class="tip-muted">Normal ${fmt.temp(d.normLow)} to ${fmt.temp(d.normHigh)}</span>` +
      `<br><span class="tip-muted">Record high ${fmt.temp(d.recHigh)}${d.recHighYear ? ` (${d.recHighYear})` : ""}</span>` +
      `<br><span class="tip-muted">Record low ${fmt.temp(d.recLow)}${d.recLowYear ? ` (${d.recLowYear})` : ""}</span>`;
  }, () => guide.attr("visibility", "hidden"));

  const aboveNormal = withData.filter((d) => d.normHigh != null &&
    (d.tmax + d.tmin) / 2 > (d.normHigh + d.normLow) / 2).length;
  return {
    days: withData.length,
    aboveNormal,
    recordHighs: days.filter((d) => d.isRecHigh).length,
    recordLows: days.filter((d) => d.isRecLow).length,
  };
}
