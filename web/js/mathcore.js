/**
 * Math core — the game-theory brain of the app.
 *
 * Everything numeric lives here: level-k ladders, implied reasoning depth,
 * opponent modeling, best-response scanning, the mixed-equilibrium simulator
 * (smoothed fictitious play), and the exact 2-player endgame analysis.
 *
 * LLM/persona players never do arithmetic — they choose among candidates
 * produced by this module.
 */

import { Rule, resolveRound } from "./engine.js";

// ---------------------------------------------------------------------------
// Level-k ladder & implied depth
// ---------------------------------------------------------------------------

/** The level-k pick: what a depth-k reasoner chooses. 50 * m^k. */
export function levelKPick(k, m = 0.8, base = 50) {
  return base * Math.pow(m, k);
}

/**
 * Invert the ladder: from an observed pick, the implied reasoning depth.
 * k = ln(c / 50) / ln(m).  Picks above 50 give negative depth ("level -1"),
 * pick 0 gives Infinity (the fixed point).
 */
export function impliedDepth(choice, m = 0.8, base = 50) {
  if (choice <= 0) return Infinity;
  return Math.log(choice / base) / Math.log(m);
}

/** Theoretical convergence curve: target if everyone reasons at depth = round. */
export function theoryTarget(round, m = 0.8, base = 50) {
  return base * Math.pow(m, round);
}

// ---------------------------------------------------------------------------
// Number aesthetics (Yashige's territory)
// ---------------------------------------------------------------------------

export const PRIMES = [2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53, 59, 61, 67, 71, 73, 79, 83, 89, 97];
export const FIBONACCI = [1, 2, 3, 5, 8, 13, 21, 34, 55, 89];

export function nearest(pool, x) {
  let best = pool[0];
  for (const p of pool) if (Math.abs(p - x) < Math.abs(best - x)) best = p;
  return best;
}

// ---------------------------------------------------------------------------
// Opponent modeling
// ---------------------------------------------------------------------------

/**
 * Predict each alive opponent's next pick from history.
 *
 * Model: players chase the target. For each opponent estimate a "chase ratio"
 * pick_t ≈ ratio * target_{t-1}, from their most recent behavior, then
 * extrapolate one round ahead. First round: assume a level-1-ish pick near 40.
 */
export function predictOpponents(history, aliveNames, selfName, m = 0.8) {
  const predictions = {};
  for (const name of aliveNames) {
    if (name === selfName) continue;
    predictions[name] = predictNextPick(history, name, m);
  }
  return predictions;
}

export function predictNextPick(history, name, m = 0.8) {
  const played = history.filter((r) => name in r.choices);
  if (played.length === 0) return Math.round(50 * m); // naive level-1 opener
  const last = played[played.length - 1];
  const lastPick = last.choices[name];
  const lastTarget = last.outcome.target;
  if (played.length === 1 || lastTarget < 1) {
    return clampInt(lastPick * m);
  }
  const prev = played[played.length - 2];
  const prevTarget = prev.outcome.target;
  const ratio = prevTarget > 1 ? lastPick / prevTarget : m;
  const bounded = Math.min(1.6, Math.max(0.3, ratio));
  return clampInt(bounded * lastTarget);
}

function clampInt(x, lo = 0, hi = 100) {
  return Math.max(lo, Math.min(hi, Math.round(x)));
}

// ---------------------------------------------------------------------------
// Best-response scanning
// ---------------------------------------------------------------------------

/**
 * Exact best response if opponents' picks were known with certainty:
 * choosing x makes target t = m(S + x)/n; solving x = t gives x = mS/(n - m).
 * The unique self-consistent "hit the target exactly" pick.
 */
export function exactBestResponse(predictedOthers, m = 0.8) {
  const others = Object.values(predictedOthers);
  const n = others.length + 1;
  const S = others.reduce((a, b) => a + b, 0);
  return (m * S) / (n - m);
}

/**
 * Scan every pick 0..100 against noisy samples of the predicted opponents.
 * Returns per-pick win probability under the ACTIVE RULES (so duplicate
 * invalidation and the 0/100 counter shape the landscape).
 */
export function scanResponses(predictedOthers, activeRules, {
  m = 0.8,
  samples = 40,
  noise = 6,
  self = "__self__",
  rng = Math.random,
} = {}) {
  const names = Object.keys(predictedOthers);
  const results = [];
  // Pre-draw opponent samples so every candidate x faces the same worlds.
  const worlds = [];
  for (let s = 0; s < samples; s++) {
    const world = {};
    for (const name of names) {
      const jitter = Math.round((rng() * 2 - 1) * noise);
      world[name] = clampInt(predictedOthers[name] + jitter);
    }
    worlds.push(world);
  }
  for (let x = 0; x <= 100; x++) {
    let wins = 0;
    for (const world of worlds) {
      const outcome = resolveRound({ ...world, [self]: x }, activeRules, m);
      if (outcome.winners.includes(self)) wins += 1;
    }
    results.push({ x, winProb: wins / samples });
  }
  return results;
}

/** Argmax pick of a scan, with optional filter over x. */
export function bestOfScan(scan, filter = null) {
  let best = null;
  for (const r of scan) {
    if (filter && !filter(r.x)) continue;
    if (!best || r.winProb > best.winProb) best = r;
  }
  return best;
}

// ---------------------------------------------------------------------------
// Candidate menu — what persona/LLM players choose among
// ---------------------------------------------------------------------------

/**
 * Build the full candidate menu for one player this round.
 * Each candidate: { key, value, label, rationale, winProb }.
 * Personas/LLM pick FROM this menu — they never compute numbers themselves.
 */
export function buildCandidates(game, selfName, { rng = Math.random } = {}) {
  const m = game.config.multiplier;
  const history = game.history;
  const rules = game.activeRules;
  const predicted = predictOpponents(history, game.aliveNames, selfName, m);
  const predictedValues = Object.values(predicted);
  const consensus = predictedValues.length
    ? predictedValues.reduce((a, b) => a + b, 0) / predictedValues.length
    : 40;
  const scan = scanResponses(predicted, rules, { m, rng });
  const probOf = (x) => scan[clampInt(x)].winProb;
  const candidates = [];
  const add = (key, value, label, rationale) => {
    const v = clampInt(value);
    if (candidates.some((c) => c.value === v)) return;
    candidates.push({ key, value: v, label, rationale, winProb: probOf(v) });
  };

  // Ladder rungs anchored on last target (or the 50-opener).
  const anchor = history.length ? history[history.length - 1].outcome.target : 50;
  add("level1", anchor * m, "level-1", `one step down the ladder: ${anchor.toFixed(1)} × ${m}`);
  add("level2", anchor * m * m, "level-2", "two steps: assume everyone else took one");
  add("level3", anchor * m * m * m, "level-3", "three steps: out-think the out-thinkers");

  // Exact self-consistent best response to the opponent model.
  const ebr = exactBestResponse(predicted, m);
  add("exact", ebr, "exact best response", `mS/(n−m) — the self-consistent target hit at ${ebr.toFixed(1)}`);

  // Global scan winner and an anti-duplicate offset of it.
  const top = bestOfScan(scan);
  add("scan", top.x, "scan optimum", `highest win probability (${Math.round(top.winProb * 100)}%) against sampled opponents`);
  const collision = new Set(predictedValues.map((v) => clampInt(v)));
  if (collision.has(top.x) && rules.has(Rule.DUPLICATE_INVALIDATION)) {
    const side = probOf(top.x + 1) >= probOf(top.x - 1) ? 1 : -1;
    add("antidup", top.x + side, "anti-duplicate", "the optimum is crowded — step off it before someone matches you");
  }

  // Outlier drag: best pick far from the herd (Chishiya's home turf).
  const far = bestOfScan(scan, (x) => Math.abs(x - consensus) >= 25);
  if (far) add("outlier", far.x, "outlier drag", `abandon the herd at ~${Math.round(consensus)}; drag the mean toward you`);

  // Beautiful numbers near the exact response (Yashige's home turf).
  add("prime", nearest(PRIMES, ebr), "nearest prime", "primes are lonely numbers — rarely duplicated");
  add("fib", nearest(FIBONACCI, ebr), "nearest Fibonacci", "nature's sequence, close enough to the target");

  // Endgame trap plays.
  if (rules.has(Rule.ZERO_HUNDRED_COUNTER)) {
    add("zero", 0, "the fixed point", "0 is where the ladder ends — bait, or conviction");
    add("hundred", 100, "the counter", "if anyone touches 0, 100 wins automatically");
  }

  return { candidates, predicted, consensus, scan, anchor };
}

// ---------------------------------------------------------------------------
// Mixed-equilibrium simulator (smoothed fictitious play / quantal response)
// ---------------------------------------------------------------------------

/**
 * Iteratively approximates the symmetric mixed equilibrium of the current
 * roster + rules by smoothed fictitious play: every step, each pure pick
 * 0..100 is scored against opponents drawn from the current population
 * distribution, and the population shifts toward a softmax best response.
 *
 * Step-able on purpose: the UI animates the distribution converging live.
 */
export class EquilibriumSim {
  constructor(nPlayers, activeRules, { m = 0.8, beta = 14, lr = 0.25, samplesPerPick = 48, rng = Math.random } = {}) {
    this.n = Math.max(2, nPlayers);
    this.rules = activeRules;
    this.m = m;
    this.beta = beta;
    this.lr = lr;
    this.samples = samplesPerPick;
    this.rng = rng;
    // Start from a soft bump around the naive opener rather than uniform.
    this.dist = new Float64Array(101);
    for (let x = 0; x <= 100; x++) this.dist[x] = Math.exp(-Math.pow((x - 40) / 25, 2));
    this._normalize();
    this.iteration = 0;
  }

  _normalize() {
    let s = 0;
    for (const v of this.dist) s += v;
    for (let x = 0; x <= 100; x++) this.dist[x] /= s;
  }

  _sampleFromDist() {
    let r = this.rng();
    for (let x = 0; x <= 100; x++) {
      r -= this.dist[x];
      if (r <= 0) return x;
    }
    return 100;
  }

  /** One fictitious-play step. Returns the updated distribution (length 101). */
  step() {
    const payoff = new Float64Array(101);
    const others = this.n - 1;
    for (let x = 0; x <= 100; x++) {
      let wins = 0;
      for (let s = 0; s < this.samples; s++) {
        const choices = { me: x };
        for (let o = 0; o < others; o++) choices[`o${o}`] = this._sampleFromDist();
        const outcome = resolveRound(choices, this.rules, this.m);
        if (outcome.winners.includes("me")) wins += 1;
      }
      payoff[x] = wins / this.samples;
    }
    // Softmax best response, blended into the population.
    let maxP = -Infinity;
    for (const p of payoff) maxP = Math.max(maxP, p);
    const br = new Float64Array(101);
    let s = 0;
    for (let x = 0; x <= 100; x++) {
      br[x] = Math.exp(this.beta * (payoff[x] - maxP));
      s += br[x];
    }
    for (let x = 0; x <= 100; x++) {
      this.dist[x] = (1 - this.lr) * this.dist[x] + this.lr * (br[x] / s);
    }
    this._normalize();
    this.iteration += 1;
    return this.dist;
  }
}

// ---------------------------------------------------------------------------
// Endgame analysis — the 2-player theorem and the RPS cycle
// ---------------------------------------------------------------------------

/**
 * 2-player fact: with picks a < b, target = 0.4(a+b); distances are
 * |0.6a − 0.4b| vs |0.6b − 0.4a|, and squaring shows LOWER ALWAYS WINS.
 * So both race to 0 — until the zero-hundred rule turns the duel into
 * rock-paper-scissors: 100 beats 0, 1 beats 100, 0 beats 1. No pure equilibrium.
 */
export function duelDistances(a, b, m = 0.8) {
  const target = (m * (a + b)) / 2;
  return { target, distA: Math.abs(a - target), distB: Math.abs(b - target) };
}

/** Best response in the endgame RPS cycle, given the opponent's expected pick. */
export function duelCounter(expectedOpponentPick) {
  if (expectedOpponentPick <= 0) return 100; // 100 beats 0 (the rule)
  if (expectedOpponentPick >= 100) return 1; // lower wins; 1 crushes 100
  if (expectedOpponentPick === 1) return 0;  // 0 beats 1 (lower wins)
  return expectedOpponentPick - 1;           // undercut by one (lower wins)
}

/** True when the game is in its RPS endgame: two alive + zero-hundred active. */
export function isDuelPhase(game) {
  return game.alivePlayers.length === 2 && game.activeRules.has(Rule.ZERO_HUNDRED_COUNTER);
}
