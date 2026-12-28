"use strict";
// Text is always added with textContent, never innerHTML, to block injected scripts.
const $ = (s) => document.querySelector(s);
const page = document.body.dataset.page;
const token = () => sessionStorage.getItem("token");

async function api(path, method = "GET", body) {
  const headers = {};
  if (token()) headers.Authorization = "Bearer " + token();
  if (body) headers["Content-Type"] = "application/json";
  const res = await fetch(path, { method, headers, body: body && JSON.stringify(body) });
  const data = await res.json().catch(() => ({}));
  if (res.status === 401 && page !== "index") {
    sessionStorage.removeItem("token");
    location.href = "index.html";
  }
  if (!res.ok) {
    throw new Error(Array.isArray(data.detail)
      ? data.detail.map((e) => e.field + ": " + e.message).join(", ")
      : data.detail || "Request failed");
  }
  return data;
}

const show = (text) => { $("#message").textContent = text; };
const formData = (form) => Object.fromEntries(new FormData(form));

function onSubmit(id, handler) {
  $(id).addEventListener("submit", async (e) => {
    e.preventDefault();
    show("");
    try { await handler(formData(e.target), e.target); } catch (err) { show(err.message); }
  });
}

function fill(select, items, value, label) {
  select.replaceChildren(...items.map((i) => new Option(label(i), i[value])));
}

function table(id, columns, rows) {
  const t = $(id);
  t.replaceChildren();
  if (!rows.length) { t.insertRow().insertCell().textContent = "Nothing yet"; return; }
  const head = t.insertRow();
  columns.forEach(([title]) => {
    const th = document.createElement("th");
    th.textContent = title;
    head.append(th);
  });
  rows.forEach((row) => {
    const tr = t.insertRow();
    columns.forEach(([, get]) => {
      const value = get(row);
      const cell = tr.insertCell();
      if (value instanceof Node) cell.append(value);
      else cell.textContent = value ?? "-";
    });
  });
}

async function stateList(select) {
  const states = await api("/states");
  select.replaceChildren(...states.map((s) => new Option(s, s)));
}

async function startSession(path, data) {
  sessionStorage.setItem("token", (await api(path, "POST", data)).token);
  location.href = "dashboard.html";
}

const ADVICE = {
  wait: "Wait 7 days", sell_now: "Sell now",
  not_sure: "Not sure: the evidence is weak", no_recent_data: "No recent price data",
};

async function dashboard() {
  const [me, mandis, vehicles] = await Promise.all([api("/me"), api("/mandis"), api("/vehicles")]);
  const names = Object.fromEntries(mandis.map((m) => [m.mandi_id, m.name]));
  document.querySelectorAll("select[name=mandi_id]").forEach((s) =>
    fill(s, mandis, "mandi_id", (m) => m.name));
  fill($("select[name=village_id]"), await api("/villages"), "village_id", (v) => v.name);
  fill($("select[name=vehicle_type]"), vehicles, "vehicle_type", (v) => v.vehicle_type);

  async function refresh() {
    const [d, sales] = await Promise.all([api("/dashboard"), api("/sales")]);
    $("#totals").textContent = `Namaste ${me.name}. Sales: ${d.total_sales}, ` +
      `quantity: ${d.total_quantity_kg} kg, money received: Rs ${d.total_net_amount}`;
    table("#sales", [["Date", (r) => r.sale_date], ["Mandi", (r) => names[r.mandi_id]],
      ["Buyer", (r) => r.buyer_name], ["Kg", (r) => r.quantity_kg],
      ["My Rs/kg", (r) => r.price_per_kg], ["Mandi Rs/kg", (r) => r.market_price],
      ["Net Rs", (r) => r.net_amount], ["Notes", (r) => r.notes],
      ["", (r) => {
        const b = document.createElement("button");
        b.textContent = "Delete";
        b.onclick = async () => {
          if (!confirm("Delete this record?")) return;
          try { await api("/sales/" + r.id, "DELETE"); await refresh(); } catch (e) { show(e.message); }
        };
        return b;
      }]], sales);
    const totals = [["Sales", (r) => r.sales], ["Kg", (r) => r.quantity_kg], ["Net Rs", (r) => r.net_amount]];
    table("#by_mandi", [["Mandi", (r) => names[r.mandi_id]], ...totals], d.by_mandi);
    table("#by_buyer", [["Buyer", (r) => r.buyer_name], ...totals], d.by_buyer);
  }

  onSubmit("#recommend", async (data) => {
    const res = await api("/recommend", "POST", {
      village_id: data.village_id, vehicle_type: data.vehicle_type, quantity_kg: Number(data.quantity_kg),
    });
    const where = res.advice_mandi_id ? " (" + names[res.advice_mandi_id] + ")" : "";
    $("#advice").textContent = [ADVICE[res.advice] + where,
      res.close_call ? "Close call between the top mandis." : "", ...res.warnings].join(" ");
    table("#ranking", [["Mandi", (r) => r.name], ["Km", (r) => r.distance_km],
      ["Price date", (r) => r.price_date], ["Net today Rs", (r) => r.today.net_revenue],
      ["In 7 days Rs", (r) => r.week && `${r.week.low} to ${r.week.high}`]], res.mandis);
  });

  onSubmit("#sale", async (data, form) => {
    for (const k of ["quantity_kg", "price_per_kg", "expenses"]) data[k] = Number(data[k]);
    await api("/sales", "POST", data);
    form.reset();
    await refresh();
  });

  onSubmit("#compare", async (data) => {
    const res = await api(`/compare/${data.mandi_id}?horizon=${data.horizon}`);
    const s = res.summary;
    $("#summary").textContent = s.checked
      ? `Checked ${s.checked} predictions. Average error Rs ${s.mae}/kg (${s.mape_percent}%). ` +
        `Actual price was inside the range ${s.in_range_percent}% of the time.`
      : "No predictions can be checked yet.";
    table("#comparison", [["For date", (r) => r.target_date], ["Predicted", (r) => r.expected],
      ["Range", (r) => `${r.low} to ${r.high}`], ["Actual", (r) => r.actual],
      ["Error", (r) => r.error]], res.rows);
  });

  await refresh();
}

async function profile() {
  const form = $("#profile");
  await stateList(form.elements.state);
  const me = await api("/me");
  for (const k of ["name", "phone", "email", "state", "district", "address", "pincode"]) form.elements[k].value = me[k];
  onSubmit("#profile", async (data) => {
    await api("/me", "PUT", data);
    show("Saved");
  });
  $("#delete").onclick = async () => {
    if (!confirm("This removes your account and all records. Continue?")) return;
    try {
      await api("/me", "DELETE");
      sessionStorage.removeItem("token");
      location.href = "signup.html";
    } catch (e) { show(e.message); }
  };
}

async function mandiPage() {
  const [me, states] = await Promise.all([api("/me"), api("/market-states")]);
  const state = $("select[name=state]");
  state.replaceChildren(...states.map((s) => new Option(s, s)));
  if (states.includes(me.state)) state.value = me.state;
  let all = [];
  let km = {};
  const distanceText = (id) => (km[id] ? km[id].km + (km[id].approximate ? " (approx)" : "") : "-");

  async function loadDistances() {
    const chosen = state.value;
    $("#from").textContent = "Finding distances...";
    try {
      const res = await api("/mandi-distances?state=" + encodeURIComponent(chosen));
      if (chosen !== state.value) return;  // the farmer picked another state meanwhile
      km = res.distances;
      $("#from").textContent = res.message;
      all.sort((a, b) => (km[a.market_id]?.km ?? 1e9) - (km[b.market_id]?.km ?? 1e9));
      draw();
    } catch (e) { $("#from").textContent = e.message; }
  }
  const costs = {};  // kept while filtering by district

  function draw() {
    const text = $("#district").value.trim().toLowerCase();
    const rows = all.filter((m) => m.district.toLowerCase().includes(text));
    table("#mandis", [["Mandi", (m) => m.market], ["District", (m) => m.district],
      ["Road km", (m) => distanceText(m.market_id)], ["Rs/kg", (m) => m.price_per_kg], ["Price date", (m) => m.price_date + (m.stale ? " (old)" : "")],
      ["My transport Rs per quintal", (m) => {
        const input = document.createElement("input");
        input.type = "number";
        input.min = "0";
        input.step = "any";
        input.value = costs[m.market_id] ?? "";
        input.oninput = () => { costs[m.market_id] = input.value; };
        return input;
      }]], rows);
  }

  async function load() {
    $("#result").textContent = "";
    $("#ranked").replaceChildren();
    for (const k of Object.keys(costs)) delete costs[k];
    all = state.value ? await api("/state-mandis?state=" + encodeURIComponent(state.value)) : [];
    $("#count").textContent = `${all.length} mandis with onion prices` +
      (all.some((m) => m.is_sample) ? " (FAKE sample data)" : "");
    km = {};
    draw();
    if (all.length) loadDistances();
  }

  if (me.state && !states.includes(me.state)) show("No price data yet for " + me.state);
  state.onchange = () => load().catch((e) => show(e.message));
  $("#district").oninput = draw;

  onSubmit("#best", async (data) => {
    const entered = Object.entries(costs).filter(([, v]) => v !== "");
    if (!entered.length) throw new Error("Enter the transport cost for at least one mandi");
    const res = await api("/best-mandi", "POST", {
      state: state.value, quantity_kg: Number(data.quantity_kg),
      costs: Object.fromEntries(entered.map(([k, v]) => [k, Number(v)])),
    });
    $("#result").textContent = res.message;
    table("#ranked", [["Mandi", (r) => r.market], ["Road km", (r) => distanceText(r.market_id)], ["Sale Rs", (r) => r.sale_amount],
      ["Transport Rs", (r) => r.transport_cost], ["You keep Rs", (r) => r.net_amount],
      ["Note", (r) => (r.stale ? "Old price" : "")]], res.results);
  });

  await load();
}

async function start() {
  if ($("#logout")) {
    if (!token()) { location.href = "index.html"; return; }
    $("#logout").onclick = async () => {
      try { await api("/auth/logout", "POST"); } catch (e) { /* already logged out */ }
      sessionStorage.removeItem("token");
      location.href = "index.html";
    };
  }
  if (page === "index") onSubmit("#login", (d) => startSession("/auth/login", d));
  if (page === "signup") {
    onSubmit("#signup", (d) => startSession("/auth/signup", d));
    $("#send_otp").onclick = async () => {
      show("");
      try {
        const phone = $("[name=phone]").value;
        const email = $("[name=email]").value.trim();
        const res = await api("/auth/otp/request", "POST", { phone, email });
        show(res.message + (res.test_otp ? " Test OTP: " + res.test_otp : ""));
      } catch (e) { show(e.message); }
    };
    await stateList($("select[name=state]"));
  }
  if (page === "dashboard") await dashboard();
  if (page === "profile") await profile();
  if (page === "mandis") await mandiPage();
}

start().catch((e) => show(e.message));
