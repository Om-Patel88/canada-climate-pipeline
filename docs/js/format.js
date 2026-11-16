import * as d3 from "https://cdn.jsdelivr.net/npm/d3@7.9.0/+esm";

const signed = d3.format("+.1f");
const signed2 = d3.format("+.2f");
const fixed1 = d3.format(".1f");
const whole = d3.format(",.0f");

const MONTHS = ["January", "February", "March", "April", "May", "June", "July",
  "August", "September", "October", "November", "December"];

export const monthName = (m) => MONTHS[m - 1];
export const monthShort = (m) => MONTHS[m - 1].slice(0, 3);

const dash = "–";

export function temp(v) {
  return v == null ? dash : `${fixed1(v)} °C`;
}

export function anomaly(v) {
  // avoid printing "+0.0" or "-0.0" for values that round to zero
  if (v == null) return dash;
  return Math.abs(v) < 0.05 ? "0.0 °C" : `${signed(v)} °C`;
}

export function rate(v) {
  return v == null ? dash : `${signed2(v)} °C`;
}

export function mm(v) {
  return v == null ? dash : `${whole(v)} mm`;
}

export function cm(v) {
  return v == null ? dash : `${whole(v)} cm`;
}

export function count(v) {
  return v == null ? dash : whole(v);
}

export function pct(v) {
  return v == null ? dash : `${Math.round(v * 100)}%`;
}

const longDate = d3.utcFormat("%B %-d, %Y");
export function date(d) {
  return longDate(d);
}

export function isoDate(s) {
  const [y, m, d] = s.split("-").map(Number);
  return `${monthName(m)} ${d}, ${y}`;
}
