"use strict";

const { t: tr, locale: uiLocale, marketLabel: localMarket, message: localMessage, digits, place: localPlace, englishPlace, person: localName } = window.AgriI18n;

const onionSampleData = true;
const $ = (s) => document.querySelector(s);
const page = document.body.dataset.page;
const token = () => sessionStorage.getItem("token");
const fmt = new Intl.NumberFormat(uiLocale, { maximumFractionDigits: 2 });
const number = (n) => n !== null && n !== undefined && n !== "" && Number.isFinite(Number(n)) ? fmt.format(Number(n)) : "—";
const moneyFmt = new Intl.NumberFormat(uiLocale, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const rupee = (n) => number(n) === "—" ? "—" : (Number(n) < 0 ? "−" : "") + "₹" + moneyFmt.format(Math.abs(Number(n)));
const wholeRupee = (n) => (Math.round(n) < 0 ? "−" : "") + "₹" + number(Math.abs(Math.round(n)));
const present = (n) => n !== null && n !== undefined && n !== "" && Number.isFinite(Number(n));
const make = (tag, text, className) => {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  if (className) el.className = className;
  return el;
};

async function api(path, method = "GET", body) {
  const headers = {};
  if (token()) headers.Authorization = "Bearer " + token();
  if (body) headers["Content-Type"] = "application/json";
  let res;
  try {
    res = await fetch(path, { method, headers, body: body && JSON.stringify(body) });
  } catch {
    throw new Error(tr("Could not connect to AgriRoute. Check that the backend is running and try again."));
  }
  const data = await res.json().catch(() => ({}));
  if (res.status === 401 && page !== "index" && page !== "signup") {
    sessionStorage.removeItem("token");
    location.href = "index.html";
  }
  if (!res.ok) {
    throw new Error(Array.isArray(data.detail)
      ? data.detail.map((e) => (e.field || (e.loc || []).join(".") || "Input") + ": " + (e.message || e.msg || "Invalid value")).join(", ")
      : typeof data.detail === "string" ? localMessage(data.detail) : tr("Request failed. Please try again."));
  }
  return data;
}

let messageTimer;
function show(text, type = "error") {
  const el = $("#sale-dialog")?.open ? $("#sale-message") : $("#message");
  if (!el) return;
  clearTimeout(messageTimer);
  el.textContent = localMessage(text) || "";
  el.classList.remove("success", "info");
  if (type !== "error") el.classList.add(type);
  if (el.classList.contains("toast")) {
    el.hidden = !text;
    if (text && type !== "error") messageTimer = setTimeout(() => { el.hidden = true; }, 5500);
  }
}
const formData = (form) => Object.fromEntries(new FormData(form));

function fieldReveal(el, cls = "field-reveal") {
  if (!el || el.hidden || !motionEnabled()) return;
  el.classList.remove(cls);
  void el.offsetWidth;
  el.classList.add(cls);
}
function fieldBusy(el, busy) {
  if (el) el.setAttribute("aria-busy", String(busy));
}
function fieldRowPositions(tableEl) {
  return new Map(Array.from(tableEl.querySelectorAll("tbody tr[data-market]"), row =>
    [row.dataset.market, row.getBoundingClientRect().top]));
}
function fieldReorder(tableEl, before) {
  if (!motionEnabled()) return;
  for (const row of tableEl.querySelectorAll("tbody tr[data-market]")) {
    if (!before.has(row.dataset.market) || !row.animate) continue;
    const delta = before.get(row.dataset.market) - row.getBoundingClientRect().top;
    if (Math.abs(delta) < 2) continue;
    row.animate([{transform: `translateY(${delta}px)`}, {transform: "translateY(0)"}],
      {duration: 320, easing:"cubic-bezier(.2,.75,.2,1)"});
  }
}

function onSubmit(id, handler) {
  const form = $(id);
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const button = form.querySelector('button[type="submit"],button:not([type])');
    if (button?.disabled) return;
    const old = button ? Array.from(button.childNodes).map(node => node.cloneNode(true)) : [];
    if (button) { button.disabled = true; button.textContent = tr("Working…"); fieldBusy(button, true); }
    show("");
    try { await handler(formData(form), form); } catch (err) { show(err.message); }
    finally { if (button) { fieldBusy(button, false); button.disabled = false; button.replaceChildren(...old); } }
  });
}

function fill(select, items, value, label) {
  select.replaceChildren(...items.map((i) => new Option(localMarket(label(i)), i[value])));
  if (!items.length) select.append(new Option(tr("No options available"), ""));
}

function table(id, columns, rows, emptyText = tr("No records yet")) {
  const t = $(id);
  t.replaceChildren();
  const head = t.createTHead().insertRow();
  columns.forEach(([title]) => {
    const th = make("th", title);
    th.scope = "col";
    head.append(th);
  });
  const tbody = t.createTBody();
  if (!rows?.length) {
    const cell = tbody.insertRow().insertCell();
    cell.colSpan = columns.length;
    cell.className = "table-empty";
    cell.textContent = emptyText;
    return;
  }
  rows.forEach((row) => {
    const tr = tbody.insertRow();
    columns.forEach(([title, get]) => {
      const value = get(row);
      const cell = tr.insertCell();
      cell.dataset.label = title;
      if (value instanceof Node) cell.append(value);
      else cell.textContent = value ?? "—";
    });
  });
}

async function stateList(select, chooseState = false) {
  const states = await api("/states");
  select.replaceChildren(...states.map((s) => new Option(localMarket(s), s)));
  if (chooseState) {
    const placeholder = new Option(tr("Select your state"), "", true, true);
    placeholder.disabled = true;
    select.prepend(placeholder);
    select.value = "";
  }
}

async function startSession(path, data) {
  const result = await api(path, "POST", data);
  if (!result.token) throw new Error(tr("No login token was returned."));
  sessionStorage.setItem("token", result.token);
  location.href = "loading.html";
}

const ADVICE = {
  wait: [tr("Wait 7 days"), tr("The forecast suggests waiting may yield a better return.")],
  sell_now: [tr("Sell now"), tr("Selling now is the recommended option.")],
  not_sure: [tr("No clear advantage"), tr("The evidence is too uncertain to recommend waiting or selling.")],
  no_recent_data: [tr("No recent price data"), tr("A reliable recommendation cannot be made with the available prices.")],
};
// "सुनीता" starts with the letter "सु", so whole letters are needed, not single characters.
const firstLetter = (word) => window.Intl?.Segmenter ? [...new Intl.Segmenter(uiLocale).segment(word)][0]?.segment || "" : word[0] || "";
const initials = (name) => String(localName(name) || "AgriRoute").trim().split(/\s+/).slice(0, 2).map(s => firstLetter(s).toUpperCase()).join("") || "AR";
const firstName = (me, other) => String(localName(me.name) || other).trim().split(/\s+/)[0];
const homePlace = (me, between) => [me.district, me.state].filter(Boolean).map(localPlace).join(between);
function setUser(me) {
  if ($("#avatar")) $("#avatar").textContent = initials(me.name);
  if ($("#mobile-avatar")) $("#mobile-avatar").textContent = initials(me.name);
  if ($("#account-location")) $("#account-location").textContent = homePlace(me, " · ");
  if ($("#nav-name")) $("#nav-name").textContent = firstName(me, tr("Profile"));
  if ($("#greeting")) $("#greeting").textContent = tr("Namaste, {0}.", localName(me.name) || tr("Farmer"));
  if ($("#profile-avatar")) $("#profile-avatar").textContent = initials(me.name);
  if ($("#profile-name")) $("#profile-name").textContent = localName(me.name) || tr("Farmer");
  if ($("#profile-location")) $("#profile-location").textContent = homePlace(me, ", ");
}

function bulletinDate(iso, compact = false) {
  const date = typeof iso === "string" && /^\d{4}-\d{2}-\d{2}$/.test(iso) ? new Date(iso + "T00:00:00Z") : null;
  if (!date || Number.isNaN(date.getTime())) return "—";
  const options = compact ? { day: "numeric", month: "short", timeZone: "UTC" } : { weekday: "short", day: "numeric", month: "short", year: "numeric", timeZone: "UTC" };
  return new Intl.DateTimeFormat(uiLocale, options).format(date);
}

function bulletinPriceDate(iso) {
  const date = typeof iso === "string" && /^\d{4}-\d{2}-\d{2}$/.test(iso) ? new Date(iso + "T00:00:00Z") : null;
  return date && !Number.isNaN(date.getTime()) ? new Intl.DateTimeFormat(uiLocale, { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }).format(date) : "—";
}

function setBulletinDate(iso) {
  if (!iso) {
    const now = new Date();
    iso = [now.getFullYear(), String(now.getMonth() + 1).padStart(2, "0"), String(now.getDate()).padStart(2, "0")].join("-");
  }
  for(const [id,compact] of [["#bulletin-date",false],["#mobile-date",true]]) {
    const el=$(id);if(el){el.textContent=bulletinDate(iso,compact);el.dateTime=iso;}
  }
}

function vehicleName(value) {
  return localMarket(String(value || "").replace(/[_-]+/g, " ").replace(/\b\w/g, s => s.toUpperCase()));
}

function deductionsFor(row, quantity, vehicle) {
  const net = row?.today?.net_revenue, price = row?.today?.price_per_kg;
  if (!present(net) || !present(price) || !present(quantity) || Number(quantity) <= 0) return { gross: null, deductions: null, freight: null, other: null };
  const gross = Math.round(Number(quantity) * Number(price) * 100) / 100;
  const deductions = Math.round((gross - Number(net)) * 100) / 100;
  const capacity = vehicle?.capacity_kg, rate = vehicle?.rate_per_km, km = row?.distance_km;
  const canCalculate = present(capacity) && Number(capacity) > 0 && present(rate) && Number(rate) >= 0 && present(km) && Number(km) >= 0;
  const freight = canCalculate ? Math.round(Math.ceil(Number(quantity) / Number(capacity)) * Number(km) * Number(rate) * 100) / 100 : null;
  const other = present(freight) ? Math.round((deductions - freight) * 100) / 100 : null;
  return { gross, deductions, freight, other };
}

function usableWeek(row) {
  const w = row?.week;
  return Boolean(row && !row.stale && w && [w.expected, w.low, w.high].every(present) && Number(w.low) <= Number(w.expected) && Number(w.expected) <= Number(w.high));
}

function recommendationView(res, quantity, vehicle) {
  const rows = Array.isArray(res.mandis) ? res.mandis : [];
  const fresh = rows.filter(r => !r.stale && present(r.today?.net_revenue)).sort((a, b) => Number(b.today.net_revenue) - Number(a.today.net_revenue));
  const bestToday = fresh[0] || null;
  const bestWeek = fresh.filter(usableWeek).sort((a, b) => Number(b.week.expected) - Number(a.week.expected))[0] || null;
  const supported = Object.hasOwn(ADVICE, res.advice);
  let status = supported ? res.advice : "not_sure";
  const target = fresh.find(r => r.mandi_id === res.advice_mandi_id) || null;
  if (!bestToday) status = "no_recent_data";
  if (status === "wait" && !usableWeek(target)) status = "not_sure";
  if (status === "sell_now" && !target) status = "not_sure";
  const selected = status === "no_recent_data" ? null : status === "not_sure" ? bestToday : target;
  const primaryNet = selected ? status === "wait" ? selected.week.expected : selected.today.net_revenue : null;
  const receipt = deductionsFor(selected, quantity, vehicle);
  return { rows, fresh, bestToday, bestWeek, status, selected, primaryNet, receipt };
}

function costText(n) {
  if (!present(n)) return "—";
  return Number(n) > 0 ? "−" + rupee(n) : Number(n) < 0 ? "+" + rupee(Math.abs(Number(n))) : rupee(0);
}

function marketTitle(row, names) {
  return localMarket(row?.name || names[row?.mandi_id] || row?.mandi_id || tr("Mandi"));
}

function renderBulletinLedger(view, names, quantity, vehicle) {
  const { rows, bestToday } = view;
  const values = rows.map(row => ({ ...row, ...deductionsFor(row, quantity, vehicle) }))
    .sort((a,b) => Number(!!a.stale)-Number(!!b.stale) ||
      (present(b.today?.net_revenue) ? Number(b.today.net_revenue) : -Infinity) -
      (present(a.today?.net_revenue) ? Number(a.today.net_revenue) : -Infinity));
  const topPositive = Math.max(0, ...values.filter(r=>!r.stale && present(r.today?.net_revenue)).map(r=>Number(r.today.net_revenue)));
  const netGap = r => r.stale || !bestToday || !present(r.today?.net_revenue) ? "—" : r.mandi_id === bestToday.mandi_id ? "Top" : costText(Number(bestToday.today.net_revenue) - Number(r.today?.net_revenue));
  const dateLabel = r => r.stale ? tr("{0} · Stale",tr("Price: {0}",bulletinPriceDate(r.price_date))) : tr("Price: {0}", bulletinPriceDate(r.price_date));
  table("#ranking", [
    [tr("Market / price date"), r => {
      const cell = make("span");
      cell.append(make("span", marketTitle(r, names), "market-name"), make("span", dateLabel(r), "market-date" + (r.stale ? " is-stale" : "")));
      return cell;
    }],
    [tr("Dist."), r => present(r.distance_km) ? tr("{0} km",number(r.distance_km)) : "—"],
    [tr("Gross"), r => rupee(r.gross)],
    [tr("Deductions"), r => costText(r.deductions)],
    [tr("Net revenue"), r => rupee(r.today?.net_revenue)],
    [tr("Vs. best"), r => netGap(r)==="Top" ? tr("Top") : netGap(r)]
  ], values, tr("No eligible mandis returned."));
  const tableRows = $("#ranking").querySelectorAll("tbody tr");
  values.forEach((row, i) => {
    const tr = tableRows[i];
    if (!tr) return;
    if (row.stale) tr.classList.add("stale-market");
    if (row.mandi_id === bestToday?.mandi_id) tr.classList.add("best-today");
    tr.cells[4]?.classList.add("net-column");
    if (row.mandi_id === bestToday?.mandi_id) tr.cells[5]?.classList.add("best-value");
  });
  const mobile = $("#mobile-ranking");
  mobile.replaceChildren();
  if (!values.length) mobile.append(make("li", tr("No eligible mandis returned.")));
  for (const [index,row] of values.entries()) {
    const item = make("li");
    if (row.mandi_id === bestToday?.mandi_id) item.classList.add("best-today");
    const heading = make("div",undefined,"ag-ranking-heading");
    heading.append(make("span", digits(String(index+1).padStart(2,"0")), "ag-position"), make("span", marketTitle(row, names), "mobile-market-name"), make("span", rupee(row.today?.net_revenue), "mobile-net" + (Number(row.today?.net_revenue) < 0 ? " loss" : "")));
    const info = make("p", [present(row.distance_km) ? tr("{0} km",number(row.distance_km)) : tr("Distance unavailable"), tr("Gross {0}",rupee(row.gross)), tr("Deductions {0}",costText(row.deductions))].join(" · "));
    const date = make("span", dateLabel(row) + (row.stale ? "" : netGap(row) === "Top" ? " · " + tr("Best fresh net today") : netGap(row) !== "—" ? " · " + tr("{0} vs. best",netGap(row)) : ""), "mobile-date" + (row.stale ? " is-stale" : ""));
    item.append(heading, info);
    if (!row.stale && topPositive>0 && present(row.today?.net_revenue) && Number(row.today.net_revenue)>0) {
      const track=make("div",undefined,"ag-net-track");
      track.setAttribute("aria-hidden","true");
      const bar=make("i");
      bar.style.width=(Math.max(0,Math.min(100,Number(row.today.net_revenue)/topPositive*100)))+"%";
      track.append(bar);item.append(track);
    }
    item.append(date);
    mobile.append(item);
  }
}

function renderBulletinOutlook(view, names) {
  const { bestToday, bestWeek } = view;
  $("#outlook-content").hidden = !bestToday;
  $("#outlook-empty").hidden = !!bestToday;
  $("#outlook-week").hidden = !bestWeek;
  $("#week-unavailable").hidden = !bestToday || !!bestWeek;
  if (!bestToday) return;
  $("#today-market").textContent = marketTitle(bestToday, names);
  $("#today-net").textContent = rupee(bestToday.today.net_revenue);
  if (!bestWeek) return;
  const week = bestWeek.week, today = Number(bestToday.today.net_revenue);
  const low = Number(week.low), high = Number(week.high), expected = Number(week.expected);
  $("#week-market").textContent = marketTitle(bestWeek, names);
  $("#week-net").textContent = rupee(expected);
  $("#week-range").textContent = rupee(low) + " – " + rupee(high);
  const change = Math.round((expected - today) * 100) / 100;
  $("#outlook-difference").textContent = change === 0 ? tr("The expected seven-day net equals today's best estimate.") :
    tr("Expected seven-day difference: {0}.",(change > 0 ? "+" : "−") + rupee(Math.abs(change)));
  const min = Math.min(low, today, expected), max = Math.max(high, today, expected);
  const spread = Math.max(max - min, 1), start = min - spread * 0.09, end = max + spread * 0.09;
  const pos = value => 4 + 272 * (value - start) / (end - start);
  const setLine = (id, x1, x2) => {
    const el = $(id);
    el.setAttribute("x1", String(pos(x1)));
    el.setAttribute("x2", String(pos(x2)));
  };
  setLine("#range-interval", low, high);
  setLine("#range-expected", expected, expected);
  setLine("#range-today", today, today);
}

function motionEnabled(){
  return !window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches;
}

const rollingTotals = new WeakMap();
function showRevenue(id, value) {
  const el = $(id);
  const previous = rollingTotals.get(el);
  if (previous?.frame != null) cancelAnimationFrame(previous.frame);
  const target = present(value) ? Number(value) : null;
  const finalText = rupee(target);
  const from = previous?.amount ?? 0;
  const state = {amount:target, frame:null};
  rollingTotals.set(el,state);
  el.setAttribute("aria-label",finalText);
  if (target === null || from === target || !motionEnabled() || document.hidden ||
      typeof requestAnimationFrame !== "function") {
    el.textContent = finalText;
    return;
  }
  const start = performance.now();
  const duration = previous ? 360 : 590;
  function tick(now) {
    const t = Math.max(0,Math.min(1,(now-start)/duration));
    if(t===1 || document.hidden || !motionEnabled() || el.closest("[hidden]")){
      el.textContent = finalText;
      state.amount = target;
      state.frame = null;
      return;
    }
    state.amount = from + (target-from) * (1-Math.pow(1-t,3));
    el.textContent = rupee(state.amount);
    state.frame = requestAnimationFrame(tick);
  }
  tick(start);
}

function harvestCollapse(collapsed){
  const strip=$(".harvest-strip"), button=$("#harvest-summary");
  if(!strip||!button)return;
  strip.dataset.collapsed=String(collapsed);
  button.setAttribute("aria-expanded",String(!collapsed));
  const label=button.querySelector("span");
  if(label)label.textContent=collapsed?tr("Edit"):tr("Hide");
}
function renderRecommend(res, names, harvest) {
  const { quantity, vehicle, villageLabel, vehicleLabel } = harvest;
  const view = recommendationView(res, quantity, vehicle);
  const { status, selected, primaryNet, receipt, rows, fresh } = view;
  const advice = ADVICE[status];
  const action = status === "sell_now" ? tr("Sell now") : status === "wait" ? tr("Wait 7 days") : advice[0];
  setBulletinDate(res.as_of);
  $("#recommendation-content").hidden = false;
  $("#ranking-panel").hidden = false;
  $("#rec-window").textContent = tr("Decision: {0}",action);
  $("#rec-market-label").textContent = status === "not_sure" ? tr("Best fresh mandi today") : status === "no_recent_data" ? tr("No current recommendation") : tr("Recommended mandi");
  $("#onion-outlook").href = selected?.mandi_id
    ? "forecast.html?mandi_id=" + encodeURIComponent(selected.mandi_id)
    : "forecast.html";
  $("#decision-title").textContent = selected ? marketTitle(selected, names) : tr("No recent prices");
  $("#rec-distance").textContent = selected && present(selected.distance_km) ? tr("{0} km from {1} · {2}",number(selected.distance_km),villageLabel,vehicleLabel) : "";
  $("#rec-net-label").textContent = status === "wait" ? tr("Estimated net after 7 days") : tr("Estimated net today");
  showRevenue("#rec-net",primaryNet);
  $("#rec-price-date").textContent = selected?.price_date ? tr("Price date: {0}",bulletinPriceDate(selected.price_date)) : tr("No reliable estimate");
  $("#decision-receipt").hidden = !selected;
  $("#rec-gross").textContent = rupee(receipt.gross);
  $("#rec-freight").textContent = costText(receipt.freight);
  $("#rec-other").textContent = costText(present(receipt.freight) ? receipt.other : receipt.deductions);
  $("#other-deductions-label").textContent = present(receipt.freight) ? tr("Other deductions") : tr("Total deductions");
  const second = fresh.find(r => r.mandi_id !== selected?.mandi_id);
  const gap = selected && status === "sell_now" && second && present(second.today?.net_revenue) ? Number(selected.today.net_revenue) - Number(second.today.net_revenue) : null;
  $("#runner-up").hidden = !present(gap) || gap < 0;
  $("#runner-up").textContent = present(gap) ? (gap === 0 ? tr("Same estimated net as {0}",marketTitle(second,names)) : tr("+{0} vs. {1}",rupee(gap),marketTitle(second,names))) : "";
  $("#advice").textContent = [
    advice[1],
    status === "wait" ? tr("The breakdown above is for selling today at this mandi.") : "",
    selected && Number(primaryNet) <= 0 ? tr("Estimated costs leave no positive net return.") : "",
    tr("Estimates are not guaranteed.")
  ].filter(Boolean).join(" ");
  const warnings = Array.isArray(res.warnings) ? res.warnings.map(String) : [];
  if (res.close_call) warnings.unshift(tr("Close call between top markets: compare distance and uncertainty before deciding."));
  $("#advice-warnings").replaceChildren(...warnings.map(w => make("li", localMessage(w))));
  $("#warnings-panel").hidden = !warnings.length;
  $("#lot-label").textContent = tr("Active lot");
  $("#lot-title").textContent = tr("{0} kg · Onion",number(quantity));
  $("#lot-description").textContent = villageLabel + " · " + vehicleLabel;
  const summary=$("#harvest-summary");
  if(summary){
    summary.replaceChildren(document.createTextNode(tr("{0} kg · Onion · {1}",number(quantity),vehicleLabel)),make("span",tr("Edit")));
    summary.hidden=false;harvestCollapse(true);
  }
  renderBulletinLedger(view, names, quantity, vehicle);
  renderBulletinOutlook(view, names);
  $("#rec-why").textContent = waitingReason(view, res);
  fieldReveal($("#recommendation-content"));
  fieldReveal($("#ranking-panel"));
  $("#recommendation-content").focus({preventScroll:true});
  $("#recommendation-content").scrollIntoView({block:"start"});
}

function resetBulletinResult() {
  $("#recommendation-content").hidden = true;
  $("#ranking-panel").hidden = true;
  $("#warnings-panel").hidden = true;
  harvestCollapse(false);
  if($("#harvest-summary"))$("#harvest-summary").hidden=true;
  $("#lot-label").textContent = tr("Market coverage");
  $("#lot-title").textContent = tr("Onion market");
}

let chartRows = [];
let chartIndex = -1;
let chartPoints = [];
let chartObserver;
function drawChart() {
  const cvs = $("#forecast-chart");
  if (!cvs || $("#chart-content").hidden || !chartRows.length) return;
  const { width, height } = cvs.getBoundingClientRect();
  if (width < 40 || height < 40) return;
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  cvs.width = Math.round(width * dpr);
  cvs.height = Math.round(height * dpr);
  const ctx = cvs.getContext("2d");
  ctx.scale(dpr, dpr);
  const pad = { l: 48, r: 16, t: 14, b: 40 };
  const w = width - pad.l - pad.r, h = height - pad.t - pad.b;
  const values = chartRows.flatMap(r => [r.actual, r.expected, r.low, r.high]).filter(present).map(Number);
  if (!values.length) return;
  const min = Math.min(...values), max = Math.max(...values), spread = Math.max(max - min, 1);
  const low = Math.max(0, min - spread * .13), high = max + spread * .13;
  const X = i => pad.l + (chartRows.length === 1 ? w / 2 : i / (chartRows.length - 1) * w);
  const Y = v => pad.t + h - (Number(v) - low) / (high - low) * h;
  ctx.font = '11px "Agri Devanagari", "Segoe UI", sans-serif'; ctx.textBaseline = "middle"; ctx.fillStyle = "#74877b";
  for (let i = 0; i <= 4; i++) {
    const v = low + (high - low) * i / 4;
    const y = Y(v);
    ctx.strokeStyle = "#a9bbad"; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(pad.l, y); ctx.lineTo(width-pad.r, y); ctx.stroke();
    ctx.textAlign = "right"; ctx.fillText(number(v), pad.l - 8, y);
  }
  chartPoints = chartRows.map((r, i) => X(i));
  const ticks = Math.min(chartRows.length, width < 500 ? 4 : 7);
  ctx.textAlign = "center";
  for (let i = 0; i < ticks; i++) {
    const j = ticks === 1 ? 0 : Math.round(i * (chartRows.length - 1) / (ticks - 1));
    const label = bulletinDate(chartRows[j].target_date, true);
    ctx.fillText(label, X(j), height - 17);
  }
  let segment = [];
  const fillBand = () => {
    if (segment.length < 2) { segment = []; return; }
    ctx.fillStyle = "#99a6fa40"; ctx.beginPath();
    segment.forEach((p,i) => i === 0 ? ctx.moveTo(X(p.i),Y(p.r.high)) : ctx.lineTo(X(p.i),Y(p.r.high)));
    [...segment].reverse().forEach(p => ctx.lineTo(X(p.i),Y(p.r.low))); ctx.closePath(); ctx.fill(); segment = [];
  };
  chartRows.forEach((r,i) => { if (present(r.low) && present(r.high)) segment.push({r,i}); else fillBand(); }); fillBand();
  for (const [key, color, dashed] of [["actual","#3c8f55",false],["expected","#c4821a",true]]) {
    ctx.strokeStyle=color; ctx.lineWidth=2.3; ctx.lineJoin="round"; ctx.lineCap="round"; ctx.setLineDash(dashed?[6,4]:[]);
    ctx.beginPath(); let open=false;
    chartRows.forEach((r,i)=>{if(!present(r[key])){open=false;return;} if(open)ctx.lineTo(X(i),Y(r[key]));else{ctx.moveTo(X(i),Y(r[key]));open=true;}});
    ctx.stroke(); ctx.setLineDash([]);
    if (chartRows.length === 1) {
      const v=chartRows[0][key];if(present(v)){ctx.fillStyle=color;ctx.beginPath();ctx.arc(X(0),Y(v),4,0,Math.PI*2);ctx.fill();}
    }
  }
  if(chartIndex>=0 && chartRows[chartIndex]){
    const r=chartRows[chartIndex],x=X(chartIndex);
    ctx.strokeStyle="#c4821a";ctx.lineWidth=1;ctx.setLineDash([3,3]);ctx.beginPath();ctx.moveTo(x,pad.t);ctx.lineTo(x,pad.t+h);ctx.stroke();ctx.setLineDash([]);
    for(const [key,color] of [["actual","#3c8f55"],["expected","#c4821a"]]){
      if(!present(r[key]))continue;ctx.fillStyle=color;ctx.beginPath();ctx.arc(x,Y(r[key]),4,0,Math.PI*2);ctx.fill();
    }
  }
}

function initChart() {
  const cvs = $("#forecast-chart");
  if (!cvs) return;
  const wrap = $("#chart-wrap");
  const tooltip = $("#chart-tooltip");
  cvs.addEventListener("pointermove", (e) => {
    if (!chartPoints.length || !chartRows.length) return;
    const bounds = cvs.getBoundingClientRect();
    const x = e.clientX - bounds.left;
    chartIndex = chartPoints.reduce((best, point, i) => Math.abs(point-x) < Math.abs(chartPoints[best]-x) ? i : best,0);
    const r=chartRows[chartIndex];
    tooltip.textContent = [bulletinPriceDate(r.target_date), tr("Actual: {0}",tr("{0}/kg",rupee(r.actual))), tr("Predicted: {0}",tr("{0}/kg",rupee(r.expected))), tr("Range: {0}",rupee(r.low) + "–" + rupee(r.high))].join("\n");
    tooltip.hidden=false;
    tooltip.style.left = Math.max(0,Math.min(chartPoints[chartIndex]+12,wrap.clientWidth-tooltip.offsetWidth))+"px";
    tooltip.style.top = "10px";
    drawChart();
  });
  cvs.addEventListener("pointerleave",()=>{chartIndex=-1;tooltip.hidden=true;drawChart();});
  if ("ResizeObserver" in window) { chartObserver = new ResizeObserver(drawChart); chartObserver.observe(wrap); }
  else window.addEventListener("resize",drawChart);
}

function renderComparison(res) {
  const s = res.summary || {};
  showPastCheck(s);
  const rows = Array.isArray(res.rows) ? res.rows : [];
  chartRows = rows.filter(r=>present(r.actual)||present(r.expected)).slice().sort((a,b)=>String(a.target_date).localeCompare(String(b.target_date)));
  chartIndex=-1;
  $("#chart-tooltip").hidden=true;
  $("#chart-empty").hidden=chartRows.length>0;
  $("#chart-content").hidden=!chartRows.length;
  $("#historical-chart").hidden=!chartRows.length;
  if(!chartRows.length) {
    const empty=$("#chart-empty");
    empty.replaceChildren(make("strong",tr("No predictions to compare yet")),make("p",tr("Try another mandi or forecast horizon.")));
  }
  const stats=$("#forecast-stats");stats.replaceChildren();
  for(const [label,value] of [[tr("Predictions checked"),number(s.checked)],[tr("Mean absolute error"),tr("{0}/kg",rupee(s.mae))],[tr("Average error (%)"),present(s.mape_percent)?number(s.mape_percent)+"%":"—"]]){
    const stat=make("div",undefined,"forecast-stat");stat.append(make("small",label),make("strong",value));stats.append(stat);
  }
  $("#summary").textContent=s.checked
    ? tr("Actual prices were within the prediction range {0}% of the time. Historical comparison; not a guarantee of future performance.",number(s.in_range_percent))
    : tr("No predictions can be checked yet.");
  const recent=rows.slice().sort((a,b)=>String(b.target_date).localeCompare(String(a.target_date)));
  table("#comparison", [[tr("Date"),r=>bulletinPriceDate(r.target_date)],[tr("Actual (₹/kg)"),r=>rupee(r.actual)],[tr("Predicted (₹/kg)"),r=>rupee(r.expected)],[tr("Range (₹/kg)"),r=>rupee(r.low)+"–"+rupee(r.high)],[tr("Error (₹/kg)"),r=>rupee(r.error)]], recent, tr("No comparison data."));
  $("#comparison").classList.remove("show-all");
  $("#show-comparison").hidden=recent.length<=5;
  $("#show-comparison").textContent=tr("Show all {0} comparison rows",recent.length);
  $("#show-comparison").setAttribute("aria-expanded","false");
  if(chartRows.length) requestAnimationFrame(drawChart);
}

async function marketPicker(id,me,allowCsv=false){
  const picker=$(id), outlook=id==="#forecast-feed";
  const feeds=await api("/market-catalog").catch(error=>{
    if(!allowCsv)throw error;
    show(tr("Other crop prices are unavailable right now."),"info");
    return [];
  });
  feeds.sort((a,b)=>Number(b.state===me.state)-Number(a.state===me.state));
  if(allowCsv)feeds.unshift({commodity:"Onion",state:"Maharashtra",csv:true,sample:onionSampleData});
  for(const f of feeds){
    const value=f.csv?"onion-csv":f.commodity+" · "+f.state+(f.sample?" · sample":"");
    const name=f.csv?tr("Onion planner")+" · "+localMarket(f.state):localMarket(f.commodity)+" · "+localMarket(f.state);
    picker.add(new Option(name+(f.sample?" · "+tr("sample"):""),value));
  }
  const saved=outlook?new URLSearchParams(location.search).get("feed"):sessionStorage.getItem("feed");
  if(feeds.length===0)picker.add(new Option(tr("No imported prices"),""));
  if(saved&&Array.from(picker.options).some(o=>o.value===saved))picker.value=saved;
  if(!outlook)picker.addEventListener("change",()=>sessionStorage.setItem("feed",picker.value));
  return ()=>feeds[picker.selectedIndex];
}

const feedQuery=f=>new URLSearchParams({commodity:f.commodity,state:f.state}).toString();
async function feedMarkets(feed){
  if(feed.csv)return api("/mandis");
  const rows=await api("/state-mandis?"+feedQuery(feed));
  return rows.map(m=>({...m,mandi_id:m.market_id,name:m.market+" · "+m.district}));
}

async function sellingDesk(me){
  const get=await marketPicker("#advisor-feed",me),status=$("#feed-status");
  if(!get()){
    status.textContent=tr("No other prices are available. Use the onion calculator above.");
    return;
  }
  const district=$("#advisor-district"),trips=$("#trip-rows"),result=$("#decision-result"),plan=$("#plant-result");
  let rows=[],current=[],revision=0;
  function trip(){
    const used=Array.from(trips.querySelectorAll("select"),e=>e.value);
    const next=current.find(m=>!used.includes(m.market_id));
    if(!next)return;
    const row=make("div",undefined,"advisor-trip"),select=make("select");
    fill(select,current,"market_id",m=>localMarket(m.market)+" · "+tr("{0}/kg",rupee(m.price_per_kg)));
    select.value=next.market_id;
    const label=make("label",tr("Mandi"));label.append(select);row.append(label);
    for(const [key,title] of [["km",tr("Distance (km)")],["hours",tr("Hours")],["transport_rs",tr("Trip cost (₹)")],["fees_rs",tr("Fees (₹)")]]){
      const el=make("input"),field=make("label",title);
      el.type="number";el.step="any";el.min="0";el.required=true;el.dataset.key=key;
      if(key==="fees_rs")el.value="0";
      field.append(el);row.append(field);
    }
    if(used.length){
      const remove=make("button",tr("Remove"),"bulletin-secondary");remove.type="button";
      remove.onclick=()=>{revision++;row.remove();result.hidden=true;buttons();};
      row.append(remove);
    }
    trips.append(row);result.hidden=true;revision++;buttons();
  }
  function buttons(){$("#add-trip").hidden=trips.children.length>=Math.min(10,current.length);}
  function draw(){
    revision++;result.hidden=plan.hidden=true;trips.replaceChildren();
    const list=rows.filter(m=>m.district===district.value).sort((a,b)=>b.price_per_kg-a.price_per_kg);
    current=list.filter(m=>!m.stale);
    const board=$("#quote-board");board.replaceChildren();
    for(const m of current.slice(0,3)){
      const card=make("article");
      card.append(make("span",localMarket(m.market)),make("strong",tr("{0}/kg",rupee(m.price_per_kg))),make("small",bulletinPriceDate(m.price_date)));
      board.append(card);
    }
    $("#trip-form").hidden=!current.length;
    if(!current.length)board.append(make("p",tr("No recent quotes in this district. Check past seasons below.")));
    else trip();
  }
  async function load(){
    const key=++revision,f=get();
    $("#advisor-body").hidden=true;status.textContent=tr("Loading prices…");
    const data=await feedMarkets(f);
    if(key!==revision)return;
    rows=data;
    const places=Array.from(new Set(rows.map(m=>m.district)));
    district.replaceChildren(...places.map(d=>new Option(localMarket(d),d)));
    if(places.includes(me.district))district.value=me.district;
    status.textContent=(f.sample?tr("Synthetic demo")+" · ":"")+tr("{0} markets in {1} · Latest report {2}",f.markets,localMarket(f.state),bulletinPriceDate(f.latest));
    $("#advisor-body").hidden=false;draw();
  }
  $("#add-trip").onclick=trip;district.onchange=draw;
  $("#advisor-feed").onchange=()=>load().catch(e=>status.textContent=localMessage(e.message));
  $("#trip-form").oninput=()=>{revision++;result.hidden=true;};
  $("#plant-form").oninput=()=>{revision++;plan.hidden=true;};
  onSubmit("#trip-form",async d=>{
    const key=++revision,{commodity,state}=get(),routes={};
    for(const row of trips.children){
      const id=row.querySelector("select").value;
      if(routes[id])throw new Error(tr("Choose a different mandi for each trip."));
      routes[id]=Object.fromEntries(Array.from(row.querySelectorAll("input"),v=>[v.dataset.key,Number(v.value)]));
    }
    const r=await api("/insights/decision","POST",{commodity,state,trips:routes,quantity_kg:+d.quantity,
      time_value_per_hour:+d.hourly,storage_loss_7d:+d.loss/100,storage_rs_7d:+d.storage,
      trader_offer_per_kg:d.offer?+d.offer:null});
    if(key!==revision)return;
    const labels={sell_now:tr("Consider selling now"),wait:tr("Consider holding for seven days"),avoid_trip:tr("Trip costs exceed returns"),not_sure:tr("Timing uncertain")};
    const market=id=>localMarket(r.results.find(m=>m.market_id===id)?.market);
    const best=r.best_now==="trader"?tr("Trader pickup"):market(r.best_now);
    result.replaceChildren(make("h3",labels[r.advice]));
    if(best)result.append(make("p",tr("Best option today · {0}",best)));
    if(r.advice==="wait")result.append(make("p",tr("Forecast destination · {0}",market(r.destination))));
    for(const m of r.results)result.append(make("p",localMarket(m.market)+" · "+tr("{0} net today",rupee(m.net_rs))+" · "+
      (m.week_net_rs?tr("{0} estimated after storage",rupee(m.week_net_rs.expected)):tr("Insufficient history for a forecast"))));
    if(r.bargain){
      result.append(make("h3",tr("Negotiation range {0}",tr("{0}/kg",r.bargain.indicative_range_per_kg.map(rupee).join(" – ")))));
      for(const text of r.bargain.talking_points)result.append(make("p",localMessage(text)));
    }
    result.hidden=false;
  });
  onSubmit("#plant-form",async d=>{
    const key=++revision;
    const r=await api("/insights/plan?"+feedQuery(get())+"&"+new URLSearchParams({district:district.value,maturity_days:d.days}));
    if(key!==revision)return;
    plan.replaceChildren(make("h3",r.candidate_sowing_window.map(bulletinPriceDate).join(" – ")),
      make("p",tr("Possible sowing window based on {0}.",digits(r.years.join(", ")))+" "+localMessage(r.warning)));
    plan.hidden=false;
  });
  await load();
}

async function dashboard(){
  if(location.hash==="#forecast-section"){location.replace("forecast.html");return;}
  if(location.hash==="#sales-section"){location.replace("sales.html");return;}
  setBulletinDate();
  $("#onion-sample").hidden = !onionSampleData;
  $("#rec-demo").hidden = !onionSampleData;
  const submit = $("#calculate-button"), form = $("#recommend");
  $("#retry-setup").onclick = () => location.reload();
  const summary=$("#harvest-summary");
  if(summary)summary.onclick=()=>harvestCollapse($(".harvest-strip").dataset.collapsed!=="true");
  api("/dashboard").then(d => {
    $("#metric-sales").textContent = number(d.total_sales);
    $("#metric-quantity").textContent = number(d.total_quantity_kg);
    showRevenue("#metric-revenue",d.total_net_amount);
    $("#totals").textContent = tr("Sales: {0}, quantity: {1} kg, money received: {2}",number(d.total_sales),number(d.total_quantity_kg),rupee(d.total_net_amount));
  }).catch(() => {
    $("#sales-status").textContent = tr("Could not load recorded sales totals. Open the sales ledger to retry.");
    $("#sales-status").hidden = false;
  });
  try {
    const [me,mandis,vehicles,villages] = await Promise.all([api("/me"),api("/mandis"),api("/vehicles"),api("/villages")]);
    setUser(me);
    const tools = $("#other-tools");
    const openTools = () => {
      if (!tools.open) return;
      tools.removeEventListener("toggle", openTools);
      sellingDesk(me).catch(e => $("#feed-status").textContent = localMessage(e.message));
    };
    tools.addEventListener("toggle", openTools);
    openTools();
    $("#greeting").textContent = tr("Namaskar, {0}.", firstName(me, tr("Farmer")));
    $("#account-location").textContent = homePlace(me, " · ");
    $("#mobile-avatar").textContent = initials(me.name);
    const names = Object.fromEntries(mandis.map(m => [m.mandi_id,m.name]));
    api("/sales").then(sales=>{
      const list=$("#recent-sales");
      if(!list)return;
      const recent=(Array.isArray(sales)?sales:[]).slice().sort((a,b)=>String(b.sale_date).localeCompare(String(a.sale_date))).slice(0,3);
      list.replaceChildren();
      if(!recent.length){list.append(make("li",tr("No recorded sales yet.")));return;}
      for(const sale of recent){
        const row=make("li"), info=make("div");
        info.append(make("strong",[sale.commodity && localMarket(sale.commodity),localMarket(sale.market_name||names[sale.mandi_id]||sale.mandi_id||"—")].filter(Boolean).join(" · ")),make("p",tr("{0} kg · {1}",number(sale.quantity_kg),bulletinPriceDate(sale.sale_date))));
        row.append(make("i","₹","coin"),info,make("strong",rupee(sale.net_amount),"recent-net"));list.append(row);
      }
    }).catch(()=>{const list=$("#recent-sales");if(list)list.replaceChildren(make("li",tr("Recent sales could not be loaded. Open Sales to retry.")));});
    const vehicleMap = Object.fromEntries(vehicles.map(v => [v.vehicle_type,v]));
    const villageSelect = form.elements.village_id, vehicleSelect = form.elements.vehicle_type;
    fill(villageSelect,villages,"village_id",v=>v.name);
    fill(vehicleSelect,vehicles,"vehicle_type",v=>vehicleName(v.vehicle_type));
    $("#market-total").textContent = number(mandis.length);
    $("#available-count").textContent = tr("{0} markets", number(mandis.length));
    $("#lot-description").textContent = tr("{0} supported markets", number(mandis.length));
    const entries = mandis.map(m => {
      const item = make("li");
      const link = make("a");
      link.href = "forecast.html?mandi_id="+encodeURIComponent(m.mandi_id);
      link.append(make("strong", localMarket(m.name || m.mandi_id)), make("span", m.latest_price_date ? tr("Price: {0}",bulletinPriceDate(m.latest_price_date)) : tr("No price date")));
      item.append(link);
      return item;
    });
    $("#markets").classList.toggle("many", mandis.length > 8);
    $("#market-list").replaceChildren(...(entries.length ? entries : [make("li", tr("No markets are currently available."))]));
    const search = $("#market-search");
    search.oninput = () => {
      const term = search.value.trim().toLocaleLowerCase();
      entries.forEach((item,i)=>{
        const m=mandis[i];
        item.hidden = ![m.name,m.mandi_id,item.firstChild.firstChild.textContent].some(name=>String(name||"").toLocaleLowerCase().includes(term));
      });
      $("#no-match").hidden = !entries.length || entries.some(item=>!item.hidden);
    };
    search.oninput();
    for (const mode of ["list","grid"]) {
      $("#"+mode+"-view").onclick = () => {
        $("#market-list").classList.toggle("compact",mode==="list");
        $("#list-view").setAttribute("aria-pressed",String(mode==="list"));
        $("#grid-view").setAttribute("aria-pressed",String(mode==="grid"));
      };
    }
    if (!villages.length || !vehicles.length || !mandis.length) {
      $("#setup-error-text").textContent = tr("No supported village, vehicle or market data is available yet.");
      $("#setup-error").hidden = false;
      return;
    }
    let revision = 0, busy = false;
    form.addEventListener("input", () => {
      revision++;
      if (!$("#recommendation-content").hidden) {
        resetBulletinResult();
        $("#lot-description").textContent = tr("{0} supported markets", number(mandis.length));
        if (!busy) submit.textContent = tr("Show where to sell");
      }
    });
    form.addEventListener("submit", async e => {
      e.preventDefault();
      if (busy || !form.reportValidity()) return;
      const data = formData(form);
      const currentRevision = revision;
      const quantity = Number(data.quantity_kg);
      const harvest = { quantity, vehicle: vehicleMap[data.vehicle_type], villageLabel: villageSelect.selectedOptions[0]?.textContent || data.village_id, vehicleLabel: vehicleSelect.selectedOptions[0]?.textContent || vehicleName(data.vehicle_type) };
      busy = true;
      submit.disabled = true;
      submit.textContent = tr("Comparing…"); fieldBusy(submit, true);
      show("");
      try {
        const res = await api("/recommend","POST",{village_id:data.village_id,vehicle_type:data.vehicle_type,quantity_kg:quantity});
        if (currentRevision === revision) renderRecommend(res,names,harvest);
      } catch (err) {
        if (currentRevision === revision) {
          resetBulletinResult();
          $("#lot-description").textContent = tr("{0} supported markets", number(mandis.length));
          show(err.message);
        }
      } finally {
        busy = false;
        fieldBusy(submit, false);
        submit.disabled = false;
        submit.textContent = $("#recommendation-content").hidden ? tr("Show where to sell") : tr("Update comparison");
      }
    });
    submit.disabled = false;
  } catch (err) {
    $("#setup-error-text").textContent = localMessage(err.message);
    $("#setup-error").hidden = false;
    $("#market-list").replaceChildren(make("li", tr("Market details could not be loaded.")));
    $("#recent-sales").replaceChildren(make("li",tr("Recent sales could not be loaded.")));
  }
}
let priceHistory = [], priceForecast = null;
function endpointDate(iso, days) {
  const date = new Date(iso + "T00:00:00Z");
  if (!Number.isFinite(date.getTime())) return null;
  date.setUTCDate(date.getUTCDate() + Number(days));
  return date.toISOString().slice(0, 10);
}
function drawPricePlot() {
  const plot = $("#price-plot");
  if (!plot || !priceHistory.length && !priceForecast) return;
  const w = Math.max(265, plot.clientWidth || 600), h = Math.max(190, plot.clientHeight || 240);
  const pad = {l:42,r:25,t:22,b:34}, chartW=w-pad.l-pad.r, chartH=h-pad.t-pad.b;
  const dates=priceHistory.map(row=>Date.parse(row.date));
  const forecastDate=priceForecast ? Date.parse(endpointDate(priceForecast.as_of,priceForecast.horizon_days)) : null;
  if(present(forecastDate))dates.push(forecastDate);
  const values=priceHistory.map(row=>Number(row.price_per_kg));
  if(priceForecast)values.push(Number(priceForecast.low),Number(priceForecast.high),Number(priceForecast.expected));
  const left=Math.min(...dates), right=Math.max(left+86400000,...dates);
  const vmin=Math.min(...values), vmax=Math.max(...values), spread=Math.max(vmax-vmin,1);
  const rough=(spread*1.2)/4, power=Math.pow(10,Math.floor(Math.log10(rough)));
  const step=([1,2,2.5,5,10].find(n=>n*power>=rough)||10)*power;
  const low=Math.max(0,Math.floor((vmin-spread*.08)/step)*step), high=Math.max(low+step,Math.ceil((vmax+spread*.08)/step)*step);
  const X=d=>pad.l+(d-left)/(right-left)*chartW;
  const Y=v=>pad.t+chartH*(1-(v-low)/(high-low));
  const svg=(tag,attrs,content)=>{
    const el=document.createElementNS("http://www.w3.org/2000/svg",tag);
    for(const [key,value] of Object.entries(attrs))el.setAttribute(key,value);
    if(content!==undefined)el.textContent=content;
    plot.append(el);return el;
  };
  plot.replaceChildren();plot.setAttribute("viewBox",`0 0 ${w} ${h}`);
  const last=priceHistory.at(-1);
  if(priceForecast&&last){
    const x=X(Date.parse(last.date));
    svg("rect",{x,y:pad.t,width:Math.max(0,X(forecastDate)-x),height:chartH,fill:"#293643","fill-opacity":.68});
  }
  for(let i=0;i<=Math.round((high-low)/step);i++){
    const val=low+i*step,y=Y(val);
    svg("line",{x1:pad.l,x2:w-pad.r,y1:y,y2:y,stroke:"#365057","stroke-width":.8});
    svg("text",{x:pad.l-7,y:y+4,"text-anchor":"end",fill:"#74877b"},number(val));
  }
  const ticks=w<470?3:5;
  for(let i=0;i<ticks;i++){
    const d=left+(right-left)*i/(ticks-1);
    if(priceForecast&&i===ticks-1)continue;
    svg("text",{x:X(d),y:h-12,"text-anchor":i===0?"start":i===ticks-1?"end":"middle",fill:"#74877b"},new Intl.DateTimeFormat(uiLocale,{day:"numeric",month:"short",timeZone:"UTC"}).format(new Date(d)));
  }
  if(priceHistory.length){
    const points = priceHistory.map(r=>X(Date.parse(r.date))+","+Y(r.price_per_kg));
    if (points.length>1) svg("polygon", {points: points.concat([X(Date.parse(last.date))+","+(pad.t+chartH), X(Date.parse(priceHistory[0].date))+","+(pad.t+chartH)]).join(" "), fill:"#52dcb4","fill-opacity":.12});
    svg("polyline",{pathLength:1,points:points.join(" "),fill:"none",stroke:"#3c8f55","stroke-width":2.4,"stroke-linecap":"round","stroke-linejoin":"round"});
    for (const r of priceHistory) {
      const dot=svg("circle",{cx:X(Date.parse(r.date)),cy:Y(r.price_per_kg),r:r===last?4:2.2,fill:"#3c8f55",class:"field-price-point"});
      const title=document.createElementNS("http://www.w3.org/2000/svg","title");
      title.textContent=tr("{0} · {1} observed",bulletinPriceDate(r.date),tr("{0}/kg",rupee(r.price_per_kg)));
      dot.append(title);
    }
  }
  if(priceForecast){
    const x=X(forecastDate),y=Y(priceForecast.expected);
    const last=priceHistory.at(-1);
    if(last)svg("line",{x1:X(Date.parse(last.date)),y1:Y(last.price_per_kg),x2:x,y2:y,stroke:"#c4821a","stroke-width":1.8,"stroke-dasharray":"5 4"});
    svg("line",{x1:x,x2:x,y1:Y(priceForecast.high),y2:Y(priceForecast.low),stroke:"#b7b4ff","stroke-width":3});
    for(const v of [priceForecast.high,priceForecast.low])svg("line",{x1:x-5,x2:x+5,y1:Y(v),y2:Y(v),stroke:"#b7b4ff","stroke-width":2});
    const dot=svg("circle",{cx:x,cy:y,r:5,fill:"#c4821a",class:"field-price-point"});
    const title=document.createElementNS("http://www.w3.org/2000/svg","title");
    title.textContent=tr("{0} · {1} expected; range {2}",bulletinPriceDate(endpointDate(priceForecast.as_of,priceForecast.horizon_days)),tr("{0}/kg",rupee(priceForecast.expected)),rupee(priceForecast.low)+" – "+rupee(priceForecast.high));
    dot.append(title);
    svg("text",{x:x-5,y:h-12,"text-anchor":"end",fill:"#c4821a"},bulletinDate(endpointDate(priceForecast.as_of,priceForecast.horizon_days),true));
  }
}
function renderCurrent(history, forecast, error, historyError="") {
  priceHistory=(Array.isArray(history)?history:[]).filter(r=>present(r.price_per_kg)&&Number.isFinite(Date.parse(r.date))).sort((a,b)=>a.date.localeCompare(b.date));
  priceForecast=forecast&&forecast.as_of&&[forecast.expected,forecast.low,forecast.high].every(present)&&endpointDate(forecast.as_of,forecast.horizon_days)?forecast:null;
  const last=priceHistory.at(-1), target=priceForecast?endpointDate(priceForecast.as_of,priceForecast.horizon_days):null;
  $("#observed-price").textContent=last?tr("{0}/kg",rupee(last.price_per_kg)):"—";
  $("#observed-date").textContent=last?tr("Price date: {0}",bulletinPriceDate(last.date)):tr("No observed prices");
  $("#expected-label").textContent=priceForecast?tr("{0}-day predicted price",priceForecast.horizon_days):tr("Predicted price");
  $("#expected-price").textContent=priceForecast?tr("{0}/kg",rupee(priceForecast.expected)):"—";
  $("#expected-date").textContent=target?tr("Target: {0}",bulletinPriceDate(target)):tr("Unavailable");
  $("#expected-range").textContent=priceForecast?rupee(priceForecast.low)+" – "+rupee(priceForecast.high):"—";
  const difference=last&&priceForecast?Math.round((Number(priceForecast.expected)-Number(last.price_per_kg))*100)/100:null;
  $("#expected-change").textContent=present(difference)?tr("{0} vs last observed",tr("{0}/kg",(difference>0?"+":"")+rupee(difference))):"";
  $("#forecast-date").textContent=priceForecast?tr("As of {0}",bulletinPriceDate(priceForecast.as_of)):"";
  $("#current-status").textContent=[historyError?tr("Price history: {0}",localMessage(historyError)):"",error?tr("Forecast unavailable: {0}",localMessage(error)):priceForecast?tr("Dashed connector shows the forecast endpoint only, not a daily forecast."):tr("No forecast available.")].filter(Boolean).join(" ");
  $("#history-plot").hidden=!priceHistory.length&&!priceForecast;
  $("#price-data").hidden=!priceHistory.length&&!priceForecast;
  const rows=priceHistory.map(r=>({date:r.date,type:tr("Observed"),price:r.price_per_kg}));
  if(priceForecast)rows.push({date:target,type:tr("Forecast endpoint"),price:priceForecast.expected,low:priceForecast.low,high:priceForecast.high});
  table("#history-table",[[tr("Date"),r=>bulletinPriceDate(r.date)],[tr("Type"),r=>r.type],[tr("₹/kg"),r=>rupee(r.price)],[tr("Forecast range"),r=>present(r.low)?rupee(r.low)+" – "+rupee(r.high):"—"]],rows,tr("No price data."));
  if(rows.length)requestAnimationFrame(()=>{drawPricePlot();fieldReveal($("#history-plot"),"field-chart-reveal");});
  fieldReveal($("#current-metrics"));
  const picker=$("#compare").elements.mandi_id;
  showOutlookTop(last, priceForecast, target, picker.selectedOptions[0]?.textContent || "", $("#forecast-feed").value==="onion-csv");
}
async function forecastPage(){
  table("#comparison",[[tr("Date"),r=>r.target_date],[tr("Predicted"),r=>r.expected],[tr("Actual"),r=>r.actual]],[],tr("Select a mandi and compare first."));
  initChart();
  if("ResizeObserver" in window)new ResizeObserver(drawPricePlot).observe($("#price-plot"));
  else window.addEventListener("resize",drawPricePlot);
  $(".historical-chart").addEventListener("toggle",()=>requestAnimationFrame(drawChart));
  const me=await api("/me");
  setUser(me);
  const form=$("#compare"), select=form.elements.mandi_id;
  $("#lot-quantity").oninput=showLotEffect;
  $("#show-comparison").onclick=()=>{
    const expanded=$("#comparison").classList.toggle("show-all");
    $("#show-comparison").setAttribute("aria-expanded",String(expanded));
    $("#show-comparison").textContent=expanded?tr("Show recent 5 rows"):tr("Show all {0} comparison rows",$("#comparison").querySelectorAll("tbody tr").length);
  };
  const selected=await marketPicker("#forecast-feed",me,true);
  const csvOption=$("#csv-one-day");
  csvOption.hidden=!selected()?.csv;csvOption.querySelector("input").disabled=csvOption.hidden;
  const mandis=await feedMarkets(selected());
  fill(select,mandis,"mandi_id",m=>m.name);
  const requested=new URLSearchParams(location.search).get("mandi_id");
  if(selected().csv && requested && mandis.some(m=>String(m.mandi_id)===requested))select.value=requested;
  $("#forecast-feed").onchange=event=>{
    const feed=event.target.value;
    location.replace(feed==="onion-csv"?"forecast.html":"forecast.html?feed="+encodeURIComponent(feed));
  };
  const clear=()=>{
    fieldBusy($(".price-chart-panel"),false);
    priceHistory=[];priceForecast=null;chartRows=[];
    $("#history-plot").hidden=true;$("#price-data").hidden=true;$("#chart-content").hidden=true;$("#chart-empty").hidden=false;$("#historical-chart").hidden=true;$("#show-comparison").hidden=true;
    for(const id of ["#observed-price","#expected-price","#expected-range"])$(id).textContent="—";
    for(const id of ["#observed-date","#expected-date","#forecast-date","#expected-change"])$(id).textContent="";
    $("#expected-label").textContent=tr("Predicted price");
    $("#current-status").textContent=tr("Compare prices for the selected mandi and horizon.");
    $("#chart-empty").textContent=tr("Choose Compare prices to view historical predictions.");
    table("#comparison",[[tr("Date"),r=>r.target_date],[tr("Predicted"),r=>r.expected],[tr("Actual"),r=>r.actual]],[],tr("No comparison yet."));
  };
  let revision=0;
  form.addEventListener("change",()=>{revision++;clear();});
  async function load(data){
    if(!data.mandi_id)return;
    const key=++revision;
    clear();fieldBusy($(".price-chart-panel"),true);$("#current-status").textContent=tr("Loading price history and forecast…");$("#chart-empty").textContent=tr("Checking historical predictions…");
    const mandi=encodeURIComponent(data.mandi_id),horizon=encodeURIComponent(data.horizon);
    const f=selected(),q=new URLSearchParams({commodity:f.commodity,market_id:data.mandi_id,horizon});
    const [hist,forecast,comparison]=await Promise.allSettled(f.csv?[
      api("/prices/"+mandi+"?days=30"),api("/forecast?mandi_id="+mandi+"&horizon="+horizon),api("/compare/"+mandi+"?horizon="+horizon)
    ]:[api("/insights/history?"+q),api("/insights/forecast?"+q),api("/compare/"+mandi+"?"+q)]);
    if(key!==revision)return;
    fieldBusy($(".price-chart-panel"),false);
    renderCurrent(hist.status==="fulfilled"?hist.value:[],forecast.status==="fulfilled"?forecast.value:null,forecast.status==="rejected"?forecast.reason.message:"",hist.status==="rejected"?hist.reason.message:"");
    if(comparison.status==="fulfilled")renderComparison(comparison.value);
    else{$("#chart-empty").hidden=false;$("#chart-content").hidden=true;$("#chart-empty").textContent=tr("Historical comparison unavailable: {0}",localMessage(comparison.reason.message));}
  }
  onSubmit("#compare",load);
  if(mandis.length){
    const b=form.querySelector('button[type="submit"]');
    b.disabled=true;fieldBusy(b,true);try{await load(formData(form));}finally{fieldBusy(b,false);b.disabled=false;}
  }else{$("#current-status").textContent=tr("No supported mandis are available.");form.querySelector('button[type="submit"]').disabled=true;}
}
async function salesPage(){
  table("#sales",[[tr("Date"),r=>r.sale_date],[tr("Mandi"),r=>r.mandi_id],[tr("Net (₹)"),r=>rupee(r.net_amount)]],[],tr("Loading sales…"));
  $("#by-mandi-summary").textContent=tr("Loading sales…");
  $("#by-buyer-summary").textContent=tr("Loading sales…");
  const me=await api("/me");
  setUser(me);
  const selected=await marketPicker("#sale-feed",me,true),names={};
  let version=0;
  async function loadSaleMarkets(){
    const key=++version,select=$("#sale select[name=mandi_id]");
    select.replaceChildren();
    const rows=await feedMarkets(selected());
    if(key!==version)return;
    fill(select,rows,"mandi_id",m=>m.name);
  }
  $("#sale-feed").onchange=()=>loadSaleMarkets().catch(e=>show(e.message));
  await loadSaleMarkets();
  $("#open-sale").disabled=false;
  $("#open-sale").onclick=()=>{$("#sale-message").textContent="";$("#sale-dialog").showModal();};
  $("#close-sale").onclick=()=>$("#sale-dialog").close();
  const deleteSale=async id=>{
    if(!confirm(tr("Delete this sale record?")))return;
    try{await api("/sales/"+encodeURIComponent(id),"DELETE");await refresh();show(tr("Sale deleted."),"success");}catch(e){show(e.message);}
  };
  function renderMobileSales(sales){
    const list=$("#mobile-sales");list.replaceChildren();
    if(!sales.length){list.append(make("li",tr("No sales recorded yet."),"bulletin-muted"));return;}
    for(const r of sales){
      const li=make("li"), top=make("div",undefined,"mobile-sale-top");
      top.append(make("strong",localMarket(r.commodity)+" · "+localMarket(names[r.mandi_id]||r.mandi_id)),make("strong",rupee(r.net_amount)));
      const meta=make("p",bulletinPriceDate(r.sale_date)+" · "+localName(r.buyer_name)+" · "+tr("{0} kg",number(r.quantity_kg))+" @ "+tr("{0}/kg",rupee(r.price_per_kg)),"bulletin-muted");
      const details=make("details"), summary=make("summary",tr("Receipt details"));
      details.append(summary,make("p",tr("Expenses: {0} · Mandi price: {1}",rupee(r.expenses),present(r.market_price)?tr("{0}/kg",rupee(r.market_price)):tr("Unavailable")),"bulletin-muted"));
      if(r.notes)details.append(make("p",r.notes,"bulletin-muted"));
      const b=make("button",tr("Delete sale"));b.type="button";b.onclick=()=>deleteSale(r.id);
      details.append(b);li.append(top,meta,details);list.append(li);
    }
  }
  function renderGroups(id,groups,groupName){
    const root=$(id);root.replaceChildren();
    if(!groups?.length){root.append(make("p",tr("No sales recorded yet."),"bulletin-muted"));return;}
    const highest=Math.max(...groups.map(g=>Number(g.net_amount)),1);
    for(const group of groups){
      const row=make("div",undefined,"sales-group-row"),info=make("div");
      info.append(make("strong",groupName(group)),make("small",tr(Number(group.sales)===1?"{0} sale · {1} kg":"{0} sales · {1} kg",number(group.sales),number(group.quantity_kg))));
      row.append(info,make("strong",rupee(group.net_amount),"group-money"));
      row.style.setProperty("--w",Math.max(0,Number(group.net_amount))/highest*100+"%");root.append(row);
    }
  }
  async function refresh(){
    const [d,sales]=await Promise.all([api("/dashboard"),api("/sales")]);
    for(const r of sales)names[r.mandi_id]=r.market_name;
    $("#metric-sales").textContent=number(d.total_sales);
    $("#metric-quantity").textContent=number(d.total_quantity_kg);
    showRevenue("#metric-revenue",d.total_net_amount);
    showRevenue("#metric-gross",sales.reduce((sum,r)=>sum+Number(r.quantity_kg)*Number(r.price_per_kg),0));
    $("#metric-expenses").textContent=costText(sales.reduce((sum,r)=>sum+Number(r.expenses),0));
    showSalesTop(d, sales);
    $("#totals").textContent=tr("Sales: {0}, quantity: {1} kg, money received: {2}",number(d.total_sales),number(d.total_quantity_kg),rupee(d.total_net_amount));
    table("#sales",[[tr("Mandi / sale date"),r=>{
      const block=make("div",undefined,"receipt-name");block.append(make("strong",localMarket(r.commodity)+" · "+localMarket(names[r.mandi_id]||r.mandi_id)),make("small",bulletinPriceDate(r.sale_date)));return block;
    }],[tr("Buyer"),r=>localName(r.buyer_name)],[tr("Qty (kg)"),r=>number(r.quantity_kg)],[tr("Sale price / kg"),r=>{
      const block=make("div",undefined,"receipt-price");block.append(make("strong",rupee(r.price_per_kg)),make("small",tr("Mandi rate: {0}",present(r.market_price)?rupee(r.market_price):"—")));return block;
    }],[tr("Expenses"),r=>rupee(r.expenses)],[tr("Net received"),r=>make("strong",rupee(r.net_amount),"receipt-net")],[tr("Notes / action"),r=>{
      const b=make("button",tr("Delete"));b.type="button";
      b.onclick=()=>deleteSale(r.id);
      const wrap=make("div",undefined,"receipt-action");
      if(r.notes)wrap.append(make("small",r.notes));
      wrap.append(b);return wrap;
    }]],sales,tr("No sales recorded yet."));
    renderMobileSales(sales);
    renderGroups("#by-mandi-summary",d.by_mandi,r=>localMarket(names[r.mandi_id]||r.mandi_id));
    renderGroups("#by-buyer-summary",d.by_buyer,r=>localName(r.buyer_name));
  }
  onSubmit("#sale",async(data,form)=>{
    for(const k of ["quantity_kg","price_per_kg","expenses"])data[k]=Number(data[k]);
    data.commodity=selected().commodity;
    await api("/sales","POST",data);const index=$("#sale-feed").selectedIndex;form.reset();$("#sale-feed").selectedIndex=index;$("#sale-dialog").close();await refresh();show(tr("Sale recorded successfully."),"success");
  });
  await refresh();
}
async function loadingPage(){
  if(!token()){location.replace("index.html");return;}
  const retry=$("#loading-retry"), status=$("#loading-status");
  let firstEntry=true;
  const enter=async()=>{
    retry.hidden=true;
    $("#session-recovery").hidden=true;$("#session-progress").hidden=false;
    status.textContent=tr("Checking your session…");
    try{
      const intro = firstEntry && motionEnabled() ? new Promise(resolve=>setTimeout(resolve,1800)) : Promise.resolve();
      firstEntry=false;
      await Promise.all([api("/me"),intro]);
      location.replace("dashboard.html");
    }catch(e){
      status.textContent=localMessage(e.message);
      $("#session-progress").hidden=true;$("#session-recovery").hidden=false;retry.hidden=false;
    }
  };
  retry.onclick=enter;
  if(new URLSearchParams(location.search).get("preview")==="1"){
    status.textContent=tr("Checking your session…");
    try{
      await api("/me");
      $("#session-progress").hidden=true;
      status.textContent=tr("Loading screen preview");
      const link=make("a",tr("Return to dashboard"),"loading-preview-link");link.href="dashboard.html";status.after(link);
    }catch(e){status.textContent=localMessage(e.message);$("#session-progress").hidden=true;$("#session-recovery").hidden=false;retry.hidden=false;}
    return;
  }
  await enter();
}

async function profile(){
  const form=$("#profile");
  await stateList(form.elements.state);
  const me=await api("/me");
  setUser(me);
  for(const k of ["name","phone","email","state","district","address","pincode"])form.elements[k].value=me[k]??"";
  // Show the name and place in the chosen language. What the farmer did not change is saved as it was.
  const shown={name:localName(me.name),district:localPlace(me.district),address:localPlace(me.address)};
  for(const k in shown)form.elements[k].value=shown[k]??"";
  onSubmit("#profile",async data=>{
    for(const k in shown)if(data[k]===shown[k])data[k]=me[k];
    data.district=englishPlace(data.district);
    const updated=await api("/me","PUT",data);setUser(updated);show(tr("Profile changes saved."),"success");
  });
  form.querySelector('button[type="submit"]').disabled=false;
  connectPreferences();
  api("/dashboard").then(showProfileFacts).catch(()=>{});
  $("#delete").disabled=false;
  const dialog=$("#delete-dialog"),confirmButton=$("#confirm-delete"),cancel=$("#cancel-delete");
  $("#delete").onclick=()=>{$("#delete-status").textContent="";dialog.showModal();};
  cancel.onclick=()=>dialog.close();
  dialog.addEventListener("cancel",e=>{if(confirmButton.disabled)e.preventDefault();});
  confirmButton.onclick=async()=>{
    confirmButton.disabled=true;cancel.disabled=true;$("#delete-status").textContent="";
    try{await api("/me","DELETE");sessionStorage.removeItem("token");location.href="signup.html";}catch(e){$("#delete-status").textContent=localMessage(e.message);confirmButton.disabled=false;cancel.disabled=false;}
  };
}

function rankResultView(response) {
  const rows=(Array.isArray(response?.results)?response.results:[]).filter(r=>r.market_id && present(r.net_amount))
    .slice().sort((a,b)=>Number(!!a.stale)-Number(!!b.stale)||Number(b.net_amount)-Number(a.net_amount));
  const fresh=rows.filter(r=>!r.stale), best=fresh[0]||null;
  return {rows,fresh,best,rank:new Map(rows.map((r,i)=>[r.market_id,i+1]))};
}
async function mandiPage(){
  const form=$("#best"),state=form.elements.state,quantity=form.elements.quantity_kg;
  const button=$("#calculate-rank-bottom"),tableEl=$("#mandis"),district=$("#district");
  const costs=Object.create(null);
  let all=[],km={},loadKey=0,revision=0,busy=false,ready=false,view=null;
  const distanceText=id=>km[id]&&present(km[id].km)?(km[id].approximate?tr("{0} · approx.",tr("{0} km",number(km[id].km))):tr("{0} km",number(km[id].km))):"—";
  const setButton=()=>{button.disabled=busy||!ready||!all.length;fieldBusy(button,busy);button.textContent=busy?tr("Calculating…"):view?tr("Recalculate ranking"):tr("Calculate ranking");};
  function cell(row,cls,label,value){
    const td=row.insertCell();td.className=cls;td.dataset.label=label;
    if(value instanceof Node)td.append(value);else td.textContent=value??"—";
    return td;
  }
  const column=(value,meta,cls)=>{
    const el=make("div",undefined,"rank-cell-stack");
    el.append(make("strong",value));
    if(meta)el.append(make("small",meta,cls));
    return el;
  };
  function clearResult(){
    revision++;
    const had=!!view;
    view=null;
    $("#ranked-panel").hidden=true;setButton();
    if(!had)return;
    showMandiTop(all,null);
    $("#rank-instruction").textContent=tr("Inputs changed. Calculate again to update the ranking.");
    tableEl.querySelectorAll("tbody tr[data-market]").forEach(marketRow=>{
      marketRow.classList.remove("rank-best","ranked-row");
      marketRow.querySelector(".rank-pos").textContent="—";
      marketRow.querySelector(".rank-gross").textContent="—";
      marketRow.querySelector(".rank-total").textContent="—";
      marketRow.querySelector(".rank-net-cell").replaceChildren(make("strong","—"),make("small",tr("Recalculate")));
    });
  }
  function draw(){
    showMandiTop(all,view);
    tableEl.classList.toggle("nodist",!Object.keys(km).length);
    const query=district.value.trim().toLowerCase(),ranks=view?.rank;
    const resultMap=new Map(view?.rows.map(r=>[r.market_id,r])||[]);
    // All results retain the server's fresh-first ordering. Unentered markets follow.
    const list=all.filter(m=>String(m.district||"").toLowerCase().includes(query)||String(localMarket(m.district)||"").toLowerCase().includes(query)).slice();
    if(view)list.sort((a,b)=>(ranks.get(a.market_id)??1e9)-(ranks.get(b.market_id)??1e9));
    $("#count").textContent=tr("{0} of {1} markets",list.length,all.length)+(all.some(m=>m.is_sample)?" · "+tr("Synthetic sample data"):"");
    tableEl.replaceChildren();
    const headers=[["#","rank-pos"],[tr("Mandi"),"rank-market"],[tr("Road distance"),"rank-distance"],[tr("Latest price (₹/kg)"),"rank-price"],[tr("Your transport cost (₹/quintal)"),"rank-freight"],[tr("Gross sale"),"rank-gross"],[tr("Transport total"),"rank-total"],[tr("After transport"),"rank-net-cell"]];
    const head=tableEl.createTHead().insertRow();
    for(const [label,cls] of headers){const th=make("th",label,cls);th.scope="col";head.append(th);}
    const tbody=tableEl.createTBody();
    if(!list.length){const marketRow=tbody.insertRow();const td=marketRow.insertCell();td.colSpan=headers.length;td.className="table-empty";td.textContent=ready?tr("No markets match this selection."):tr("Loading market prices…");return;}
    for(const m of list){
      const r=resultMap.get(m.market_id),current=r||m,marketRow=tbody.insertRow();
      marketRow.dataset.market=m.market_id;
      if(r)marketRow.classList.add("ranked-row");
      if(r && view.best?.market_id===m.market_id && Number(r.net_amount)>0)marketRow.classList.add("rank-best");
      if(current.stale)marketRow.classList.add("rank-stale");
      cell(marketRow,"rank-pos",tr("Rank"),r?digits(String(ranks.get(m.market_id)).padStart(2,"0")):"—");
      cell(marketRow,"rank-market",tr("Mandi"),column(localMarket(current.market),localMarket(current.district)));
      cell(marketRow,"rank-distance",tr("Distance"),distanceText(m.market_id));
      cell(marketRow,"rank-price",tr("Observed / kg"),column(rupee(current.price_per_kg),(current.stale?tr("{0} · Stale",bulletinPriceDate(current.price_date)):bulletinPriceDate(current.price_date)),current.stale?"rank-old":""));
      const input=document.createElement("input");
      input.type="number";input.id="freight-"+m.market_id;input.min="0";input.max="100000";input.step="any";input.inputMode="decimal";input.placeholder=tr("Enter rate");
      input.setAttribute("aria-label",tr("Transport rupees per quintal for {0}",localMarket(current.market)));input.value=costs[m.market_id]??"";
      input.oninput=()=>{costs[m.market_id]=input.value;clearResult();};
      cell(marketRow,"rank-freight",tr("Your transport cost (₹/quintal)"),input);
      cell(marketRow,"rank-gross",tr("Gross"),r?rupee(r.sale_amount):"—");
      cell(marketRow,"rank-total",tr("Transport total"),r?rupee(r.transport_cost):"—");
      let diff=tr("Not calculated");
      if(r){
        if(r.stale)diff=tr("Stale price");
        else if(view.best?.market_id===r.market_id)diff=Number(r.net_amount)>0?tr("Best fresh"):tr("Highest fresh");
        else if(view.best)diff=tr("{0} vs best",rupee(Number(r.net_amount)-Number(view.best.net_amount)));
        else diff=tr("No fresh comparison");
      }
      const td=cell(marketRow,"rank-net-cell",tr("After transport"),make("strong",r?rupee(r.net_amount):"—"));
      td.append(make("small",diff));
    }
  }
  async function load(){
    const key=++loadKey,chosen=state.value;ready=false;clearResult();all=[];km={};
    for(const k of Object.keys(costs))delete costs[k];
    $("#from").textContent="";$("#rank-instruction").textContent=tr("Enter transport in ₹ per quintal for markets you want to rank.");
    draw();
    try{
      const rows=chosen?await api("/state-mandis?"+feedQuery(selected())):[];
      if(key!==loadKey)return;
      all=Array.isArray(rows)?rows:[];ready=true;draw();setButton();
    }catch(e){if(key===loadKey){ready=true;draw();setButton();show(e.message);}return;}
    if(!all.length)return;
    $("#from").textContent=tr("Checking road distances…");
    try{
      const res=await api("/mandi-distances?"+feedQuery(selected()));
      if(key!==loadKey)return;
      km=res.distances||{};
      tableEl.classList.toggle("nodist",!Object.keys(km).length);
      const msg=String(res.message||"");
      $("#from").textContent=(res.configured===false||msg.includes("ORS_API_KEY"))
        ? tr("Road distances are currently unavailable. Enter your transport rates manually.")
        : msg.includes("address")||msg.includes("Profile")||msg.includes("Road distances from")?msg:"";
      tableEl.querySelectorAll("tbody tr[data-market]").forEach(tr=>{tr.querySelector(".rank-distance").textContent=distanceText(tr.dataset.market);});
    }catch(e){if(key===loadKey)$("#from").textContent=tr("Road distances could not be loaded. Manual rates are still available.");}
  }
  state.onchange=()=>load();
  district.oninput=draw;
  quantity.oninput=clearResult;
  form.addEventListener("submit",async e=>{
    e.preventDefault();
    if(busy||!ready||!form.reportValidity())return;
    const validMarkets=new Set(all.map(m=>m.market_id));
    const entered=Object.entries(costs).filter(([k,v])=>validMarkets.has(k)&&v!=="");
    if(!entered.length){show(tr("Enter a transport rate for at least one mandi."));return;}
    if(entered.length>200){show(tr("Compare up to 200 mandis at a time."));return;}
    if(entered.some(([,v])=>!present(v)||Number(v)<0||Number(v)>100000)){show(tr("Transport rates must be between ₹0 and ₹1,00,000 per quintal."));return;}
    const inputQty=Number(quantity.value);if(!present(inputQty)||inputQty<=0||inputQty>100000){show(tr("Enter a quantity between 0 and 100,000 kg."));return;}
    const chosen=state.value,key=++revision;busy=true;setButton();show("");
    try{
      const res=await api("/best-mandi","POST",{state:chosen,commodity:selected().commodity,quantity_kg:inputQty,costs:Object.fromEntries(entered.map(([k,v])=>[k,Number(v)]))});
      if(key!==revision||state.value!==chosen)return;
      const before=fieldRowPositions(tableEl);
      view=rankResultView(res);draw();
      const best=view.best,positive=best&&Number(best.net_amount)>0,runner=view.fresh[1];
      $("#ranked-panel").hidden=false;
      $("#rank-label").textContent=positive?tr("Best mandi for you"):best?tr("No positive fresh return"):tr("No fresh recommendation");
      $("#rank-winner").textContent=best?localMarket(best.market):tr("Check market prices");
      $("#rank-context").textContent=tr("{0} kg · {1} ranked markets",number(inputQty),view.rows.length)+(view.rows.some(r=>r.is_sample)?" · "+tr("Synthetic sample data"):"");
      showRevenue("#rank-net",best?.net_amount);
      $(".rank-lead-value").hidden=!best;
      $("#rank-per-kg").textContent=best?tr("That is {0} per kg",rupee(Number(best.net_amount)/inputQty)):"";
      $("#rank-difference").textContent=best&&runner?tr("{0} above next fresh mandi",rupee(Number(best.net_amount)-Number(runner.net_amount))):"";
      $("#result").textContent=!best?tr("Fresh price data is unavailable. Verify rates before dispatch."):!positive?tr("Transport equals or exceeds the sale value. Other expenses are not included."):tr("Commission, loading and other expenses are not deducted.");
      $("#rank-instruction").textContent=tr("Change any rate or quantity and recalculate to update the comparison.");
      // Measure after the result summary appears so only the rank reorder, not the new summary height, contributes.
      const previousFirst=Math.min(...before.values());
      const firstVisible=tableEl.querySelector("tbody tr[data-market]");
      if(firstVisible && Number.isFinite(previousFirst)){
        const shift=firstVisible.getBoundingClientRect().top-previousFirst;
        for(const [id,pos] of before)before.set(id,pos+shift);
        fieldReorder(tableEl,before);
      }
      fieldReveal($("#ranked-panel"));
      // Keep the summary and input table in one flow. On mobile, reveal the result after using the bottom button.
      if(e.submitter===$("#calculate-rank-bottom"))$("#ranked-panel").scrollIntoView({behavior:motionEnabled()?"smooth":"auto",block:"start"});
    }catch(err){if(key===revision)show(err.message);}
    finally{busy=false;setButton();}
  });
  const me=await api("/me");setUser(me);
  const selected=await marketPicker("#rank-feed",me);
  state.value=selected()?.state||"";
  $("#rank-feed").onchange=()=>{state.value=selected().state;district.value="";load();};
  await load();
}

function bindUI(){
  document.querySelectorAll(".password-toggle").forEach(btn=>{
    btn.onclick=()=>{
      const input=btn.parentElement.querySelector("input");
      const showPassword=input.type==="password";
      input.type=showPassword?"text":"password";btn.textContent=showPassword?tr("Hide"):tr("Show");btn.setAttribute("aria-label",showPassword?tr("Hide password"):tr("Show password"));
    };
  });

}

async function start(){
  bindUI();
  if($("#mobile-date") || $("#bulletin-date"))setBulletinDate();
  if(!["index","signup"].includes(page)&&!token()){location.replace("index.html");return;}
  if($("#logout")){
    $("#logout").onclick=async()=>{try{await api("/auth/logout","POST");}catch{}sessionStorage.removeItem("token");location.href="index.html";};
  }
  if(page==="index")onSubmit("#login",d=>startSession("/auth/login",d));
  if(page==="signup"){
    onSubmit("#signup",d=>startSession("/auth/signup",{...d,district:englishPlace(d.district)}));
    $("#send_otp").onclick=async()=>{
      const b=$("#send_otp");
      if(b.disabled)return;
      show("");b.disabled=true;b.textContent=tr("Sending…");
      try{
        const phone=$("[name=phone]").value;
        if(!/^[6-9][0-9]{9}$/.test(phone))throw new Error(tr("Enter a valid 10-digit mobile number."));
        const email=$("[name=email]").value.trim();
        if(!email||!$("[name=email]").validity.valid)throw new Error(tr("Enter a valid email address."));
        const res=await api("/auth/otp/request","POST",{phone,email});
        show(localMessage(res.message)+(res.test_otp?" "+tr("Test OTP: {0}",res.test_otp):""),"info");
      }catch(e){show(e.message);}finally{b.disabled=false;b.textContent=tr("Send OTP");}
    };
    await stateList($("select[name=state]"), true);
  }
  if(page==="loading")await loadingPage();
  if(page==="dashboard")await dashboard();
  if(page==="forecast")await forecastPage();
  if(page==="sales")await salesPage();
  if(page==="profile")await profile();
  if(page==="mandis")await mandiPage();
}
start().catch(e=>show(e.message));
