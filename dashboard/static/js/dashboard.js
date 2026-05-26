/* dashboard.js — FraudLens interactive frontend */

// ── Chart.js global defaults ───────────────────────────────────────────────
Chart.defaults.color          = "#64748b";
Chart.defaults.borderColor    = "#1f2d45";
Chart.defaults.font.family    = "'DM Mono', monospace";
Chart.defaults.font.size      = 11;
Chart.defaults.plugins.legend.labels.boxWidth = 12;

const ACCENT  = "#00d4ff";
const ACCENT2 = "#ff4d6d";
const ACCENT3 = "#a78bfa";
const MUTED   = "#1f2d45";
const GREY    = "#334155";

// ── State ─────────────────────────────────────────────────────────────────
const charts = {};
let   currentSection = "overview";

// ── Helpers ───────────────────────────────────────────────────────────────

const fmt = {
  num:   v => v == null ? "—" : Number(v).toLocaleString(),
  usd:   v => v == null ? "—" : "$" + Number(v).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }),
  pct:   v => v == null ? "—" : Number(v).toFixed(2) + "%",
  short: v => {
    if (v == null) return "—";
    if (v >= 1e9) return "$" + (v/1e9).toFixed(1) + "B";
    if (v >= 1e6) return "$" + (v/1e6).toFixed(1) + "M";
    if (v >= 1e3) return "$" + (v/1e3).toFixed(1) + "K";
    return "$" + v.toFixed(0);
  }
};

function buildParams() {
  const p = new URLSearchParams();
  const from  = document.getElementById("f-date-from").value;
  const to    = document.getElementById("f-date-to").value;
  const cat   = document.getElementById("f-category").value;
  const state = document.getElementById("f-state").value;
  const fraud = document.getElementById("f-fraud-only").checked;
  if (from)         p.set("date_from", from);
  if (to)           p.set("date_to",   to);
  if (cat !== "all") p.set("category", cat);
  if (state !== "all") p.set("state", state);
  if (fraud)        p.set("fraud_only", "1");
  return p.toString() ? "?" + p.toString() : "";
}

async function get(url) {
  const r = await fetch(url);
  return r.json();
}

function destroyChart(id) {
  if (charts[id]) { charts[id].destroy(); delete charts[id]; }
}

// ── Navigation ─────────────────────────────────────────────────────────────

document.querySelectorAll(".nav-item").forEach(link => {
  link.addEventListener("click", e => {
    e.preventDefault();
    const sec = link.dataset.section;
    switchSection(sec);
  });
});

function switchSection(sec) {
  document.querySelectorAll(".nav-item").forEach(l => l.classList.toggle("active", l.dataset.section === sec));
  document.querySelectorAll(".section").forEach(s => s.classList.toggle("active", s.id === "section-" + sec));
  document.getElementById("section-title").textContent = sec.charAt(0).toUpperCase() + sec.slice(1);
  currentSection = sec;
  renderSection(sec);
}

// ── Filters ────────────────────────────────────────────────────────────────

document.getElementById("apply-filters").addEventListener("click", () => loadAll());
document.getElementById("reset-filters").addEventListener("click", () => {
  document.getElementById("f-date-from").value = "";
  document.getElementById("f-date-to").value   = "";
  document.getElementById("f-category").value  = "all";
  document.getElementById("f-state").value     = "all";
  document.getElementById("f-fraud-only").checked = false;
  loadAll();
});

async function loadFilterOptions() {
  const d = await get("/api/filter_options");
  const catSel   = document.getElementById("f-category");
  const stateSel = document.getElementById("f-state");
  (d.categories || []).forEach(c => {
    const o = document.createElement("option"); o.value = c; o.textContent = c; catSel.appendChild(o);
  });
  (d.states || []).forEach(s => {
    const o = document.createElement("option"); o.value = s; o.textContent = s; stateSel.appendChild(o);
  });
  if (d.date_range) {
    document.getElementById("f-date-from").value = d.date_range.min_date || "";
    document.getElementById("f-date-to").value   = d.date_range.max_date || "";
  }
}

// ── Status ─────────────────────────────────────────────────────────────────

async function checkStatus() {
  const d = await get("/api/status");
  const dot  = document.getElementById("status-dot");
  const txt  = document.getElementById("status-text");
  const banner = document.getElementById("offline-banner");
  if (d.ready) {
    dot.className  = "status-dot online";
    txt.textContent = "Live";
    banner.classList.add("hidden");
  } else {
    dot.className  = "status-dot offline";
    txt.textContent = "No data";
    banner.classList.remove("hidden");
  }
}

// ── KPI Cards ──────────────────────────────────────────────────────────────

async function loadSummary() {
  const d = await get("/api/summary" + buildParams());
  document.getElementById("kpi-total").textContent       = fmt.num(d.total_transactions);
  document.getElementById("kpi-volume").textContent      = fmt.short(d.total_volume);
  document.getElementById("kpi-avg").textContent         = fmt.usd(d.avg_transaction);
  document.getElementById("kpi-fraud-rate").textContent  = fmt.pct(d.fraud_rate);
  document.getElementById("kpi-fraud-count").textContent = fmt.num(d.total_fraud);
  document.getElementById("kpi-fraud-vol").textContent   = fmt.short(d.fraud_volume);
  document.getElementById("last-updated").textContent    = "Updated " + new Date().toLocaleTimeString();
}

// ── Charts ─────────────────────────────────────────────────────────────────

async function loadDailyVolume() {
  destroyChart("daily-volume");
  const rows = await get("/api/daily" + buildParams());
  const ctx  = document.getElementById("chart-daily-volume").getContext("2d");
  charts["daily-volume"] = new Chart(ctx, {
    data: {
      labels: rows.map(r => r.trans_date),
      datasets: [
        { type: "bar",  label: "Volume ($)", data: rows.map(r => r.volume),     backgroundColor: "rgba(0,212,255,0.15)", borderColor: ACCENT, borderWidth: 1, yAxisID: "y" },
        { type: "line", label: "Transactions", data: rows.map(r => r.transactions), borderColor: ACCENT3, borderWidth: 1.5, pointRadius: 0, tension: 0.4, yAxisID: "y2" }
      ]
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      plugins: { legend: { position: "top" } },
      scales: {
        x:  { ticks: { maxTicksLimit: 12 }, grid: { color: MUTED } },
        y:  { ticks: { callback: v => fmt.short(v) }, grid: { color: MUTED } },
        y2: { position: "right", grid: { drawOnChartArea: false }, ticks: { callback: v => fmt.num(v) } }
      }
    }
  });
}

async function loadFraudRate() {
  destroyChart("fraud-rate");
  const rows = await get("/api/daily" + buildParams());
  const ctx  = document.getElementById("chart-fraud-rate").getContext("2d");
  charts["fraud-rate"] = new Chart(ctx, {
    type: "line",
    data: {
      labels: rows.map(r => r.trans_date),
      datasets: [{
        label: "Fraud Rate %",
        data: rows.map(r => r.fraud_rate),
        borderColor: ACCENT2,
        backgroundColor: "rgba(255,77,109,0.08)",
        borderWidth: 1.5,
        pointRadius: 0,
        tension: 0.4,
        fill: true,
      }]
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { ticks: { maxTicksLimit: 12 }, grid: { color: MUTED } },
        y: { ticks: { callback: v => v + "%" }, grid: { color: MUTED } }
      }
    }
  });
}

async function loadHourly() {
  destroyChart("hourly");
  const rows = await get("/api/hourly" + buildParams());
  const ctx  = document.getElementById("chart-hourly").getContext("2d");
  charts["hourly"] = new Chart(ctx, {
    type: "bar",
    data: {
      labels: rows.map(r => r.trans_hour + ":00"),
      datasets: [{
        label: "Fraud Count",
        data: rows.map(r => r.fraud_count),
        backgroundColor: rows.map(r => r.trans_hour >= 0 && r.trans_hour <= 5 ? "rgba(255,77,109,0.7)" : "rgba(0,212,255,0.3)"),
        borderColor:     rows.map(r => r.trans_hour >= 0 && r.trans_hour <= 5 ? ACCENT2 : ACCENT),
        borderWidth: 1
      }]
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: { callbacks: { afterLabel: ctx => "Fraud rate: " + fmt.pct(rows[ctx.dataIndex]?.fraud_rate) } }
      },
      scales: {
        x: { grid: { color: MUTED } },
        y: { grid: { color: MUTED }, ticks: { callback: v => fmt.num(v) } }
      }
    }
  });
}

async function loadCategories() {
  destroyChart("categories");
  destroyChart("cat-pie");
  const rows = await get("/api/categories" + buildParams());

  // Bar
  const ctx1 = document.getElementById("chart-categories").getContext("2d");
  charts["categories"] = new Chart(ctx1, {
    type: "bar",
    data: {
      labels: rows.map(r => r.merchant_category),
      datasets: [{
        label: "Fraud Rate %",
        data: rows.map(r => r.fraud_rate),
        backgroundColor: rows.map(r => r.fraud_rate > 1 ? "rgba(255,77,109,0.6)" : "rgba(0,212,255,0.35)"),
        borderColor:     rows.map(r => r.fraud_rate > 1 ? ACCENT2 : ACCENT),
        borderWidth: 1
      }]
    },
    options: {
      indexAxis: "y",
      responsive: true, maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { ticks: { callback: v => v + "%" }, grid: { color: MUTED } },
        y: { grid: { color: MUTED } }
      }
    }
  });

  // Pie
  const colors = [ACCENT, ACCENT2, ACCENT3, "#10b981", "#f59e0b", "#ec4899", "#06b6d4", "#84cc16", "#f97316", "#6366f1", "#14b8a6", "#8b5cf6", "#ef4444", "#3b82f6", "#22d3ee"];
  const ctx2 = document.getElementById("chart-cat-pie").getContext("2d");
  charts["cat-pie"] = new Chart(ctx2, {
    type: "doughnut",
    data: {
      labels: rows.map(r => r.merchant_category),
      datasets: [{
        data: rows.map(r => r.transactions),
        backgroundColor: colors.slice(0, rows.length),
        borderColor: "#111827",
        borderWidth: 2
      }]
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      cutout: "60%",
      plugins: { legend: { position: "bottom", labels: { font: { size: 10 } } } }
    }
  });
}

async function loadGeography() {
  destroyChart("states");
  destroyChart("state-rate");
  const rows = await get("/api/states" + buildParams());

  const ctx1 = document.getElementById("chart-states").getContext("2d");
  charts["states"] = new Chart(ctx1, {
    type: "bar",
    data: {
      labels: rows.map(r => r.state),
      datasets: [{
        label: "Fraud Count",
        data: rows.map(r => r.fraud_count),
        backgroundColor: "rgba(255,77,109,0.5)",
        borderColor: ACCENT2,
        borderWidth: 1
      }]
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { grid: { color: MUTED } },
        y: { grid: { color: MUTED }, ticks: { callback: v => fmt.num(v) } }
      }
    }
  });

  const ctx2 = document.getElementById("chart-state-rate").getContext("2d");
  const sorted = [...rows].sort((a,b) => b.fraud_rate - a.fraud_rate);
  charts["state-rate"] = new Chart(ctx2, {
    type: "bar",
    data: {
      labels: sorted.map(r => r.state),
      datasets: [{
        label: "Fraud Rate %",
        data: sorted.map(r => r.fraud_rate),
        backgroundColor: "rgba(167,139,250,0.5)",
        borderColor: ACCENT3,
        borderWidth: 1
      }]
    },
    options: {
      indexAxis: "y",
      responsive: true, maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { ticks: { callback: v => v + "%" }, grid: { color: MUTED } },
        y: { grid: { color: MUTED } }
      }
    }
  });
}

async function loadAmountBucket() {
  destroyChart("amount-bucket");
  const rows = await get("/api/amount_dist" + buildParams());
  const ctx  = document.getElementById("chart-amount-bucket").getContext("2d");
  charts["amount-bucket"] = new Chart(ctx, {
    type: "bar",
    data: {
      labels: rows.map(r => r.amount_bucket),
      datasets: [
        { label: "Total",  data: rows.map(r => r.transactions), backgroundColor: "rgba(0,212,255,0.25)", borderColor: ACCENT, borderWidth: 1 },
        { label: "Fraud",  data: rows.map(r => r.fraud_count),  backgroundColor: "rgba(255,77,109,0.6)", borderColor: ACCENT2, borderWidth: 1 }
      ]
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      plugins: { legend: { position: "top" } },
      scales: {
        x: { grid: { color: MUTED } },
        y: { grid: { color: MUTED }, ticks: { callback: v => fmt.num(v) } }
      }
    }
  });
}

async function loadAlerts() {
  const rows  = await get("/api/recent_fraud" + buildParams());
  const tbody = document.getElementById("fraud-tbody");
  document.getElementById("alerts-count").textContent = rows.length + " records";
  tbody.innerHTML = "";
  rows.forEach(r => {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${r.trans_date || "—"}</td>
      <td>${r.trans_hour != null ? r.trans_hour + ":00" : "—"}</td>
      <td>${r.merchant_name || "—"}</td>
      <td>${r.merchant_category || "—"}</td>
      <td class="amount-cell">${fmt.usd(r.amount_usd)}</td>
      <td>${r.state || "—"}</td>
      <td class="card-cell">${r.card_number || "—"}</td>
    `;
    tbody.appendChild(tr);
  });
}

// ── Section router ─────────────────────────────────────────────────────────

function renderSection(sec) {
  if (sec === "overview")   { loadSummary(); loadDailyVolume(); loadAmountBucket(); }
  if (sec === "trends")     { loadFraudRate(); loadHourly(); }
  if (sec === "categories") { loadCategories(); }
  if (sec === "geography")  { loadGeography(); }
  if (sec === "alerts")     { loadAlerts(); }
}

function loadAll() {
  renderSection(currentSection);
  if (currentSection !== "overview") loadSummary();
}

// ── Boot ───────────────────────────────────────────────────────────────────

(async () => {
  await checkStatus();
  await loadFilterOptions();
  loadAll();
})();
