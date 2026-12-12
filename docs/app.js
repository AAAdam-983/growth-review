"use strict";

const byId = (id) => document.getElementById(id);
const safe = (value) => String(value).replaceAll("&", "&amp;").replaceAll("<", "&lt;")
  .replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&#39;");
const labels = {
  onboarding: "Checklist onboarding", "support-pressure": "Support cost", "small-lift": "Small lift",
  "early-read": "Early read", allocation: "Allocation fault", custom: "Custom sample",
  "event-replay": "Event replay", "replay-upload": "Uploaded log",
};
const gateLabels = { pass: "Pass", fail: "Blocked", wait: "Wait", pending: "Pending" };
let scenarios = [];
const replays = {};
let selected = "onboarding";
let claudeReady = false;
const percent = (value) => (value * 100).toFixed(1) + "%";
const points = (value) => (value >= 0 ? "+" : "") + (value * 100).toFixed(2) + " pp";
const count = (value) => value.toLocaleString("en-US");
const titleCase = (value) => value[0].toUpperCase() + value.slice(1);

function scenario() {
  return replays[selected]?.analysis || scenarios.find((item) => item.experiment.id === selected);
}

function chart(report) {
  const e = report.experiment;
  const entries = [["Activation lift", report.results.primary, e.minimum_lift],
    ["Support contact change", report.results.guardrail, e.contact_cap]];
  const min = Math.min(-.01, ...entries.map((item) => item[1].low)) - .006;
  const max = Math.max(.04, ...entries.map((item) => Math.max(item[1].high, item[2]))) + .006;
  const position = (value) => ((value - min) * 100 / (max - min)).toFixed(3) + "%";
  return entries.map(([label, data, threshold]) =>
    '<div class="chart-row"><div><span>' + label + '</span><span class="stat">' + points(data.low) +
    ' to ' + points(data.high) + '</span></div><div class="rail" role="img" aria-label="' + label +
    ' 95% confidence interval from ' + points(data.low) + ' to ' + points(data.high) + '">' +
    '<i class="zero" style="left:' + position(0) + '"></i><i class="threshold" style="left:' + position(threshold) +
    '"></i><i class="interval" style="left:' + position(data.low) + ';width:' +
    ((data.high - data.low) * 100 / (max - min)).toFixed(3) + '%"></i><i class="estimate" style="left:' +
    position(data.lift) + '"></i></div></div>').join("");
}

function metric(label, data, gate) {
  return '<article class="panel metric"><h3>' + label + '</h3><strong class="' + safe(gate.state) + '">' +
    points(data.lift) + '</strong><p>Control ' + percent(data.control) + ' → Treatment ' +
    percent(data.treatment) + '</p><p>95% CI · ' + points(data.low) + ' to ' + points(data.high) + '</p></article>';
}

function segmentView(segments) {
  if (!segments.length) return "";
  return '<section class="panel"><div class="chart-head"><h3>Segment read</h3><span class="page-label">Exploratory</span></div>' +
    '<table class="segment-table"><thead><tr><th scope="col">Segment</th><th scope="col">Users</th>' +
    '<th scope="col">Activation change</th></tr></thead><tbody>' + segments.map((segment) =>
      '<tr><td>' + safe(segment.name) + '</td><td>' + count(segment.users) + '</td><td>' +
      points(segment.lift) + '</td></tr>').join("") + '</tbody></table></section>';
}

function receiptView(replayed) {
  const c = replayed.counts;
  const facts = [
    ["Rows in snapshot", c.observed_rows],
    ["Mature workspaces", c.mature.control + c.mature.treatment],
    ["Cross-arm conflicts", c.conflicted_workspaces],
    ["Pending workspaces", c.pending_workspaces],
    ["Duplicate outcomes", c.duplicate_outcomes],
    ["Outcomes outside window", c.before_assignment + c.after_window],
  ];
  return '<section class="panel receipt"><div class="chart-head"><h3>Replay receipt</h3><span class="page-label">' +
    replayed.contract.window_days + '-day window</span></div><div class="receipt-grid">' +
    facts.map(([label, value]) => '<span><strong>' + count(value) + '</strong>' + label + '</span>').join("") +
    '</div><p class="page-label">Cutoff ' + safe(replayed.contract.as_of) + '</p>' +
    '<details><summary>View SHA-256 receipt</summary><code>' + safe(replayed.receipt) + '</code></details></section>';
}

function render() {
  const report = scenario();
  const replayed = replays[selected];
  if (!report && !replayed) return;
  const choices = scenarios.map(({ experiment }) => [experiment.id, experiment.title]);
  for (const key of Object.keys(replays)) choices.push([key, labels[key]]);
  byId("scenarios").innerHTML = choices.map(([id, title]) => {
    return '<button class="scenario" data-scenario="' + safe(id) + '" aria-pressed="' +
      (id === selected) + '">' + safe(labels[id] || title) + '</button>';
  }).join("");
  if (!report) {
    byId("report").innerHTML = '<section class="decision"><div><p class="decision-label">Event log replay</p>' +
      '<h2>' + safe(titleCase(replayed.status)) + '</h2><p>' + safe(replayed.reason) + '</p></div></section>' +
      receiptView(replayed);
    return;
  }
  const exp = report.experiment;
  const gates = report.gates.map((gate) => '<li class="gate"><div><strong>' + safe(gate.label) +
    '</strong><small>' + safe(gate.detail) + '</small></div><span class="badge ' + safe(gate.state) + '">' +
    safe(gateLabels[gate.state]) + '</span></li>').join("");
  const review = report.memo.review.map((attempt) => '<li><span class="badge ' +
    (attempt.status === "pass" ? "pass" : "wait") + '">' + safe(titleCase(attempt.status)) + '</span>' +
    safe(attempt.feedback.length ? attempt.feedback.join(" ") : "Required evidence and next action verified.") + '</li>').join("");
  byId("report").innerHTML =
    '<section class="decision"><div><p class="decision-label">' + safe(exp.title) + '</p><h2>' +
    safe(titleCase(report.verdict)) + '</h2><p>' + safe(report.reason) +
    '</p></div><button class="head-action" id="copy-memo">Copy decision memo</button></section>' +
    '<div class="grid"><div class="stack"><div class="two-metrics">' +
    metric("Activation", report.results.primary, report.gates[2]) +
    metric("Support contacts", report.results.guardrail, report.gates[3]) + '</div>' +
    '<section class="panel"><div class="chart-head"><h3>' +
    (["audit", "wait"].includes(report.verdict) ? "Observed intervals · diagnostic" : "Effect intervals") +
    '</h3><span class="page-label">' +
    count(exp.control.users + exp.treatment.users) + ' users</span></div>' + chart(report) +
    '<p class="chart-foot">Purple bars: 95% intervals. Amber markers: decision thresholds.</p></section>' +
    segmentView(report.segments) + (replayed ? receiptView(replayed) : "") + '</div><div class="stack">' +
    '<section class="panel"><div class="chart-head"><h3>Decision checks</h3><span class="page-label">Fixed horizon</span></div>' +
    '<ul class="gate-list">' + gates + '</ul></section>' +
    '<section class="panel memo"><div class="chart-head"><h3>Decision memo</h3><span class="page-label">' +
    (report.memo.mode === "claude" ? "Claude + policy review" : "Simulated writer + policy review") + '</span></div>' +
    '<p>' + safe(report.memo.next_step) + '</p><ol>' + review + '</ol>' +
    (claudeReady && !replayed && exp.id !== "custom" ? '<button class="action" id="claude-review">Review with Claude</button>' : '') +
    '</section></div></div>';
}

byId("scenarios").addEventListener("click", (event) => {
  const item = event.target.closest("[data-scenario]");
  if (!item) return;
  selected = item.dataset.scenario;
  byId("status").textContent = "";
  render();
  byId("scenarios").querySelector('[aria-pressed="true"]').focus();
});

async function request(endpoint, data) {
  const response = await fetch(endpoint, {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(data),
  });
  const result = await response.json();
  if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : "Check the supplied sample counts.");
  return result;
}

function replaceReport(report) {
  const matched = scenarios.findIndex((item) => item.experiment.id === report.experiment.id);
  if (matched === -1) scenarios.push(report);
  else scenarios[matched] = report;
}

byId("report").addEventListener("click", async (event) => {
  const report = scenario();
  if (event.target.id === "copy-memo" && report) {
    const memo = report.experiment.title + " · " + titleCase(report.verdict) + "\n" + report.memo.summary + "\n" +
      report.memo.facts.map((fact) => fact.value).join("\n") + "\nNext: " + report.memo.next_step;
    try {
      await navigator.clipboard.writeText(memo);
      byId("status").textContent = "Decision memo copied.";
    } catch {
      byId("status").textContent = "Clipboard access is unavailable in this browser.";
    }
  }
  if (event.target.id !== "claude-review" || !report) return;
  event.target.disabled = true;
  byId("status").textContent = "Reviewing the memo with Claude…";
  try {
    replaceReport(await request("/api/experiments/" + encodeURIComponent(report.experiment.id) + "/review", {use_model: true}));
    byId("status").textContent = "Claude review received.";
  } catch (error) {
    byId("status").textContent = error.message;
  }
  render();
});

byId("custom-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const input = new FormData(event.target);
  const quantity = (key) => Number(input.get(key));
  const arm = (key) => ({ users: quantity(key + "_users"), activated: quantity(key + "_activated"), contacts: quantity(key + "_contacts") });
  byId("status").textContent = "Analyzing the supplied counts…";
  try {
    const result = await request("/api/analyze", {
      target_per_arm: quantity("target"), minimum_lift: quantity("lift") / 100, contact_cap: quantity("cap") / 100,
      control: arm("control"), treatment: arm("treatment"), use_model: claudeReady,
    });
    replaceReport(result);
    selected = result.experiment.id;
    render();
    byId("status").textContent = "Custom sample analyzed.";
  } catch (error) {
    byId("status").textContent = error.message;
  }
});

byId("replay-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  const submit = form.querySelector('button[type="submit"]');
  const input = new FormData(form);
  const file = input.get("events");
  if (!file.size || file.size > 5_000_000) {
    byId("status").textContent = "Choose an event log between 1 byte and 5 MB.";
    return;
  }
  submit.disabled = true;
  byId("status").textContent = "Reconstructing cohorts and checking assignment integrity…";
  try {
    const events = (await file.text()).split(/\r?\n/).flatMap((line, i) => {
      if (!line.trim()) return [];
      try { return [JSON.parse(line)]; } catch { throw new Error("Invalid JSON on line " + (i + 1) + "."); }
    });
    replays["replay-upload"] = await request("/api/replay", {
      events, as_of: input.get("cutoff"), window_days: Number(input.get("window")),
      target_per_arm: Number(input.get("target")), minimum_lift: Number(input.get("lift")) / 100,
      contact_cap: Number(input.get("cap")) / 100, use_model: claudeReady,
    });
    selected = "replay-upload";
    render();
    byId("status").textContent = "Replay complete. The receipt records the cutoff and case diagnostics.";
  } catch (error) {
    byId("status").textContent = error.message;
  } finally {
    submit.disabled = false;
  }
});

async function start() {
  try {
    const response = await fetch("./data.json");
    if (!response.ok) throw new Error("The experiment scenarios could not be loaded.");
    scenarios = (await response.json()).scenarios;
    try { replays["event-replay"] = await requestJson("./replay.json"); } catch {}
    render();
    if (location.hostname.endsWith(".github.io")) return;
    const health = await fetch("/api/status");
    if (health.ok) {
      const config = await health.json();
      claudeReady = config.claude_ready;
      byId("custom-panel").hidden = false;
      byId("replay-panel").hidden = !config.event_replay;
      if (claudeReady) byId("environment").textContent = "Claude connected";
      render();
    }
  } catch (error) {
    if (!scenarios.length) byId("report").textContent = error.message;
  }
}

async function requestJson(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error("Could not load replay data.");
  return response.json();
}
start();
