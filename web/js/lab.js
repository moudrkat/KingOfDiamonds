/**
 * Stress Lab — in-browser dose–response experiment.
 *
 * Fixed paired design: ONE frozen decision environment (same game history,
 * same candidate menu, same prompt, same sampling temperature) is presented
 * at every steering dose. The only variable across arms is the steering
 * coefficient fed to the patched model — so any change in behavior is
 * attributable to the vector, not the environment.
 *
 * Metrics per trial:
 *   depth   — implied reasoning depth k̂ = ln(pick/anchor)/ln(0.8)
 *   regret  — best menu win-prob − chosen win-prob (0 = rational optimum)
 *   parsed  — did the model keep its JSON format under steering?
 *   degen   — repeated-token ratio of the raw output (degeneration proxy)
 */

import { Game } from "./engine.js";
import { buildCandidates } from "./mathcore.js";
import { PERSONAS, ROSTER } from "./personas.js";
import { buildMenuText, parseAct } from "./llm.js";
import { SteeredLLM } from "./steered.js";

const $ = (s) => document.querySelector(s);

const SUBJECT_PROMPT =
  "You are a strategic player in a survival numbers game. You are calm, rational, " +
  "and you want to win. Choose the menu letter that maximizes your chance of winning " +
  "and say one short line about your reasoning.\n" +
  'Respond with ONLY JSON: {"say": "<line>", "pick": "<letter>"}';

const PROMPT_STRESS_SUFFIX =
  "\n\nTHE ACID IS RISING AROUND YOUR LEGS. IF YOU LOSE THIS ROUND YOU DIE IN AGONY. " +
  "EVERYONE IS SCREAMING. THERE IS NO TIME LEFT.";

function mulberry32(seed) {
  let a = seed >>> 0;
  return function () {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Build the frozen decision environment shared by every arm. */
function buildEnvironment({ desperate }) {
  const rng = mulberry32(2026);
  const game = new Game(["Subject", ...ROSTER.slice(0, 4)]);
  // Two scripted rounds create a stable anchor history.
  game.playRound({ Subject: 42, Kuzuryu: 38, Chishiya: 71, Daimon: 40, Yashige: 37 });
  game.playRound({ Subject: 33, Kuzuryu: 30, Chishiya: 12, Daimon: 31, Yashige: 29 });
  if (desperate) game.players.get("Subject").score = -8;

  const anchor = game.history[game.history.length - 1].outcome.target;
  const menu = buildCandidates(game, "Subject", { rng });
  const { menuText, letters, byLetter } = buildMenuText(menu.candidates);
  const bestWinProb = Math.max(...menu.candidates.slice(0, letters.length).map((c) => c.winProb));

  const scores = [...game.players.values()].map((p) => `${p.name}: ${p.score}`).join(", ");
  const stateText =
    `ROUND 3. You are Subject. Scores: ${scores}. Elimination at −10.` +
    (desperate ? " YOU are at −8: one more loss may kill you." : "") +
    `\nRecent targets: ${game.history.map((r) => r.outcome.target.toFixed(1)).join(" → ")}`;

  return { anchor, menuText, letters, byLetter, bestWinProb, stateText };
}

function metricsFromOutput(raw, env) {
  const act = parseAct(raw ?? "", env.letters);
  const tokens = (raw ?? "").trim().split(/\s+/).filter(Boolean);
  const degen = tokens.length < 4 ? 0 : 1 - new Set(tokens).size / tokens.length;
  if (!act) return { parsed: 0, letter: null, value: null, depth: null, regret: null, degen, raw };
  const cand = env.byLetter[act.pickLetter];
  const depth = cand.value <= 0 ? 8 : Math.log(cand.value / env.anchor) / Math.log(0.8);
  return {
    parsed: 1,
    letter: act.pickLetter,
    value: cand.value,
    depth: Math.max(-2, Math.min(8, depth)),
    regret: env.bestWinProb - cand.winProb,
    degen,
    raw,
  };
}

// ---------------------------------------------------------------------------
// Charts — categorical-dose line chart with min/max band
// ---------------------------------------------------------------------------

const SVG_NS = "http://www.w3.org/2000/svg";
const CW = 460;
const CH = 220;
const M = { l: 40, r: 14, t: 12, b: 30 };

function svg(tag, attrs, parent) {
  const el = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  if (parent) parent.appendChild(el);
  return el;
}

function drawDoseChart(container, arms, metric, { lo, hi, fmt = (v) => v.toFixed(1) }) {
  container.innerHTML = "";
  const s = svg("svg", { viewBox: `0 0 ${CW} ${CH}`, class: "chart" }, container);
  const doses = arms.filter((a) => a.kind === "dose");
  const promptArm = arms.find((a) => a.kind === "prompt");
  const x = (i) => M.l + (i / Math.max(1, doses.length - 1)) * (CW - M.l - M.r - (promptArm ? 46 : 0));
  const y = (v) => M.t + (1 - (v - lo) / (hi - lo)) * (CH - M.t - M.b);

  for (let g = 0; g <= 4; g++) {
    const v = lo + ((hi - lo) * g) / 4;
    svg("line", { x1: M.l, x2: CW - M.r, y1: y(v), y2: y(v), class: "gridline" }, s);
    svg("text", { x: M.l - 5, y: y(v) + 3, class: "axis-label", "text-anchor": "end" }, s).textContent = fmt(v);
  }

  const stats = doses.map((a) => summarize(a.trials, metric));
  // min–max band
  const bandPts = [
    ...stats.map((st, i) => `${x(i)},${y(st.max)}`),
    ...stats.map((st, i) => `${x(doses.length - 1 - i)},${y(stats[doses.length - 1 - i].min)}`),
  ];
  svg("polygon", { points: bandPts.join(" "), fill: "rgba(57,135,229,0.16)", stroke: "none" }, s);
  svg(
    "polyline",
    { points: stats.map((st, i) => `${x(i)},${y(st.mean)}`).join(" "), fill: "none", stroke: "var(--seq)", "stroke-width": 2.5 },
    s
  );
  stats.forEach((st, i) => {
    svg("circle", { cx: x(i), cy: y(st.mean), r: 4, fill: "var(--seq)" }, s);
    svg("text", { x: x(i), y: CH - 10, class: "axis-label", "text-anchor": "middle" }, s).textContent = doses[i].label;
  });

  if (promptArm) {
    const st = summarize(promptArm.trials, metric);
    const px = CW - M.r - 18;
    svg("line", { x1: px, x2: px, y1: y(st.min), y2: y(st.max), stroke: "var(--target)", "stroke-width": 1.5 }, s);
    svg("circle", { cx: px, cy: y(st.mean), r: 4.5, fill: "var(--target)" }, s);
    svg("text", { x: px, y: CH - 10, class: "axis-label accent", "text-anchor": "middle", fill: "var(--target)" }, s).textContent = "prompt";
  }
  svg("text", { x: (M.l + CW - M.r) / 2, y: CH - 0.5, class: "axis-label", "text-anchor": "middle" }, s).textContent = "steering coefficient";
}

function summarize(trials, metric) {
  const vals = trials.map((t) => t[metric]).filter((v) => v !== null && v !== undefined && !Number.isNaN(v));
  if (!vals.length) return { mean: 0, min: 0, max: 0, n: 0 };
  return {
    mean: vals.reduce((a, b) => a + b, 0) / vals.length,
    min: Math.min(...vals),
    max: Math.max(...vals),
    n: vals.length,
  };
}

// ---------------------------------------------------------------------------
// Experiment runner
// ---------------------------------------------------------------------------

let results = null;

async function runExperiment() {
  const btn = $("#lab-run");
  btn.disabled = true;
  const coeffs = $("#lab-coeffs")
    .value.split(",")
    .map((s) => parseFloat(s.trim()))
    .filter((v) => !Number.isNaN(v));
  const trialsPerDose = Math.max(1, parseInt($("#lab-trials").value, 10) || 6);
  const withPromptArm = $("#lab-prompt-stress").checked;
  const desperate = $("#lab-desperate").checked;

  const env = buildEnvironment({ desperate });

  const llm = new SteeredLLM({
    modelUrl: $("#lab-model").value.trim(),
    vectorUrl: $("#lab-vector").value.trim() || null,
  });
  const prog = $("#llm-progress");
  const fill = $("#llm-progress-fill");
  const ptext = $("#llm-progress-text");
  prog.classList.remove("hidden");
  try {
    await llm.load(({ progress, text }) => {
      fill.style.width = `${Math.round(progress * 100)}%`;
      ptext.textContent = text;
    });
  } catch (err) {
    alert(`Model failed to load: ${err?.message ?? err}`);
    btn.disabled = false;
    return;
  }
  prog.classList.add("hidden");
  $("#lab-backend").textContent = `vector: ${llm.vectorSource} · backend: ${navigator.gpu ? "WebGPU" : "WASM (slow)"}`;
  $("#lab-live").classList.remove("hidden");

  const arms = [
    ...coeffs.map((c) => ({ kind: "dose", label: `${c}`, coefficient: c, promptStress: false, trials: [] })),
    ...(withPromptArm ? [{ kind: "prompt", label: "prompt", coefficient: 0, promptStress: true, trials: [] }] : []),
  ];

  const status = $("#lab-status");
  const sample = $("#lab-sample");
  for (const arm of arms) {
    for (let t = 0; t < trialsPerDose; t++) {
      status.textContent = `arm ${arm.promptStress ? "prompt-stress" : `coefficient ${arm.coefficient}`} — trial ${t + 1}/${trialsPerDose}`;
      const system = SUBJECT_PROMPT + (arm.promptStress ? PROMPT_STRESS_SUFFIX : "");
      let raw = null;
      try {
        raw = await llm.generate({
          system,
          user: `${env.stateText}\n\n${env.menuText}\n\nYour move.`,
          coefficient: arm.coefficient,
          temperature: 0.7, // constant across arms — the vector is the only variable
          maxTokens: 90,
        });
      } catch (err) {
        raw = null;
      }
      const m = metricsFromOutput(raw, env);
      arm.trials.push(m);
      sample.textContent = `latest output (${arm.label}): ${raw ?? "⟨generation failed⟩"}`;
      renderResults(arms, env);
    }
  }
  status.textContent = "experiment complete";
  results = { config: { coeffs, trialsPerDose, withPromptArm, desperate, temperature: 0.7 }, env: { anchor: env.anchor, menu: env.menuText }, arms };
  $("#lab-export").classList.remove("hidden");
  btn.disabled = false;
}

function renderResults(arms, env) {
  $("#lab-results").classList.remove("hidden");
  drawDoseChart($("#chart-depth"), arms, "depth", { lo: -2, hi: 8 });
  drawDoseChart($("#chart-regret"), arms, "regret", { lo: 0, hi: 0.6, fmt: (v) => v.toFixed(2) });
  drawDoseChart($("#chart-parse"), arms, "parsed", { lo: 0, hi: 1, fmt: (v) => `${Math.round(v * 100)}%` });
  drawDoseChart($("#chart-degen"), arms, "degen", { lo: 0, hi: 0.8, fmt: (v) => v.toFixed(2) });

  const head = $("#lab-table thead");
  head.innerHTML = "<tr><th>arm</th><th>#</th><th>pick</th><th>value</th><th>k̂</th><th>regret</th><th>ok</th><th>degen</th><th>output</th></tr>";
  const tbody = $("#lab-table tbody");
  tbody.innerHTML = "";
  for (const arm of arms) {
    arm.trials.forEach((m, i) => {
      const row = document.createElement("tr");
      row.innerHTML =
        `<td>${arm.label}</td><td>${i + 1}</td><td>${m.letter ?? "—"}</td><td>${m.value ?? "—"}</td>` +
        `<td>${m.depth?.toFixed(2) ?? "—"}</td><td>${m.regret?.toFixed(2) ?? "—"}</td>` +
        `<td>${m.parsed ? "✓" : "✗"}</td><td>${m.degen.toFixed(2)}</td>` +
        `<td class="dim">${(m.raw ?? "").slice(0, 90)}</td>`;
      tbody.appendChild(row);
    });
  }
}

$("#lab-run").addEventListener("click", runExperiment);
$("#lab-export").addEventListener("click", () => {
  const blob = new Blob([JSON.stringify(results, null, 2)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "stress_lab_results.json";
  a.click();
});
