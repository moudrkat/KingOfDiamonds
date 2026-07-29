/**
 * DOM layer — player cards, stage, reveals, dialogue, history table.
 * No game logic here; main.js drives, ui.js renders.
 */

import { RULE_INFO, Rule } from "./engine.js";
import { animateNumber } from "./viz.js";

const $ = (sel) => document.querySelector(sel);

export const els = {
  setup: () => $("#setup"),
  game: () => $("#game"),
  dashboard: () => $("#dashboard"),
  cards: () => $("#cards"),
  rulesBar: () => $("#rules-bar"),
  roundBanner: () => $("#round-banner"),
  targetDisplay: () => $("#target-display"),
  targetNumber: () => $("#target-number"),
  phaseMsg: () => $("#phase-msg"),
  humanDock: () => $("#human-dock"),
  nextBtn: () => $("#next-btn"),
  autoPlay: () => $("#auto-play"),
};

// ---------------------------------------------------------------------------
// Rules bar
// ---------------------------------------------------------------------------

const RULE_ORDER = [Rule.DUPLICATE_INVALIDATION, Rule.EXACT_MATCH_BONUS, Rule.ZERO_HUNDRED_COUNTER];

export function renderRulesBar(activeRules) {
  const bar = els.rulesBar();
  bar.innerHTML = "";
  for (const rule of RULE_ORDER) {
    const active = activeRules.has(rule);
    const chip = document.createElement("span");
    chip.className = `rule-chip ${active ? "active" : "locked"}`;
    chip.innerHTML = `${active ? "◆" : "◇"} ${RULE_INFO[rule].name}`;
    chip.title = RULE_INFO[rule].description;
    bar.appendChild(chip);
  }
}

export function flashRuleUnlock(rule) {
  const banner = document.createElement("div");
  banner.className = "rule-unlock";
  banner.innerHTML = `<span class="diamond">♦</span> NEW RULE: <b>${RULE_INFO[rule].name}</b><br/><small>${RULE_INFO[rule].description}</small>`;
  document.body.appendChild(banner);
  setTimeout(() => banner.classList.add("show"), 30);
  setTimeout(() => {
    banner.classList.remove("show");
    setTimeout(() => banner.remove(), 600);
  }, 3400);
}

// ---------------------------------------------------------------------------
// Player cards
// ---------------------------------------------------------------------------

const cardEls = new Map();

export function buildCards(playersMeta, threshold) {
  const wrap = els.cards();
  wrap.innerHTML = "";
  cardEls.clear();
  for (const p of playersMeta) {
    const card = document.createElement("div");
    card.className = "card";
    card.style.setProperty("--pc", p.color);
    card.innerHTML = `
      <div class="bubble hidden"></div>
      <div class="avatar-wrap"><img src="${p.avatar}" alt="${p.name}" /><div class="pick-chip hidden">?</div></div>
      <div class="card-name">${p.name}</div>
      <div class="hp-track" title="score — dead at ${threshold}"><div class="hp-fill"></div><span class="hp-num">0</span></div>
      <div class="stress-track" title="stress = how close to the acid. In steered-model mode this drives the activation-steering coefficient."><div class="stress-fill"></div></div>
    `;
    wrap.appendChild(card);
    cardEls.set(p.name, {
      root: card,
      bubble: card.querySelector(".bubble"),
      chip: card.querySelector(".pick-chip"),
      hpFill: card.querySelector(".hp-fill"),
      hpNum: card.querySelector(".hp-num"),
      stressFill: card.querySelector(".stress-fill"),
      score: 0,
    });
  }
}

export function setThinking(name, on) {
  const c = cardEls.get(name);
  if (!c) return;
  c.root.classList.toggle("thinking", on);
  if (on) {
    c.chip.classList.remove("hidden", "revealed");
    c.chip.textContent = "?";
    c.bubble.classList.add("hidden");
    c.root.classList.remove("winner", "invalidated", "exact");
  }
}

export function revealPick(name, value, line) {
  const c = cardEls.get(name);
  if (!c) return;
  c.root.classList.remove("thinking");
  c.chip.classList.remove("hidden");
  c.chip.classList.add("revealed");
  c.chip.textContent = value;
  if (line) {
    c.bubble.textContent = line;
    c.bubble.classList.remove("hidden");
  }
}

export function speak(name, line) {
  const c = cardEls.get(name);
  if (!c || !line) return;
  c.bubble.classList.remove("dying");
  c.bubble.textContent = line;
  c.bubble.classList.remove("hidden");
}

/** Final words, MEGASTEERED to chaos — glitching red bubble with a tag. */
export function speakDying(name, line) {
  const c = cardEls.get(name);
  if (!c || !line) return;
  c.bubble.innerHTML = `<span class="megasteer-tag">⚠ MEGASTEERED</span>${escapeHtml(line)}`;
  c.bubble.classList.remove("hidden");
  c.bubble.classList.add("dying");
}

function escapeHtml(s) {
  return s.replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]));
}

export function setOutcome(winners, invalidated, isExact) {
  for (const [name, c] of cardEls) {
    if (winners.includes(name)) {
      c.root.classList.add("winner");
      if (isExact) c.root.classList.add("exact");
    }
    if (invalidated.includes(name)) c.root.classList.add("invalidated");
  }
}

/** Animate scores + stress. threshold is negative (-10). */
export function updateScores(scores, threshold, aliveNames) {
  for (const [name, c] of cardEls) {
    if (!(name in scores)) continue;
    const score = scores[name];
    const frac = Math.max(0, 1 - score / threshold); // 1 = full health, 0 = dead
    const stress = Math.min(1, Math.max(0, score / threshold)); // 0..1 toward death
    c.hpFill.style.width = `${frac * 100}%`;
    c.hpFill.classList.toggle("low", stress >= 0.6);
    c.stressFill.style.width = `${stress * 100}%`;
    if (c.score !== score) animateNumber(c.hpNum, c.score, score, 800, (v) => `${Math.round(v)}`);
    c.score = score;
    c.root.classList.toggle("desperate", aliveNames.includes(name) && stress >= 0.8);
  }
}

export function eliminate(name) {
  const c = cardEls.get(name);
  if (!c) return;
  c.root.classList.remove("thinking", "winner", "desperate");
  c.root.classList.add("dissolving");
  setTimeout(() => {
    c.root.classList.remove("dissolving");
    c.root.classList.add("dead");
    // the dying words stay on the corpse until the next round clears bubbles
  }, 1900);
}

export function crownVictor(name) {
  const c = cardEls.get(name);
  if (!c) return;
  c.root.classList.add("victor");
}

export function clearRoundStates() {
  for (const [, c] of cardEls) {
    c.root.classList.remove("winner", "invalidated", "exact");
    c.bubble.classList.add("hidden");
    c.bubble.classList.remove("dying");
    if (!c.root.classList.contains("dead")) {
      c.chip.classList.add("hidden");
      c.chip.classList.remove("revealed");
    }
  }
}

/** Stress values (0..1) per player — the would-be steering coefficients. */
export function stressOf(scores, threshold) {
  const out = {};
  for (const [name, score] of Object.entries(scores)) {
    out[name] = Math.min(1, Math.max(0, score / threshold));
  }
  return out;
}

// ---------------------------------------------------------------------------
// Stage
// ---------------------------------------------------------------------------

export function setRoundBanner(text) {
  els.roundBanner().textContent = text;
}

export function setPhase(text) {
  els.phaseMsg().textContent = text ?? "";
}

export function showTarget(target, ms) {
  const disp = els.targetDisplay();
  disp.classList.remove("hidden");
  disp.classList.add("revealing");
  animateNumber(els.targetNumber(), Math.random() * 100, target, ms, (v) => v.toFixed(1));
  setTimeout(() => disp.classList.remove("revealing"), ms + 200);
}

export function hideTarget() {
  els.targetDisplay().classList.add("hidden");
}

// ---------------------------------------------------------------------------
// Human input
// ---------------------------------------------------------------------------

export function requestHumanPick() {
  const dock = els.humanDock();
  const slider = $("#human-slider");
  const number = $("#human-number");
  const lock = $("#human-lock");
  dock.classList.remove("hidden");
  slider.oninput = () => (number.value = slider.value);
  number.oninput = () => (slider.value = number.value);
  return new Promise((resolve) => {
    lock.onclick = () => {
      const v = Math.max(0, Math.min(100, parseInt(number.value || "0", 10)));
      dock.classList.add("hidden");
      resolve(v);
    };
  });
}

// ---------------------------------------------------------------------------
// History table
// ---------------------------------------------------------------------------

export function initHistoryTable(playerNames) {
  const head = $("#history-table thead");
  head.innerHTML = `<tr><th>R</th>${playerNames.map((n) => `<th>${n}</th>`).join("")}<th>Target</th><th>Winner</th></tr>`;
  $("#history-table tbody").innerHTML = "";
}

export function appendHistoryRow(record, playerNames) {
  const tbody = $("#history-table tbody");
  const cells = playerNames
    .map((n) => {
      if (!(n in record.choices)) return "<td class='dim'>—</td>";
      const inv = record.outcome.invalidated.includes(n) ? " class='inv' title='invalidated'" : "";
      const win = record.outcome.winners.includes(n) ? " class='win'" : "";
      return `<td${inv || win}>${record.choices[n]}</td>`;
    })
    .join("");
  const winner = record.outcome.winners.join(", ") || "nobody";
  const exact = record.outcome.isExactMatch ? " ◆exact" : "";
  const row = document.createElement("tr");
  row.innerHTML = `<td>${record.roundNumber}</td>${cells}<td class="tgt">${record.outcome.target.toFixed(1)}</td><td>${winner}${exact}</td>`;
  tbody.prepend(row);
}
