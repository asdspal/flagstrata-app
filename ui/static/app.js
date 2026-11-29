const states = ["state-empty", "state-loading", "state-success", "state-refusal", "state-error"];
function show(id) {
  for (const s of states) document.getElementById(s).hidden = s !== id;
}
function identity() {
  const pinned = new URLSearchParams(window.location.search).get("identity");
  if (pinned) return pinned;
  let value = sessionStorage.getItem("flagstrata-identity");
  if (!value) {
    value = "ui-" + Math.random().toString(16).slice(2, 10);
    sessionStorage.setItem("flagstrata-identity", value);
  }
  return value;
}

async function loadPill() {
  try {
    const response = await fetch("/api/session?identity_key=" + encodeURIComponent(identity()));
    const data = await response.json();
    if (data.environment) document.getElementById("pill-env").textContent = data.environment;
    if (data.flag) document.getElementById("pill-flag").textContent = data.flag;
    document.getElementById("pill-variation").textContent = data.variation;
  } catch (error) {
    document.getElementById("pill-variation").textContent = "unknown";
  }
}

async function loadRuns() {
  try {
    const response = await fetch("/api/runs");
    const rows = await response.json();
    const body = document.getElementById("runs-body");
    body.innerHTML = "";
    for (const row of rows.slice(0, 12)) {
      const tr = document.createElement("tr");
      for (const value of [row.verdict || "", row.arm || "", row.family || "", (row.question || "").slice(0, 70), row.latency_ms == null ? "" : row.latency_ms]) {
        const td = document.createElement("td");
        td.textContent = value;
        tr.appendChild(td);
      }
      body.appendChild(tr);
    }
    if (!rows.length) body.innerHTML = "<tr><td colspan='5'>no sessions yet</td></tr>";
  } catch (error) {
    document.getElementById("runs-body").innerHTML = "<tr><td colspan='5'>run log unavailable</td></tr>";
  }
}

function renderSuccess(data) {
  const answer = data.answer || {};
  const unit = answer.unit === "rate" ? "%" : "";
  const value = typeof answer.value === "number" ? answer.value : 0;
  document.getElementById("answer-value").textContent =
    answer.unit === "rate" ? (value * 100).toFixed(1) + "%" : value.toFixed(4);
  document.getElementById("answer-meta").textContent =
    (answer.metric || "metric") + " · n = " + (answer.n_identities ?? "?") + " identities";
  const rawModel = (data.audit && data.audit.model_id) || data.model_id || "glm-5p3-flash";
  const shortModel = String(rawModel).split("/").pop();
  document.getElementById("success-meta").textContent =
    (data.arm || "") + " arm · model " + shortModel;
  const interval = data.interval;
  const intervalCard = document.getElementById("interval-card");
  if (interval && typeof interval.low === "number") {
    intervalCard.hidden = false;
    const scale = Math.max(interval.high * 1.2, value * 1.2, 0.01);
    const lowPct = Math.max(0, (interval.low / scale) * 100);
    const highPct = Math.min(100, (interval.high / scale) * 100);
    const pointPct = Math.min(100, Math.max(0, (value / scale) * 100));
    document.getElementById("interval-band").style.left = lowPct + "%";
    document.getElementById("interval-band").style.width = Math.max(1, highPct - lowPct) + "%";
    document.getElementById("interval-point").style.left = pointPct + "%";
    document.getElementById("interval-caption").textContent =
      "95% interval " + (interval.low * 100).toFixed(1) + "% … " + (interval.high * 100).toFixed(1) + "% · point estimate marked by the vertical line";
    document.getElementById("interval-track").setAttribute("aria-label",
      "Interval bar: point estimate " + (value * 100).toFixed(1) + " percent, interval " + (interval.low * 100).toFixed(1) + " to " + (interval.high * 100).toFixed(1) + " percent");
  } else {
    intervalCard.hidden = true;
  }
  document.getElementById("sql-block").textContent = data.sql || "(no SQL recorded)";
  const operators = ((data.audit || {}).operators_applied || (data.audit || {}).operators || []).join(", ") || "compiler";
  document.getElementById("audit-operators").textContent = operators;
  document.getElementById("copy-sql").onclick = () => navigator.clipboard.writeText(data.sql || "");
  show("state-success");
}

async function ask(question) {
  show("state-loading");
  const started = performance.now();
  try {
    const response = await fetch("/ask", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({
        environment_key: window.FLAGSTRATA_ENV,
        feature_name: "hillstrom_arm",
        question,
        identity_key: identity(),
        arm: "auto",
      }),
    });
    const data = await response.json();
    if (response.status === 409 || data.verdict === "refused") {
      document.getElementById("refusal-reason").textContent = data.reason || "The question was refused rather than guessed.";
      document.getElementById("refusal-meta").textContent =
        "Reason code " + (data.reason_code || "?") + (data.named_variable ? " · named variable " + data.named_variable : "") + " · correlation " + (data.correlation_id || "");
      show("state-refusal");
    } else if (response.ok && data.verdict === "answered") {
      renderSuccess(data);
    } else {
      document.getElementById("error-reason").textContent =
        (data.error && data.error.message) || data.detail || "The service did not produce an answer.";
      document.getElementById("error-meta").textContent = "Correlation id " + (data.correlation_id || (data.error || {}).correlation_id || "?") + " · distinguishable from a refusal: errors are failures, refusals are answers";
      show("state-error");
    }
  } catch (error) {
    document.getElementById("error-reason").textContent = "The service is unreachable: " + error;
    document.getElementById("error-meta").textContent = "network failure · nothing was executed";
    show("state-error");
  }
  loadRuns();
}

document.getElementById("ask-form").addEventListener("submit", (event) => {
  event.preventDefault();
  ask(document.getElementById("question").value);
});
for (const chip of document.querySelectorAll("[data-q]")) {
  chip.addEventListener("click", () => {
    document.getElementById("question").value = chip.getAttribute("data-q");
  });
}
document.getElementById("question").addEventListener("input", (event) => {
  document.getElementById("question-counter").textContent = event.target.value.length + " / 500 characters";
});
fetch("/api/config").then((r) => r.json()).then((config) => {
  window.FLAGSTRATA_ENV = config.environment_key;
  const link = document.getElementById("experiment-link");
  if (config.experiment_url) link.href = config.experiment_url;
});
loadPill();
loadRuns();
