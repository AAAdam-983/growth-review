"use strict";

const byId = (id) => document.getElementById(id);
const safe = (value) => String(value).replaceAll("&", "&amp;").replaceAll("<", "&lt;")
  .replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&#39;");
const labels = {
  onboarding: "Checklist onboarding", "support-pressure": "Support cost", "small-lift": "Small lift",
  "early-read": "Early read", allocation: "Allocation fault", custom: "Custom sample",
};
const gateLabels = { pass: "Pass", fail: "Blocked", wait: "Wait", pending: "Pending" };
let scenarios = [];
let selected = "onboarding";
let claudeReady = false;
const percent = (value) => (value * 100).toFixed(1) + "%";
const points = (value) => (value >= 0 ? "+" : "") + (value * 100).toFixed(2) + " pp";
const count = (value) => value.toLocaleString("en-US");
const titleCase = (value) => value[0].toUpperCase() + value.slice(1);

function scenario() {
  return scenarios.find((item) => item.experiment.id === selected);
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

function render() {
  const report = scenario();
  if (!report) return;
  byId("scenarios").innerHTML = scenarios.map((item) => {
    const exp = item.experiment;
    return '<button class="scenario" data-scenario="' + safe(exp.id) + '" aria-pressed="' +
      (exp.id === selected) + '">' + safe(labels[exp.id] || exp.title) + '</button>';
  }).join("");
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
    '<section class="panel"><div class="chart-head"><h3>Effect intervals</h3><span class="page-label">' +
    count(exp.control.users + exp.treatment.users) + ' users</span></div>' + chart(report) +
    '<p class="chart-foot">Purple bars: 95% intervals. Amber markers: decision thresholds.</p></section>' +
    segmentView(report.segments) + '</div><div class="stack">' +
    '<section class="panel"><div class="chart-head"><h3>Decision checks</h3><span class="page-label">Fixed horizon</span></div>' +
    '<ul class="gate-list">' + gates + '</ul></section>' +
    '<section class="panel memo"><div class="chart-head"><h3>Decision memo</h3><span class="page-label">' +
    (report.memo.mode === "claude" ? "Claude + policy review" : "Simulated writer + policy review") + '</span></div>' +
    '<p>' + safe(report.memo.next_step) + '</p><ol>' + review + '</ol>' +
    (claudeReady && exp.id !== "custom" ? '<button class="action" id="claude-review">Review with Claude</button>' : '') +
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

async function start() {
  try {
    const response = await fetch("./data.json");
    if (!response.ok) throw new Error("The experiment scenarios could not be loaded.");
    scenarios = (await response.json()).scenarios;
    render();
    if (location.hostname.endsWith(".github.io")) return;
    const health = await fetch("/api/status");
    if (health.ok) {
      claudeReady = (await health.json()).claude_ready;
      byId("custom-panel").hidden = false;
      if (claudeReady) byId("environment").textContent = "Claude connected";
      render();
    }
  } catch (error) {
    if (!scenarios.length) byId("report").textContent = error.message;
  }
}
start();
