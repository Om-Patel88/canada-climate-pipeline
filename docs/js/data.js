const DAY_MS = 86400000;

// days before each month in a leap year; the doy arrays use leap-year numbering
const LEAP_CUM = [0, 31, 60, 91, 121, 152, 182, 213, 244, 274, 305, 335];

let metaPromise = null;
const cityCache = new Map();

async function getJSON(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`Could not load ${url} (HTTP ${res.status})`);
  return res.json();
}

export function loadMeta() {
  if (!metaPromise) {
    metaPromise = getJSON("data/meta.json");
    metaPromise.catch(() => { metaPromise = null; });
  }
  return metaPromise;
}

export function loadCity(slug) {
  if (!cityCache.has(slug)) {
    const p = getJSON(`data/${slug}.json`).then(prepareCity);
    // don't cache a failed request, so picking the city again retries
    p.catch(() => cityCache.delete(slug));
    cityCache.set(slug, p);
  }
  return cityCache.get(slug);
}

export function parseDate(s) {
  const [y, m, d] = s.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d));
}

// 0-based index into the 366-slot doy arrays
export function doyIndex(date) {
  return LEAP_CUM[date.getUTCMonth()] + date.getUTCDate() - 1;
}

function prepareCity(raw) {
  const a = raw.annual;
  const byYear = new Map();
  a.year.forEach((year, i) => {
    byYear.set(year, {
      year,
      tmean: a.tmean[i],
      anomaly: a.anomaly[i],
      rolling: a.anomaly_rolling[i],
      precip: a.precip[i],
      rain: a.rain[i],
      snow: a.snow[i],
      frostDays: a.frost_days[i],
      hotDays: a.hot_days[i],
      complete: a.complete[i],
    });
  });

  // fill missing years with empty rows so charts get one slot per calendar year
  const firstYear = a.year[0];
  const lastYear = a.year[a.year.length - 1];
  const annual = [];
  for (let y = firstYear; y <= lastYear; y++) {
    annual.push(byYear.get(y) || {
      year: y, tmean: null, anomaly: null, rolling: null, precip: null, rain: null,
      snow: null, frostDays: null, hotDays: null, complete: false,
    });
  }

  const m = raw.monthly;
  const monthly = new Map();
  m.year.forEach((year, i) => {
    monthly.set(`${year}-${m.month[i]}`, {
      year,
      month: m.month[i],
      tmean: m.tmean[i],
      anomaly: m.anomaly[i],
      precip: m.precip[i],
      snow: m.snow[i],
      complete: m.complete[i],
    });
  });

  const start = parseDate(raw.daily.start);
  const daily = { start, tmax: raw.daily.tmax, tmin: raw.daily.tmin, precip: raw.daily.precip };
  const n = daily.tmax.length;
  const end = new Date(start.getTime() + (n - 1) * DAY_MS);

  // years that have at least one temperature reading
  const yearsWithData = new Set();
  for (let i = 0; i < n; i++) {
    if (daily.tmax[i] != null || daily.tmin[i] != null) {
      yearsWithData.add(new Date(start.getTime() + i * DAY_MS).getUTCFullYear());
    }
  }

  return {
    slug: raw.slug,
    annual,
    firstYear,
    lastYear,
    monthly,
    normals: raw.normals,
    doy: raw.doy,
    daily,
    end,
    dailyYears: [...yearsWithData].sort((x, y) => x - y),
  };
}

// every calendar day of a year with its readings and doy slot
export function daysOfYear(city, year) {
  const days = [];
  const { start, tmax, tmin, precip } = city.daily;
  for (let t = Date.UTC(year, 0, 1); t < Date.UTC(year + 1, 0, 1); t += DAY_MS) {
    const date = new Date(t);
    const i = Math.round((t - start.getTime()) / DAY_MS);
    const inRange = i >= 0 && i < tmax.length;
    days.push({
      date,
      slot: doyIndex(date),
      tmax: inRange ? tmax[i] : null,
      tmin: inRange ? tmin[i] : null,
      precip: inRange ? precip[i] : null,
    });
  }
  return days;
}
