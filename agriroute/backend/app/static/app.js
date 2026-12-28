"use strict";

const $ = (s) => document.querySelector(s);
const page = document.body.dataset.page;
const token = () => sessionStorage.getItem("token");
const fmt = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 });
const number = (n) => n !== null && n !== undefined && n !== "" && Number.isFinite(Number(n)) ? fmt.format(Number(n)) : "—";
const rupee = (n) => number(n) === "—" ? "—" : "₹" + number(n);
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
    throw new Error("Could not connect to AgriRoute. Check that the backend is running and try again.");
  }
  const data = await res.json().catch(() => ({}));
  if (res.status === 401 && page !== "index" && page !== "signup") {
    sessionStorage.removeItem("token");
    location.href = "index.html";
  }
  if (!res.ok) {
    throw new Error(Array.isArray(data.detail)
      ? data.detail.map((e) => (e.field || (e.loc || []).join(".") || "Input") + ": " + (e.message || e.msg || "Invalid value")).join(", ")
      : typeof data.detail === "string" ? data.detail : "Request failed. Please try again.");
  }
  return data;
}

let messageTimer;
function show(text, type = "error") {
  const el = $("#sale-dialog")?.open ? $("#sale-message") : $("#message");
  if (!el) return;
  clearTimeout(messageTimer);
  el.textContent = text || "";
  el.classList.remove("success", "info");
  if (type !== "error") el.classList.add(type);
  if (el.classList.contains("toast")) {
    el.hidden = !text;
    if (text && type !== "error") messageTimer = setTimeout(() => { el.hidden = true; }, 5500);
  }
}
const formData = (form) => Object.fromEntries(new FormData(form));

function onSubmit(id, handler) {
  const form = $(id);
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const button = form.querySelector('button[type="submit"],button:not([type])');
    if (button?.disabled) return;
    const old = button ? Array.from(button.childNodes).map(node => node.cloneNode(true)) : [];
    if (button) { button.disabled = true; button.textContent = "Working…"; }
    show("");
    try { await handler(formData(form), form); } catch (err) { show(err.message); }
    finally { if (button) { button.disabled = false; button.replaceChildren(...old); } }
  });
}

function fill(select, items, value, label) {
  select.replaceChildren(...items.map((i) => new Option(label(i), i[value])));
  if (!items.length) select.append(new Option("No options available", ""));
}

function table(id, columns, rows, emptyText = "No records yet") {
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
    columns.forEach(([, get]) => {
      const value = get(row);
      const cell = tr.insertCell();
      if (value instanceof Node) cell.append(value);
      else cell.textContent = value ?? "—";
    });
  });
}

async function stateList(select, chooseState = false) {
  const states = await api("/states");
  select.replaceChildren(...states.map((s) => new Option(s, s)));
  if (chooseState) {
    const placeholder = new Option("Select your state", "", true, true);
    placeholder.disabled = true;
    select.prepend(placeholder);
    select.value = "";
  }
}

async function startSession(path, data) {
  const result = await api(path, "POST", data);
  if (!result.token) throw new Error("No login token was returned.");
  sessionStorage.setItem("token", result.token);
  location.href = "loading.html";
}

const ADVICE = {
  wait: ["Wait 7 days", "The forecast suggests waiting may yield a better return."],
  sell_now: ["Sell now", "Selling now is the recommended option."],
  not_sure: ["No clear advantage", "The evidence is too uncertain to recommend waiting or selling."],
  no_recent_data: ["No recent price data", "A reliable recommendation cannot be made with the available prices."],
};
const initials = (name) => String(name || "AgriRoute").trim().split(/\s+/).slice(0, 2).map(s => s[0]?.toUpperCase() || "").join("") || "AR";
function setUser(me) {
  if ($("#avatar")) $("#avatar").textContent = initials(me.name);
  if ($("#nav-name")) $("#nav-name").textContent = String(me.name || "Profile").trim().split(/\s+/)[0];
  if ($("#greeting")) $("#greeting").textContent = "Namaste, " + (me.name || "farmer") + ".";
  if ($("#profile-avatar")) $("#profile-avatar").textContent = initials(me.name);
  if ($("#profile-name")) $("#profile-name").textContent = me.name || "Farmer";
  if ($("#profile-location")) $("#profile-location").textContent = [me.district, me.state].filter(Boolean).join(", ");
}

function renderRecommend(res, names) {
  const advice = ADVICE[res.advice] || ["Recommendation", "Review the estimates below."];
  const where = res.advice_mandi_id ? names[res.advice_mandi_id] || res.advice_mandi_id : "";
  $("#decision-title").textContent = advice[0] + (where ? " · " + where : "");
  const recommended = (res.mandis || []).find(r => r.mandi_id === res.advice_mandi_id);
  const best = recommended || (res.mandis || [])[0];
  $("#rec-net").textContent = rupee(best?.today?.net_revenue);
  $("#rec-distance").textContent = number(best?.distance_km);
  $("#rec-window").textContent = advice[0];
  if(res.advice === "sell_now" && present(recommended?.today?.net_revenue)){
    const amount=make("span",rupee(recommended.today.net_revenue)+" net today","hero-amount");
    $("#decision-title").append(amount);
  }
  const warnings = Array.isArray(res.warnings) ? res.warnings : [];
  $("#advice").textContent = [advice[1], res.close_call ? "Close call between the top mandis." : "", ...warnings].filter(Boolean).join(" ");
  $("#advice-empty").hidden = true;
  $("#recommendation-content").hidden = false;
  const rows = Array.isArray(res.mandis) ? res.mandis : [];
  const cards = $("#recommend-cards");
  cards.replaceChildren();
  rows.slice(0, 2).forEach((r, i) => {
    const card = make("article", undefined, "recommend-card");
    const heading = make("div", undefined, "row-title");
    heading.append(make("strong", r.name || names[r.mandi_id] || "Mandi"), make("span", "#" + (i + 1) + " · " + number(r.distance_km) + " km", "card-rank"));
    const nums = make("div", undefined, "card-numbers");
    for (const [label, value] of [["Net today", rupee(r.today?.net_revenue)], ["7-day net range", present(r.week?.low) && present(r.week?.high) ? rupee(r.week.low) + "–" + rupee(r.week.high) : "Unavailable"]]) {
      const col = make("div");
      col.append(make("small", label), make("strong", value));
      nums.append(col);
    }
    card.append(heading, nums);
    cards.append(card);
  });
  if (!rows.length) cards.append(make("p", "No eligible mandis returned."));
  table("#ranking", [["Mandi", (r) => r.name], ["Distance (km)", (r) => number(r.distance_km)],
    ["Price date", (r) => r.price_date], ["Net today (₹)", (r) => rupee(r.today?.net_revenue)],
    ["7-day net range (₹)", (r) => present(r.week?.low) && present(r.week?.high) ? rupee(r.week.low) + "–" + rupee(r.week.high) : "Unavailable"]], rows, "No eligible mandis returned.");
  $("#ranking-panel").hidden = false;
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
  ctx.font = '11px "Segoe UI", sans-serif'; ctx.textBaseline = "middle"; ctx.fillStyle = "#555C52";
  for (let i = 0; i <= 4; i++) {
    const v = low + (high - low) * i / 4;
    const y = Y(v);
    ctx.strokeStyle = "#DFD5C5"; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(pad.l, y); ctx.lineTo(width-pad.r, y); ctx.stroke();
    ctx.textAlign = "right"; ctx.fillText(number(v), pad.l - 8, y);
  }
  chartPoints = chartRows.map((r, i) => X(i));
  const ticks = Math.min(chartRows.length, width < 500 ? 4 : 7);
  ctx.textAlign = "center";
  for (let i = 0; i < ticks; i++) {
    const j = ticks === 1 ? 0 : Math.round(i * (chartRows.length - 1) / (ticks - 1));
    const label = String(chartRows[j].target_date || "").slice(5);
    ctx.fillText(label, X(j), height - 17);
  }
  let segment = [];
  const fillBand = () => {
    if (segment.length < 2) { segment = []; return; }
    ctx.fillStyle = "#E09F3E32"; ctx.beginPath();
    segment.forEach((p,i) => i === 0 ? ctx.moveTo(X(p.i),Y(p.r.high)) : ctx.lineTo(X(p.i),Y(p.r.high)));
    [...segment].reverse().forEach(p => ctx.lineTo(X(p.i),Y(p.r.low))); ctx.closePath(); ctx.fill(); segment = [];
  };
  chartRows.forEach((r,i) => { if (present(r.low) && present(r.high)) segment.push({r,i}); else fillBand(); }); fillBand();
  for (const [key, color, dashed] of [["actual","#3D5242",false],["expected","#9E3E14",true]]) {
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
    ctx.strokeStyle="#9E3E14";ctx.lineWidth=1;ctx.setLineDash([3,3]);ctx.beginPath();ctx.moveTo(x,pad.t);ctx.lineTo(x,pad.t+h);ctx.stroke();ctx.setLineDash([]);
    for(const [key,color] of [["actual","#3D5242"],["expected","#9E3E14"]]){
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
    tooltip.textContent = [r.target_date || "", "Actual: " + rupee(r.actual) + "/kg", "Predicted: " + rupee(r.expected) + "/kg", "Range: " + rupee(r.low) + "–" + rupee(r.high)].join("\n");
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
  const rows = Array.isArray(res.rows) ? res.rows : [];
  chartRows = rows.filter(r=>present(r.actual)||present(r.expected)).slice().sort((a,b)=>String(a.target_date).localeCompare(String(b.target_date)));
  chartIndex=-1;
  $("#chart-tooltip").hidden=true;
  $("#chart-empty").hidden=chartRows.length>0;
  $("#chart-content").hidden=!chartRows.length;
  if(!chartRows.length) {
    const empty=$("#chart-empty");
    empty.replaceChildren(make("span","⌁"),make("strong","No predictions to compare yet"),make("p","Try another mandi or forecast horizon."));
  }
  const stats=$("#forecast-stats");stats.replaceChildren();
  for(const [label,value] of [["Predictions checked",number(s.checked)],["Mean absolute error",rupee(s.mae)+"/kg"],["MAPE",present(s.mape_percent)?number(s.mape_percent)+"%":"—"]]){
    const stat=make("div",undefined,"forecast-stat");stat.append(make("small",label),make("strong",value));stats.append(stat);
  }
  $("#summary").textContent=s.checked
    ? "Actual prices were within the prediction range " + number(s.in_range_percent) + "% of the time. Historical comparison; not a guarantee of future performance."
    : "No predictions can be checked yet.";
  table("#comparison", [["Date",r=>r.target_date],["Predicted (₹/kg)",r=>rupee(r.expected)],["Range (₹/kg)",r=>rupee(r.low)+"–"+rupee(r.high)],["Actual (₹/kg)",r=>rupee(r.actual)],["Error (₹/kg)",r=>number(r.error)]], rows, "No comparison data.");
  if(chartRows.length) requestAnimationFrame(drawChart);
}

async function dashboard(){
  if(location.hash==="#forecast-section"){location.replace("forecast.html");return;}
  if(location.hash==="#sales-section"){location.replace("sales.html");return;}
  const [me,mandis,vehicles,villages]=await Promise.all([api("/me"),api("/mandis"),api("/vehicles"),api("/villages")]);
  setUser(me);
  const names=Object.fromEntries(mandis.map(m=>[m.mandi_id,m.name]));
  fill($("select[name=village_id]"),villages,"village_id",v=>v.name);
  fill($("select[name=vehicle_type]"),vehicles,"vehicle_type",v=>v.vehicle_type);
  onSubmit("#recommend",async data=>{
    const res=await api("/recommend","POST",{village_id:data.village_id,vehicle_type:data.vehicle_type,quantity_kg:Number(data.quantity_kg)});
    renderRecommend(res,names);
  });
  const d=await api("/dashboard");
  $("#metric-sales").textContent=number(d.total_sales);
  $("#metric-quantity").textContent=number(d.total_quantity_kg);
  $("#metric-revenue").textContent=rupee(d.total_net_amount);
  $("#totals").textContent="Sales: "+number(d.total_sales)+", quantity: "+number(d.total_quantity_kg)+" kg, money received: "+rupee(d.total_net_amount);
}
async function forecastPage(){
  table("#comparison",[["Date",r=>r.target_date],["Predicted",r=>r.expected],["Actual",r=>r.actual]],[],"Select a mandi and compare first.");
  initChart();
  const [me,mandis]=await Promise.all([api("/me"),api("/mandis")]);
  setUser(me);
  fill($("select[name=mandi_id]"),mandis,"mandi_id",m=>m.name);
  onSubmit("#compare",async data=>{
    const res=await api(`/compare/${encodeURIComponent(data.mandi_id)}?horizon=${encodeURIComponent(data.horizon)}`);
    renderComparison(res);
  });
}
async function salesPage(){
  table("#sales",[["Date",r=>r.sale_date],["Mandi",r=>r.mandi_id],["Net (₹)",r=>rupee(r.net_amount)]],[],"Loading sales…");
  table("#by_mandi",[["Mandi",r=>r.mandi_id],["Net (₹)",r=>rupee(r.net_amount)]],[],"Loading sales…");
  table("#by_buyer",[["Buyer",r=>r.buyer_name],["Net (₹)",r=>rupee(r.net_amount)]],[],"Loading sales…");
  const [me,mandis]=await Promise.all([api("/me"),api("/mandis")]);
  setUser(me);
  const names=Object.fromEntries(mandis.map(m=>[m.mandi_id,m.name]));
  fill($("select[name=mandi_id]"),mandis,"mandi_id",m=>m.name);
  $("#open-sale").onclick=()=>{$("#sale-message").textContent="";$("#sale-dialog").showModal();};
  $("#close-sale").onclick=()=>$("#sale-dialog").close();
  async function refresh(){
    const [d,sales]=await Promise.all([api("/dashboard"),api("/sales")]);
    $("#metric-sales").textContent=number(d.total_sales);
    $("#metric-quantity").textContent=number(d.total_quantity_kg);
    $("#metric-revenue").textContent=rupee(d.total_net_amount);
    $("#totals").textContent="Sales: "+number(d.total_sales)+", quantity: "+number(d.total_quantity_kg)+" kg, money received: "+rupee(d.total_net_amount);
    table("#sales",[["Date",r=>r.sale_date],["Mandi",r=>names[r.mandi_id]||r.mandi_id],["Buyer",r=>r.buyer_name],["Qty (kg)",r=>number(r.quantity_kg)],["Sale price (₹/kg)",r=>rupee(r.price_per_kg)],["Mandi price (₹/kg)",r=>rupee(r.market_price)],["Net (₹)",r=>rupee(r.net_amount)],["Notes",r=>r.notes],["Action",r=>{
      const b=make("button","Delete");b.type="button";
      b.onclick=async()=>{if(!confirm("Delete this sale record?"))return;try{await api("/sales/"+r.id,"DELETE");await refresh();show("Sale deleted.","success");}catch(e){show(e.message);}};
      return b;
    }]],sales,"No sales recorded yet.");
    const totals=[["Sales",r=>number(r.sales)],["Qty (kg)",r=>number(r.quantity_kg)],["Net (₹)",r=>rupee(r.net_amount)]];
    table("#by_mandi",[["Mandi",r=>names[r.mandi_id]||r.mandi_id],...totals],d.by_mandi,"No sales recorded yet.");
    table("#by_buyer",[["Buyer",r=>r.buyer_name],...totals],d.by_buyer,"No sales recorded yet.");
  }
  onSubmit("#sale",async(data,form)=>{
    for(const k of ["quantity_kg","price_per_kg","expenses"])data[k]=Number(data[k]);
    await api("/sales","POST",data);form.reset();$("#sale-dialog").close();await refresh();show("Sale recorded successfully.","success");
  });
  await refresh();
}
async function loadingPage(){
  if(!token()){location.replace("index.html");return;}
  const retry=$("#loading-retry"), status=$("#loading-status");
  const enter=async()=>{
    retry.hidden=true;
    status.textContent="Checking your session…";
    try{
      await Promise.all([api("/me"),new Promise(r=>setTimeout(r,500))]);
      location.replace("dashboard.html");
    }catch(e){
      status.textContent=e.message;
      retry.hidden=false;
    }
  };
  retry.onclick=enter;
  await enter();
}

async function profile(){
  const form=$("#profile");
  await stateList(form.elements.state);
  const me=await api("/me");
  setUser(me);
  for(const k of ["name","phone","email","state","district","address","pincode"])form.elements[k].value=me[k]??"";
  onSubmit("#profile",async data=>{
    await api("/me","PUT",data);setUser({...me,...data});show("Profile changes saved.","success");
  });
  $("#delete").onclick=async()=>{
    if(!confirm("This removes your account and all records. Continue?"))return;
    try{await api("/me","DELETE");sessionStorage.removeItem("token");location.href="signup.html";}catch(e){show(e.message);}
  };
}

async function mandiPage(){
  const [me,states]=await Promise.all([api("/me"),api("/market-states")]);
  setUser(me);
  const state=$("select[name=state]");
  state.replaceChildren(...states.map(s=>new Option(s,s)));
  if(states.includes(me.state))state.value=me.state;
  let all=[],km={},loadKey=0;
  const distanceText=id=>km[id]?number(km[id].km)+(km[id].approximate?" (approx.)":""):"—";
  const costs={};
  function draw(){
    const text=$("#district").value.trim().toLowerCase();
    const rows=all.filter(m=>String(m.district||"").toLowerCase().includes(text));
    table("#mandis",[["Mandi",m=>m.market],["District",m=>m.district],["Road km",m=>distanceText(m.market_id)],["Price (₹/kg)",m=>rupee(m.price_per_kg)],["Price date",m=>(m.price_date||"—")+(m.stale?" (old)":"")],["Your transport (₹/quintal)",m=>{
      const inp=document.createElement("input");
      inp.type="number";inp.min="0";inp.step="any";inp.placeholder="Enter cost";
      inp.setAttribute("aria-label","Transport cost in rupees per quintal for "+m.market);
      inp.value=costs[m.market_id]??"";
      inp.oninput=()=>{costs[m.market_id]=inp.value;};
      return inp;
    }]],rows,"No mandis match your selection.");
  }
  async function load(){
    const id=++loadKey,chosen=state.value;
    $("#ranked-panel").hidden=true; $("#ranked").replaceChildren(); $("#result").textContent="";
    $("#from").textContent="";$("#count").textContent="Loading markets…";
    for(const k of Object.keys(costs))delete costs[k];
    const markets=chosen?await api("/state-mandis?state="+encodeURIComponent(chosen)):[];
    if(id!==loadKey)return;
    all=markets;km={};draw();
    $("#count").textContent=all.length+" mandis with onion prices"+(all.some(m=>m.is_sample)?" · FAKE sample data":"");
    if(!all.length)return;
    $("#from").textContent="Finding distances…";
    try{
      const res=await api("/mandi-distances?state="+encodeURIComponent(chosen));
      if(id!==loadKey)return;
      km=res.distances||{};$("#from").textContent=res.message||"";
      all.sort((a,b)=>(km[a.market_id]?.km??1e9)-(km[b.market_id]?.km??1e9));draw();
    }catch(e){if(id===loadKey)$("#from").textContent=e.message;}
  }
  if(me.state&&!states.includes(me.state))show("No price data yet for "+me.state,"info");
  state.onchange=()=>load().catch(e=>show(e.message));
  $("#district").oninput=draw;
  onSubmit("#best",async data=>{
    const entered=Object.entries(costs).filter(([,v])=>v!=="");
    if(!entered.length)throw new Error("Enter a transport cost for at least one mandi.");
    if(entered.some(([,v])=>!present(v)||Number(v)<0))throw new Error("Transport costs must be non-negative numbers.");
    const chosen=state.value;
    const res=await api("/best-mandi","POST",{state:chosen,quantity_kg:Number(data.quantity_kg),costs:Object.fromEntries(entered.map(([k,v])=>[k,Number(v)]))});
    if(state.value!==chosen)return;
    $("#ranked-panel").hidden=false;$("#result").textContent=res.message||"";
    const results=res.results||[],cards=$("#best-cards");cards.replaceChildren();
    results.slice(0,3).forEach((r,i)=>{
      const card=make("article",undefined,"market-card");
      card.append(make("small","#"+(i+1)+" · "+r.market),make("strong",rupee(r.net_amount)),make("p","Estimated net receipt"),make("p","Transport: "+rupee(r.transport_cost)+(r.stale?" · Old price":"")));
      cards.append(card);
    });
    table("#ranked",[["Mandi",r=>r.market],["Road km",r=>distanceText(r.market_id)],["Sale (₹)",r=>rupee(r.sale_amount)],["Transport (₹)",r=>rupee(r.transport_cost)],["Net amount (₹)",r=>rupee(r.net_amount)],["Note",r=>r.stale?"Old price":"—"]],results,"No eligible results.");
    $("#ranked-panel").scrollIntoView({behavior:"smooth",block:"start"});
  });
  await load();
}

function bindUI(){
  document.querySelectorAll(".password-toggle").forEach(btn=>{
    btn.onclick=()=>{
      const input=btn.parentElement.querySelector("input");
      const showPassword=input.type==="password";
      input.type=showPassword?"text":"password";btn.textContent=showPassword?"Hide":"Show";btn.setAttribute("aria-label",showPassword?"Hide password":"Show password");
    };
  });

}

async function start(){
  bindUI();
  if(!["index","signup"].includes(page)&&!token()){location.replace("index.html");return;}
  if($("#logout")){
    $("#logout").onclick=async()=>{try{await api("/auth/logout","POST");}catch{}sessionStorage.removeItem("token");location.href="index.html";};
  }
  if(page==="index")onSubmit("#login",d=>startSession("/auth/login",d));
  if(page==="signup"){
    onSubmit("#signup",d=>startSession("/auth/signup",d));
    $("#send_otp").onclick=async()=>{
      const b=$("#send_otp");
      if(b.disabled)return;
      show("");b.disabled=true;b.textContent="Sending…";
      try{
        const phone=$("[name=phone]").value;
        if(!/^[6-9][0-9]{9}$/.test(phone))throw new Error("Enter a valid 10-digit mobile number.");
        const email=$("[name=email]").value.trim();
        if(email&&!$("[name=email]").validity.valid)throw new Error("Enter a valid email address.");
        const res=await api("/auth/otp/request","POST",{phone,email});
        show(res.message+(res.test_otp?" Test OTP: "+res.test_otp:""),"info");
      }catch(e){show(e.message);}finally{b.disabled=false;b.textContent="Send OTP";}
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
