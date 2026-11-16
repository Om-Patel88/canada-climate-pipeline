import { loadMeta, loadCity } from "./data.js";
import * as fmt from "./format.js";
import { hide as hideTooltip } from "./tooltip.js";
import { drawAnomaly } from "./charts/anomaly.js";
import { drawYear } from "./charts/yearview.js";
import { drawHeatmap, drawHeatLegend } from "./charts/heatmap.js";
import { drawPrecipAnnual, drawSnow, drawClimatology } from "./charts/precip.js";
import { drawCompare } from "./charts/compare.js";
import { drawCompleteness, gapNote } from "./charts/completeness.js";

const DEFAULT_CITY = "halifax";

const state = {
  meta: null,
  slug: null,
  city: null,
  year: null,
  others: null, // all five cities, once loaded
};

const $ = (id) => document.getElementById(id);

function showError(message) {
  const box = $("error");
  const p = document.createElement("p");
  p.textContent = message;
  box.appendChild(p);
  box.hidden = false;
}

function cityInfo(slug) {
  return state.meta.cities.find((c) => c.slug === slug);
}

// hash looks like "#toronto" or "#toronto/1998"
function readHash() {
  const [slug, year] = location.hash.replace(/^#/, "").split("/");
  return { slug, year: year ? Number(year) : null };
}

function writeHash() {
  const hash = `#${state.slug}${state.year ? `/${state.year}` : ""}`;
  if (location.hash !== hash) history.replaceState(null, "", hash);
}

function buildPicker() {
  const nav = $("city-picker");
  nav.innerHTML = "";
  for (const c of state.meta.cities) {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = c.name;
    b.dataset.slug = c.slug;
    b.addEventListener("click", () => selectCity(c.slug));
    nav.appendChild(b);
  }
}

function updatePicker() {
  for (const b of $("city-picker").querySelectorAll("button")) {
    b.setAttribute("aria-pressed", String(b.dataset.slug === state.slug));
  }
}

function tile(label, value, note) {
  return `<div class="tile"><div class="tile-label">${label}</div>` +
    `<div class="tile-value">${value}</div><div class="tile-note">${note}</div></div>`;
}

function renderTiles() {
  const slug = state.slug;
  const trend = state.meta.trends[slug]?.since_1953;
  const latest = [...state.city.annual].reverse().find((r) => r.complete && r.tmean != null);
  const warmest = state.meta.records[slug]?.find((r) => r.kind === "warmest_year");
  const info = cityInfo(slug);

  const html = [
    tile("Warming since 1953",
      trend ? `${fmt.rate(trend.slope_per_decade)}<span class="unit"> / decade</span>` : "–",
      trend ? `straight-line fit over ${trend.n} complete years, ${trend.first_year}-${trend.last_year}` : ""),
    tile(latest ? `Mean temperature, ${latest.year}` : "Latest complete year",
      latest ? fmt.temp(latest.tmean) : "–",
      latest ? `${fmt.anomaly(latest.anomaly)} vs 1961-1990` : ""),
    tile("Warmest year on record",
      warmest ? warmest.date : "–",
      warmest ? `mean ${fmt.temp(warmest.value)}` : ""),
    tile("Data through",
      info ? fmt.isoDate(info.last_date) : "–",
      info ? `${fmt.count(info.rows)} days since ${info.first_date.slice(0, 4)}` : ""),
  ];
  $("tiles").innerHTML = html.join("");
}

function renderYearControls() {
  const years = state.city.dailyYears;
  const select = $("year-select");
  select.innerHTML = years.map((y) => `<option value="${y}">${y}</option>`).join("");
  select.value = String(state.year);
  const i = years.indexOf(state.year);
  $("year-prev").disabled = i <= 0;
  $("year-next").disabled = i >= years.length - 1;
}

function renderYear() {
  const name = cityInfo(state.slug).name;
  const s = drawYear($("chart-year"), state.city, state.year, name);
  const parts = [`${state.year}: ${s.days} days with readings`];
  if (s.days > 0) parts.push(`${s.aboveNormal} warmer than normal`);
  parts.push(`${s.recordHighs} record high${s.recordHighs === 1 ? "" : "s"}`);
  parts.push(`${s.recordLows} record low${s.recordLows === 1 ? "" : "s"}`);
  $("year-summary").textContent = parts.join(", ") + ".";
}

function setYear(year) {
  state.year = year;
  writeHash();
  renderYearControls();
  hideTooltip();
  renderYear();
}

function renderRecords() {
  const recs = (slug, kind) => state.meta.records[slug]?.find((r) => r.kind === kind);
  const cell = (r, unit) => (r ? `${unit(r.value)}<span class="sub">${r.date.length > 4 ? fmt.isoDate(r.date) : r.date}</span>` : "–");
  const rows = state.meta.cities.map((c) => {
    const t = state.meta.trends[c.slug] || {};
    const since = (k) => (t[k] ? fmt.rate(t[k].slope_per_decade).replace(" °C", "") : "–");
    const fitNote = t.since_1953 && t.since_1953.first_year !== 1953
      ? `<span class="sub">fit from ${t.since_1953.first_year}</span>` : "";
    return `<tr class="${c.slug === state.slug ? "is-selected" : ""}">` +
      `<td>${c.name}<span class="sub">${c.province}</span></td>` +
      `<td class="num">${since("since_1953")}${fitNote}</td>` +
      `<td class="num">${since("since_1980")}</td>` +
      `<td>${cell(recs(c.slug, "warmest_year"), fmt.temp)}</td>` +
      `<td>${cell(recs(c.slug, "hottest_day"), fmt.temp)}</td>` +
      `<td>${cell(recs(c.slug, "coldest_day"), fmt.temp)}</td>` +
      `<td>${cell(recs(c.slug, "wettest_day"), fmt.mm)}</td>` +
      `<td>${cell(recs(c.slug, "snowiest_day"), fmt.cm)}</td></tr>`;
  });
  $("records-body").innerHTML = rows.join("");
}

function renderAbout() {
  const m = state.meta;
  $("about-source").innerHTML =
    `Daily observations from <a href="${m.source.url}">${m.source.name}</a>, used under the ${m.source.licence}. ` +
    `Each city joins two stations at the same airport, an older one and its automatic replacement. ` +
    `Anomalies are measured against the ${m.baseline[0]}-${m.baseline[1]} average.`;
  const generated = new Date(m.generated_at);
  const facts = [
    ["Daily rows", fmt.count(m.totals.daily_rows)],
    ["Raw rows read", fmt.count(m.totals.raw_rows)],
    ["Source files", fmt.count(m.totals.files)],
    ["Rows rejected", fmt.count(m.totals.rejects)],
    ["Data generated", `${generated.toISOString().slice(0, 16).replace("T", " ")} UTC`],
  ];
  $("about-facts").innerHTML = facts.map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join("");
}

function renderCompare() {
  if (!state.others) return;
  drawCompare($("chart-compare"), state.others, state.slug);
}

function renderCharts() {
  const name = cityInfo(state.slug).name;
  const comp = state.meta.completeness[state.slug];
  drawAnomaly($("chart-anomaly"), state.city, name, comp);
  renderYear();
  drawHeatLegend($("legend-heat"));
  const heat = $("chart-heat");
  drawHeatmap(heat, $("heat-labels"), state.city, name);
  heat.scrollLeft = heat.scrollWidth; // show the latest years first on narrow screens
  drawPrecipAnnual($("chart-precip"), state.city, name);
  drawSnow($("chart-snow"), state.city, name);
  drawClimatology($("chart-clim"), state.city, name);
  renderCompare();
  if (comp) {
    drawCompleteness($("chart-complete"), comp, name);
    $("gap-note").textContent = gapNote(comp, name);
  }
}

function renderCity() {
  const name = cityInfo(state.slug).name;
  document.querySelectorAll(".city-name").forEach((el) => { el.textContent = name; });
  updatePicker();
  renderTiles();
  renderYearControls();
  renderRecords();
  renderCharts();
}

let requestId = 0;

async function selectCity(slug, year = null) {
  if (!state.meta.cities.some((c) => c.slug === slug)) slug = DEFAULT_CITY;
  const id = ++requestId;
  hideTooltip();
  let city;
  try {
    city = await loadCity(slug);
  } catch (err) {
    showError(`${err.message}. Check your connection and pick the city again.`);
    return;
  }
  if (id !== requestId) return; // a newer click won the race
  $("error").hidden = true;
  $("error").innerHTML = "";

  state.slug = slug;
  state.city = city;
  const years = city.dailyYears;
  const wanted = year ?? state.year;
  state.year = years.includes(wanted) ? wanted : years[years.length - 1];
  writeHash();
  renderCity();
}

async function loadOthers() {
  try {
    const data = await Promise.all(state.meta.cities.map((c) => loadCity(c.slug)));
    state.others = state.meta.cities.map((c, i) => ({ slug: c.slug, name: c.name, data: data[i] }));
    renderCompare();
  } catch (err) {
    $("chart-compare").innerHTML = "";
    showError(`${err.message}. The city comparison could not be drawn.`);
  }
}

function debounce(fn, ms) {
  let t;
  return () => {
    clearTimeout(t);
    t = setTimeout(fn, ms);
  };
}

function watchLayout() {
  let lastWidth = $("main").clientWidth;
  const redraw = debounce(() => {
    if (state.city) renderCharts();
  }, 150);
  new ResizeObserver(() => {
    const w = $("main").clientWidth;
    if (w !== lastWidth) {
      lastWidth = w;
      redraw();
    }
  }).observe($("main"));
  // colours come from CSS variables, so redraw when the theme flips
  window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", redraw);
}

function wireControls() {
  $("year-select").addEventListener("change", (e) => setYear(Number(e.target.value)));
  const step = (dir) => {
    const years = state.city.dailyYears;
    const i = years.indexOf(state.year) + dir;
    if (i >= 0 && i < years.length) setYear(years[i]);
  };
  $("year-prev").addEventListener("click", () => step(-1));
  $("year-next").addEventListener("click", () => step(1));
  window.addEventListener("hashchange", () => {
    const h = readHash();
    if (h.slug !== state.slug || (h.year && h.year !== state.year)) selectCity(h.slug, h.year);
  });
}

async function start() {
  try {
    state.meta = await loadMeta();
  } catch (err) {
    showError(`${err.message}. The dashboard needs this file to start.`);
    return;
  }
  buildPicker();
  renderAbout();
  wireControls();
  const h = readHash();
  await selectCity(h.slug || DEFAULT_CITY, h.year);
  watchLayout();
  // the comparison needs every city file, so fetch those after the first paint
  requestAnimationFrame(() => setTimeout(loadOthers, 0));
}

start();
