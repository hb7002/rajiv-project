"use strict";

// Fills the cards at the top of Mandis, Outlook, Sales and Profile.
// app.js loads the data and calls these functions. They only show numbers the backend returned.

// The backend refuses advice on prices older than this (STALE_DAYS in config.py).
const OLD_PRICE_DAYS = 3;

function daysOld(iso) {
  const now = new Date();
  const today = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate());
  return Math.max(0, Math.round((today - Date.parse(iso + "T00:00:00Z")) / 86400000));
}

function ageText(days) {
  if (days === 0) return tr("today");
  return days === 1 ? tr("1 day old") : tr("{0} days old", number(days));
}

function latestDate(dates) {
  return dates.filter(Boolean).sort().at(-1) || null;
}

function setTopAnswer(label, answer, note) {
  $("#top-label").textContent = label;
  $("#top-answer").replaceChildren(...[answer].flat().map(part => make("span", part)));
  $("#top-note").textContent = note;
}

// ---------- Overview ----------

// One plain sentence under the decision: what waiting for a week would change here.
function waitingReason(view, res) {
  const { status, selected } = view;
  if (status === "no_recent_data") {
    const last = latestDate((res.mandis || []).map(row => row.price_date));
    return last ? tr("The last prices are from {0} ({1}). We cannot advise on old prices.", bulletinPriceDate(last), ageText(daysOld(last))) : "";
  }
  if (!usableWeek(selected)) return "";
  if (status === "not_sure") return tr("Waiting 7 days may bring a little more, but it is not certain.");
  const change = Math.round(selected.week.expected - selected.today.net_revenue);
  const amount = "₹" + number(Math.abs(change));
  return change < 0
    ? tr("Waiting 7 days is estimated to bring {0} less here.", amount)
    : tr("Waiting 7 days is estimated to bring {0} more here.", amount);
}

// ---------- Mandis ----------

function drawBars(rows) {
  const highest = Math.max(...rows.map(row => row.value), 1);
  $("#price-bars").replaceChildren(...rows.slice(0, 6).map(row => {
    const line = make("div", undefined, "r" + (row.best ? " top" : ""));
    const track = make("div"), bar = make("i");
    bar.style.width = Math.max(0, row.value) / highest * 100 + "%";
    track.append(bar);
    line.append(make("span", localMarket(row.name)), track, make("b", row.text));
    return line;
  }));
}

// Before calculating: compare prices. After calculating: compare what is left after transport.
function showMandiTop(markets, ranking) {
  const fresh = markets.filter(m => !m.stale);
  const best = (fresh.length ? fresh : markets).slice().sort((a, b) => b.price_per_kg - a.price_per_kg)[0];
  const age = $("#price-age");
  $("#mandis").classList.toggle("done", !!ranking);
  if (!best) {
    setTopAnswer(tr("Latest price"), "—", tr("No prices are available for this crop and state."));
    drawBars([]);
    age.textContent = "";
    return;
  }
  setTopAnswer(tr("Highest latest price"), [localMarket(best.market), tr("{0}/kg", rupee(best.price_per_kg))],
    tr("Price only. Add transport cost below to see where you earn the most."));
  $("#bars-title").textContent = tr(ranking ? "What you keep after transport" : "Latest price per kg");
  drawBars(ranking
    ? ranking.rows.map(r => ({ name: r.market, value: Number(r.net_amount), text: wholeRupee(r.net_amount), best: r.market_id === ranking.best?.market_id }))
    : markets.slice().sort((a, b) => b.price_per_kg - a.price_per_kg).map(m => ({ name: m.market, value: m.price_per_kg, text: rupee(m.price_per_kg), best: m === best })));
  const days = daysOld(best.price_date);
  const old = days > OLD_PRICE_DAYS;
  age.classList.toggle("old", old);
  age.textContent = tr("Prices of {0} ({1}).", bulletinPriceDate(best.price_date), ageText(days)) +
    (old ? " " + tr("Ask for today's price before you travel.") : "");
}

// ---------- Outlook ----------

let outlookChange = null;

function showLotEffect() {
  const quantity = Number($("#lot-quantity").value), box = $("#lot-effect");
  if (!(quantity > 0) || !present(outlookChange)) { box.textContent = ""; return; }
  const amount = Math.round(Math.abs(outlookChange) * quantity);
  box.textContent = (amount === 0
    ? tr("For {0} kg, almost no change.", number(quantity))
    : tr(outlookChange < 0 ? "For {0} kg, about ₹{1} less." : "For {0} kg, about ₹{1} more.", number(quantity), number(amount))) +
    " " + tr("Produce also loses weight in storage.");
}

function showOutlookTop(last, forecast, targetDate, mandi, isOnionPlanner) {
  const card = $("#range-card");
  card.hidden = !(last && forecast);
  $(".plan-link").hidden = !isOnionPlanner || card.hidden;
  outlookChange = null;
  if (!last) {
    setTopAnswer(mandi, "—", tr("No observed prices"));
    return;
  }
  const now = Number(last.price_per_kg), days = daysOld(last.date);
  const when = tr("Last price is from {0} ({1}).", bulletinPriceDate(last.date), ageText(days));
  if (!forecast) {
    setTopAnswer(tr("Last price at {0}", mandi), tr("{0}/kg", rupee(now)),
      when + " " + tr(days > OLD_PRICE_DAYS ? "It is too old to estimate the coming days." : "No estimate is available for the coming days."));
    return;
  }
  const expected = Number(forecast.expected), low = Number(forecast.low), high = Number(forecast.high);
  const change = Math.round((expected - now) * 100) / 100;
  const sentence = Math.abs(change) < .05
    ? tr("Almost the same as the last price.")
    : tr(change < 0 ? "About {0} less per kg than the last price." : "About {0} more per kg than the last price.", rupee(Math.abs(change)));
  const unsure = now >= low && now <= high ? " " + tr("But it could go either way.") : "";
  setTopAnswer(tr("{0}: expected price on {1}", mandi, bulletinPriceDate(targetDate)), tr("{0}/kg", rupee(expected)), sentence + unsure + " " + when);

  const start = Math.min(low, now), width = Math.max(high, now) - start || 1;
  const place = value => (value - start) / width * 100;
  const band = make("div", undefined, "band");
  band.style.left = place(low) + "%";
  band.style.right = 100 - place(high) + "%";
  const marker = (name, value, className) => {
    const mark = make("div", undefined, "m " + className), text = make("span", name);
    text.append(make("b", tr("{0}/kg", rupee(value))));
    mark.style.left = place(value) + "%";
    mark.append(text);
    return mark;
  };
  $("#price-scale").replaceChildren(band, marker(tr("Last"), now, "l"), marker(tr("Expected"), expected, "e"));
  $("#range-low").textContent = rupee(low);
  $("#range-high").textContent = rupee(high);
  outlookChange = change;
  showLotEffect();
}

function showPastCheck(summary) {
  $("#past-line").textContent = summary.checked && present(summary.mae)
    ? tr("We checked {0} past estimates against real prices. On average they were off by {1}.", number(summary.checked), tr("{0}/kg", rupee(summary.mae)))
    : tr("No past estimates can be checked yet.");
}

// ---------- Sales ----------

function showSalesTop(totals, sales) {
  const gross = sales.reduce((sum, sale) => sum + Number(sale.quantity_kg) * Number(sale.price_per_kg), 0);
  const net = Number(totals.total_net_amount), quantity = Number(totals.total_quantity_kg);
  const share = gross > 0 ? Math.max(0, Math.min(100, net / gross * 100)) : 0;
  $("#metric-kept").textContent = rupee(net);
  $("#metric-per-kg").textContent = quantity > 0 ? rupee(net / quantity) : "—";
  $("#kept-bar").classList.toggle("empty", !gross);
  $("#kept-bar i").style.width = share + "%";
  $("#kept-note").textContent = gross > 0 ? tr("Out of every ₹100 sold, you kept ₹{0}.", number(Math.round(share))) : tr("Record your first sale to see your earnings here.");

  // Only sales where the backend knows that day's mandi price can be compared.
  const compared = sales.filter(sale => present(sale.difference_per_kg));
  const versus = Math.round(compared.reduce((sum, sale) => sum + sale.difference_per_kg * sale.quantity_kg, 0));
  $("#versus-row").hidden = !compared.length;
  $("#metric-versus").textContent = versus === 0 ? tr("Same") : tr(versus > 0 ? "₹{0} more" : "₹{0} less", number(Math.abs(versus)));
  $("#metric-versus").classList.toggle("loss", versus < 0);
}

// ---------- Profile ----------

function showProfileFacts(totals) {
  $("#profile-earned").textContent = wholeRupee(totals.total_net_amount);
  $("#profile-sold").textContent = tr("{0} kg", number(totals.total_quantity_kg));
  $("#profile-sales").textContent = number(totals.total_sales);
  $("#profile-facts").hidden = false;
}

function connectChoice(id, current, choose) {
  const buttons = [...document.querySelectorAll(id + " button")];
  const mark = () => buttons.forEach(b => b.setAttribute("aria-pressed", String(b.dataset.value === current())));
  for (const button of buttons) button.onclick = () => { choose(button.dataset.value); mark(); };
  mark();
  return mark;
}

function connectPreferences() {
  connectChoice("#language-buttons", () => window.AgriI18n.language, value => {
    const select = $(".agri-language-choice select");
    select.value = value;
    select.dispatchEvent(new Event("change", { bubbles: true }));
  });
  document.addEventListener("themechange", connectChoice("#theme-buttons", window.AgriTheme.get, window.AgriTheme.set));
}
