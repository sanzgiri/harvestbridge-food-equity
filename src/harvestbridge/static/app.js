const state = {
  scope: "oregon",
  mode: "planner",
  language: "en",
  sessionId: null,
  tracts: [],
  resources: [],
  showResources: true,
  showPolygons: true,
  activeSim: null,
};

const SCOPE_VIEWS = {
  oregon: { center: [44.05, -120.55], zoom: 7 },
  pnw: { center: [45.75, -119.5], zoom: 6 },
  us: { center: [39.5, -98.35], zoom: 4 },
};

const QUICK_PROMPTS = {
  planner: [
    "Rank Oregon urban vs rural/frontier food deserts",
    "Show fragile single-grocer alerts",
    "Compare all 4 interventions in Rockwood",
    "Simulate corner-store SNAP upgrade in Malheur",
    "Draft USDA HFFI grant brief for Warm Springs",
    "Compare PNW and nationwide hotspots",
  ],
  resident: [
    "Find transit-accessible pantries near Rockwood (no car)",
    "Where can I use Double Up Food Bucks in Portland?",
    "SNAP grocers & markets in ZIP 97233",
    "Food pantries near Burns, OR",
    "SNAP & WIC resources in South Tacoma",
  ],
};

const map = L.map("map", { zoomControl: true }).setView(SCOPE_VIEWS.oregon.center, SCOPE_VIEWS.oregon.zoom);
L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
  attribution: "&copy; OpenStreetMap contributors",
  maxZoom: 19,
}).addTo(map);

const tractLayer = L.layerGroup().addTo(map);
const resourceLayer = L.layerGroup().addTo(map);
const simLayer = L.layerGroup().addTo(map);

function statusColor(status) {
  if (status === "severe_desert") return "#ef4444";
  if (status === "moderate_desert") return "#fb923c";
  if (status === "fragile_single_grocer") return "#f59e0b";
  return "#10b981";
}

function resourceColor(rtype) {
  if (rtype === "corner_store_candidate") return "#a78bfa";
  if (rtype === "farmers_market") return "#34d399";
  if (rtype === "supermarket") return "#60a5fa";
  return "#10b981";
}

function escapeHtml(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function renderSimpleMarkdown(md) {
  const safe = escapeHtml(md);
  const lines = safe.split("\n");
  const out = [];
  let inList = false;
  let inTable = false;

  const inlineFmt = (s) =>
    s
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/\*(.+?)\*/g, "<em>$1</em>")
      .replace(/`([^`]+)`/g, "<code>$1</code>");

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const trimmed = line.trim();

    if (/^\|.*\|$/.test(trimmed)) {
      if (inList) { out.push("</ul>"); inList = false; }
      const cells = trimmed.slice(1, -1).split("|").map((c) => c.trim());
      if (cells.every((c) => /^:?-{2,}:?$/.test(c))) continue;
      if (!inTable) {
        out.push("<table class='md-table'><thead><tr>" + cells.map((c) => `<th>${inlineFmt(c)}</th>`).join("") + "</tr></thead><tbody>");
        inTable = true;
      } else {
        out.push("<tr>" + cells.map((c) => `<td>${inlineFmt(c)}</td>`).join("") + "</tr>");
      }
      continue;
    } else if (inTable) {
      out.push("</tbody></table>");
      inTable = false;
    }

    if (/^[-*]\s+/.test(trimmed)) {
      if (!inList) { out.push("<ul>"); inList = true; }
      out.push(`<li>${inlineFmt(trimmed.replace(/^[-*]\s+/, ""))}</li>`);
      continue;
    } else if (inList) {
      out.push("</ul>");
      inList = false;
    }

    if (/^---+$/.test(trimmed)) {
      out.push("<hr class='md-hr'/>");
    } else if (/^###\s+/.test(trimmed)) {
      out.push(`<h3>${inlineFmt(trimmed.replace(/^###\s+/, ""))}</h3>`);
    } else if (/^##\s+/.test(trimmed)) {
      out.push(`<h3>${inlineFmt(trimmed.replace(/^##\s+/, ""))}</h3>`);
    } else if (/^#\s+/.test(trimmed)) {
      out.push(`<h3>${inlineFmt(trimmed.replace(/^#\s+/, ""))}</h3>`);
    } else if (trimmed === "") {
      out.push("<div class='md-gap'></div>");
    } else {
      out.push(`<p class='md-p'>${inlineFmt(trimmed)}</p>`);
    }
  }
  if (inList) out.push("</ul>");
  if (inTable) out.push("</tbody></table>");
  return out.join("");
}

async function loadHealth() {
  const res = await fetch("/api/health");
  const data = await res.json();
  const bp = document.getElementById("backend-pill");
  bp.textContent = data.backend === "bigquery_gis" ? "BigQuery GIS" : "Local SQLite Mirror";
  bp.className = `pill ${data.backend === "bigquery_gis" ? "ok" : ""}`;

  const lp = document.getElementById("llm-pill");
  if (data.llm_configured) {
    lp.textContent = `ADK + ${data.gemini_model}`;
    lp.className = "pill ok";
  } else {
    lp.textContent = "Tool Mode (set GOOGLE_API_KEY)";
    lp.className = "pill warn";
  }
}

async function refreshScope(scope, fly = true) {
  state.scope = scope;
  document.querySelectorAll("#scope-switcher .seg-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.scope === scope);
  });

  const [sumRes, tractRes, resRes] = await Promise.all([
    fetch(`/api/summary?scope=${scope}`),
    fetch(`/api/tracts?scope=${scope}&status=priority&limit=220&include_geometry=true`),
    fetch(`/api/resources?scope=${scope}&limit=200`),
  ]);

  const summary = await sumRes.json();
  const tractsData = await tractRes.json();
  const resData = await resRes.json();

  state.tracts = tractsData.tracts || [];
  state.resources = resData.resources || [];

  document.getElementById("kpi-deserts").textContent = summary.active_desert_tracts;
  document.getElementById("kpi-split").textContent =
    `${summary.urban_desert_tracts} urban · ${summary.rural_frontier_desert_tracts} rural/frontier`;
  document.getElementById("kpi-pop").textContent = Number(summary.population_in_deserts).toLocaleString();
  document.getElementById("kpi-hh").textContent =
    `${Number(summary.snap_households_in_deserts).toLocaleString()} SNAP · ` +
    `${Number(summary.zero_vehicle_households_in_deserts).toLocaleString()} zero-car HH`;
  document.getElementById("kpi-fragile").textContent = summary.fragile_single_grocer_tracts;
  document.getElementById("kpi-resources").textContent = summary.total_resources;
  document.getElementById("kpi-dufb").textContent =
    `${summary.double_up_markets} Double Up markets · ${summary.corner_store_upgrade_candidates} upgrade sites`;

  renderMapLayers();
  if (fly && SCOPE_VIEWS[scope]) {
    map.flyTo(SCOPE_VIEWS[scope].center, SCOPE_VIEWS[scope].zoom, { duration: 0.7 });
  }
}

function renderMapLayers(highlightFips = null) {
  tractLayer.clearLayers();
  resourceLayer.clearLayers();

  const hlSet = highlightFips ? new Set(highlightFips) : null;

  for (const t of state.tracts) {
    const isHl = hlSet ? hlSet.has(t.tract_fips) : false;
    const color = statusColor(t.desert_status);
    const radius = Math.max(7, Math.min(18, 6 + t.desert_severity_score / 9));

    const marker = L.circleMarker([t.lat, t.lon], {
      radius: isHl ? radius + 4 : radius,
      color: isHl ? "#38bdf8" : color,
      weight: isHl ? 3 : 1.5,
      fillColor: color,
      fillOpacity: hlSet && !isHl ? 0.25 : 0.65,
    });

    const popupHtml = `
      <div style="min-width:230px;font-size:12px;">
        <div style="font-weight:700;font-size:13px;margin-bottom:3px;">${escapeHtml(t.community_name)}</div>
        <div style="color:#94a3b8;margin-bottom:6px;">
          ${escapeHtml(t.county_name)} County, ${escapeHtml(t.state_abbr)} · FIPS <code>${escapeHtml(t.tract_fips)}</code>
        </div>
        <div>Status: <strong>${escapeHtml(t.desert_status.replaceAll("_", " "))}</strong> (${escapeHtml(t.urban_rural)})</div>
        <div>Severity: <strong>${t.desert_severity_score}/100</strong> · Fragility: <strong>${t.fragility_score}/100</strong></div>
        <div>Nearest Grocer: <strong>${t.nearest_supermarket_miles} mi</strong> · Zero-Car HH: <strong>${t.zero_vehicle_households}</strong></div>
        <div>SNAP HH: <strong>${t.snap_households}</strong> · Poverty: <strong>${t.poverty_rate}%</strong></div>
        <div style="margin-top:4px;color:#cbd5e1;"><em>${escapeHtml(t.primary_barrier)}</em></div>
        <div class="popup-actions">
          <button class="popup-btn" onclick="window.runQuickSim('${escapeHtml(t.tract_fips)}','mobile_pantry')">
            Simulate Mobile Pantry Here
          </button>
          <button class="popup-btn" onclick="window.runCompare('${escapeHtml(t.tract_fips)}')">
            Compare All 4 Interventions (ROI)
          </button>
          <button class="popup-btn" onclick="window.downloadGrantBrief('${escapeHtml(t.tract_fips)}','mobile_pantry')">
            Download USDA Grant Brief (.md)
          </button>
        </div>
      </div>
    `;

    if (state.showPolygons && t.tract_geojson) {
      try {
        const geo = JSON.parse(t.tract_geojson);
        const poly = L.geoJSON(geo, {
          style: {
            color: isHl ? "#38bdf8" : color,
            weight: isHl ? 2.5 : 1.2,
            fillColor: color,
            fillOpacity: hlSet && !isHl ? 0.16 : 0.42,
          },
        });
        poly.bindPopup(popupHtml);
        poly.addTo(tractLayer);
        continue;
      } catch (_) {
        // fallback to circleMarker if geometry cannot be parsed
      }
    }

    const marker = L.circleMarker([t.lat, t.lon], {
      radius: isHl ? radius + 4 : radius,
      color: isHl ? "#38bdf8" : color,
      weight: isHl ? 3 : 1.5,
      fillColor: color,
      fillOpacity: hlSet && !isHl ? 0.25 : 0.65,
    });
    marker.bindPopup(popupHtml);
    marker.addTo(tractLayer);
  }

  if (state.showResources) {
    for (const r of state.resources) {
      const m = L.circleMarker([r.lat, r.lon], {
        radius: 5,
        color: "#0b1120",
        weight: 1.5,
        fillColor: resourceColor(r.resource_type),
        fillOpacity: 0.95,
      });
      const tags = [
        r.resource_type.replaceAll("_", " "),
        r.accepts_snap ? "SNAP" : null,
        r.double_up_food_bucks ? "Double Up 2x" : null,
        r.transit_accessible ? "Transit OK" : null,
      ].filter(Boolean).join(" · ");

      m.bindPopup(`
        <div style="min-width:210px;font-size:12px;">
          <div style="font-weight:700;">${escapeHtml(r.name)}</div>
          <div style="color:#6ee7b7;margin:2px 0;">${escapeHtml(tags)}</div>
          <div>${escapeHtml(r.address)}</div>
          <div style="color:#94a3b8;margin-top:4px;">Hours: ${escapeHtml(r.hours)}</div>
          <div style="margin-top:4px;">${escapeHtml(r.notes)}</div>
        </div>
      `);
      m.addTo(resourceLayer);
    }
  }
}

function showSimulationOverlay(sim, comparisonData = null) {
  state.activeSim = sim;
  simLayer.clearLayers();
  const meters = sim.coverage_radius_miles * 1609.344;
  L.circle([sim.target_lat, sim.target_lon], {
    radius: meters,
    color: "#38bdf8",
    weight: 2,
    dashArray: "6 6",
    fillColor: "#38bdf8",
    fillOpacity: 0.14,
  }).addTo(simLayer);

  L.circleMarker([sim.target_lat, sim.target_lon], {
    radius: 8,
    color: "#ffffff",
    weight: 2,
    fillColor: "#0ea5e9",
    fillOpacity: 1,
  })
    .bindPopup(`<strong>${escapeHtml(sim.intervention_type.replaceAll("_", " "))}</strong><br/>${escapeHtml(sim.target_label)}`)
    .addTo(simLayer);

  map.flyTo([sim.target_lat, sim.target_lon], sim.coverage_radius_miles > 8 ? 9 : 11, { duration: 0.8 });

  document.getElementById("sim-type-tag").textContent =
    `${sim.intervention_type.replaceAll("_", " ")} · ${sim.coverage_radius_miles} mi radius`;
  document.getElementById("sim-title").textContent = sim.target_label;
  document.getElementById("sim-metrics").innerHTML = `
    <div class="sim-stat"><span>Low-Income HH Lifted</span><strong>${Number(sim.low_income_households_lifted).toLocaleString()}</strong></div>
    <div class="sim-stat"><span>Zero-Vehicle HH Reached</span><strong>${Number(sim.zero_vehicle_households_reached).toLocaleString()}</strong></div>
    <div class="sim-stat"><span>Cost / HH Lifted</span><strong>$${Number(sim.cost_per_household_lifted_usd).toLocaleString()}</strong></div>
    <div class="sim-stat"><span>Annual Budget</span><strong>$${Number(sim.estimated_annual_cost_usd).toLocaleString()}</strong></div>
  `;

  const cmpEl = document.getElementById("sim-compare");
  if (comparisonData && comparisonData.comparisons) {
    const rows = comparisonData.comparisons
      .map(
        (c) =>
          `<tr><td><code>${escapeHtml(c.intervention_type)}</code></td>` +
          `<td>$${Number(c.estimated_annual_cost_usd).toLocaleString()}</td>` +
          `<td>${Number(c.low_income_households_lifted).toLocaleString()}</td>` +
          `<td>${Number(c.zero_vehicle_households_reached).toLocaleString()}</td>` +
          `<td><strong>$${Number(c.cost_per_household_lifted_usd).toLocaleString()}</strong></td></tr>`
      )
      .join("");
    cmpEl.innerHTML =
      `<table class="md-table"><thead><tr><th>Intervention</th><th>Annual Cost</th><th>LI HH Lifted</th><th>Zero-Car HH</th><th>Cost / HH</th></tr></thead><tbody>${rows}</tbody></table>`;
    cmpEl.hidden = false;
  } else {
    cmpEl.hidden = true;
    cmpEl.innerHTML = "";
  }

  document.getElementById("sim-grants").textContent =
    `Eligible Grants: ${(sim.recommended_grant_programs || []).join(" · ")}`;
  document.getElementById("sim-hud").hidden = false;
  document.getElementById("btn-clear-sim").hidden = false;
}

function clearSimulation() {
  state.activeSim = null;
  simLayer.clearLayers();
  document.getElementById("sim-hud").hidden = true;
  document.getElementById("sim-compare").hidden = true;
  document.getElementById("btn-clear-sim").hidden = true;
}

window.runCompare = async function (tractOrQuery) {
  const res = await fetch("/api/compare", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ target_query: tractOrQuery }),
  });
  if (!res.ok) return;
  const cmp = await res.json();
  if (cmp.comparisons && cmp.comparisons.length > 0) {
    showSimulationOverlay(cmp.comparisons[0], cmp);
  }
};

window.downloadGrantBrief = async function (tractOrQuery, interventionType = "mobile_pantry") {
  const res = await fetch("/api/grant-brief", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ target_query: tractOrQuery, intervention_type: interventionType }),
  });
  if (!res.ok) return;
  const data = await res.json();
  const blob = new Blob([data.markdown_brief || ""], { type: "text/markdown;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = data.filename || "harvestbridge_grant_brief.md";
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
};

window.runQuickSim = async function (tractFips, interventionType) {
  const res = await fetch("/api/simulate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ target_query: tractFips, intervention_type: interventionType }),
  });
  if (!res.ok) return;
  const sim = await res.json();
  showSimulationOverlay(sim);
  appendMessage(
    "assistant",
    `### Counterfactual Simulation (${sim.intervention_type.replaceAll("_", " ")})\n` +
      `- **Site:** ${sim.target_label} (${sim.coverage_radius_miles} mi coverage)\n` +
      `- **Impact:** Lifts **${sim.low_income_households_lifted.toLocaleString()}** low-income HH ` +
      `and reaches **${sim.zero_vehicle_households_reached.toLocaleString()}** zero-vehicle HH\n` +
      `- **Efficiency:** **$${sim.cost_per_household_lifted_usd.toLocaleString()}/HH** ($${sim.estimated_annual_cost_usd.toLocaleString()}/yr)`,
    [{ tool: "simulate_food_intervention", summary: `Interactive map counterfactual on tract ${tractFips}` }]
  );
};

window.askAgent = function (promptText) {
  document.getElementById("chat-input").value = promptText;
  document.getElementById("chat-form").requestSubmit();
};

function renderQuickPrompts() {
  const box = document.getElementById("quick-prompts");
  box.innerHTML = "";
  for (const p of QUICK_PROMPTS[state.mode]) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "chip-btn";
    btn.textContent = p;
    btn.addEventListener("click", () => window.askAgent(p));
    box.appendChild(btn);
  }
}

function setMode(mode) {
  state.mode = mode;
  document.querySelectorAll("#mode-switcher .seg-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.mode === mode);
  });
  document.getElementById("chat-mode-title").textContent =
    mode === "planner"
      ? "Planner & Counterfactual Simulator Agent"
      : "Resident Community Food Navigator";
  document.getElementById("chat-input").placeholder =
    mode === "planner"
      ? "Ask to rank deserts, check fragility, simulate interventions, or draft USDA grant briefs..."
      : "Enter your city, neighborhood, or ZIP (e.g., Rockwood no car, Double Up Food Bucks)...";
  renderQuickPrompts();
}

function appendMessage(role, content, trace = []) {
  const container = document.getElementById("messages");
  const div = document.createElement("div");
  div.className = `msg msg-${role}`;

  const body = document.createElement("div");
  body.className = "msg-body";
  body.innerHTML = role === "user" ? escapeHtml(content) : renderSimpleMarkdown(content);
  div.appendChild(body);

  if (role === "assistant" && trace && trace.length > 0) {
    const details = document.createElement("details");
    details.className = "trace-box";
    const summary = document.createElement("summary");
    summary.textContent = `ADK Agent & GIS Tool Trace (${trace.length} step${trace.length > 1 ? "s" : ""})`;
    details.appendChild(summary);
    for (const step of trace) {
      const item = document.createElement("div");
      item.className = "trace-item";
      item.innerHTML = `<code>${escapeHtml(step.tool)}</code> — ${escapeHtml(step.summary)}`;
      details.appendChild(item);
    }
    div.appendChild(details);
  }

  container.appendChild(div);
  container.scrollTop = container.scrollHeight;
}

async function applyMapActions(actions) {
  for (const act of actions || []) {
    if (act.action_type === "set_scope" && act.payload.scope && act.payload.scope !== state.scope) {
      await refreshScope(act.payload.scope, true);
    } else if (act.action_type === "focus_tracts") {
      renderMapLayers(act.payload.tract_fips_list);
      if (act.payload.center_lat && act.payload.center_lon) {
        map.flyTo([act.payload.center_lat, act.payload.center_lon], 8, { duration: 0.7 });
      }
    } else if (act.action_type === "show_simulation") {
      showSimulationOverlay(act.payload);
    } else if (act.action_type === "show_comparison") {
      if (act.payload.comparisons && act.payload.comparisons.length > 0) {
        showSimulationOverlay(act.payload.comparisons[0], act.payload);
      }
    } else if (act.action_type === "show_resources") {
      if (act.payload.center_lat && act.payload.center_lon) {
        map.flyTo([act.payload.center_lat, act.payload.center_lon], 11, { duration: 0.7 });
      }
    }
  }
}

document.getElementById("chat-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const input = document.getElementById("chat-input");
  const sendBtn = document.getElementById("send-btn");
  const text = input.value.trim();
  if (!text) return;

  appendMessage("user", text);
  input.value = "";
  sendBtn.disabled = true;
  sendBtn.textContent = "...";

  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message: text,
        mode: state.mode,
        scope: state.scope,
        language: state.language,
        session_id: state.sessionId,
      }),
    });
    const data = await res.json();
    state.sessionId = data.session_id;
    appendMessage("assistant", data.reply, data.agent_trace);
    await applyMapActions(data.map_actions);
  } catch (err) {
    appendMessage("assistant", `Request failed: ${err.message}`);
  } finally {
    sendBtn.disabled = false;
    sendBtn.textContent = "Send";
  }
});

document.querySelectorAll("#scope-switcher .seg-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    clearSimulation();
    refreshScope(btn.dataset.scope, true);
  });
});

document.querySelectorAll("#mode-switcher .seg-btn").forEach((btn) => {
  btn.addEventListener("click", () => setMode(btn.dataset.mode));
});

document.getElementById("toggle-resources").addEventListener("change", (e) => {
  state.showResources = e.target.checked;
  renderMapLayers();
});

document.getElementById("toggle-polygons").addEventListener("change", (e) => {
  state.showPolygons = e.target.checked;
  renderMapLayers();
});

document.getElementById("lang-select").addEventListener("change", (e) => {
  state.language = e.target.value;
});

document.getElementById("btn-hud-compare").addEventListener("click", () => {
  if (state.activeSim && state.activeSim.tracts_impacted && state.activeSim.tracts_impacted[0]) {
    window.runCompare(state.activeSim.tracts_impacted[0].tract_fips);
  }
});

document.getElementById("btn-hud-export").addEventListener("click", () => {
  if (state.activeSim && state.activeSim.tracts_impacted && state.activeSim.tracts_impacted[0]) {
    window.downloadGrantBrief(state.activeSim.tracts_impacted[0].tract_fips, state.activeSim.intervention_type);
  }
});

document.getElementById("kpi-fragile-card").addEventListener("click", () => {
  setMode("planner");
  window.askAgent(`Show fragile single-grocer alerts in ${state.scope}`);
});

document.getElementById("btn-clear-sim").addEventListener("click", clearSimulation);
document.getElementById("btn-close-hud").addEventListener("click", clearSimulation);

(async function init() {
  renderQuickPrompts();
  await loadHealth();
  await refreshScope("oregon", false);
})();
