/**
 * Animated math visualizations.
 *
 * ConvergenceChart — picks & targets per round vs the 50·0.8ⁿ theory curve
 * CobwebChart     — fixed-point iteration of f(x)=0.8x, theory + actual play
 * DepthGauges     — implied reasoning depth k̂ = ln(c/a)/ln(0.8) per player
 * EquilibriumStrip — live smoothed-fictitious-play mixed equilibrium, 0..100
 * DuelCycle       — the endgame rock-paper-scissors triangle (0 → 1 → 100)
 *
 * All charts are hand-rolled SVG/DOM, dark-surface palette, hover tooltips.
 */

import { impliedDepth, theoryTarget } from "./mathcore.js";

const SVG_NS = "http://www.w3.org/2000/svg";

function svg(tag, attrs = {}, parent = null) {
  const el = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  if (parent) parent.appendChild(el);
  return el;
}

function div(cls, parent, html = "") {
  const el = document.createElement("div");
  el.className = cls;
  if (html) el.innerHTML = html;
  if (parent) parent.appendChild(el);
  return el;
}

// --- shared tooltip ---------------------------------------------------------

let tooltipEl = null;

function tooltip() {
  if (!tooltipEl) {
    tooltipEl = div("viz-tooltip", document.body);
    tooltipEl.style.display = "none";
  }
  return tooltipEl;
}

export function showTooltip(html, clientX, clientY) {
  const t = tooltip();
  t.innerHTML = html;
  t.style.display = "block";
  const pad = 14;
  const rect = t.getBoundingClientRect();
  let x = clientX + pad;
  let y = clientY - rect.height - pad;
  if (x + rect.width > window.innerWidth - 8) x = clientX - rect.width - pad;
  if (y < 8) y = clientY + pad;
  t.style.left = `${x}px`;
  t.style.top = `${y}px`;
}

export function hideTooltip() {
  tooltip().style.display = "none";
}

// --- number counter animation ----------------------------------------------

export function animateNumber(el, from, to, ms, fmt = (v) => v.toFixed(1)) {
  const start = performance.now();
  function frame(now) {
    const t = Math.min(1, (now - start) / ms);
    const eased = 1 - Math.pow(1 - t, 3);
    el.textContent = fmt(from + (to - from) * eased);
    if (t < 1) requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
}

/** Animate an SVG stroke drawing itself in. */
function drawIn(el, ms = 500, delay = 0) {
  let len = 100;
  try {
    if (el.getTotalLength) len = el.getTotalLength();
  } catch {
    return; // non-rendered element (hidden container) — skip the animation
  }
  el.style.strokeDasharray = `${len}`;
  el.style.strokeDashoffset = `${len}`;
  el.style.transition = "none";
  requestAnimationFrame(() => {
    el.style.transition = `stroke-dashoffset ${ms}ms ease-out ${delay}ms`;
    el.style.strokeDashoffset = "0";
  });
}

// ---------------------------------------------------------------------------
// Convergence chart
// ---------------------------------------------------------------------------

const M = { l: 38, r: 12, t: 12, b: 26 };
const W = 640;
const H = 300;

export class ConvergenceChart {
  /** seriesMeta: [{name, color}] for players. */
  constructor(container, seriesMeta) {
    this.container = container;
    this.meta = seriesMeta;
    this.xMax = 8;
    this._drawnRounds = 0;

    this.legend = div("chart-legend", container);
    for (const s of seriesMeta) {
      this.legend.insertAdjacentHTML(
        "beforeend",
        `<span class="legend-item"><i style="background:${s.color}"></i>${s.name}</span>`
      );
    }
    this.legend.insertAdjacentHTML(
      "beforeend",
      `<span class="legend-item"><i class="legend-line target"></i>Target</span>` +
        `<span class="legend-item"><i class="legend-line theory"></i>Theory 50·0.8ⁿ</span>`
    );

    this.svg = svg("svg", { viewBox: `0 0 ${W} ${H}`, class: "chart" }, container);
    this.gGrid = svg("g", {}, this.svg);
    this.gTheory = svg("g", {}, this.svg);
    this.gData = svg("g", {}, this.svg);
    this.gHover = svg("g", {}, this.svg);
    this._drawFrame();
  }

  _x(round) {
    return M.l + ((round - 1) / Math.max(1, this.xMax - 1)) * (W - M.l - M.r);
  }

  _y(v) {
    return M.t + (1 - v / 100) * (H - M.t - M.b);
  }

  _drawFrame() {
    this.gGrid.innerHTML = "";
    for (const v of [0, 25, 50, 75, 100]) {
      svg("line", { x1: M.l, x2: W - M.r, y1: this._y(v), y2: this._y(v), class: "gridline" }, this.gGrid);
      svg("text", { x: M.l - 6, y: this._y(v) + 4, class: "axis-label", "text-anchor": "end" }, this.gGrid).textContent = v;
    }
    for (let r = 1; r <= this.xMax; r++) {
      svg("text", { x: this._x(r), y: H - 8, class: "axis-label", "text-anchor": "middle" }, this.gGrid).textContent = r;
    }
    // Theory curve
    this.gTheory.innerHTML = "";
    const pts = [];
    for (let r = 1; r <= this.xMax; r++) pts.push(`${this._x(r)},${this._y(theoryTarget(r))}`);
    svg("polyline", { points: pts.join(" "), class: "theory-line" }, this.gTheory);
  }

  update(history) {
    if (history.length + 1 > this.xMax) {
      this.xMax += 6;
      this._fullRedraw(history);
      return;
    }
    for (let i = this._drawnRounds; i < history.length; i++) this._drawRound(history, i, true);
    this._drawnRounds = history.length;
    this._buildHover(history);
  }

  _fullRedraw(history) {
    this._drawFrame();
    this.gData.innerHTML = "";
    for (let i = 0; i < history.length; i++) this._drawRound(history, i, false);
    this._drawnRounds = history.length;
    this._buildHover(history);
  }

  _drawRound(history, i, animate) {
    const rec = history[i];
    const prev = i > 0 ? history[i - 1] : null;
    const x = this._x(rec.roundNumber);
    // player segments + markers
    for (const s of this.meta) {
      if (!(s.name in rec.choices)) continue;
      const y = this._y(rec.choices[s.name]);
      if (prev && s.name in prev.choices) {
        const seg = svg(
          "line",
          { x1: this._x(prev.roundNumber), y1: this._y(prev.choices[s.name]), x2: x, y2: y, stroke: s.color, class: "series-seg" },
          this.gData
        );
        if (animate) drawIn(seg, 420);
      }
      const dot = svg("circle", { cx: x, cy: y, r: 3.5, fill: s.color, class: animate ? "marker pop" : "marker" }, this.gData);
      dot.style.animationDelay = animate ? "120ms" : "0ms";
    }
    // target segment + marker
    const ty = this._y(rec.outcome.target);
    if (prev) {
      const seg = svg(
        "line",
        { x1: this._x(prev.roundNumber), y1: this._y(prev.outcome.target), x2: x, y2: ty, class: "target-seg series-seg" },
        this.gData
      );
      if (animate) drawIn(seg, 420, 150);
    }
    svg("circle", { cx: x, cy: ty, r: 4.5, class: animate ? "target-marker pop" : "target-marker" }, this.gData);
  }

  _buildHover(history) {
    this.gHover.innerHTML = "";
    const colW = (W - M.l - M.r) / Math.max(1, this.xMax - 1);
    for (const rec of history) {
      const x = this._x(rec.roundNumber);
      const rect = svg(
        "rect",
        { x: x - colW / 2, y: M.t, width: colW, height: H - M.t - M.b, fill: "transparent" },
        this.gHover
      );
      rect.addEventListener("mousemove", (e) => {
        const rows = this.meta
          .filter((s) => s.name in rec.choices)
          .map((s) => `<div><i style="background:${s.color}"></i>${s.name}: <b>${rec.choices[s.name]}</b></div>`)
          .join("");
        showTooltip(
          `<div class="tt-title">Round ${rec.roundNumber}</div>${rows}` +
            `<div class="tt-target">Target: <b>${rec.outcome.target.toFixed(1)}</b></div>`,
          e.clientX,
          e.clientY
        );
      });
      rect.addEventListener("mouseleave", hideTooltip);
    }
  }
}

// ---------------------------------------------------------------------------
// Cobweb chart — fixed-point iteration on f(x) = 0.8x
// ---------------------------------------------------------------------------

const CW = 320;
const CM = { l: 34, r: 10, t: 10, b: 26 };

export class CobwebChart {
  constructor(container, m = 0.8) {
    this.m = m;
    this.svg = svg("svg", { viewBox: `0 0 ${CW} ${CW}`, class: "chart square" }, container);
    this._roundsDrawn = 0;
    this._drawStatic();
    this.gActual = svg("g", {}, this.svg);
  }

  _x(v) {
    return CM.l + (v / 100) * (CW - CM.l - CM.r);
  }

  _y(v) {
    return CM.t + (1 - v / 100) * (CW - CM.t - CM.b);
  }

  _drawStatic() {
    for (const v of [0, 50, 100]) {
      svg("text", { x: this._x(v), y: CW - 8, class: "axis-label", "text-anchor": "middle" }, this.svg).textContent = v;
      svg("text", { x: CM.l - 5, y: this._y(v) + 4, class: "axis-label", "text-anchor": "end" }, this.svg).textContent = v;
    }
    // y = x
    svg("line", { x1: this._x(0), y1: this._y(0), x2: this._x(100), y2: this._y(100), class: "identity-line" }, this.svg);
    svg("text", { x: this._x(88), y: this._y(93), class: "axis-label" }, this.svg).textContent = "y = x";
    // y = m·x
    svg("line", { x1: this._x(0), y1: this._y(0), x2: this._x(100), y2: this._y(100 * this.m), class: "map-line" }, this.svg);
    svg("text", { x: this._x(72), y: this._y(64), class: "axis-label accent" }, this.svg).textContent = `y = ${this.m}x`;
    // fixed point
    svg("circle", { cx: this._x(0), cy: this._y(0), r: 4, class: "fixed-point" }, this.svg);

    // Theoretical cobweb staircase from 50, ambient draw-in
    const pts = [];
    let x = 50;
    pts.push([x, 0]);
    for (let i = 0; i < 9; i++) {
      const fx = x * this.m;
      pts.push([x, fx]); // vertical to the map
      pts.push([fx, fx]); // horizontal to y = x
      x = fx;
    }
    const path = svg(
      "polyline",
      { points: pts.map(([px, py]) => `${this._x(px)},${this._y(py)}`).join(" "), class: "cobweb-theory" },
      this.svg
    );
    drawIn(path, 3200, 400);
  }

  /** Overlay actual play: dot at (mean, target) each round, spiral path between rounds. */
  update(history) {
    for (let i = this._roundsDrawn; i < history.length; i++) {
      const rec = history[i];
      const mean = rec.outcome.target / this.m;
      const px = this._x(mean);
      const py = this._y(rec.outcome.target);
      if (i > 0) {
        const prev = history[i - 1];
        const seg = svg(
          "line",
          { x1: this._x(prev.outcome.target / this.m), y1: this._y(prev.outcome.target), x2: px, y2: py, class: "cobweb-actual" },
          this.gActual
        );
        drawIn(seg, 600);
      }
      const dot = svg("circle", { cx: px, cy: py, r: 4, class: "target-marker pop pulse" }, this.gActual);
      dot.addEventListener("mousemove", (e) =>
        showTooltip(
          `<div class="tt-title">Round ${rec.roundNumber}</div><div>mean: <b>${mean.toFixed(1)}</b></div><div>target: <b>${rec.outcome.target.toFixed(1)}</b></div>`,
          e.clientX,
          e.clientY
        )
      );
      dot.addEventListener("mouseleave", hideTooltip);
    }
    this._roundsDrawn = history.length;
  }
}

// ---------------------------------------------------------------------------
// Implied-depth gauges
// ---------------------------------------------------------------------------

const DEPTH_MAX = 6;

export class DepthGauges {
  constructor(container, seriesMeta) {
    this.rows = new Map();
    for (const s of seriesMeta) {
      const row = div("depth-row", container);
      row.innerHTML =
        `<span class="depth-name"><i style="background:${s.color}"></i>${s.name}</span>` +
        `<span class="depth-track"><span class="depth-fill" style="background:${s.color}"></span></span>` +
        `<span class="depth-value">–</span>`;
      this.rows.set(s.name, {
        fill: row.querySelector(".depth-fill"),
        value: row.querySelector(".depth-value"),
        row,
        last: 0,
      });
    }
  }

  /** Depth is measured against the round's anchor (previous target, or 50). */
  update(history) {
    if (!history.length) return;
    const rec = history[history.length - 1];
    const anchor = history.length > 1 ? history[history.length - 2].outcome.target : 50;
    for (const [name, r] of this.rows) {
      if (!(name in rec.choices)) {
        r.row.classList.add("dead");
        continue;
      }
      const c = rec.choices[name];
      const k = c <= 0 ? Infinity : Math.log(c / anchor) / Math.log(0.8);
      const clamped = k === Infinity ? DEPTH_MAX : Math.max(-1, Math.min(DEPTH_MAX, k));
      const pct = ((clamped + 1) / (DEPTH_MAX + 1)) * 100;
      r.fill.style.width = `${pct}%`;
      // ∞ = picked the fixed point; −∞ = leapt far ABOVE the anchor (e.g. the 100-counter).
      const fmt = (v) => (k === Infinity ? "∞" : k < -6 ? "−∞" : v.toFixed(1));
      animateNumber(r.value, r.last, clamped, 700, fmt);
      r.value.title = `implied depth k̂ = ln(${c}/${anchor.toFixed(1)}) / ln(0.8) = ${fmt(k)}`;
      r.last = clamped;
    }
  }
}

// ---------------------------------------------------------------------------
// Equilibrium strip — live fictitious play
// ---------------------------------------------------------------------------

export class EquilibriumStrip {
  constructor(container) {
    this.status = div("eq-status", container, "waiting…");
    this.strip = div("eq-strip", container);
    this.cells = [];
    for (let x = 0; x <= 100; x++) {
      const cell = div("eq-cell", this.strip);
      cell.addEventListener("mousemove", (e) =>
        showTooltip(`<div><b>${x}</b> — P(x) ${(this._dist ? this._dist[x] * 100 : 0).toFixed(1)}%</div>`, e.clientX, e.clientY)
      );
      cell.addEventListener("mouseleave", hideTooltip);
      this.cells.push(cell);
    }
    const axis = div("eq-axis", container);
    for (const v of [0, 25, 50, 75, 100]) axis.insertAdjacentHTML("beforeend", `<span>${v}</span>`);
    this.markers = div("eq-markers", this.strip);
    this._timer = null;
    this._dist = null;
  }

  /** Animate a sim converging: one fictitious-play step every tick. */
  run(sim, steps = 60, tickMs = 90) {
    this.stop();
    this._timer = setInterval(() => {
      const dist = sim.step();
      this._dist = dist;
      this._paint(dist);
      this.status.textContent = `smoothed fictitious play — iteration ${sim.iteration}/${steps} · ${sim.n} players`;
      if (sim.iteration >= steps) {
        this.stop();
        this.status.textContent = `mixed equilibrium ≈ converged (${sim.n} players, ${sim.rules.size} rule${sim.rules.size === 1 ? "" : "s"})`;
      }
    }, tickMs);
  }

  stop() {
    if (this._timer) clearInterval(this._timer);
    this._timer = null;
  }

  _paint(dist) {
    let max = 0;
    for (const v of dist) max = Math.max(max, v);
    for (let x = 0; x <= 100; x++) {
      const a = max > 0 ? Math.pow(dist[x] / max, 0.65) : 0;
      this.cells[x].style.background = `rgba(57, 135, 229, ${(a * 0.95).toFixed(3)})`;
    }
  }

  /** Show where players actually picked last round. */
  mark(choices, colorOf) {
    this.markers.innerHTML = "";
    for (const [name, v] of Object.entries(choices)) {
      const mk = div("eq-mark", this.markers);
      mk.style.left = `${(v / 100) * 100}%`;
      mk.style.background = colorOf(name);
      mk.title = `${name}: ${v}`;
    }
  }
}

// ---------------------------------------------------------------------------
// Duel cycle — the endgame RPS triangle
// ---------------------------------------------------------------------------

export class DuelCycle {
  constructor(container) {
    this.panel = container.closest(".panel");
    this.root = div("duel-cycle hidden", container);
    if (this.panel) this.panel.classList.add("hidden");
    this.root.innerHTML = `<div class="duel-title">ENDGAME — no pure equilibrium</div>`;
    const s = svg("svg", { viewBox: "0 0 260 240", class: "duel-svg" }, this.root);

    const nodes = {
      0: { x: 130, y: 44 },
      100: { x: 42, y: 190 },
      1: { x: 218, y: 190 },
    };
    // edges: winner <- loser, arrow points at the number it BEATS
    const edges = [
      { from: 100, to: 0, label: "the rule", key: "100beats0" },
      { from: 1, to: 100, label: "lower wins", key: "1beats100" },
      { from: 0, to: 1, label: "lower wins", key: "0beats1" },
    ];
    this.edgeEls = {};
    for (const e of edges) {
      const a = nodes[e.from];
      const b = nodes[e.to];
      const mx = (a.x + b.x) / 2 + (b.y - a.y) * 0.18;
      const my = (a.y + b.y) / 2 - (b.x - a.x) * 0.18;
      const path = svg("path", { d: `M ${a.x} ${a.y} Q ${mx} ${my} ${b.x} ${b.y}`, class: "duel-edge flow" }, s);
      this.edgeEls[e.key] = path;
      svg("text", { x: mx, y: my, class: "axis-label", "text-anchor": "middle" }, s).textContent = e.label;
    }
    for (const [num, p] of Object.entries(nodes)) {
      svg("circle", { cx: p.x, cy: p.y, r: 22, class: "duel-node" }, s);
      svg("text", { x: p.x, y: p.y + 5, class: "duel-node-label", "text-anchor": "middle" }, s).textContent = num;
    }
    this.caption = div("duel-caption", this.root, "0 beats 1 · 1 beats 100 · 100 beats 0");
  }

  show() {
    this.root.classList.remove("hidden");
    if (this.panel) this.panel.classList.remove("hidden");
  }

  hide() {
    this.root.classList.add("hidden");
    if (this.panel) this.panel.classList.add("hidden");
  }

  /** Flash the edge that just decided a round, if any. */
  fire(choices) {
    const vals = Object.values(choices);
    let key = null;
    if (vals.includes(0) && vals.includes(100)) key = "100beats0";
    else if (vals.includes(1) && vals.includes(100)) key = "1beats100";
    else if (vals.includes(0) && vals.includes(1)) key = "0beats1";
    if (!key) return;
    const el = this.edgeEls[key];
    el.classList.remove("fired");
    void el.getBoundingClientRect();
    el.classList.add("fired");
    this.caption.textContent = {
      "100beats0": "⚡ 100 BEATS 0 — the counter fires",
      "1beats100": "⚡ 1 BEATS 100 — lower always wins",
      "0beats1": "⚡ 0 BEATS 1 — the fixed point bites",
    }[key];
  }
}
