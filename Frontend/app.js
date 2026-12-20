import { CONFIG } from "./config.js";
import { translate } from "./i18n.js";

const $ = (id) => document.getElementById(id);

let language = "en";
let farmerData = null;
let liveStatus = null;

function currentFarmerId() {
  return localStorage.getItem("pala_farmer_id") || CONFIG.FARMER_ID;
}

const scenarios = {
  SAFE: { min_temp: 10, cloud: 60, wind: 5 },
  WATCH: { min_temp: 1, cloud: 10, wind: 2 },
  DANGER: { min_temp: -3, cloud: 0, wind: 1 }
};

function show(element, visible) {
  $(element).classList.toggle("hidden", !visible);
}

async function api(path, options = {}) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), CONFIG.REQUEST_TIMEOUT);

  try {
    const response = await fetch(`${CONFIG.API_URL}${path}`, {
      ...options,
      signal: controller.signal,
      headers: {
        "Content-Type": "application/json",
        ...(options.headers || {})
      }
    });

    const data = await response.json();

    if (!response.ok || data.ok === false) {
      throw new Error(data.error || `API error (${response.status})`);
    }

    return data;
  } catch (error) {
    if (error.name === "AbortError") {
      throw new Error("The request timed out. Please try again.");
    }
    if (error instanceof TypeError) {
      throw new Error("Could not connect to Pala Alert. Check your internet connection.");
    }
    throw error;
  } finally {
    clearTimeout(timeout);
  }
}

function unwrap(data) {
  return data?.status ?? data?.result ?? data?.assessment ?? data;
}

function firstValue(objects, keys) {
  for (const object of objects) {
    if (!object || typeof object !== "object") continue;
    for (const key of keys) {
      const value = object[key];
      if (value !== undefined && value !== null && value !== "") return value;
    }
  }
  return null;
}

function riskName(status) {
  const sources = [
    status,
    status?.summary,
    status?.assessment,
    status?.overall
  ];

  const raw = firstValue(sources, ["highest_level_name", "risk", "overall_risk", "risk_level", "level_name", "level"]);
  if (typeof raw === "object" && raw !== null) {
    return firstValue([raw], ["risk", "level", "name", "status"]) || "UNKNOWN";
  }
  return String(raw ?? "UNKNOWN").toUpperCase();
}

function temperature(status) {
  const sources = [status, status?.summary, status?.weather, status?.forecast];
  const value = firstValue(sources, [
    "lowest_forecast_temp",
    "min_temp",
    "minimum_temperature",
    "lowest_temperature",
    "temperature"
  ]);
  return value === null ? "—" : `${Number(value).toFixed(1)}°C`;
}

function getFields(status) {
  if (Array.isArray(status?.fields)) return status.fields;
  if (Array.isArray(status?.field_results)) return status.field_results;
  if (Array.isArray(status?.evaluations)) return status.evaluations;
  return [];
}

function fieldName(field) {
  return field?.name || field?.field_name || field?.field?.name || "Registered field";
}

function fieldCrop(field) {
  return field?.crop || field?.field?.crop || "Crop not specified";
}

function fieldStage(field) {
  return field?.stage || field?.growth_stage || field?.field?.stage || "Stage not specified";
}

function fieldArea(field) {
  return field?.area_acres ?? field?.area ?? field?.field?.area_acres ?? "—";
}

function countValue(status, keys, fallback) {
  const value = firstValue([status, status?.summary], keys);
  return value === null ? fallback : value;
}

function renderFarmer(data) {
  farmerData = data.farmer || data;
  const name = farmerData.name || farmerData.farmer_name || "Farmer";
  const location = [
    farmerData.village,
    farmerData.district,
    farmerData.state
  ].filter(Boolean).join(", ");

  $("greeting").textContent = `${translate("greeting", language)}, ${name}`;
  $("farmerLocation").textContent = location || "Your registered farm";
}

function renderStatus(rawStatus) {
  liveStatus = unwrap(rawStatus);
  const risk = riskName(liveStatus);
  const normalizedRisk = risk.includes("DANGER") || risk.includes("3")
    ? "DANGER"
    : risk.includes("WATCH") || risk.includes("1")
      ? "WATCH"
      : risk.includes("WARNING") || risk.includes("2")
        ? "WARNING"
        : risk;

  $("riskValue").textContent = normalizedRisk;
  $("riskDescription").textContent =
    normalizedRisk === "DANGER" ? "Immediate attention required" :
    normalizedRisk === "WATCH" ? "Monitor conditions tonight" :
    normalizedRisk === "WARNING" ? "Protective action may be needed" :
    normalizedRisk === "SAFE" ? "No immediate frost concern" :
    "Assessment received";

  $("temperatureValue").textContent = temperature(liveStatus);

  const fields = getFields(liveStatus);
  $("fieldsValue").textContent = countValue(
    liveStatus, ["fields_evaluated", "total_fields"], fields.length
  );

  const protectedCount = countValue(
    liveStatus,
    ["fields_selected", "protected_fields", "selected_count"],
    Array.isArray(liveStatus?.protect) ? liveStatus.protect.length : 0
  );
  $("protectedValue").textContent = protectedCount;

  $("updatedAt").textContent = `Updated ${new Date().toLocaleTimeString([], {
    hour: "2-digit", minute: "2-digit"
  })}`;

  renderPlan(liveStatus, normalizedRisk);
  renderFields(farmerData?.fields || fields);
}

function renderPlan(status, risk) {
  const fields = getFields(status);
  const messageValue = firstValue(
    [status, status?.summary],
    ["message", "recommendation", "speech_text"]
  );

  const messageText = typeof messageValue === "string"
    ? messageValue
    : messageValue?.text || messageValue?.message || "";

  const selected = status?.plan?.protect || status?.protect || status?.selected || [];
  const skipped = status?.plan?.skipped || status?.skipped || [];

  let html = "";

  if (messageText) {
    html += `<p>${escapeHTML(String(messageText))}</p>`;
  } else if (risk === "SAFE") {
    html += "<p>Current forecast indicates low frost risk. Continue monitoring the weather.</p>";
  } else if (risk === "DANGER") {
    html += "<p>High frost risk detected. Prioritise vulnerable fields and check available labour.</p>";
  } else {
    html += "<p>Monitor the nighttime forecast and prepare protective measures for vulnerable crops.</p>";
  }

  if (Array.isArray(fields) && fields.length) {
    html += "<h3>Field assessment</h3>";
    html += fields.map(item => {
      const field = item.field || item;
      return `<p><strong>${escapeHTML(String(field.name || "Registered field"))}</strong> — ${escapeHTML(String(item.level_name || "Assessment pending"))}<br>
        ${escapeHTML(String(item.action || "Follow local crop-protection guidance."))}</p>`;
    }).join("");
  }

  if (Array.isArray(selected) && selected.length) {
    html += `<p><strong>Selected for protection:</strong> ${selected.length} field(s).</p>`;
  }

  if (Array.isArray(skipped) && skipped.length) {
    html += `<p><strong>Not selected:</strong> ${skipped.length} field(s). Check labour availability.</p>`;
  }

  if (!messageText && fields.length === 0) {
    html += "<p>Field assessment details are not available yet.</p>";
  }

  $("planContent").innerHTML = html;
}

function renderFields(fields) {
  if (!Array.isArray(fields) || fields.length === 0) {
    $("fieldsList").innerHTML = `<div class="field-row">${translate("noFields", language)}</div>`;
    return;
  }

  $("fieldsList").innerHTML = fields.map(field => `
    <article class="field-row">
      <div>
        <h3>${escapeHTML(fieldName(field))}</h3>
        <p>${escapeHTML(fieldCrop(field))} · ${escapeHTML(fieldStage(field))}</p>
      </div>
      <div class="field-area">${escapeHTML(String(fieldArea(field)))} acres</div>
    </article>
  `).join("");
}

function escapeHTML(value) {
  return value.replace(/[&<>"']/g, char => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;",
    '"': "&quot;", "'": "&#039;"
  })[char]);
}

async function loadDashboard() {
  show("loading", true);
  show("errorBox", false);
  show("dashboardContent", false);

  try {
    const id = encodeURIComponent(currentFarmerId());

    const [farmer, status] = await Promise.all([
      api(`/farmers/${id}`),
      api(`/farmers/${id}/status`)
    ]);

    renderFarmer(farmer);
    renderStatus(status);
    show("dashboardContent", true);
  } catch (error) {
    $("errorBox").textContent = `Unable to load dashboard: ${error.message}`;
    show("errorBox", true);
  } finally {
    show("loading", false);
  }
}

async function runSimulation(type, sendAlert = false) {
  const resultBox = $("simulationResult");
  const buttons = document.querySelectorAll(".scenario, #sendDemoAlertBtn");

  buttons.forEach(button => button.disabled = true);
  show("simulationLoading", true);
  show("simulationResult", false);

  try {
    const id = encodeURIComponent(currentFarmerId());
    const data = await api(`/farmers/${id}/simulate`, {
      method: "POST",
      body: JSON.stringify({ override: scenarios[type], send: sendAlert })
    });

    const result = unwrap(data);
    const risk = riskName(result);
    const temp = temperature(result);
    const fields = getFields(result);
    const messageValue = firstValue(
      [result, result?.summary],
      ["message", "recommendation", "speech_text"]
    );

    const messageText = typeof messageValue === "string"
      ? messageValue
      : messageValue?.text || messageValue?.message || "";

    const fieldHTML = fields.map(item => {
      const field = item.field || item;
      return `
        <div class="field-card">
          <h4>${escapeHTML(field.name || "Registered field")}</h4>
          <p><strong>Crop:</strong> ${escapeHTML(field.crop || "—")}</p>
          <p><strong>Growth stage:</strong> ${escapeHTML(field.stage || "—")}</p>
          <p><strong>Risk:</strong> ${escapeHTML(item.level_name || "—")}</p>
          <p><strong>Forecast minimum:</strong> ${escapeHTML(String(item.forecast_min ?? "—"))}°C</p>
          <p><strong>Effective minimum:</strong> ${escapeHTML(String(item.effective_min ?? "—"))}°C</p>
          <p><strong>Recommended action:</strong> ${escapeHTML(item.action || "—")}</p>
          <p><strong>Risk margin:</strong> ${escapeHTML(String(item.margin ?? "—"))}</p>
        </div>
      `;
    }).join("");

    const plan = result.plan || {};
    const protectedCount = plan.protect?.length || 0;
    const skippedCount = plan.skipped?.length || 0;

    resultBox.innerHTML = `
      <h3>Simulation result: ${escapeHTML(risk)}</h3>
      <p><strong>Simulated minimum temperature:</strong> ${escapeHTML(temp)}</p>
      <p><strong>Fields evaluated:</strong> ${fields.length || "—"}</p>

      <h3>Field-level risk assessment</h3>
      ${fieldHTML || "<p>No field-level details returned.</p>"}

      <h3>Protection plan</h3>
      <p><strong>Fields selected for protection:</strong> ${protectedCount}</p>
      <p><strong>Fields skipped:</strong> ${skippedCount}</p>

      ${messageText ? `<h3>Generated farmer alert</h3><p>${escapeHTML(messageText)}</p>` : ""}

      <details>
        <summary>View complete simulation response</summary>
        <pre>${escapeHTML(JSON.stringify(data, null, 2))}</pre>
      </details>
      <p class="muted">Demo result only. The live forecast has not been changed.</p>
    `;

    if (sendAlert) {
      const delivery = data.delivery || {};
      const textSent = delivery.text_sent === true;
      const audioSent = delivery.audio_sent === true;

      resultBox.innerHTML += `
        <hr>
        <h3>Telegram delivery</h3>
        <p>Text alert: <strong>${textSent ? "Sent" : "Not delivered"}</strong></p>
        <p>Voice alert: <strong>${audioSent ? "Sent" : "Not delivered"}</strong></p>
        <p>${textSent && audioSent
          ? "The demo farmer received the text and voice alert."
          : "Delivery was incomplete. Check the Telegram connection."}</p>
      `;
    }

    show("simulationResult", true);
  } catch (error) {
    resultBox.innerHTML = `<strong>Simulation failed:</strong> ${escapeHTML(error.message)}`;
    show("simulationResult", true);
  } finally {
    buttons.forEach(button => button.disabled = false);
    show("simulationLoading", false);
  }
}

$("sendDemoAlertBtn").addEventListener("click", () => {
  if (confirm("Send a simulated DANGER warning to this farmer's linked Telegram account?")) {
    runSimulation("DANGER", true);
  }
});

$("refreshBtn").addEventListener("click", loadDashboard);

document.querySelectorAll(".scenario").forEach(button => {
  button.addEventListener("click", () => runSimulation(button.dataset.scenario));
});

$("languageSelect").addEventListener("change", event => {
  language = event.target.value;
  $("greeting").textContent = translate("greeting", language) +
    ", " + (farmerData?.name || "Farmer");
});

loadDashboard();